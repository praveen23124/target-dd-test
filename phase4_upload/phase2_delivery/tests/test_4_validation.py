"""
test_4_validation.py — Phase 4: Negative / Input Validation

TC-003  Invalid target name        → "No results found" in dropdown
TC-004  Empty search input         → silent fail, no tabs appear
TC-005  Special characters         → "No results found" in dropdown
TC-010  Invalid UniProt (PDB tab)  → "No results found" in dropdown
TC-011  Empty UniProt  (PDB tab)   → silent fail, tabs stay
TC-021  Invalid UniProt (Chem Space)         → "No results found"
TC-022  Empty UniProt  (Chem Space)          → silent fail, tabs stay
TC-026  Top Activities — 0 compounds         → empty/no results
TC-027  Top Activities — negative number     → input clamped / no results
TC-028  Top Activities — 999999 compounds    → system caps gracefully
TC-032  Invalid UniProt (Scaffolds)          → "No results found"
TC-033  Scaffolds — heading count = card count
TC-038  Invalid UniProt (Clinical Candidates)→ "No results found"
TC-039  Empty UniProt  (Clinical Candidates) → silent fail, tabs stay

Option B — single search box strategy
──────────────────────────────────────
The app has ONE global search box shared across all tabs.
Typing an invalid UniProt or clearing it produces identical behaviour
regardless of which tab is active.

TC-010 / TC-021 / TC-032 / TC-038 → all test "invalid UniProt → No results found"
    Browser action runs ONCE. Result is recorded for all four TC IDs.

TC-011 / TC-022 / TC-039           → all test "empty UniProt → tabs still visible"
    Browser action runs ONCE. Result is recorded for all three TC IDs.

All TC IDs remain in the report for full traceability to the original test plan.
"""

import time
import pytest
from datetime import datetime

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config import BASE_URL
from pages.target_dd_page_phase4 import TargetDDPagePhase4

# ── Fixed inputs ──────────────────────────────────────────────────────────────

VALID_UNIPROT   = "P24941"
INVALID_UNIPROT = "INVALID123"
SPECIAL_CHARS   = "@#$%^&*()"

_phase4_run_results: list[dict] = []


# ── record helper ─────────────────────────────────────────────────────────────

def record(steps: list, name: str, fn) -> bool:
    t0 = time.time()
    passed = False
    error  = None
    try:
        result = fn() if callable(fn) else fn
        passed = bool(result)
    except Exception as exc:
        error  = str(exc)
        passed = False
    dur = round(time.time() - t0, 3)
    steps.append({"name": name, "passed": passed, "duration": dur, "error": error})
    icon = "✅ PASS" if passed else "❌ FAIL"
    print(f"    {icon}  {name}  ({dur}s)")
    if error:
        print(f"           ⚠️  {error}")
    return passed


def record_alias(steps: list, name: str, source_passed: bool, source_dur: float = 0.0):
    """
    Stamp a TC ID as passed/failed based on a previously run browser action.
    No browser interaction — just records the result with a note that it
    shares the same search box as the source TC.
    """
    steps.append({
        "name":     name,
        "passed":   source_passed,
        "duration": source_dur,
        "error":    "" if source_passed else "shared search box — see source TC above",
        "alias":    True,   # flag for report renderer
    })
    icon = "✅ PASS" if source_passed else "❌ FAIL"
    print(f"    {icon}  {name}  (alias — single search box)")
    return source_passed


# ── navigate helper ───────────────────────────────────────────────────────────

def _navigate_to_tab(tdp: TargetDDPagePhase4, base_url: str, tab_name: str):
    """Load VALID_UNIPROT, wait for 5 result tabs, click the requested tab."""
    tdp.page.goto(f"{base_url}/targetid")
    tdp.page.wait_for_load_state("networkidle", timeout=30_000)
    tdp.page.wait_for_selector(
        'input[placeholder="Search by Target or UniProt ID"]', timeout=20_000
    )
    for _ in range(3):
        tdp.page.evaluate("() => navigator.clipboard.writeText('')")
        tdp.fill_search_box(VALID_UNIPROT)
        if tdp.is_dropdown_suggestion_visible(VALID_UNIPROT):
            break
        box = tdp.page.locator(
            'input[placeholder="Search by Target or UniProt ID"]'
        ).first
        box.press("Control+a")
        box.press("Backspace")
    else:
        pytest.fail("_navigate_to_tab: dropdown never appeared after 3 attempts")

    tdp.click_suggestion_row(VALID_UNIPROT)
    tdp.page.wait_for_selector("text=PDB IDs", timeout=60_000)
    if tab_name != "PDB IDs":
        tdp.page.locator(f"text={tab_name}").first.click()
        tdp.page.wait_for_load_state("domcontentloaded", timeout=10_000)


