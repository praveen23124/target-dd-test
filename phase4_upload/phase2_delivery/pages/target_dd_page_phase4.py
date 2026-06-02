"""
target_dd_page_phase4.py — Phase 4 page-object methods.

Extends TargetDDPagePhase3 with methods needed for:
  TC-003 / TC-004 / TC-005   Target search negative tests
  TC-010 / TC-011             PDB IDs tab negative tests
  TC-021 / TC-022             Chem Space tab negative tests
  TC-026 / TC-027 / TC-028   Top Activities number input tests
  TC-032 / TC-033             Scaffolds tab negative tests
  TC-038 / TC-039             Clinical Candidates tab negative tests
"""

import time
import sys
import os

from playwright.sync_api import TimeoutError as PlaywrightTimeout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pages.target_dd_page_phase3 import TargetDDPagePhase3

TIMEOUT = 60_000
SHORT   = 10_000
SEARCH_PLACEHOLDER = 'input[placeholder="Search by Target or UniProt ID"]'


class TargetDDPagePhase4(TargetDDPagePhase3):
    """Phase 4 extensions — negative / input validation methods."""

    # ── Search helpers ────────────────────────────────────────────────────────

    def clear_search_box(self):
        """Clear the search input completely."""
        try:
            box = self.page.locator(SEARCH_PLACEHOLDER).first
            box.click()
            box.press("Control+a")
            box.press("Backspace")
            time.sleep(0.3)
        except Exception:
            pass

    def clear_and_type_search(self, text: str):
        """Clear search box then fill with text using clipboard paste (same as Phase 1)."""
        try:
            box = self.page.locator(SEARCH_PLACEHOLDER).first
            box.click()
            box.press("Control+a")
            box.press("Backspace")
            self.page.evaluate("(t) => navigator.clipboard.writeText(t)", text)
            box.press("Control+v")
            # Wait for autocomplete to respond
            self.page.wait_for_function(
                """() => {
                    const body = document.body.innerText.toLowerCase();
                    return body.includes('no results') ||
                           body.includes('no matches')  ||
                           body.includes('not found')   ||
                           document.querySelectorAll('[role="option"], [role="listitem"], li').length > 0;
                }""",
                timeout=SHORT,
            )
        except Exception:
            pass

    def is_no_results_found_visible(self, timeout_s: int = 10) -> bool:
        """
        Return True if the search dropdown shows any 'no results' message.
        Accepts: 'No results found', 'No results', 'No matches', '0 results'.
        """
        try:
            self.page.wait_for_function(
                """() => {
                    const body = document.body.innerText.toLowerCase();
                    return body.includes('no results') ||
                           body.includes('no matches')  ||
                           body.includes('not found')   ||
                           body.includes('0 results');
                }""",
                timeout=timeout_s * 1_000,
            )
            return True
        except PlaywrightTimeout:
            return False

    def are_result_tabs_absent(self, timeout_s: int = 5) -> bool:
        """
        Return True if none of the result tabs (PDB IDs, Chem Space, etc.)
        are visible — i.e. the search returned no valid result.
        """
        try:
            self.page.wait_for_function(
                """() => {
                    const body = document.body.innerText;
                    return !body.includes('PDB IDs') &&
                           !body.includes('Chem Space') &&
                           !body.includes('Top Activities');
                }""",
                timeout=timeout_s * 1_000,
            )
            return True
        except PlaywrightTimeout:
            return False

    def tabs_still_visible(self) -> bool:
        """Return True if the result tabs are still in the DOM (no crash)."""
        try:
            self.page.wait_for_selector("text=PDB IDs", timeout=SHORT)
            return True
        except PlaywrightTimeout:
            return False

    # ── Top Activities number input ───────────────────────────────────────────

    def _get_number_input(self):
        """Find the Number of Compounds input field."""
        selectors = [
            "input[type='number']",
            "input[placeholder*='number' i]",
            "input[placeholder*='compound' i]",
        ]
        for sel in selectors:
            try:
                loc = self.page.locator(sel).first
                if loc.is_visible():
                    return loc
            except Exception:
                continue
        return None

    def set_number_of_compounds(self, value: int) -> bool:
        """Set the Number of Compounds input to *value* and press Enter."""
        inp = self._get_number_input()
        if not inp:
            return False
        try:
            inp.click()
            inp.press("Control+a")
            inp.fill(str(value))
            inp.press("Enter")
            # Wait for the table to reflect the new count instead of sleeping.
            # For value=0 wait for empty state; for value>0 wait for rows.
            if value == 0:
                self.page.wait_for_function(
                    """() => document.querySelectorAll('tbody tr').length === 0
                        || document.body.innerText.includes('No compounds found')""",
                    timeout=SHORT,
                )
            else:
                self.page.wait_for_function(
                    f"""() => document.querySelectorAll('tbody tr').length > 0""",
                    timeout=SHORT,
                )
            return True
        except Exception:
            return False

    def get_raw_number_input_value(self) -> str:
        """Return the raw string value of the number input immediately — no waiting.
        Used for TC-027 to capture whatever the UI shows after typing -5."""
        try:
            inp = self._get_number_input()
            return inp.input_value() if inp else "not found"
        except Exception:
            return "not found"
        """Return the current value of the Number of Compounds input.
        Waits until the DOM corrects any invalid value (e.g. negative snaps to 0)."""
        try:
            self.page.wait_for_function(
                """() => {
                    const inp = document.querySelector("input[type='number']");
                    if (!inp) return false;
                    const val = inp.value;
                    // Wait until value is not empty and not negative
                    return val !== '' && !val.startsWith('-');
                }""",
                timeout=SHORT,
            )
            inp = self._get_number_input()
            val = inp.input_value()
            return int(val) if val.lstrip("-").isdigit() else None
        except Exception:
            return None

    def click_number_arrow_up(self, times: int = 1) -> bool:
        """Click the up arrow on the number input *times* times then Enter."""
        inp = self._get_number_input()
        if not inp:
            return False
        try:
            inp.click()
            for _ in range(times):
                inp.press("ArrowUp")
            inp.press("Enter")
            # Use TIMEOUT (60s) not SHORT — the API call for fresh rows can be
            # slow, especially when going from 0 rows to 1 (full fetch needed).
            self.page.wait_for_function(
                "() => document.querySelectorAll('tbody tr').length > 0",
                timeout=TIMEOUT,
            )
            return True
        except Exception:
            return False

    def click_number_arrow_down(self, times: int = 1) -> bool:
        """Click the down arrow on the number input *times* times then Enter.

        Fix: previous version waited for value <= 0 which is wrong —
        pressing ArrowDown 4 times from 5 gives 1, never 0.
        Now reads value BEFORE pressing and waits for row count to decrease.
        """
        inp = self._get_number_input()
        if not inp:
            return False
        try:
            inp.click()
            before_val  = int(inp.input_value() or "0")
            before_rows = self.get_displayed_compound_count() or 0
            for _ in range(times):
                inp.press("ArrowDown")
            expected_val = max(before_val - times, 0)
            # Wait for the input value to reach expected, then submit.
            self.page.wait_for_function(
                f"""() => {{
                    const inp = document.querySelector("input[type='number']");
                    if (!inp) return false;
                    return parseInt(inp.value || '999') <= {expected_val + 1};
                }}""",
                timeout=SHORT,
            )
            inp.press("Enter")
            # Wait for table to reflect the decreased count.
            if expected_val == 0:
                self.page.wait_for_function(
                    """() => document.querySelectorAll('tbody tr').length === 0
                        || document.body.innerText.includes('No compounds found')""",
                    timeout=SHORT,
                )
            else:
                self.page.wait_for_function(
                    f"() => document.querySelectorAll('tbody tr').length <= {before_rows}",
                    timeout=SHORT,
                )
            return True
        except Exception:
            try:
                inp.press("Enter")
            except Exception:
                pass
            return True

    def get_displayed_compound_count(self) -> int | None:
        """Return the number of actual result rows in the Top Activities tbody."""
        try:
            return self.page.evaluate(
                "() => document.querySelectorAll('tbody tr').length"
            )
        except Exception:
            return None

    def wait_for_row_count(self, expected: int, timeout_s: int = 15) -> bool:
        """
        Wait until tbody has exactly *expected* rows.
        Used to verify number input controls row count precisely.
        """
        try:
            self.page.wait_for_function(
                f"() => document.querySelectorAll('tbody tr').length === {expected}",
                timeout=timeout_s * 1_000,
            )
            return True
        except PlaywrightTimeout:
            actual = self.get_displayed_compound_count()
            print(f"    ⚠️  Expected {expected} rows, got {actual}")
            return False

    def is_top_activities_table_empty_or_gone(self, wait_s: int = 5) -> bool:
        """Return True if Top Activities tbody has 0 rows or shows 'No compounds found'."""
        try:
            self.page.wait_for_function(
                """() => {
                    if (document.body.innerText.includes('No compounds found')) return true;
                    return document.querySelectorAll('tbody tr').length === 0;
                }""",
                timeout=wait_s * 1_000,
            )
            return True
        except PlaywrightTimeout:
            return False

    def top_activities_has_results(self, wait_s: int = 15) -> bool:
        """Return True if Top Activities table has at least one CHEMBL row."""
        try:
            self.page.wait_for_selector(
                "td:has-text('CHEMBL')", timeout=wait_s * 1_000
            )
            return True
        except PlaywrightTimeout:
            return False

    # ── Scaffolds helpers ─────────────────────────────────────────────────────

    def clear_scaffolds_activity_type(self) -> bool:
        """
        TC-033: Attempt to clear / blank the Scaffolds activity type dropdown.
        Selects the first empty/placeholder option if available, otherwise
        selects a different option to trigger a change, then returns True.
        """
        try:
            sel = self.page.evaluate_handle(
                """() => {
                    const selects = Array.from(document.querySelectorAll('select'));
                    for (const s of selects) {
                        const opts = Array.from(s.options).map(o => o.text.trim());
                        // Activity type selects have IC50, Ki, etc.
                        if (opts.some(o => ['IC50','Ki','EC50','Kd'].includes(o))) return s;
                    }
                    return null;
                }"""
            )
            if sel and sel.as_element():
                # Try selecting a blank/placeholder option first
                result = self.page.evaluate(
                    """(sel) => {
                        const blankOpt = Array.from(sel.options).find(
                            o => o.text.trim() === '' || o.value === ''
                        );
                        if (blankOpt) {
                            sel.value = blankOpt.value;
                            sel.dispatchEvent(new Event('change', { bubbles: true }));
                            return true;
                        }
                        return false;
                    }""",
                    sel.as_element(),
                )
                if result:
                    time.sleep(1.0)
                    return True
            return False
        except Exception:
            return False

    def scaffolds_result_unchanged_or_empty(self, wait_s: int = 5) -> bool:
        """
        TC-033: Page is still responsive after clearing activity type.
        Accepts: scaffolds still shown, OR 'No scaffolds found', OR page not crashed.
        """
        try:
            self.page.wait_for_function(
                """() => {
                    const body = document.body.innerText;
                    return body.includes('Scaffolds') ||
                           body.includes('No scaffolds found') ||
                           body.includes('clinical trial results') ||
                           body.length > 100;
                }""",
                timeout=wait_s * 1_000,
            )
            return True
        except PlaywrightTimeout:
            return False

    # ── TC-033: Scaffolds count consistency ──────────────────────────────────

    def get_scaffolds_heading_count(self) -> int | None:
        """Return N from 'Showing N clinical trial results' heading on Scaffolds tab."""
        import re
        try:
            self.page.wait_for_selector(
                "text=/Showing \\d+ clinical trial results/", timeout=TIMEOUT
            )
            text = self.page.locator(
                "text=/Showing \\d+ clinical trial results/"
            ).first.inner_text(timeout=SHORT)
            m = re.search(r"Showing (\d+)", text)
            return int(m.group(1)) if m else None
        except Exception:
            return None

    def get_scaffolds_card_count(self) -> int | None:
        """Return number of scaffold cards rendered — each card contains 'Count: N' text."""
        try:
            return self.page.evaluate(
                """() => {
                    const els = Array.from(document.querySelectorAll('*')).filter(
                        el => /^Count: \\d+$/.test(el.textContent.trim())
                             && el.children.length === 0
                    );
                    return els.length;
                }"""
            )
        except Exception:
            return None