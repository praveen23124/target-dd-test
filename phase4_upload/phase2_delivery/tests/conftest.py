"""
conftest.py — Login once, share the authenticated session across all runs.

The browser opens ONCE for login, saves the storage state, then every
parametrised test run reuses that state in a shared context so we never
log-in again mid-suite.

Viewport strategy
─────────────────
Both the login browser and the shared test context are launched with
`--start-maximized` so Chromium fills the real monitor resolution, and
`no_viewport=True` so Playwright never overrides that with a fixed size.
This mirrors genuine human-user behaviour and prevents layout cropping.
"""

import json
import pytest
from playwright.sync_api import sync_playwright
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config import EMAIL, PASSWORD, BASE_URL, UNIPROT_CSV, NUM_RUNS


# ── Load UniProt IDs ──────────────────────────────────────────────────────────

def load_uniprot_ids():
    csv_path = os.path.join(os.path.dirname(__file__), "..", UNIPROT_CSV)

    with open(csv_path) as f:
        pool = [line.strip() for line in f if line.strip()]

    if not pool:
        raise ValueError(f"No UniProt IDs found in {UNIPROT_CSV}")

    if NUM_RUNS is None:
        return pool

    return [pool[i % len(pool)] for i in range(NUM_RUNS)]


UNIPROT_IDS = load_uniprot_ids()


# ── Shared result stores (populated by test modules) ─────────────────────────

_all_run_results  = []   # Phase 1 — populated by test_1_target_dd.py
_all_perf_results = []   # Phase 1 — populated by test_1_target_dd.py


# ── One-time login fixture ────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def saved_session():
    """Login once and persist the auth state for the whole test session."""
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--start-maximized"],   # fill real monitor resolution
        )
        context = browser.new_context(
            no_viewport=True,             # surrender resolution to the OS
        )
        page = context.new_page()

        page.goto(BASE_URL)
        page.wait_for_load_state("networkidle")

        page.fill('input[type="email"]',    EMAIL)
        page.fill('input[type="password"]', PASSWORD)
        page.click('button:has-text("Sign in")')
        page.wait_for_url("**/dashboard**", timeout=60_000)

        # Navigate to Target DD so the session_storage is populated
        page.locator("a[href='/targetid']").first.click()
        page.wait_for_selector(
            'input[placeholder="Search by Target or UniProt ID"]',
            timeout=30_000,
        )

        storage_state = context.storage_state()

        session_storage = page.evaluate("""
            () => {
                const data = {};
                for (let i = 0; i < sessionStorage.length; i++) {
                    const key = sessionStorage.key(i);
                    data[key] = sessionStorage.getItem(key);
                }
                return data;
            }
        """)

        browser.close()

    yield {"storage_state": storage_state, "session_storage": session_storage}


# ── Shared browser context (session-scoped) ───────────────────────────────────

@pytest.fixture(scope="session")
def browser_context(saved_session):
    """Return a persistent, authenticated browser context for the whole suite."""
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--start-maximized"],   # fill real monitor resolution
        )
        context = browser.new_context(
            no_viewport=True,             # surrender resolution to the OS
            storage_state=saved_session["storage_state"],
        )

        context.add_init_script(f"""
            const data = {json.dumps(saved_session["session_storage"])};
            for (const [k, v] of Object.entries(data)) {{
                try {{ sessionStorage.setItem(k, v); }} catch(e) {{}}
            }}
        """)

        yield context

        context.close()
        browser.close()


# ── Generate HTML reports after the session ends ──────────────────────────────

def pytest_sessionfinish(session, exitstatus):
    # ── Phase 1 reports (unchanged) ───────────────────────────────────────────
    from tests.test_1_target_dd import _generate_test_report, _generate_perf_report

    if _all_run_results:
        _generate_test_report(_all_run_results)

    if _all_perf_results:
        _generate_perf_report(_all_perf_results)

    # ── Phase 2 report ────────────────────────────────────────────────────────
    try:
        from tests.test_2_navigation import _phase2_run_results
        if _phase2_run_results:
            _generate_phase2_report(_phase2_run_results)
    except ImportError:
        pass   # Phase 2 not collected this run — fine

    # ── Phase 3 report ────────────────────────────────────────────────────────
    try:
        from tests.test_3_structures import _phase3_run_results
        if _phase3_run_results:
            _generate_phase3_report(_phase3_run_results)
    except ImportError:
        pass   # Phase 3 not collected this run — fine

    # ── Phase 4 report ────────────────────────────────────────────────────────
    try:
        from tests.test_4_validation import _phase4_run_results
        if _phase4_run_results:
            _generate_phase4_report(_phase4_run_results)
    except ImportError:
        pass   # Phase 4 not collected this run — fine


