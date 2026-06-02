"""
test_target_dd.py

Each run = one UniProt ID = one new browser tab.
Every user action is recorded individually as PASS / FAIL.

Two HTML reports are generated at session end:
  reports/targetdd_test_report.html
  reports/targetdd_perf_report.html  ← matches the reference design exactly
"""

import time
import statistics
import pytest
from datetime import datetime
from playwright.sync_api import TimeoutError as PlaywrightTimeout
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config import BASE_URL, TAB_LOAD_TIMEOUT_S
from tests.conftest import UNIPROT_IDS, _all_run_results, _all_perf_results
from pages.target_dd_page import TargetDDPage

TIMEOUT_MS = TAB_LOAD_TIMEOUT_S * 1000


# ── Helpers ───────────────────────────────────────────────────────────────────

def record(steps, name, fn):
    """
    Call *fn*, record its pass/fail status and duration into *steps*.
    Returns True if the step passed, False otherwise.
    """
    t = time.time()
    try:
        result  = fn()
        passed  = result is not False
    except Exception as e:
        passed = False
        result = str(e)[:120]

    duration = round(time.time() - t, 3)
    steps.append({
        "name":     name,
        "passed":   passed,
        "duration": duration,
        "error":    "" if passed else (
            result if isinstance(result, str) else "returned False"
        ),
    })

    icon = "✅ PASS" if passed else "❌ FAIL"
    print(f"    {icon}  {name}  ({duration}s)")
    return passed


