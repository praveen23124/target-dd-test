"""
test_2_navigation.py — Phase 2: Navigation & Interactions

Runs ONCE with a fixed UniProt ID (default P24941 / CDK2).
Every user action is recorded as PASS / FAIL using the same
record() helper pattern as Phase 1.

TCs covered
───────────
TC-002  Partial target name → dropdown shows ≥2 variants → select one
TC-008  Click PDB ID link → new tab opens on RCSB / PDB database
TC-009  Click View button → 3D Structures viewer loads
TC-025  Change activity type in Top Activities → different results
TC-031  Change activity type in Scaffolds → different results
TC-040  UniProt ID persists across all 5 tabs
TC-042  Loading indicators appear and resolve on tab clicks

Phase 1 files are NOT modified. This file adds a new test module
and uses TargetDDPagePhase2 (which inherits TargetDDPage unchanged).

Key fix vs v1
─────────────
TC-009 causes a full route change to the 3D viewer page
(e.g. caitdev.centella.ai/targetid showing '← 3D Structure | P24941 → 9UGF').
After TC-009 the test calls navigate_back_and_search() to return to the
search-results context before running TC-040 / TC-025 / TC-031 / TC-042.
"""

import time
import pytest
from datetime import datetime
from playwright.sync_api import TimeoutError as PlaywrightTimeout
import sys, os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config import BASE_URL, TAB_LOAD_TIMEOUT_S
from pages.target_dd_page_phase2 import TargetDDPagePhase2

TIMEOUT_MS    = TAB_LOAD_TIMEOUT_S * 1000
FIXED_UNIPROT = "P24941"   # CDK2 — well-known target with rich data
PARTIAL_QUERY = "CDK"      # TC-002 partial search term


# ── Shared result store ───────────────────────────────────────────────────────

_phase2_run_results = []


# ── record() — identical contract to Phase 1 ─────────────────────────────────

def record(steps, name, fn):
    t = time.time()
    try:
        result = fn()
        passed = result is not False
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


# ── helpers ───────────────────────────────────────────────────────────────────

def _reach_search_results(tdp, page, steps, label=""):
    """
    Navigate to app → search FIXED_UNIPROT → wait for 5 result tabs.
    Records each step under an optional label prefix.
    Returns True when tabs are ready, False otherwise.
    """
    prefix = f"{label}: " if label else ""

    record(steps, f"{prefix}Navigate to app",
           lambda: (tdp.goto(BASE_URL) or True) and "b2clogin" not in page.url)

    record(steps, f"{prefix}Sidebar Target DD icon visible",
           tdp.is_sidebar_icon_visible)

    record(steps, f"{prefix}Click Target DD sidebar icon",
           lambda: tdp.click_sidebar_icon() or True)

    record(steps, f"{prefix}Search box visible",
           tdp.is_search_box_visible)

    record(steps, f"{prefix}Click search box",
           lambda: tdp.click_search_box() or True)

    record(steps, f"{prefix}Fill search box with {FIXED_UNIPROT}",
           lambda: tdp.fill_search_box(FIXED_UNIPROT) or True)

    record(steps, f"{prefix}Dropdown suggestion appears",
           lambda: tdp.is_dropdown_suggestion_visible(FIXED_UNIPROT))

    record(steps, f"{prefix}Click matching suggestion row",
           lambda: tdp.click_suggestion_row(FIXED_UNIPROT) or True)

    record(steps, f"{prefix}Press Enter to submit search",
           lambda: tdp.press_enter_on_search() or True)

    ok = record(steps, f"{prefix}All 5 result tabs visible",
                tdp.are_result_tabs_visible)
    return ok


# ── Phase 2 test ──────────────────────────────────────────────────────────────