# ── Phase 2 HTML report generator ────────────────────────────────────────────

def _generate_phase2_report(all_results):
    """
    Generate reports/targetdd_phase2_report.html — step-level pass/fail
    for Phase 2 Navigation & Interactions, styled to match Phase 1.
    """
    from datetime import datetime

    os.makedirs("reports", exist_ok=True)
    now         = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    total_runs  = len(all_results)
    passed_runs = sum(1 for r in all_results if r["passed"])
    failed_runs = total_runs - passed_runs

    # ── TC summary rows ───────────────────────────────────────────────────────
    TC_LABELS = {
        "TC-002": "Partial search — dropdown shows variants",
        "TC-008": "PDB ID link → RCSB page",
        "TC-009": "View button → 3D Structures viewer",
        "TC-025": "Change activity type in Top Activities",
        "TC-031": "Change activity type in Scaffolds",
        "TC-040": "UniProt ID persists across all tabs",
        "TC-042": "Loading indicators appear and resolve",
    }

    def _tc_status(steps, prefix):
        """Return (passed, total) for steps whose name starts with prefix."""
        matched = [s for s in steps if s["name"].startswith(prefix)]
        if not matched:
            return None, None
        return sum(1 for s in matched if s["passed"]), len(matched)

    css = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: 'Segoe UI', Arial, sans-serif; background: #f4f6f9; color: #2d3748; padding: 32px 24px; }
  .report-header { background: linear-gradient(135deg, #1a3c5e 0%, #2563a8 100%); color: #fff; border-radius: 10px; padding: 28px 32px; margin-bottom: 28px; box-shadow: 0 4px 16px rgba(37,99,168,0.18); }
  .report-header h1 { font-size: 1.7rem; font-weight: 700; margin-bottom: 10px; }
  .meta-grid { display: flex; flex-wrap: wrap; gap: 18px 36px; font-size: 0.93rem; opacity: 0.92; }
  .meta-item span { font-weight: 600; }
  .badge { display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 0.82rem; font-weight: 700; margin-left: 6px; }
  .badge-green { background: #22c55e; color: #fff; }
  .badge-red   { background: #ef4444; color: #fff; }
  .section { background: #fff; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.07); margin-bottom: 24px; overflow: hidden; }
  .section-title { font-size: 1.05rem; font-weight: 700; padding: 16px 20px 12px; border-bottom: 2px solid #e8edf5; color: #1a3c5e; background: #f8fafd; }
  table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
  thead tr { background: #f0f4fb; }
  th { padding: 10px 12px; text-align: left; font-weight: 600; color: #374151; border-bottom: 2px solid #dde3ef; white-space: nowrap; }
  td { padding: 8px 12px; border-bottom: 1px solid #eef0f5; }
  tr.run-header td { background: #e9ecef; font-weight: bold; padding: 10px 12px; border-left: 4px solid #2563a8; }
  tr.run-pass td { border-left: 4px solid #22c55e !important; }
  tr.run-fail td { border-left: 4px solid #ef4444 !important; }
  tr.step-ok td { background: #f0fff4; }
  tr.step-fail td { background: #fff8f8; color: #b91c1c; }
  tr.tc-pass td { background: #f0fff4; }
  tr.tc-fail td { background: #fff8f8; color: #b91c1c; }
  tr.tc-skip td { background: #fafafa; color: #9ca3af; }
  .err { color: #dc3545; font-size: 11px; }
  .footer { text-align: center; color: #9ca3af; font-size: 0.82rem; margin-top: 16px; }
"""

    # ── TC summary table ──────────────────────────────────────────────────────
    tc_rows = ""
    for r in all_results:
        for tc_id, tc_desc in TC_LABELS.items():
            p, t = _tc_status(r["steps"], tc_id)
            if p is None:
                row_cls = "tc-skip"
                status  = "—"
            elif p == t:
                row_cls = "tc-pass"
                status  = f"✅ {p}/{t}"
            else:
                row_cls = "tc-fail"
                status  = f"❌ {p}/{t}"
            tc_rows += f"""
        <tr class="{row_cls}">
          <td><strong>{tc_id}</strong></td>
          <td>{tc_desc}</td>
          <td>{status}</td>
        </tr>"""

    tc_summary_section = f"""
<div class="section">
  <div class="section-title">🗂 TC Coverage Summary</div>
  <table>
    <thead><tr><th>TC</th><th>Description</th><th>Result</th></tr></thead>
    <tbody>{tc_rows}</tbody>
  </table>
</div>
"""

    # ── Step-by-step detail ───────────────────────────────────────────────────
    detail_rows = ""
    for r in all_results:
        icon    = "✅" if r["passed"] else "❌"
        hdr_cls = "run-pass" if r["passed"] else "run-fail"
        detail_rows += f"""
        <tr class="run-header {hdr_cls}">
          <td colspan="4">
            {icon} Phase 2 — {r["uniprot_id"]} &nbsp;|&nbsp;
            {r["passed_steps"]}/{r["total_steps"]} steps &nbsp;|&nbsp;
            {r["duration_s"]}s &nbsp;|&nbsp; {r["timestamp"]}
          </td>
        </tr>"""
        for s in r["steps"]:
            s_icon  = "✅" if s["passed"] else "❌"
            err     = f'<span class="err">{s["error"]}</span>' if s["error"] else ""
            row_cls = "step-ok" if s["passed"] else "step-fail"
            detail_rows += f"""
        <tr class="{row_cls}">
          <td>{s_icon}</td>
          <td>{s["name"]}</td>
          <td>{s["duration"]}s</td>
          <td>{err}</td>
        </tr>"""

    detail_section = f"""
<div class="section">
  <div class="section-title">📋 Step-by-Step Results</div>
  <table>
    <thead><tr><th>Status</th><th>Step</th><th>Duration</th><th>Error</th></tr></thead>
    <tbody>{detail_rows}</tbody>
  </table>
</div>
"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CASCADE Target DD — Phase 2 Report</title>
<style>{css}</style>
</head>
<body>
<div class="report-header">
  <h1>🧭 CASCADE Target DD — Phase 2: Navigation &amp; Interactions</h1>
  <div class="meta-grid">
    <div class="meta-item">📅 Generated: <span>{now}</span></div>
    <div class="meta-item">UniProt: <span>P24941 (CDK2)</span></div>
    <div class="meta-item">
      Passed: <span class="badge badge-green">{passed_runs} ✅</span>
    </div>
    <div class="meta-item">
      Failed: <span class="badge badge-red">{failed_runs} ❌</span>
    </div>
  </div>
</div>
{tc_summary_section}
{detail_section}
<div class="footer">
  Generated by CASCADE Target DD Performance Tester · {now}
</div>
</body>
</html>"""

    path = os.path.join("reports", "targetdd_phase2_report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"\n  📄 Phase 2 report → {path}")


# ── Phase 3 HTML report generator ────────────────────────────────────────────

def _generate_phase3_report(all_results):
    """
    Generate reports/targetdd_phase3_report.html
    Sections: Entry, TC-017 Ligand Focus, TC-012 Show Surface,
              TC-013 Select Chains, TC-014 Ligand Style,
              TC-015 Water Molecules, TC-016 Hydrogens
    Each section shows its own steps with pass/fail, matching Phase 1/2 style.
    """
    from datetime import datetime

    os.makedirs("reports", exist_ok=True)
    now         = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    total_runs  = len(all_results)
    passed_runs = sum(1 for r in all_results if r["passed"])
    failed_runs = total_runs - passed_runs

    # Section definitions: (display_title, step_prefix, tc_id)
    SECTIONS = [
        ("🚀 Entry — Navigate to Viewer",        ["Navigate to 3D viewer", "3D viewer ready"],  "Entry"),
        ("🎯 TC-017 — Ligand Focus",              ["TC-017"],                                    "TC-017"),
        ("🌐 TC-012 — Show Surface",              ["TC-012"],                                    "TC-012"),
        ("⛓ TC-013 — Select Chains",              ["TC-013"],                                    "TC-013"),
        ("💊 TC-014 — Ligand Style",              ["TC-014"],                                    "TC-014"),
        ("💧 TC-015 — Show Water Molecules",      ["TC-015"],                                    "TC-015"),
        ("⚗️ TC-016 — Hydrogens",                 ["TC-016"],                                    "TC-016"),
    ]

    css = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: 'Segoe UI', Arial, sans-serif; background: #f4f6f9; color: #2d3748; padding: 32px 24px; }
  .report-header { background: linear-gradient(135deg, #1a3c5e 0%, #2563a8 100%); color: #fff; border-radius: 10px; padding: 28px 32px; margin-bottom: 28px; box-shadow: 0 4px 16px rgba(37,99,168,0.18); }
  .report-header h1 { font-size: 1.7rem; font-weight: 700; margin-bottom: 10px; }
  .meta-grid { display: flex; flex-wrap: wrap; gap: 18px 36px; font-size: 0.93rem; opacity: 0.92; }
  .meta-item span { font-weight: 600; }
  .badge { display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 0.82rem; font-weight: 700; margin-left: 6px; }
  .badge-green { background: #22c55e; color: #fff; }
  .badge-red   { background: #ef4444; color: #fff; }
  .badge-grey  { background: #9ca3af; color: #fff; }
  .section { background: #fff; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.07); margin-bottom: 24px; overflow: hidden; }
  .section-title { font-size: 1.05rem; font-weight: 700; padding: 14px 20px; border-bottom: 2px solid #e8edf5; color: #1a3c5e; background: #f8fafd; display: flex; justify-content: space-between; align-items: center; }
  .section-title .tc-badge { font-size: 0.82rem; font-weight: 700; padding: 3px 12px; border-radius: 12px; }
  table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
  thead tr { background: #f0f4fb; }
  th { padding: 10px 12px; text-align: left; font-weight: 600; color: #374151; border-bottom: 2px solid #dde3ef; white-space: nowrap; }
  td { padding: 8px 12px; border-bottom: 1px solid #eef0f5; }
  tr.run-header td { background: #e9ecef; font-weight: bold; padding: 10px 12px; border-left: 4px solid #2563a8; }
  tr.run-pass td { border-left: 4px solid #22c55e !important; }
  tr.run-fail td { border-left: 4px solid #ef4444 !important; }
  tr.step-ok    td { background: #f0fff4; }
  tr.step-fail  td { background: #fff8f8; color: #b91c1c; }
  tr.step-alias td { background: #f0f6ff; color: #2563a8; font-style: italic; }
  tr.no-steps   td { background: #fafafa; color: #9ca3af; font-style: italic; }
  .err { color: #dc3545; font-size: 11px; }
  .alias-note { color: #2563a8; font-size: 11px; }
  .summary-section { background: #fff; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.07); margin-bottom: 24px; overflow: hidden; }
  .footer { text-align: center; color: #9ca3af; font-size: 0.82rem; margin-top: 16px; }
"""

    def steps_for_section(steps, prefixes):
        """Return steps whose name starts with any of the given prefixes."""
        matched = []
        for s in steps:
            for p in prefixes:
                if s["name"].startswith(p):
                    matched.append(s)
                    break
        return matched

    def section_badge(steps):
        if not steps:
            return '<span class="tc-badge badge-grey">—</span>'
        p = sum(1 for s in steps if s["passed"])
        t = len(steps)
        if p == t:
            return f'<span class="tc-badge badge-green">✅ {p}/{t}</span>'
        return f'<span class="tc-badge badge-red">❌ {p}/{t}</span>'

    # ── Overall summary table ────────────────────────────────────────────────
    summary_rows = ""
    for r in all_results:
        for title, prefixes, tc_id in SECTIONS:
            sec_steps = steps_for_section(r["steps"], prefixes)
            badge = section_badge(sec_steps)
            summary_rows += f"""
        <tr>
          <td><strong>{tc_id}</strong></td>
          <td>{title}</td>
          <td>{badge}</td>
        </tr>"""

    summary_html = f"""
<div class="summary-section">
  <div class="section-title">🗂 TC Coverage Summary</div>
  <table>
    <thead><tr><th>TC</th><th>Section</th><th>Result</th></tr></thead>
    <tbody>{summary_rows}</tbody>
  </table>
</div>
"""

    # ── Per-section detail blocks ────────────────────────────────────────────
    sections_html = ""
    for r in all_results:
        for title, prefixes, tc_id in SECTIONS:
            sec_steps = steps_for_section(r["steps"], prefixes)
            badge = section_badge(sec_steps)

            if sec_steps:
                step_rows = ""
                for s in sec_steps:
                    icon    = "✅" if s["passed"] else "❌"
                    is_alias = s.get("alias", False)
                    if is_alias:
                        row_cls = "step-alias"
                        note    = f'<span class="alias-note">📎 shared search box — result from source TC above</span>'
                        step_rows += f"""
        <tr class="{row_cls}">
          <td>{icon}</td>
          <td>{s["name"]}</td>
          <td>—</td>
          <td>{note}</td>
        </tr>"""
                    else:
                        err     = f'<span class="err">{s["error"]}</span>' if s["error"] else ""
                        row_cls = "step-ok" if s["passed"] else "step-fail"
                        step_rows += f"""
        <tr class="{row_cls}">
          <td>{icon}</td>
          <td>{s["name"]}</td>
          <td>{s["duration"]}s</td>
          <td>{err}</td>
        </tr>"""
            else:
                step_rows = """
        <tr class="no-steps"><td colspan="4">No steps recorded for this section</td></tr>"""

            sections_html += f"""
<div class="section">
  <div class="section-title">
    <span>{title}</span>
    {badge}
  </div>
  <table>
    <thead><tr><th>Status</th><th>Step</th><th>Duration</th><th>Error</th></tr></thead>
    <tbody>{step_rows}</tbody>
  </table>
</div>
"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CASCADE Target DD — Phase 3 Report</title>
<style>{css}</style>
</head>
<body>
<div class="report-header">
  <h1>🔬 CASCADE Target DD — Phase 3: 3D Structures Viewer</h1>
  <div class="meta-grid">
    <div class="meta-item">📅 Generated: <span>{now}</span></div>
    <div class="meta-item">UniProt: <span>P00533 (EGFR)</span></div>
    <div class="meta-item">
      Passed: <span class="badge badge-green">{passed_runs} ✅</span>
    </div>
    <div class="meta-item">
      Failed: <span class="badge badge-red">{failed_runs} ❌</span>
    </div>
  </div>
</div>
{summary_html}
{sections_html}
<div class="footer">
  Generated by CASCADE Target DD Performance Tester · {now}
</div>
</body>
</html>"""

    path = os.path.join("reports", "targetdd_phase3_report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"\n  📄 Phase 3 report → {path}")


# ── Phase 4 HTML report generator ────────────────────────────────────────────

def _generate_phase4_report(all_results):
    """
    Generate reports/targetdd_phase4_report.html
    Sections per TC group: Target Search, PDB IDs, Chem Space,
    Top Activities, Scaffolds, Clinical Candidates.
    """
    from datetime import datetime

    os.makedirs("reports", exist_ok=True)
    now         = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    total_runs  = len(all_results)
    passed_runs = sum(1 for r in all_results if r["passed"])
    failed_runs = total_runs - passed_runs

    # Option B: TC-010/021/032/038 share one browser action; TC-011/022/039 share one.
    # Sections reflect the logical grouping — alias TCs appear in their own row.
    SECTIONS = [
        ("🔍 Target Search",                                    ["TC-003", "TC-004", "TC-005"]),
        ("🔎 Invalid UniProt — all tabs (TC-010/021/032/038)",  ["TC-010", "TC-021", "TC-032", "TC-038"]),
        ("🗑 Empty UniProt — all tabs (TC-011/022/039)",        ["TC-011", "TC-022", "TC-039"]),
        ("📊 Top Activities Tab",                               ["TC-026", "TC-027", "TC-028"]),
        ("🧩 Scaffolds — TC-033: Heading count = card count",   ["TC-033"]),
    ]

    css = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: 'Segoe UI', Arial, sans-serif; background: #f4f6f9; color: #2d3748; padding: 32px 24px; }
  .report-header { background: linear-gradient(135deg, #1a3c5e 0%, #2563a8 100%); color: #fff; border-radius: 10px; padding: 28px 32px; margin-bottom: 28px; box-shadow: 0 4px 16px rgba(37,99,168,0.18); }
  .report-header h1 { font-size: 1.7rem; font-weight: 700; margin-bottom: 10px; }
  .meta-grid { display: flex; flex-wrap: wrap; gap: 18px 36px; font-size: 0.93rem; opacity: 0.92; }
  .meta-item span { font-weight: 600; }
  .badge { display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 0.82rem; font-weight: 700; margin-left: 6px; }
  .badge-green { background: #22c55e; color: #fff; }
  .badge-red   { background: #ef4444; color: #fff; }
  .badge-grey  { background: #9ca3af; color: #fff; }
  .section { background: #fff; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.07); margin-bottom: 24px; overflow: hidden; }
  .section-title { font-size: 1.05rem; font-weight: 700; padding: 14px 20px; border-bottom: 2px solid #e8edf5; color: #1a3c5e; background: #f8fafd; display: flex; justify-content: space-between; align-items: center; }
  .tc-badge { font-size: 0.82rem; font-weight: 700; padding: 3px 12px; border-radius: 12px; }
  table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
  thead tr { background: #f0f4fb; }
  th { padding: 10px 12px; text-align: left; font-weight: 600; color: #374151; border-bottom: 2px solid #dde3ef; white-space: nowrap; }
  td { padding: 8px 12px; border-bottom: 1px solid #eef0f5; }
  tr.step-ok   td { background: #f0fff4; }
  tr.step-fail td { background: #fff8f8; color: #b91c1c; }
  tr.no-steps  td { background: #fafafa; color: #9ca3af; font-style: italic; }
  .err { color: #dc3545; font-size: 11px; }
  .summary-section { background: #fff; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.07); margin-bottom: 24px; overflow: hidden; }
  .footer { text-align: center; color: #9ca3af; font-size: 0.82rem; margin-top: 16px; }
"""

    def steps_for_section(steps, prefixes):
        matched = []
        for s in steps:
            for p in prefixes:
                if s["name"].startswith(p):
                    matched.append(s)
                    break
        return matched

    def section_badge(steps):
        if not steps:
            return '<span class="tc-badge badge-grey">—</span>'
        p = sum(1 for s in steps if s["passed"])
        t = len(steps)
        cls = "badge-green" if p == t else "badge-red"
        icon = "✅" if p == t else "❌"
        return f'<span class="tc-badge {cls}">{icon} {p}/{t}</span>'

    # ── Summary table ────────────────────────────────────────────────────────
    summary_rows = ""
    for r in all_results:
        for title, prefixes in SECTIONS:
            sec_steps = steps_for_section(r["steps"], prefixes)
            badge = section_badge(sec_steps)
            tc_ids = ", ".join(prefixes)
            summary_rows += f"""
        <tr>
          <td><strong>{tc_ids}</strong></td>
          <td>{title}</td>
          <td>{badge}</td>
        </tr>"""

    summary_html = f"""
<div class="summary-section">
  <div class="section-title">🗂 TC Coverage Summary</div>
  <table>
    <thead><tr><th>TCs</th><th>Section</th><th>Result</th></tr></thead>
    <tbody>{summary_rows}</tbody>
  </table>
</div>
"""

    # ── Per-section detail blocks ────────────────────────────────────────────
    sections_html = ""
    for r in all_results:
        for title, prefixes in SECTIONS:
            sec_steps = steps_for_section(r["steps"], prefixes)
            badge = section_badge(sec_steps)

            if sec_steps:
                step_rows = ""
                for s in sec_steps:
                    icon    = "✅" if s["passed"] else "❌"
                    err     = f'<span class="err">{s["error"]}</span>' if s["error"] else ""
                    row_cls = "step-ok" if s["passed"] else "step-fail"
                    step_rows += f"""
        <tr class="{row_cls}">
          <td>{icon}</td>
          <td>{s["name"]}</td>
          <td>{s["duration"]}s</td>
          <td>{err}</td>
        </tr>"""
            else:
                step_rows = """
        <tr class="no-steps"><td colspan="4">No steps recorded for this section</td></tr>"""

            sections_html += f"""
<div class="section">
  <div class="section-title">
    <span>{title}</span>
    {badge}
  </div>
  <table>
    <thead><tr><th>Status</th><th>Step</th><th>Duration</th><th>Error</th></tr></thead>
    <tbody>{step_rows}</tbody>
  </table>
</div>
"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CASCADE Target DD — Phase 4 Report</title>
<style>{css}</style>
</head>
<body>
<div class="report-header">
  <h1>🚫 CASCADE Target DD — Phase 4: Input Validation &amp; Negative Tests</h1>
  <div class="meta-grid">
    <div class="meta-item">📅 Generated: <span>{now}</span></div>
    <div class="meta-item">Valid UniProt used: <span>P24941 (CDK2)</span></div>
    <div class="meta-item">
      Passed: <span class="badge badge-green">{passed_runs} ✅</span>
    </div>
    <div class="meta-item">
      Failed: <span class="badge badge-red">{failed_runs} ❌</span>
    </div>
  </div>
</div>
{summary_html}
{sections_html}
<div class="footer">
  Generated by CASCADE Target DD Performance Tester · {now}
</div>
</body>
</html>"""

    path = os.path.join("reports", "targetdd_phase4_report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"\n  📄 Phase 4 report → {path}")