# ── Parametrised test ─────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "run_index, uniprot_id",
    [(i + 1, uid) for i, uid in enumerate(UNIPROT_IDS)],
    ids=[f"run{i+1}_{uid}" for i, uid in enumerate(UNIPROT_IDS)],
)
def test_target_dd_run(browser_context, run_index, uniprot_id):

    print(f"\n{'─'*60}")
    print(f"  RUN {run_index} | UniProt: {uniprot_id}")
    print(f"{'─'*60}")

    steps   = []
    t_start = time.time()
    net     = {"total": 0, "failed": 0}

    page = browser_context.new_page()
    page.on("request",       lambda r: net.update(total=net["total"] + 1))
    page.on("requestfailed", lambda r: net.update(failed=net["failed"] + 1))

    tdp = TargetDDPage(page)

    perf = {
        "run":            run_index,
        "uniprot_id":     uniprot_id,
        "login_load":     None,
        "app_render":     None,
        "search_tabs":    None,
        "pdb_ids":        None,
        "chem_space_pdb": None,
        "chem_space_plots": None,
        "top_activities": None,
        "scaffolds":      None,
        "clinical":       None,
        "requests_total": 0,
        "requests_failed": 0,
        "fcp":            None,
        "lcp":            None,
        "dom_interactive": None,
        "dom_complete":   None,
        "transfer_kb":    None,
        "succeeded":      False,
    }

    try:
        # ── Navigate ──────────────────────────────────────────────────────────
        t0 = time.time()
        ok = record(steps, "Navigate to app",
            lambda: (tdp.goto(BASE_URL) or True) and "b2clogin" not in page.url
        )
        perf["login_load"] = round(time.time() - t0, 3)

        # ── Sidebar ───────────────────────────────────────────────────────────
        t0 = time.time()
        ok = record(steps, "Sidebar Target DD icon visible",
                    tdp.is_sidebar_icon_visible)
        perf["app_render"] = round(time.time() - t0, 3)

        if ok:
            record(steps, "Click Target DD sidebar icon",
                   lambda: tdp.click_sidebar_icon() or True)

        # ── Search ────────────────────────────────────────────────────────────
        ok = record(steps, "Search box visible", tdp.is_search_box_visible)

        if ok:
            record(steps, "Click search box",
                   lambda: tdp.click_search_box() or True)

        if ok:
            def fill_and_verify():
                tdp.fill_search_box(uniprot_id)
                return True

            ok = record(steps, f"Fill search box with {uniprot_id}",
                        fill_and_verify)

        if ok:
            ok = record(steps, "Dropdown suggestion appears",
                        lambda: tdp.is_dropdown_suggestion_visible(uniprot_id))

        if ok:
            record(steps, "Click matching suggestion row",
                   lambda: tdp.click_suggestion_row(uniprot_id) or True)

            record(steps, "Press Enter to submit search",
                   lambda: tdp.press_enter_on_search() or True)

        # ── All tabs ──────────────────────────────────────────────────────────
        t0 = time.time()
        ok = record(steps, "All 5 result tabs visible",
                    tdp.are_result_tabs_visible)
        perf["search_tabs"] = round(time.time() - t0, 3)

        # ── PDB IDs ───────────────────────────────────────────────────────────
        if ok:
            record(steps, "PDB IDs tab — clickable",
                   tdp.is_pdb_ids_tab_clickable)
            record(steps, "PDB IDs tab — click",
                   lambda: tdp.click_pdb_ids_tab() or True)

            t0 = time.time()
            record(steps, "PDB IDs — heading count > 0, all columns present, first row has link + View",
                   lambda: tdp.is_pdb_ids_table_loaded(uniprot_id))
            perf["pdb_ids"] = round(time.time() - t0, 3)
            pdb_count = tdp.get_pdb_count()
            print(f"    ℹ️  PDB IDs: Showing {pdb_count} results")

        # ── Chem Space ────────────────────────────────────────────────────────
        if ok:
            record(steps, "Chem Space tab — clickable",
                   tdp.is_chem_space_tab_clickable)
            record(steps, "Chem Space tab — click",
                   lambda: tdp.click_chem_space_tab() or True)

            t0 = time.time()
            record(steps, "Chem Space / PDB Results — all columns present, first row has valid data",
                   tdp.is_chem_space_pdb_results_loaded)
            perf["chem_space_pdb"] = round(time.time() - t0, 3)
            chem_rows = tdp.get_chem_space_row_count()
            print(f"    ℹ️  Chem Space: {chem_rows} target rows loaded")

            record(steps, "Chem Space / Plots subtab — visible",
                   tdp.is_chem_space_plots_subtab_visible)
            record(steps, "Chem Space / Plots subtab — click",
                   lambda: tdp.click_chem_space_plots_subtab() or True)

            t0 = time.time()
            record(steps, "Chem Space / Plots — Activity Types Distribution visible",
                   tdp.is_chem_space_plots_loaded)
            perf["chem_space_plots"] = round(time.time() - t0, 3)

        # ── Top Activities ────────────────────────────────────────────────────
        if ok:
            record(steps, "Top Activities tab — clickable",
                   tdp.is_top_activities_tab_clickable)
            record(steps, "Top Activities tab — click",
                   lambda: tdp.click_top_activities_tab() or True)

            t0 = time.time()
            record(steps, "Top Activities — count > 0",
                   tdp.is_top_activities_count_nonzero)
            perf["top_activities"] = round(time.time() - t0, 3)
            top_count = tdp.get_top_activities_count()
            print(f"    ℹ️  Top Activities: Showing {top_count} compounds")

            record(steps, "Top Activities — CHEMBL rows present",
                   tdp.is_top_activities_chembl_row_present)

            selected_type = tdp.get_selected_activity_type() or "IC50"
            print(f"    ℹ️  Top Activities: Activity Type = '{selected_type}'")
            record(steps, f"Top Activities — Type column matches dropdown ('{selected_type}')",
                   lambda t=selected_type: tdp.is_top_activities_type_column_shows(t))

        # ── Scaffolds ─────────────────────────────────────────────────────────
        if ok:
            record(steps, "Scaffolds tab — clickable",
                   tdp.is_scaffolds_tab_clickable)
            record(steps, "Scaffolds tab — click",
                   lambda: tdp.click_scaffolds_tab() or True)

            t0 = time.time()
            record(steps, "Scaffolds — heading count > 0 and cards loaded",
                   tdp.is_scaffolds_loaded)
            perf["scaffolds"] = round(time.time() - t0, 3)
            scaffold_count = tdp.get_scaffolds_count()
            print(f"    ℹ️  Scaffolds: Showing {scaffold_count} clinical trial results")

        # ── Clinical Candidates ───────────────────────────────────────────────
        if ok:
            record(steps, "Clinical Candidates tab — clickable",
                   tdp.is_clinical_candidates_tab_clickable)
            record(steps, "Clinical Candidates tab — click",
                   lambda: tdp.click_clinical_candidates_tab() or True)

            t0 = time.time()
            record(steps, "Clinical Candidates — heading count > 0, Max Phase numeric, Trade Names populated",
                   tdp.is_clinical_candidates_loaded)
            perf["clinical"] = round(time.time() - t0, 3)
            clinical_count = tdp.get_clinical_count()
            print(f"    ℹ️  Clinical Candidates: Showing {clinical_count} results")

        # ── Browser paint metrics ─────────────────────────────────────────────
        try:
            paint = page.evaluate("""
                () => {
                    const nav  = performance.getEntriesByType('navigation')[0] || {};
                    const fcp  = performance.getEntriesByName('first-contentful-paint')[0];
                    const lcpE = performance.getEntriesByType('largest-contentful-paint');
                    return {
                        fcp:             fcp  ? Math.round(fcp.startTime) : null,
                        lcp:             lcpE.length
                                         ? Math.round(lcpE[lcpE.length-1].startTime)
                                         : null,
                        dom_interactive: nav.domInteractive ? Math.round(nav.domInteractive) : null,
                        dom_complete:    nav.domComplete    ? Math.round(nav.domComplete)    : null,
                        transfer_kb:     nav.transferSize
                                         ? Math.round(nav.transferSize / 1024 * 10) / 10
                                         : null,
                    };
                }
            """)
            perf.update({
                "fcp":            paint.get("fcp"),
                "lcp":            paint.get("lcp"),
                "dom_interactive": paint.get("dom_interactive"),
                "dom_complete":   paint.get("dom_complete"),
                "transfer_kb":    paint.get("transfer_kb"),
            })
        except Exception:
            pass

        perf["succeeded"] = all(s["passed"] for s in steps)

    finally:
        perf["requests_total"]  = net["total"]
        perf["requests_failed"] = net["failed"]
        page.close()

    # ── Tally ─────────────────────────────────────────────────────────────────
    total_dur    = round(time.time() - t_start, 2)
    passed_steps = sum(1 for s in steps if s["passed"])
    failed_steps = len(steps) - passed_steps
    run_passed   = failed_steps == 0

    _all_run_results.append({
        "run":          run_index,
        "uniprot_id":   uniprot_id,
        "passed":       run_passed,
        "steps":        steps,
        "total_steps":  len(steps),
        "passed_steps": passed_steps,
        "failed_steps": failed_steps,
        "duration_s":   total_dur,
        "timestamp":    datetime.now().isoformat(),
    })
    _all_perf_results.append(perf)

    print(
        f"\n  {'✅ RUN PASSED' if run_passed else '❌ RUN FAILED'} | "
        f"{passed_steps}/{len(steps)} steps | {total_dur}s"
    )

    if not run_passed:
        failed_names = [s["name"] for s in steps if not s["passed"]]
        pytest.fail(
            f"Run {run_index} ({uniprot_id}): "
            f"{failed_steps} step(s) failed: {failed_names}"
        )