def test_phase2_navigation(browser_context):
    """
    Single run with FIXED_UNIPROT.
    Covers TC-002, TC-008, TC-009, TC-025, TC-031, TC-040, TC-042.
    """

    print(f"\n{'─'*60}")
    print(f"  PHASE 2 | UniProt: {FIXED_UNIPROT}")
    print(f"{'─'*60}")

    steps   = []
    t_start = time.time()

    page = browser_context.new_page()
    tdp  = TargetDDPagePhase2(page)

    try:

        # ══════════════════════════════════════════════════════════════════════
        # TC-002: Partial search
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-002: Partial search ({PARTIAL_QUERY}) ──")

        record(steps, "Navigate to app",
               lambda: (tdp.goto(BASE_URL) or True) and "b2clogin" not in page.url)
        record(steps, "Sidebar Target DD icon visible", tdp.is_sidebar_icon_visible)
        record(steps, "Click Target DD sidebar icon",
               lambda: tdp.click_sidebar_icon() or True)
        record(steps, "Search box visible", tdp.is_search_box_visible)

        record(steps, "TC-002: Click search box",
               lambda: tdp.click_search_box() or True)

        record(steps, f"TC-002: Type partial query '{PARTIAL_QUERY}'",
               lambda: tdp.fill_partial_search(PARTIAL_QUERY) or True)

        ok_dropdown = record(steps, "TC-002: Dropdown shows ≥2 variants",
                             lambda: tdp.is_partial_dropdown_visible(PARTIAL_QUERY))

        suggestions = tdp.get_dropdown_suggestion_texts()
        print(f"    ℹ️  Dropdown options seen: {suggestions[:5]}")

        selected_text = [""]
        def _click_first():
            selected_text[0] = tdp.click_first_dropdown_suggestion()
            return True

        record(steps, "TC-002: Select first dropdown suggestion", _click_first)
        print(f"    ℹ️  Selected: '{selected_text[0]}'")

        # ══════════════════════════════════════════════════════════════════════
        # Re-search with fixed UniProt — gives TC-008 / TC-009 stable data
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── Re-search with {FIXED_UNIPROT} for TC-008 / TC-009 ──")

        record(steps, f"Re-search: click search box",
               lambda: tdp.click_search_box() or True)
        record(steps, f"Re-search: fill with {FIXED_UNIPROT}",
               lambda: tdp.fill_search_box(FIXED_UNIPROT) or True)
        record(steps, "Re-search: dropdown suggestion appears",
               lambda: tdp.is_dropdown_suggestion_visible(FIXED_UNIPROT))
        record(steps, "Re-search: click suggestion row",
               lambda: tdp.click_suggestion_row(FIXED_UNIPROT) or True)
        record(steps, "Re-search: press Enter",
               lambda: tdp.press_enter_on_search() or True)

        ok_tabs = record(steps, "All 5 result tabs visible",
                         tdp.are_result_tabs_visible)
        if not ok_tabs:
            pytest.fail("Result tabs did not appear — cannot continue Phase 2")

        # ══════════════════════════════════════════════════════════════════════
        # TC-042 (a): Loading indicator on PDB IDs tab
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-042 (PDB IDs tab) ──")

        record(steps, "TC-042: PDB IDs tab — loading indicator resolves",
               lambda: tdp.trigger_and_observe_loading_indicator(
                   lambda: tdp.click_pdb_ids_tab()
               )["resolved"])

        record(steps, "PDB IDs table fully loaded",
               lambda: tdp.is_pdb_ids_table_loaded(FIXED_UNIPROT))

        pdb_id_text = tdp.get_first_pdb_id_text()
        print(f"    ℹ️  First PDB ID: {pdb_id_text}")

        # ══════════════════════════════════════════════════════════════════════
        # TC-008: PDB ID link → RCSB
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-008: PDB ID link → RCSB ──")

        opened_url = [None]
        def _click_pdb_link():
            opened_url[0] = tdp.click_first_pdb_id_link()
            return opened_url[0] is not None

        record(steps, "TC-008: Click first PDB ID link → new tab opens", _click_pdb_link)
        record(steps, "TC-008: Opened URL is an RCSB / PDB database page",
               lambda: tdp.is_pdb_link_url_valid(opened_url[0]))
        print(f"    ℹ️  Opened URL: {opened_url[0]}")

        # ══════════════════════════════════════════════════════════════════════
        # TC-009: View button → 3D Structures viewer
        # NOTE: this causes a full route change to the viewer page.
        #       After the assertion we call navigate_back_and_search() to
        #       restore the search-results context for the remaining TCs.
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-009: View button → 3D Structures viewer ──")

        record(steps, "TC-009: Click first View button in PDB table",
               lambda: tdp.click_first_view_button())

        record(steps, "TC-009: 3D Structures viewer loaded",
               tdp.is_3d_viewer_loaded)

        # ── Restore search-results context after TC-009 route change ──────────
        print(f"\n  ── Restoring search-results context after TC-009 ──")

        ok_back = record(steps, "Navigate back to search results",
                         lambda: tdp.navigate_back_and_search(BASE_URL, FIXED_UNIPROT))

        if not ok_back:
            pytest.fail("Could not restore search-results context after TC-009")

        # ══════════════════════════════════════════════════════════════════════
        # TC-042 (b): Loading indicator on Chem Space tab
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-042 (Chem Space tab) ──")

        record(steps, "TC-042: Chem Space tab — loading indicator resolves",
               lambda: tdp.trigger_and_observe_loading_indicator(
                   lambda: tdp.click_chem_space_tab()
               )["resolved"])

        # ══════════════════════════════════════════════════════════════════════
        # TC-040: UniProt ID persistence across all 5 tabs
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-040: UniProt ID persistence across all tabs ──")

        persistence = [{}]
        def _check_persistence():
            persistence[0] = tdp.check_uniprot_persists_across_all_tabs(FIXED_UNIPROT)
            return all(persistence[0].values())

        record(steps, f"TC-040: {FIXED_UNIPROT} present across all 5 tabs",
               _check_persistence)

        for tab, found in persistence[0].items():
            icon = "✅" if found else "❌"
            print(f"    {icon}  {tab}: UniProt {'found' if found else 'NOT found'}")

        # ══════════════════════════════════════════════════════════════════════
        # TC-025: Change activity type in Top Activities
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-025: Change activity type in Top Activities ──")

        record(steps, "TC-025: Click Top Activities tab",
               lambda: tdp.click_top_activities_tab() or True)

        record(steps, "TC-025: Top Activities loaded (IC50 default)",
               tdp.is_top_activities_count_nonzero)

        # Full sweep: select every activity type and verify results each time.
        # verify_top_activities_for_type() accepts both outcomes:
        #   • count > 0 AND Type column == selected type  → pass
        #   • count = 0 AND "No compounds found" present  → pass
        tc025_result = [{}]
        def _run_tc025():
            tc025_result[0] = tdp.run_tc025_all_types()
            return tc025_result[0]["passed"]

        record(steps, "TC-025: All activity types verified (results or no-compounds)",
               _run_tc025)

        # Per-type breakdown visible in pytest -s output
        for atype, ok in tc025_result[0].get("results", {}).items():
            icon = "✅" if ok else "❌"
            print(f"      {icon}  {atype}")

        # ══════════════════════════════════════════════════════════════════════
        # TC-042 (c): Loading indicator on Scaffolds tab
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-042 (Scaffolds tab) ──")

        record(steps, "TC-042: Scaffolds tab — loading indicator resolves",
               lambda: tdp.trigger_and_observe_loading_indicator(
                   lambda: tdp.click_scaffolds_tab()
               )["resolved"])

        # ══════════════════════════════════════════════════════════════════════
        # TC-031: Change activity type in Scaffolds
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-031: Change activity type in Scaffolds ──")

        record(steps, "TC-031: Scaffolds loaded (IC50 default)",
               tdp.is_scaffolds_loaded)

        # Full sweep: select every activity type and verify results each time.
        # verify_scaffolds_for_type() accepts both outcomes:
        #   • count > 0 AND at least one card with Count > 0  → pass
        #   • count = 0 AND "No scaffolds found" present      → pass
        tc031_result = [{}]
        def _run_tc031():
            tc031_result[0] = tdp.run_tc031_all_types()
            return tc031_result[0]["passed"]

        record(steps, "TC-031: All scaffold activity types verified (results or no-scaffolds)",
               _run_tc031)

        # Per-type breakdown visible in pytest -s output
        for atype, ok in tc031_result[0].get("results", {}).items():
            icon = "✅" if ok else "❌"
            print(f"      {icon}  {atype}")

        # ══════════════════════════════════════════════════════════════════════
        # TC-042 (d): Loading indicator on Clinical Candidates tab
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-042 (Clinical Candidates tab) ──")

        record(steps, "TC-042: Clinical Candidates tab — loading indicator resolves",
               lambda: tdp.trigger_and_observe_loading_indicator(
                   lambda: tdp.click_clinical_candidates_tab()
               )["resolved"])

    finally:
        page.close()

    # ── Tally ─────────────────────────────────────────────────────────────────
    total_dur    = round(time.time() - t_start, 2)
    passed_steps = sum(1 for s in steps if s["passed"])
    failed_steps = len(steps) - passed_steps
    run_passed   = failed_steps == 0

    _phase2_run_results.append({
        "passed":       run_passed,
        "steps":        steps,
        "total_steps":  len(steps),
        "passed_steps": passed_steps,
        "failed_steps": failed_steps,
        "duration_s":   total_dur,
        "timestamp":    datetime.now().isoformat(),
        "uniprot_id":   FIXED_UNIPROT,
    })

    print(
        f"\n  {'✅ PHASE 2 PASSED' if run_passed else '❌ PHASE 2 FAILED'} | "
        f"{passed_steps}/{len(steps)} steps | {total_dur}s"
    )

    if not run_passed:
        failed_names = [s["name"] for s in steps if not s["passed"]]
        pytest.fail(f"Phase 2: {failed_steps} step(s) failed: {failed_names}")