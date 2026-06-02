"""
target_dd_page_phase2.py — Phase 2 page-object methods.

Extends TargetDDPage with methods needed for:
  TC-002  Partial target name search → dropdown shows variants → select one
  TC-008  Click PDB ID link → new tab opens on RCSB
  TC-009  Click View button → navigates to 3D Structures viewer
  TC-025  Change activity type in Top Activities → results change
  TC-031  Change activity type in Scaffolds → results change
  TC-040  UniProt ID persists across all tabs
  TC-042  Loading indicators appear then resolve

Nothing in this file imports from or modifies any Phase 1 file.
Phase 1's TargetDDPage is imported as a base so all Phase 1 methods
remain available inside the Phase 2 test unchanged.
"""

import re
import time
from playwright.sync_api import TimeoutError as PlaywrightTimeout
import sys, os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pages.target_dd_page import TargetDDPage

TIMEOUT = 60_000
SHORT   = 10_000


class TargetDDPagePhase2(TargetDDPage):
    """Phase 2 extensions — navigation & interaction methods."""

    # ── TC-002: Partial search ────────────────────────────────────────────────

    def fill_partial_search(self, partial: str):
        """Type a partial target name so the autocomplete dropdown fires."""
        from pages.target_dd_page import SEARCH_PLACEHOLDER
        search_box = self.page.locator(SEARCH_PLACEHOLDER).first
        search_box.click()
        search_box.press("Control+a")
        search_box.press("Backspace")
        # Type character-by-character so React's onChange fires per keystroke
        # Paste via clipboard so React's onChange fires on the complete string at once
        self.page.evaluate("(text) => navigator.clipboard.writeText(text)", partial)
        search_box.press("Control+v")

    def is_partial_dropdown_visible(self, partial: str) -> bool:
        """
        TC-002: After typing a partial string (e.g. 'CDK'), verify that at
        least 2 dropdown suggestions appeared.

        The suggestions show as "Organism • UniProtID" (e.g. "Homo sapiens • P50613")
        — they do NOT contain the typed text — so we just check that ≥2 items
        are visible in the dropdown list, not their content.
        """
        try:
            self.page.wait_for_function(
                """() => {
                    // Any of these patterns covers the dropdown list items
                    const selectors = [
                        "[role='option']",
                        "[role='listitem']",
                        "[role='menuitem']",
                        "li",
                    ];
                    for (const sel of selectors) {
                        const items = [...document.querySelectorAll(sel)].filter(el => {
                            const r = el.getBoundingClientRect();
                            return r.width > 0 && r.height > 0 && el.textContent.trim();
                        });
                        if (items.length >= 2) return true;
                    }
                    return false;
                }""",
                timeout=15_000,
            )
            return True
        except PlaywrightTimeout:
            return False

    def click_first_dropdown_suggestion(self) -> str:
        """
        TC-002: Click the first visible dropdown option and return its text.
        Tries multiple selector strategies before falling back to Enter.
        """
        from pages.target_dd_page import SEARCH_PLACEHOLDER
        strategies = [
            "[role='option']:visible",
            "[role='listitem']:visible",
            "[role='menuitem']:visible",
            "[class*='dropdown'] div:visible",
            "[class*='autocomplete'] div:visible",
            "[class*='suggest'] div:visible",
            "[class*='menu'] li:visible",
            "[class*='list'] li:visible",
        ]
        for sel in strategies:
            try:
                option = self.page.locator(sel).first
                option.wait_for(state="visible", timeout=2_000)
                text = option.inner_text().strip()
                if text:
                    option.click()
                    return text
            except Exception:
                continue
        # Final fallback: press Enter
        self.page.locator(SEARCH_PLACEHOLDER).first.press("Enter")
        return ""

    def get_dropdown_suggestion_texts(self) -> list[str]:
        """Return visible dropdown suggestion texts for logging."""
        try:
            results = self.page.evaluate(
                """() => {
                    const selectors = [
                        "[role='option']", "[role='listitem']", "[role='menuitem']",
                        "[class*='dropdown'] div", "[class*='autocomplete'] div",
                        "[class*='suggest'] div", "[class*='menu'] li", "li"
                    ];
                    for (const sel of selectors) {
                        const items = [...document.querySelectorAll(sel)]
                            .filter(el => el.offsetParent !== null && el.textContent.trim());
                        if (items.length >= 2)
                            return items.slice(0, 10).map(el => el.textContent.trim());
                    }
                    return [];
                }"""
            )
            return results or []
        except Exception:
            return []

    # ── TC-008: PDB ID link opens RCSB ───────────────────────────────────────

    def get_first_pdb_id_text(self) -> str | None:
        """Return the text of the first PDB ID anchor in the table."""
        try:
            return self.page.locator("tbody tr td a").first.inner_text().strip()
        except Exception:
            return None

    def click_first_pdb_id_link(self) -> str | None:
        """
        TC-008: Click the first PDB ID link; waits for a new tab to open.
        Returns the URL of the new tab, or None on failure.
        """
        try:
            with self.page.context.expect_page(timeout=20_000) as new_page_info:
                self.page.locator("tbody tr td a").first.click()
            new_tab = new_page_info.value
            new_tab.wait_for_load_state("domcontentloaded", timeout=30_000)
            url = new_tab.url
            new_tab.close()
            return url
        except Exception:
            return None

    def is_pdb_link_url_valid(self, url: str | None) -> bool:
        """TC-008: Opened URL must be an RCSB or PDB database page."""
        if not url:
            return False
        return any(domain in url for domain in (
            "rcsb.org", "pdbe.org", "pdbj.org", "ebi.ac.uk/pdbe"
        ))

    # ── TC-009: View button → 3D Structures viewer ───────────────────────────

    def click_first_view_button(self) -> bool:
        """
        TC-009: Click the first View button in the PDB table.
        Returns True if clicked without error.
        """
        try:
            btn = self.page.locator(
                "tbody tr td button:has-text('View'),"
                "tbody tr td a:has-text('View')"
            ).first
            btn.wait_for(state="visible", timeout=SHORT)
            btn.click()
            return True
        except Exception:
            return False

    def is_3d_viewer_loaded(self) -> bool:
        """
        TC-009: After clicking View, verify the 3D Structures viewer page loaded.

        The viewer route shows (from the screenshot):
          • A breadcrumb / back-link containing '3D Structure'
          • 'Select PDB Structure' and/or 'Select Chains' dropdowns
          • A 'Filters' panel
          • A <canvas> element (molstar / 3Dmol renderer)

        We wait for at least one of those signals to appear in the DOM.
        A canvas alone is accepted as a last-resort because some builds
        render the viewer before the text labels hydrate.
        """
        try:
            # First: wait for the route change to settle
            self.page.wait_for_load_state("domcontentloaded", timeout=15_000)
        except Exception:
            pass

        try:
            self.page.wait_for_function(
                """() => {
                    const body = document.body.innerText || '';
                    // Primary signals: UI labels from the screenshot
                    const hasViewerText = (
                        body.includes('3D Structure') ||
                        body.includes('Select PDB Structure') ||
                        body.includes('Select Chains') ||
                        body.includes('Filters')
                    );
                    // Secondary signal: a canvas rendered by the 3-D engine
                    const hasCanvas = !!document.querySelector('canvas');
                    return hasViewerText || hasCanvas;
                }""",
                timeout=TIMEOUT,
            )
            # Capture what we found and print it (shows up in pytest -s output)
            found = self.page.evaluate(
                """() => {
                    const body = document.body.innerText || '';
                    return {
                        has3DStructure:      body.includes('3D Structure'),
                        hasSelectPDB:        body.includes('Select PDB Structure'),
                        hasSelectChains:     body.includes('Select Chains'),
                        hasFilters:          body.includes('Filters'),
                        hasCanvas:           !!document.querySelector('canvas'),
                        url:                 window.location.href,
                    };
                }"""
            )
            print(f"    ℹ️  TC-009 viewer signals: {found}")
            return True
        except PlaywrightTimeout:
            # Emit a diagnostic so failures are easy to triage
            try:
                url     = self.page.url
                snippet = self.page.evaluate(
                    "() => document.body.innerText.slice(0, 300)"
                )
                print(
                    f"    ❌  TC-009 viewer NOT detected.\n"
                    f"         URL     : {url}\n"
                    f"         Body(300): {snippet!r}"
                )
            except Exception:
                pass
            return False

    def navigate_back_and_search(self, base_url: str, uniprot_id: str) -> bool:
        """
        TC-009 leaves the app on the 3D viewer route.

        Recovery strategy (tried in order):
          1. Click the '← 3D Structure' in-app back-link on the viewer page
             (SPA-friendly; preserves the search-results state in React).
          2. Browser history go_back() as a fallback.
          3. Hard-navigate to /targetid and re-search character-by-character
             (last resort; always works even if the SPA history was cleared).

        Returns True once all 5 result tabs are visible.
        """
        from pages.target_dd_page import SEARCH_PLACEHOLDER

        # ── Strategy 1: click the in-app back arrow on the viewer page ────────
        # The breadcrumb renders as an element containing an arrow + '3D Structure'
        # text.  Several possible DOM shapes are tried.
        _back_selectors = [
            # arrow + label in one clickable element
            "a:has-text('3D Structure')",
            "button:has-text('3D Structure')",
            "[class*='back']:has-text('3D Structure')",
            "[class*='breadcrumb'] a:first-child",
            # generic 'go back' affordances React apps commonly use
            "a:has-text('←')",
            "button:has-text('←')",
            "[aria-label*='back' i]",
            "[aria-label*='Back' i]",
        ]
        for sel in _back_selectors:
            try:
                back_btn = self.page.locator(sel).first
                back_btn.wait_for(state="visible", timeout=3_000)
                back_btn.click()
                # Check whether the result tabs are now visible
                self.page.wait_for_selector("text=PDB IDs", timeout=8_000)
                print("    ℹ️  TC-009 back: used in-app back link")
                return True
            except Exception:
                continue

        # ── Strategy 2: browser history ───────────────────────────────────────
        try:
            self.page.go_back()
            self.page.wait_for_load_state("domcontentloaded", timeout=15_000)
            self.page.wait_for_selector("text=PDB IDs", timeout=8_000)
            print("    ℹ️  TC-009 back: used browser go_back()")
            return True
        except Exception:
            pass

        # ── Strategy 3: hard navigate + re-search ─────────────────────────────
        print("    ℹ️  TC-009 back: falling back to full re-search")
        try:
            self.page.goto(f"{base_url}/targetid")
            self.page.wait_for_load_state("domcontentloaded", timeout=15_000)
            self.page.wait_for_selector(SEARCH_PLACEHOLDER, timeout=20_000)

            search_box = self.page.locator(SEARCH_PLACEHOLDER).first
            search_box.click()
            search_box.press("Control+a")
            search_box.press("Backspace")

            # Paste via clipboard so React's onChange fires on the complete string at once
            self.page.evaluate("(text) => navigator.clipboard.writeText(text)", uniprot_id)
            search_box.press("Control+v")

            # Wait for the dropdown to appear and click the matching suggestion
            try:
                self.page.wait_for_selector(
                    f"text={uniprot_id}", timeout=15_000
                )
                row = self.page.locator(
                    f"[role='option']:has-text('{uniprot_id}'),"
                    f"[role='listitem']:has-text('{uniprot_id}'),"
                    f"li:has-text('{uniprot_id}')"
                ).first
                row.wait_for(state="visible", timeout=5_000)
                row.click()
            except Exception:
                search_box.press("Enter")

            # Final Enter to submit
            search_box.press("Enter")

            # Wait for all 5 result tabs
            for label in ("PDB IDs", "Chem Space", "Top Activities",
                          "Scaffolds", "Clinical Candidates"):
                self.page.wait_for_selector(f"text={label}", timeout=TIMEOUT)
            return True
        except Exception as exc:
            print(f"    ❌  TC-009 back: re-search failed — {exc}")
            return False

    # ── TC-025: Change activity type in Top Activities ────────────────────────

    def _find_top_activities_select(self):
        """
        Return the Playwright Locator for the Activity Type <select> on the
        Top Activities tab.

        The dropdown is a plain <select> rendered with Tailwind classes
        (border-gray-300 etc.).  We locate it directly — no heading walk needed.
        Two strategies, tried in order:
          1. The <select> that sits inside/near the "Showing results for top
             compounds" heading region.
          2. The first <select> visible on the page (safe because Top Activities
             is the active tab, so only one select is in the DOM).
        """
        # Strategy 1: look for a <select> next to the heading text
        try:
            sel = self.page.locator(
                "text=Activity Type >> xpath=following-sibling::select | "
                "text=Activity Type >> xpath=../select | "
                "text=Activity Type >> xpath=../..//select"
            ).first
            if sel.is_visible():
                return sel
        except Exception:
            pass

        # Strategy 2: any visible <select> on the page
        return self.page.locator("select").first

    def get_top_activities_table_snapshot(self) -> list[str]:
        """Return ChEMBL IDs currently visible in Top Activities table."""
        try:
            return self.page.evaluate(
                """() => {
                    return Array.from(document.querySelectorAll('tbody tr td'))
                        .filter(td => td.textContent.trim().startsWith('CHEMBL'))
                        .map(td => td.textContent.trim())
                        .slice(0, 10);
                }"""
            )
        except Exception:
            return []

    def get_available_activity_types(self) -> list[str]:
        """
        Return all <option> labels from the Activity Type dropdown on the
        Top Activities tab.

        Uses a direct select locator instead of a heading-based DOM walk,
        which was the reason TC-025 always got [] and skipped.
        """
        try:
            # Direct: grab every <select> and pick the one whose options look
            # like activity types (i.e. has 'IC50' as one of the options).
            options = self.page.evaluate(
                """() => {
                    const selects = Array.from(document.querySelectorAll('select'));
                    for (const sel of selects) {
                        const opts = Array.from(sel.options).map(o => o.text.trim());
                        if (opts.includes('IC50')) return opts;
                    }
                    // Fallback: return options of the first visible select
                    const first = selects[0];
                    return first ? Array.from(first.options).map(o => o.text.trim()) : [];
                }"""
            )
            return options or []
        except Exception:
            return []

    def get_selected_activity_type(self) -> str | None:
        """Return the currently selected option text from the Activity Type dropdown."""
        try:
            return self.page.evaluate(
                """() => {
                    const selects = Array.from(document.querySelectorAll('select'));
                    for (const sel of selects) {
                        const opts = Array.from(sel.options).map(o => o.text.trim());
                        if (opts.includes('IC50')) {
                            return sel.options[sel.selectedIndex]?.text.trim() || null;
                        }
                    }
                    return null;
                }"""
            )
        except Exception:
            return None

    def select_activity_type(self, activity_type: str) -> bool:
        """
        TC-025 / TC-031: Select *activity_type* from the Activity Type dropdown.

        Uses Playwright's select_option() on the correct <select> element so
        React's onChange fires reliably (dispatchEvent alone can miss synthetic
        event listeners in some React versions).
        """
        try:
            # Find the right <select>: the one that contains 'IC50' as an option
            sel_locator = self.page.locator("select").filter(has_text="IC50").first
            sel_locator.wait_for(state="visible", timeout=SHORT)
            sel_locator.select_option(label=activity_type)
            return True
        except Exception:
            pass

        # Fallback: fire a DOM change event manually (handles non-Playwright selects)
        try:
            changed = self.page.evaluate(
                f"""() => {{
                    const selects = Array.from(document.querySelectorAll('select'));
                    for (const sel of selects) {{
                        const opt = Array.from(sel.options).find(
                            o => o.text.trim() === '{activity_type}'
                        );
                        if (opt) {{
                            sel.value = opt.value;
                            sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
                            return true;
                        }}
                    }}
                    return false;
                }}"""
            )
            return bool(changed)
        except Exception:
            return False

    def wait_for_top_activities_reload(self, old_snapshot: list[str], timeout_s: int = 30) -> bool:
        """TC-025: Wait until Top Activities table content differs from old_snapshot."""
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                new_snapshot = self.get_top_activities_table_snapshot()
                if new_snapshot and new_snapshot != old_snapshot:
                    return True
            except Exception:
                pass
            time.sleep(0.5)
        return False

    def verify_top_activities_for_type(self, activity_type: str) -> bool:
        """
        TC-025: After selecting *activity_type*, verify the result is consistent:

        Case A — compounds exist (count > 0):
            • Heading shows "Showing results for top compounds (N)" where N > 0
            • Every row in the Type column matches *activity_type*

        Case B — no compounds (count = 0):
            • Heading shows "(0)"  AND  "No compounds found" text is present

        Both are valid outcomes; the test passes either way.
        """
        try:
            result = self.page.evaluate(
                f"""() => {{
                    const bodyText = document.body.innerText;

                    // ── Extract count from heading ─────────────────────────
                    const headingMatch = bodyText.match(
                        /Showing results for top compounds \\((\\d+)\\)/
                    );
                    const count = headingMatch ? parseInt(headingMatch[1]) : -1;

                    // ── Case B: zero results ───────────────────────────────
                    if (count === 0) {{
                        const noCompounds = bodyText.includes('No compounds found');
                        return {{ valid: noCompounds, count: 0, noCompounds, typeMatch: null }};
                    }}

                    // ── Case A: results present ────────────────────────────
                    if (count > 0) {{
                        // Check that every visible Type cell matches the selected type
                        const typeCells = Array.from(
                            document.querySelectorAll('tbody tr td:nth-child(3)')
                        ).map(td => td.textContent.trim());

                        const allMatch = typeCells.length > 0 &&
                            typeCells.every(v => v === '{activity_type}');
                        return {{ valid: allMatch, count, noCompounds: false, typeMatch: allMatch }};
                    }}

                    // Heading not found yet — still loading
                    return {{ valid: false, count: -1, noCompounds: false, typeMatch: null }};
                }}"""
            )
            return bool(result.get("valid", False))
        except Exception:
            return False

    def run_tc025_all_types(self) -> dict:
        """
        TC-025 full sweep: iterate every activity type option, select each one,
        and verify results via verify_top_activities_for_type().

        Returns a summary dict:
            {
                "passed": True/False,
                "results": { "IC50": True, "Ki": True, "cKi": False, ... }
            }
        """
        activity_types = self.get_available_activity_types()
        if not activity_types:
            print("    ⚠️  TC-025: no activity types found in dropdown")
            return {"passed": False, "results": {}}

        results = {}
        for atype in activity_types:
            ok_select = self.select_activity_type(atype)
            if not ok_select:
                print(f"    ❌  TC-025: could not select '{atype}'")
                results[atype] = False
                continue

            # Keep polling until verified — do NOT break early on snapshot change
            # because the table may still be mid-render at that point.
            deadline = time.time() + 30
            verified = False
            while time.time() < deadline:
                # Zero-result fast path: "No compounds found" text present
                try:
                    body = self.page.evaluate("() => document.body.innerText")
                    if "No compounds found" in body:
                        verified = self.verify_top_activities_for_type(atype)
                        if verified:
                            break
                except Exception:
                    pass

                verified = self.verify_top_activities_for_type(atype)
                if verified:
                    break
                time.sleep(0.5)

            icon = "✅" if verified else "❌"
            print(f"    {icon}  TC-025 '{atype}': {'pass' if verified else 'FAIL'}")
            results[atype] = verified

        passed = all(results.values())
        return {"passed": passed, "results": results}

    # ── TC-031: Change activity type in Scaffolds ─────────────────────────────

    def get_scaffolds_snapshot(self) -> list[str]:
        """
        Return a snapshot of all scaffold card labels (Count + percentage) for
        before/after comparison.  Captures both values so even a count-same /
        percentage-changed switch is detected.
        """
        try:
            return self.page.evaluate(
                """() => {
                    // Each scaffold card shows "Count: N" and "X%" as separate
                    // leaf text nodes.  Grab both and pair them so the snapshot
                    // is "Count: N | X%" per card.
                    const countEls = Array.from(document.querySelectorAll('*'))
                        .filter(el => /^Count: \\d+$/.test(el.textContent.trim())
                                      && el.children.length === 0);
                    return countEls.map(el => {
                        const countText = el.textContent.trim();
                        // The percentage sibling is typically the next element
                        const pct = el.nextElementSibling
                            ? el.nextElementSibling.textContent.trim()
                            : '';
                        return pct ? `${countText} | ${pct}` : countText;
                    }).slice(0, 10);
                }"""
            )
        except Exception:
            return []

    def get_scaffolds_activity_type_options(self) -> list[str]:
        """
        Return all <option> labels from the Scaffolds Activity Type dropdown.

        Uses the same IC50-anchor strategy as Top Activities — find the <select>
        that contains 'IC50', return all its options.  Falls back to the first
        <select> on the page if no IC50 anchor is found.
        """
        try:
            return self.page.evaluate(
                """() => {
                    const selects = Array.from(document.querySelectorAll('select'));
                    for (const sel of selects) {
                        const opts = Array.from(sel.options).map(o => o.text.trim());
                        if (opts.includes('IC50')) return opts;
                    }
                    const first = selects[0];
                    return first
                        ? Array.from(first.options).map(o => o.text.trim())
                        : [];
                }"""
            )
        except Exception:
            return []

    def verify_scaffolds_for_type(self, activity_type: str) -> bool:
        """
        TC-031: After selecting *activity_type* on the Scaffolds tab, verify
        the result is consistent.

        Case A — scaffolds exist (header count > 0):
            • Heading text is "Showing N clinical trial results" where N > 0
            • At least one scaffold card is present with Count > 0

        Case B — no scaffolds (header count = 0):
            • Heading shows "Showing 0 clinical trial results"
            • "No scaffolds found" text is present

        Both are valid; returns True for either.
        """
        try:
            result = self.page.evaluate(
                """() => {
                    const bodyText = document.body.innerText;

                    // Extract header count from "Showing N clinical trial results"
                    const headingMatch = bodyText.match(
                        /Showing (\\d+) clinical trial results/
                    );
                    const headerCount = headingMatch
                        ? parseInt(headingMatch[1])
                        : -1;

                    // Case B: zero results
                    if (headerCount === 0) {
                        const noScaffolds = bodyText.includes('No scaffolds found');
                        return { valid: noScaffolds, headerCount: 0, noScaffolds };
                    }

                    // Case A: results present — check at least one card with Count > 0
                    if (headerCount > 0) {
                        const cardCounts = Array.from(document.querySelectorAll('*'))
                            .filter(el => /^Count: \\d+$/.test(el.textContent.trim())
                                          && el.children.length === 0)
                            .map(el => parseInt(el.textContent.replace('Count:', '').trim()));
                        const hasPositiveCount = cardCounts.length > 0
                            && cardCounts[0] > 0;
                        return { valid: hasPositiveCount, headerCount, noScaffolds: false };
                    }

                    // Heading not found yet — still loading
                    return { valid: false, headerCount: -1, noScaffolds: false };
                }"""
            )
            return bool(result.get("valid", False))
        except Exception:
            return False

    def wait_for_scaffolds_reload(self, old_snapshot: list[str], timeout_s: int = 30) -> bool:
        """
        TC-031: Wait until scaffold content changes from old_snapshot OR
        'No scaffolds found' appears (zero-result case is also a valid reload).
        """
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                # Zero-result case
                body = self.page.evaluate(
                    "() => document.body.innerText"
                )
                if "No scaffolds found" in body:
                    return True
                new_snapshot = self.get_scaffolds_snapshot()
                if new_snapshot != old_snapshot:
                    return True
            except Exception:
                pass
            time.sleep(0.5)
        return False

    def run_tc031_all_types(self) -> dict:
        """
        TC-031 full sweep: iterate every activity type in the Scaffolds dropdown,
        select each one, and verify via verify_scaffolds_for_type().

        Verification rules (same logic as TC-025 for Top Activities):
          • count > 0  → at least one card present with Count > 0          → pass
          • count = 0  → "No scaffolds found" text present                 → pass

        Returns:
            { "passed": bool, "results": { activity_type: bool, ... } }
        """
        activity_types = self.get_scaffolds_activity_type_options()
        if not activity_types:
            print("    ⚠️  TC-031: no activity types found in Scaffolds dropdown")
            return {"passed": False, "results": {}}

        results = {}
        for atype in activity_types:
            snapshot_before = self.get_scaffolds_snapshot()

            ok_select = self.select_activity_type(atype)
            if not ok_select:
                print(f"    ❌  TC-031: could not select '{atype}'")
                results[atype] = False
                continue

            # Wait for reload: content changes OR zero-result text appears
            deadline = time.time() + 30
            verified = False
            while time.time() < deadline:
                verified = self.verify_scaffolds_for_type(atype)
                if verified:
                    break
                new_snap = self.get_scaffolds_snapshot()
                if new_snap != snapshot_before:
                    verified = self.verify_scaffolds_for_type(atype)
                    break
                time.sleep(0.5)

            icon = "✅" if verified else "❌"
            print(f"    {icon}  TC-031 '{atype}': {'pass' if verified else 'FAIL'}")
            results[atype] = verified

        passed = all(results.values())
        return {"passed": passed, "results": results}

    # ── TC-040: UniProt ID persistence across tabs ────────────────────────────

    def check_uniprot_persists_across_all_tabs(self, expected_uniprot: str) -> dict[str, bool]:
        """
        TC-040: Visit each of the 5 result tabs and verify the UniProt ID
        is present in the tab's input field or page text.
        Returns dict of {tab_label: True/False}.
        """
        tabs = ["PDB IDs", "Chem Space", "Top Activities",
                "Scaffolds", "Clinical Candidates"]
        results = {}
        for tab in tabs:
            try:
                self.page.locator(f"text={tab}").first.click()
                # Wait until the tab content has rendered — either the UniProt ID
                # appears in an input/body, OR any table rows/cards are present.
                # Replaces unconditional sleep(0.8).
                try:
                    self.page.wait_for_function(
                        f"""() => {{
                            const inputs = Array.from(document.querySelectorAll('input'));
                            for (const inp of inputs) {{
                                if ((inp.value || '').includes('{expected_uniprot}')) return true;
                            }}
                            if (document.body.innerText.includes('{expected_uniprot}')) return true;
                            return document.querySelectorAll('tbody tr, [class*="card"]').length > 0
                                || document.body.innerText.length > 200;
                        }}""",
                        timeout=10_000,
                    )
                except PlaywrightTimeout:
                    pass   # evaluate below is best-effort
                found = self.page.evaluate(
                    f"""() => {{
                        const inputs = Array.from(document.querySelectorAll('input'));
                        for (const inp of inputs) {{
                            if ((inp.value || '').includes('{expected_uniprot}')) return true;
                        }}
                        return document.body.innerText.includes('{expected_uniprot}');
                    }}"""
                )
                results[tab] = bool(found)
            except Exception:
                results[tab] = False
        return results

    # ── TC-042: Loading indicators ────────────────────────────────────────────

    def trigger_and_observe_loading_indicator(
        self, trigger_fn, indicator_selector: str = None, timeout_appear: int = 8_000
    ) -> dict[str, bool]:
        """
        TC-042: Call trigger_fn, then check a loading indicator appeared and resolved.
        If loading is instantaneous (missed), still returns resolved=True.
        """
        selectors = [indicator_selector] if indicator_selector else [
            "[class*='loading']",
            "[class*='spinner']",
            "[class*='skeleton']",
            "text=Loading...",
            "[aria-busy='true']",
            "[class*='loader']",
        ]

        appeared = False
        resolved = False

        trigger_fn()

        deadline = time.time() + (timeout_appear / 1000)
        while time.time() < deadline:
            for sel in selectors:
                try:
                    if self.page.locator(sel).first.is_visible():
                        appeared = True
                        break
                except Exception:
                    pass
            if appeared:
                break
            time.sleep(0.1)

        if appeared:
            for sel in selectors:
                try:
                    self.page.locator(sel).first.wait_for(
                        state="hidden", timeout=TIMEOUT
                    )
                    resolved = True
                    break
                except Exception:
                    pass
        else:
            resolved = True   # too fast to observe — not a failure

        return {"appeared": appeared, "resolved": resolved}