# ── HTML Report Generators ────────────────────────────────────────────────────

def _stat(values):
    """Return (min, max, avg, stdev) rounded to 3dp, skipping None."""
    v = [x for x in values if x is not None]
    if not v:
        return None, None, None, None
    mn  = round(min(v), 3)
    mx  = round(max(v), 3)
    avg = round(statistics.mean(v), 3)
    std = round(statistics.stdev(v), 3) if len(v) > 1 else 0.0
    return mn, mx, avg, std


def _generate_perf_report(all_perf_results):
    """
    Generate reports/targetdd_perf_report.html matching the reference
    design exactly:
      • Gradient header with meta summary
      • Tab Load Time Summary cards (min/max/avg/σ per tab)
      • Full Metrics Summary table
      • Per-Run Breakdown table with reliability bar
      • Network Requests Summary
      • Browser Paint Metrics per run
    """
    import os

    os.makedirs("reports", exist_ok=True)
    now        = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    total_runs = len(all_perf_results)
    succeeded  = sum(1 for r in all_perf_results if r.get("succeeded"))
    failed     = total_runs - succeeded

    # ── Aggregate stats per timing key ───────────────────────────────────────
    timing_keys = [
        ("login_load",      "Login Page Load"),
        ("app_render",      "App Render"),
        ("search_tabs",     "Search → Tabs"),
        ("pdb_ids",         "PDB IDs Load"),
        ("chem_space_pdb",  "Chem Space / PDB"),
        ("chem_space_plots","Chem Space / Plots"),
        ("top_activities",  "Top Activities"),
        ("scaffolds",       "Scaffolds"),
        ("clinical",        "Clinical Candidates"),
    ]

    tab_keys = [
        ("pdb_ids",          "🔬 PDB IDs"),
        ("chem_space_pdb",   "🧪 Chem Space / PDB Results"),
        ("chem_space_plots", "📊 Chem Space / Plots"),
        ("top_activities",   "📈 Top Activities"),
        ("scaffolds",        "🏗 Scaffolds"),
        ("clinical",         "💊 Clinical Candidates"),
    ]

    # ── CSS ───────────────────────────────────────────────────────────────────
    css = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: 'Segoe UI', Arial, sans-serif; background: #f4f6f9; color: #2d3748; padding: 32px 24px; }
  .report-header { background: linear-gradient(135deg, #1a3c5e 0%, #2563a8 100%); color: #fff; border-radius: 10px; padding: 28px 32px; margin-bottom: 28px; box-shadow: 0 4px 16px rgba(37,99,168,0.18); }
  .report-header h1 { font-size: 1.7rem; font-weight: 700; letter-spacing: 0.01em; margin-bottom: 10px; }
  .report-header .meta-grid { display: flex; flex-wrap: wrap; gap: 18px 36px; font-size: 0.93rem; opacity: 0.92; }
  .meta-item span { font-weight: 600; }
  .badge { display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 0.82rem; font-weight: 700; margin-left: 6px; }
  .badge-green { background: #22c55e; color: #fff; }
  .badge-red   { background: #ef4444; color: #fff; }
  .section { background: #fff; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.07); margin-bottom: 24px; overflow: hidden; }
  .section-title { font-size: 1.05rem; font-weight: 700; padding: 16px 20px 12px; border-bottom: 2px solid #e8edf5; color: #1a3c5e; background: #f8fafd; }
  .tab-cards { display: flex; flex-wrap: wrap; gap: 16px; padding: 20px; }
  .tab-card { background: #f8fafd; border: 1px solid #dde3ef; border-radius: 8px; padding: 16px 20px; min-width: 180px; flex: 1; }
  .tab-card-title { font-weight: 700; font-size: 0.95rem; color: #1a3c5e; margin-bottom: 10px; }
  .tab-card-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 16px; }
  .stat-label { font-size: 0.78rem; color: #6b7280; display: block; }
  .stat-val { font-size: 1.05rem; font-weight: 700; color: #2563a8; display: block; }
  table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
  thead tr { background: #f0f4fb; }
  th { padding: 10px 12px; text-align: left; font-weight: 600; color: #374151; border-bottom: 2px solid #dde3ef; white-space: nowrap; }
  td { padding: 8px 12px; border-bottom: 1px solid #eef0f5; white-space: nowrap; }
  tr:last-child td { border-bottom: none; }
  tr.success td { background: #fff; }
  tr.error td { background: #fff8f8; color: #b91c1c; }
  td.count-cell { font-weight: 700; color: #2563a8; }
  .run-num { font-weight: 600; }
  .uid-cell { font-family: 'Courier New', monospace; font-size: 0.85rem; color: #2563a8; }
  tr:nth-child(even):not(.error) td { background: #f9fbff; }
  .reliability-bar { display: flex; align-items: center; gap: 12px; padding: 14px 20px; font-size: 0.93rem; background: #f8fafd; border-top: 2px solid #e8edf5; }
  .rel-label { font-weight: 600; color: #374151; }
  .progress-track { flex: 1; height: 10px; background: #e5e7eb; border-radius: 99px; overflow: hidden; }
  .progress-fill { height: 100%; background: linear-gradient(90deg, #22c55e, #16a34a); border-radius: 99px; }
  .error-pct { color: #ef4444; font-weight: 600; }
  .footer { text-align: center; color: #9ca3af; font-size: 0.82rem; margin-top: 16px; }
"""

    # ── Header ────────────────────────────────────────────────────────────────
    uniprot_pool_size = len(set(r["uniprot_id"] for r in all_perf_results))
    succeeded_badge = f'<span class="badge badge-green">{succeeded} ✅</span>'
    failed_badge    = (f'<span class="badge badge-red">{failed} ❌</span>'
                       if failed else "")

    header = f"""
<div class="report-header">
  <h1>🎯 CASCADE Target Due Diligence — Performance Report</h1>
  <div class="meta-grid">
    <div class="meta-item">🌐 Target: <span>https://caitdev.centella.ai</span></div>
    <div class="meta-item">🧬 UniProt pool: <span>{uniprot_pool_size} IDs</span></div>
    <div class="meta-item">📅 Generated: <span>{now}</span></div>
    <div class="meta-item">
      Runs: <span>{succeeded}/{total_runs} succeeded</span>
      {succeeded_badge}
      {failed_badge}
    </div>
  </div>
</div>
"""

    # ── Tab Load Time Summary cards ───────────────────────────────────────────
    cards_html = ""
    for key, label in tab_keys:
        vals = [r.get(key) for r in all_perf_results]
        mn, mx, avg, std = _stat(vals)
        if mn is None:
            cards_html += f"""
            <div class="tab-card">
                <div class="tab-card-title">{label}</div>
                <div style="color:#9ca3af;font-style:italic;font-size:0.9rem;">No data</div>
            </div>"""
        else:
            cards_html += f"""
            <div class="tab-card">
                <div class="tab-card-title">{label}</div>
                <div class="tab-card-stats">
                    <div><span class="stat-label">Min</span><span class="stat-val">{mn}s</span></div>
                    <div><span class="stat-label">Max</span><span class="stat-val">{mx}s</span></div>
                    <div><span class="stat-label">Avg</span><span class="stat-val">{avg}s</span></div>
                    <div><span class="stat-label">σ</span><span class="stat-val">{std}s</span></div>
                </div>
            </div>"""

    tab_cards_section = f"""
<div class="section">
  <div class="section-title">⚡ Tab Load Time Summary</div>
  <div class="tab-cards">{cards_html}</div>
</div>
"""

    # ── Full Metrics Summary table ────────────────────────────────────────────
    metrics_rows = ""
    for key, label in timing_keys:
        vals = [r.get(key) for r in all_perf_results]
        mn, mx, avg, std = _stat(vals)
        if mn is None:
            metrics_rows += f"<tr><td>{label}</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>"
        else:
            metrics_rows += f"""
            <tr>
                <td>{label}</td>
                <td>{mn}</td>
                <td>{mx}</td>
                <td>{avg}</td>
                <td>{std}</td>
            </tr>"""

    metrics_section = f"""
<div class="section">
  <div class="section-title">📋 Full Metrics Summary</div>
  <table>
    <thead><tr><th>Metric</th><th>Min (s)</th><th>Max (s)</th><th>Avg (s)</th><th>Std Dev</th></tr></thead>
    <tbody>{metrics_rows}</tbody>
  </table>
</div>
"""

    # ── Per-Run Breakdown table ───────────────────────────────────────────────
    run_rows = ""
    for r in all_perf_results:
        ok       = r.get("succeeded", False)
        icon     = "✅" if ok else "❌"
        row_cls  = "success" if ok else "error"
        uid_text = f'[{r["run"]}] {r["uniprot_id"]}'

        def _fmt(k):
            v = r.get(k)
            return f"{v:.2f}" if v is not None else "—"

        net_cell = (f'{r["requests_total"]} '
                    f'({r["requests_failed"]} ✗)')

        run_rows += f"""
            <tr class="{row_cls}">
                <td class="run-num">{icon} {r["run"]}</td>
                <td class="uid-cell">{uid_text}</td>
                <td>{_fmt("login_load")}</td><td>{_fmt("app_render")}</td>
                <td>{_fmt("search_tabs")}</td><td>{_fmt("pdb_ids")}</td>
                <td>{_fmt("chem_space_pdb")}</td><td>{_fmt("chem_space_plots")}</td>
                <td>{_fmt("top_activities")}</td><td>{_fmt("scaffolds")}</td>
                <td>{_fmt("clinical")}</td>
                <td>{net_cell}</td>
            </tr>"""

    rel_pct = round(succeeded / total_runs * 100, 1) if total_runs else 0
    err_pct = round(100 - rel_pct, 1)

    per_run_section = f"""
<div class="section">
  <div class="section-title">📈 Per-Run Breakdown</div>
  <div style="overflow-x:auto">
  <table>
    <thead>
      <tr>
        <th>Run</th>
        <th>UniProt ID</th>
        <th>Login Page Load</th><th>App Render</th><th>Search → Tabs</th>
        <th>PDB IDs Load</th><th>Chem Space / PDB</th><th>Chem Space / Plots</th>
        <th>Top Activities</th><th>Scaffolds</th><th>Clinical Candidates</th>
        <th>Requests</th>
      </tr>
    </thead>
    <tbody>{run_rows}</tbody>
  </table>
  </div>
  <div class="reliability-bar">
    <span class="rel-label">Reliability</span>
    <div class="progress-track">
      <div class="progress-fill" style="width:{rel_pct}%"></div>
    </div>
    <span>{succeeded}/{total_runs} runs succeeded</span>
    <span class="error-pct">Error rate: {err_pct}%</span>
  </div>
</div>
"""

    # ── Network Requests Summary ──────────────────────────────────────────────
    tot_vals  = [r["requests_total"]  for r in all_perf_results]
    fail_vals = [r["requests_failed"] for r in all_perf_results]

    def _net_stat(v):
        if not v:
            return "—", "—", "—"
        return min(v), max(v), round(statistics.mean(v), 1)

    t_mn, t_mx, t_avg = _net_stat(tot_vals)
    f_mn, f_mx, f_avg = _net_stat(fail_vals)

    network_section = f"""
        <div class="section">
            <div class="section-title">🌐 Network Requests Summary</div>
            <table>
                <thead><tr><th>Metric</th><th>Min</th><th>Max</th><th>Avg</th></tr></thead>
                <tbody>
                    <tr><td>Total Requests</td>
                        <td>{t_mn}</td><td>{t_mx}</td><td>{t_avg}</td></tr>
                    <tr><td>Failed Requests</td>
                        <td>{f_mn}</td><td>{f_mx}</td><td>{f_avg}</td></tr>
                </tbody>
            </table>
        </div>
"""

    # ── Browser Paint Metrics ─────────────────────────────────────────────────
    paint_rows = ""
    for r in all_perf_results:
        def _ms(k):
            v = r.get(k)
            return f"{v} ms" if v is not None else "N/A"
        def _kb(k):
            v = r.get(k)
            return f"{v} KB" if v is not None else "N/A"

        paint_rows += f"""
        <tr>
            <td>Run {r["run"]}</td>
            <td>{_ms("fcp")}</td><td>{_ms("lcp")}</td>
            <td>{_ms("dom_interactive")}</td><td>{_ms("dom_complete")}</td>
            <td>{_kb("transfer_kb")}</td>
        </tr>"""

    paint_section = f"""
        <div class="section">
            <div class="section-title">🖥 Browser Paint Metrics</div>
            <table>
                <thead>
                    <tr>
                        <th>Run</th><th>FCP</th><th>LCP</th>
                        <th>DOM Interactive</th><th>DOM Complete</th><th>Transfer Size</th>
                    </tr>
                </thead>
                <tbody>{paint_rows}</tbody>
            </table>
        </div>
"""

    # ── Footer ────────────────────────────────────────────────────────────────
    footer = f"""
<div class="footer">
  Generated by CASCADE Target DD Performance Tester · {now}
</div>
"""

    # ── Assemble ──────────────────────────────────────────────────────────────
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CASCADE Target DD Performance Report</title>
<style>{css}
</style>
</head>
<body>
{header}
{tab_cards_section}
{metrics_section}
{per_run_section}
{network_section}
{paint_section}
{footer}
</body>
</html>"""

    path = os.path.join("reports", "targetdd_perf_report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"  📄 Perf report  → {path}")


def _generate_test_report(all_run_results):
    """
    Generate reports/targetdd_test_report.html — step-level pass/fail
    for every run, styled to match the CASCADE design language.
    """
    import os

    os.makedirs("reports", exist_ok=True)
    now         = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    total_runs  = len(all_run_results)
    passed_runs = sum(1 for r in all_run_results if r["passed"])
    failed_runs = total_runs - passed_runs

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
  .err { color: #dc3545; font-size: 11px; }
  .footer { text-align: center; color: #9ca3af; font-size: 0.82rem; margin-top: 16px; }
"""

    rows = ""
    for r in all_run_results:
        icon    = "✅" if r["passed"] else "❌"
        hdr_cls = "run-pass" if r["passed"] else "run-fail"
        rows += f"""
        <tr class="run-header {hdr_cls}">
          <td colspan="4">
            {icon} Run {r["run"]} — {r["uniprot_id"]} &nbsp;|&nbsp;
            {r["passed_steps"]}/{r["total_steps"]} steps &nbsp;|&nbsp;
            {r["duration_s"]}s &nbsp;|&nbsp; {r["timestamp"]}
          </td>
        </tr>"""
        for s in r["steps"]:
            s_icon  = "✅" if s["passed"] else "❌"
            err     = f'<span class="err">{s["error"]}</span>' if s["error"] else ""
            row_cls = "step-ok" if s["passed"] else "step-fail"
            rows += f"""
        <tr class="{row_cls}">
          <td>{s_icon}</td>
          <td>{s["name"]}</td>
          <td>{s["duration"]}s</td>
          <td>{err}</td>
        </tr>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CASCADE Target DD Test Report</title>
<style>{css}
</style>
</head>
<body>
<div class="report-header">
  <h1>🎯 CASCADE Target Due Diligence — Test Report</h1>
  <div class="meta-grid">
    <div class="meta-item">📅 Generated: <span>{now}</span></div>
    <div class="meta-item">Runs: <span>{total_runs}</span></div>
    <div class="meta-item">
      Passed: <span class="badge badge-green">{passed_runs} ✅</span>
    </div>
    <div class="meta-item">
      Failed: <span class="badge badge-red">{failed_runs} ❌</span>
    </div>
  </div>
</div>

<div class="section">
  <div class="section-title">📋 Step-by-Step Results</div>
  <table>
    <thead><tr><th>Status</th><th>Step</th><th>Duration</th><th>Error</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</div>

<div class="footer">
  Generated by CASCADE Target DD Performance Tester · {now}
</div>
</body>
</html>"""

    path = os.path.join("reports", "targetdd_test_report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"\n  📄 Test report  → {path}")