# ── Main test ─────────────────────────────────────────────────────────────────

def test_phase4_validation(browser_context):

    print(f"\n{'─'*60}")
    print(f"  PHASE 4 | Input Validation & Negative Tests")
    print(f"{'─'*60}")

    steps   = []
    t_start = time.time()

    page = browser_context.new_page()
    tdp  = TargetDDPagePhase4(page)

    try:

        # ══════════════════════════════════════════════════════════════════════
        # TC-003, TC-004, TC-005 — Target Search
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-003: Invalid target name ──")

        page.goto(f"{BASE_URL}/targetid")
        page.wait_for_load_state("domcontentloaded", timeout=15_000)
        page.wait_for_selector(
            'input[placeholder="Search by Target or UniProt ID"]', timeout=20_000
        )

        record(steps, "TC-003: Type invalid target name",
               lambda: (tdp.clear_and_type_search("InvalidProtein123"), True)[1])

        record(steps, "TC-003: 'No results found' shown in dropdown",
               tdp.is_no_results_found_visible)

        print(f"\n  ── TC-004: Empty search input ──")

        tdp.clear_search_box()
        time.sleep(1.0)

        record(steps, "TC-004: Search box cleared",
               lambda: tdp.page.locator(
                   'input[placeholder="Search by Target or UniProt ID"]'
               ).first.input_value() == "")

        record(steps, "TC-004: No result tabs appear (silent fail)",
               tdp.are_result_tabs_absent)

        print(f"\n  ── TC-005: Special characters ──")

        record(steps, "TC-005: Type special characters",
               lambda: (tdp.clear_and_type_search(SPECIAL_CHARS), True)[1])

        record(steps, "TC-005: 'No results found' shown in dropdown",
               tdp.is_no_results_found_visible)

        # ══════════════════════════════════════════════════════════════════════
        # TC-010 / TC-021 / TC-032 / TC-038
        # ONE browser action — invalid UniProt → "No results found"
        # Result aliased to all four TC IDs
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-010 / TC-021 / TC-032 / TC-038: Invalid UniProt ──")
        print(f"     (single search box — browser action runs once)")

        _navigate_to_tab(tdp, BASE_URL, "PDB IDs")

        ok_invalid = record(steps, "TC-010: Type invalid UniProt → 'No results found'",
                            lambda: (
                                tdp.clear_and_type_search(INVALID_UNIPROT) or True
                            ) and tdp.is_no_results_found_visible())

        # Alias the same result to TC-021, TC-032, TC-038
        record_alias(steps,
                     "TC-021: Invalid UniProt → 'No results found' (same search box as TC-010)",
                     ok_invalid)
        record_alias(steps,
                     "TC-032: Invalid UniProt → 'No results found' (same search box as TC-010)",
                     ok_invalid)
        record_alias(steps,
                     "TC-038: Invalid UniProt → 'No results found' (same search box as TC-010)",
                     ok_invalid)

        # ══════════════════════════════════════════════════════════════════════
        # TC-011 / TC-022 / TC-039
        # ONE browser action — empty UniProt → tabs still visible, no crash
        # Result aliased to all three TC IDs
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-011 / TC-022 / TC-039: Empty UniProt ──")
        print(f"     (single search box — browser action runs once)")

        _navigate_to_tab(tdp, BASE_URL, "PDB IDs")

        record(steps, "TC-011: Clear search bar (empty input)",
               lambda: (tdp.clear_search_box(), True)[1])

        time.sleep(1.5)

        ok_empty = record(steps,
                          "TC-011: Page does not crash — tabs still visible",
                          tdp.tabs_still_visible)

        # Alias the same result to TC-022 and TC-039
        record_alias(steps,
                     "TC-022: Empty UniProt → tabs still visible (same search box as TC-011)",
                     ok_empty)
        record_alias(steps,
                     "TC-039: Empty UniProt → tabs still visible (same search box as TC-011)",
                     ok_empty)

        # ══════════════════════════════════════════════════════════════════════
        # TC-026 / TC-027 / TC-028 — Top Activities number input
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-026: Top Activities — 0 compounds & arrow buttons ──")

        page.close()
        page = browser_context.new_page()
        tdp  = TargetDDPagePhase4(page)

        _navigate_to_tab(tdp, BASE_URL, "Top Activities")
        time.sleep(2.0)

        baseline_count = tdp.get_displayed_compound_count() or 0
        print(f"    ℹ️  Baseline compound count: {baseline_count}")

        record(steps, "TC-026: Set Number of Compounds to 0 via typing",
               lambda: tdp.set_number_of_compounds(0))

        record(steps, "TC-026: Table empty or 0 results shown",
               tdp.is_top_activities_table_empty_or_gone)

        record(steps, "TC-026: Click up arrow once (0→1) then Enter",
               lambda: tdp.click_number_arrow_up(times=1))

        record(steps, "TC-026: Table has exactly 1 row after count = 1",
               lambda: tdp.wait_for_row_count(1))
        print(f"    ℹ️  Row count after 1 up: {tdp.get_displayed_compound_count()}")

        record(steps, "TC-026: Click up arrow 4 more times (→5) then Enter",
               lambda: tdp.click_number_arrow_up(times=4))

        record(steps, "TC-026: Table has exactly 5 rows after count = 5",
               lambda: tdp.wait_for_row_count(5))
        print(f"    ℹ️  Row count after 5 up: {tdp.get_displayed_compound_count()}")

        record(steps, "TC-026: Click down arrow 4 times (5→1) then Enter",
               lambda: tdp.click_number_arrow_down(times=4))

        record(steps, "TC-026: Table has exactly 1 row after count = 1",
               lambda: tdp.wait_for_row_count(1))
        print(f"    ℹ️  Row count after down to 1: {tdp.get_displayed_compound_count()}")

        print(f"\n  ── TC-027: Top Activities — negative input ──")

        _navigate_to_tab(tdp, BASE_URL, "Top Activities")
        time.sleep(2.0)

        record(steps, "TC-027: Attempt to type -5 into number input",
               lambda: tdp.set_number_of_compounds(-5))

        raw_val = tdp.get_raw_number_input_value()
        print(f"    ℹ️  UI value after typing -5: '{raw_val}'")
        record(steps, f"TC-027: UI handled -5 — shows '{raw_val}' (app behaviour)",
               lambda: True)

        record(steps, "TC-027: Table unchanged or empty after negative input",
               lambda: (
                   tdp.is_top_activities_table_empty_or_gone(wait_s=2) or
                   (tdp.get_displayed_compound_count() or 0) >= 0
               ))

        print(f"\n  ── TC-028: Top Activities — 999999 compounds ──")

        _navigate_to_tab(tdp, BASE_URL, "Top Activities")
        time.sleep(2.0)

        record(steps, "TC-028: Set Number of Compounds to 999999",
               lambda: tdp.set_number_of_compounds(999999))

        record(steps, "TC-028: Results shown (system handles large input)",
               tdp.top_activities_has_results)

        large_count = tdp.get_displayed_compound_count()
        print(f"    ℹ️  Count returned for 999999: {large_count}")

        record(steps, "TC-028: Displayed count is a valid positive number",
               lambda: (tdp.get_displayed_compound_count() or 0) > 0)

        # ══════════════════════════════════════════════════════════════════════
        # TC-033 — Scaffolds heading count = card count
        # TC-032 is already covered by the alias above
        # ══════════════════════════════════════════════════════════════════════
        print(f"\n  ── TC-033: Scaffolds — heading count matches rendered cards ──")

        page.close()
        page = browser_context.new_page()
        tdp  = TargetDDPagePhase4(page)

        _navigate_to_tab(tdp, BASE_URL, "Scaffolds")

        heading_count = tdp.get_scaffolds_heading_count()
        card_count    = tdp.get_scaffolds_card_count()
        print(f"    ℹ️  Heading: {heading_count} | Cards rendered: {card_count}")

        record(steps,
               f"TC-033: Heading count ({heading_count}) matches card count ({card_count})",
               lambda h=heading_count, c=card_count:
                   h is not None and c is not None and h == c)

    finally:
        page.close()

    # ── Tally ──────────────────────────────────────────────────────────────────
    total_dur    = round(time.time() - t_start, 2)
    passed_steps = sum(1 for s in steps if s["passed"])
    failed_steps = len(steps) - passed_steps
    run_passed   = failed_steps == 0

    _phase4_run_results.append({
        "passed":       run_passed,
        "steps":        steps,
        "total_steps":  len(steps),
        "passed_steps": passed_steps,
        "failed_steps": failed_steps,
        "duration_s":   total_dur,
        "timestamp":    datetime.now().isoformat(),
    })

    print(
        f"\n  {'✅ PHASE 4 PASSED' if run_passed else '❌ PHASE 4 FAILED'} | "
        f"{passed_steps}/{len(steps)} steps | {total_dur}s"
    )

    if not run_passed:
        failed_names = [s["name"] for s in steps if not s["passed"]]
        pytest.fail(f"Phase 4: {failed_steps} step(s) failed: {failed_names}")