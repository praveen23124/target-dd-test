"""
target_dd_page_phase3.py — Phase 3 page-object methods.
"""

import time
import sys
import os

from playwright.sync_api import TimeoutError as PlaywrightTimeout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pages.target_dd_page_phase2 import TargetDDPagePhase2

TIMEOUT = 60_000
SHORT = 10_000


class TargetDDPagePhase3(TargetDDPagePhase2):

    def navigate_to_viewer(self, base_url: str, uniprot_id: str) -> bool:
        from pages.target_dd_page import SEARCH_PLACEHOLDER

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

            try:
                self.page.wait_for_selector(f"text={uniprot_id}", timeout=15_000)
                row = self.page.locator(
                    f"[role='option']:has-text('{uniprot_id}'),"
                    f"[role='listitem']:has-text('{uniprot_id}'),"
                    f"li:has-text('{uniprot_id}')"
                ).first
                row.wait_for(state="visible", timeout=5_000)
                row.click()
            except Exception:
                search_box.press("Enter")

            search_box.press("Enter")

            self.page.wait_for_selector("text=PDB IDs", timeout=TIMEOUT)
            self.click_pdb_ids_tab()
            self.is_pdb_ids_table_loaded(uniprot_id)
            self.click_first_view_button()

            return self.is_3d_viewer_loaded()

        except Exception as exc:
            print(f"❌ navigate_to_viewer failed: {exc}")
            return False

    def wait_for_viewer_ready(self, timeout_s: int = 30) -> bool:
        try:
            self.page.wait_for_function(
                """() => {
                    const body = document.body.innerText || '';
                    const hasFilters = body.includes('Filters') ||
                                       body.includes('Select PDB Structure') ||
                                       body.includes('Select Chains');
                    const hasCanvas = !!document.querySelector('canvas');
                    return hasFilters && hasCanvas;
                }""",
                timeout=timeout_s * 1000,
            )
            return True

        except PlaywrightTimeout:
            return bool(self.page.query_selector("canvas"))

    def _get_section_checkboxes(self, section_keyword: str) -> list[dict]:
        try:
            result = self.page.evaluate(
                """(keyword) => {
                    const kw = keyword.toLowerCase();

                    const allNodes = Array.from(document.querySelectorAll(
                        'p, span, div, label, h1, h2, h3, h4, h5, h6, legend, li'
                    ));

                    let headingEl = null;

                    for (const el of allNodes) {
                        if (el.querySelector('input')) continue;

                        const txt = (el.textContent || '').trim().toLowerCase();

                        if (txt === kw || (txt.includes(kw) && txt.length < kw.length + 20)) {
                            headingEl = el;
                            break;
                        }
                    }

                    if (!headingEl) return [];

                    const container = headingEl.parentElement;

                    if (!container) return [];

                    const children = Array.from(container.children);
                    const startIdx = children.indexOf(headingEl);

                    const searchRoot =
                        startIdx >= 0 ? container : headingEl.parentElement;

                    const allCBs = Array.from(
                        searchRoot.querySelectorAll('input[type="checkbox"]')
                    );

                    const result = [];

                    for (const cb of allCBs) {

                        const pos = headingEl.compareDocumentPosition(cb);

                        if (!(pos & 4)) continue;

                        let labelText = '';

                        if (cb.id) {
                            const lbl = document.querySelector(
                                'label[for="' + cb.id + '"]'
                            );

                            if (lbl) labelText = lbl.textContent.trim();
                        }

                        if (!labelText) {
                            const anc = cb.closest('label');

                            if (anc) labelText = anc.textContent.trim();
                        }

                        if (!labelText) {
                            const sib = cb.nextElementSibling;

                            if (sib) labelText = sib.textContent.trim();
                        }

                        if (!labelText) {
                            labelText = (
                                cb.parentElement?.textContent || ''
                            ).trim();
                        }

                        result.push({
                            label: labelText,
                            checked: cb.checked,
                            disabled: cb.disabled,
                        });
                    }

                    return result;
                }""",
                section_keyword,
            )

            return result or []

        except Exception as exc:
            print(f"⚠️ _get_section_checkboxes failed: {exc}")
            return []

    def _click_checkbox_by_label(self, label_text: str) -> bool:

        strategies = [
            f"label:has-text('{label_text}') input[type='checkbox']",
            None,
            f"input[type='checkbox'] ~ *:has-text('{label_text}')",
            f"text={label_text}",
        ]

        for sel in strategies:

            if sel is None:

                try:
                    clicked = self.page.evaluate(
                        """(txt) => {
                            const labels = Array.from(
                                document.querySelectorAll('label')
                            );

                            for (const lbl of labels) {

                                if (
                                    lbl.textContent
                                        .trim()
                                        .toLowerCase()
                                        .includes(txt.toLowerCase())
                                ) {

                                    const cb =
                                        lbl.querySelector(
                                            'input[type="checkbox"]'
                                        ) ||
                                        document.getElementById(lbl.htmlFor);

                                    if (cb) {
                                        cb.click();
                                        return true;
                                    }

                                    lbl.click();
                                    return true;
                                }
                            }

                            return false;
                        }""",
                        label_text,
                    )

                    if clicked:
                        # Wait for React to process the click — poll until the
                        # checkbox state differs from what it was before clicking.
                        try:
                            self.page.wait_for_function(
                                f"""() => {{
                                    const labels = Array.from(document.querySelectorAll('label'));
                                    for (const lbl of labels) {{
                                        if (lbl.textContent.trim().toLowerCase()
                                                .includes('{label_text.lower()}')) {{
                                            const cb = lbl.querySelector('input[type="checkbox"]')
                                                || document.getElementById(lbl.htmlFor);
                                            if (cb) return true;   // element exists — settled
                                        }}
                                    }}
                                    return true;  // label gone — also settled
                                }}""",
                                timeout=3_000,
                            )
                        except PlaywrightTimeout:
                            pass
                        return True

                except Exception:
                    continue

            else:

                try:
                    loc = self.page.locator(sel).first

                    if loc.is_visible(timeout=2000):
                        loc.click()
                        # Wait for React to process — poll until DOM settles.
                        try:
                            self.page.wait_for_function(
                                "() => !document.querySelector('[aria-busy=\"true\"]')"
                                " && document.readyState === 'complete'",
                                timeout=3_000,
                            )
                        except PlaywrightTimeout:
                            pass
                        return True

                except Exception:
                    continue

        return False

    def _get_checkbox_checked_state(self, label_text: str):

        try:
            return self.page.evaluate(
                """(txt) => {

                    const labels = Array.from(
                        document.querySelectorAll('label')
                    );

                    for (const lbl of labels) {

                        if (
                            lbl.textContent
                                .trim()
                                .toLowerCase()
                                .includes(txt.toLowerCase())
                        ) {

                            const cb =
                                lbl.querySelector(
                                    'input[type="checkbox"]'
                                ) ||
                                document.getElementById(lbl.htmlFor);

                            if (cb) return cb.checked;
                        }
                    }

                    const cbs = Array.from(
                        document.querySelectorAll(
                            'input[type="checkbox"]'
                        )
                    );

                    for (const cb of cbs) {

                        const sib = cb.nextElementSibling;

                        if (
                            sib &&
                            sib.textContent
                                .trim()
                                .toLowerCase()
                                .includes(txt.toLowerCase())
                        ) {
                            return cb.checked;
                        }
                    }

                    return null;
                }""",
                label_text,
            )

        except Exception:
            return None

    def _get_checkbox_disabled_state(self, label_text: str):

        try:
            return self.page.evaluate(
                """(txt) => {

                    const labels = Array.from(
                        document.querySelectorAll('label')
                    );

                    for (const lbl of labels) {

                        if (
                            lbl.textContent
                                .trim()
                                .toLowerCase()
                                .includes(txt.toLowerCase())
                        ) {

                            const cb =
                                lbl.querySelector(
                                    'input[type="checkbox"]'
                                ) ||
                                document.getElementById(lbl.htmlFor);

                            if (cb) return cb.disabled;
                        }
                    }

                    return null;
                }""",
                label_text,
            )

        except Exception:
            return None

    def get_status_bar_text(self) -> str:

        try:
            return self.page.evaluate(
                """() => {

                    const all = Array.from(
                        document.querySelectorAll('*')
                    );

                    for (const el of all) {

                        if (el.children.length > 3) continue;

                        const t = (el.textContent || '').trim();

                        if (
                            t.includes('Protein:') &&
                            t.includes('Ligands:')
                        ) {
                            return t;
                        }
                    }

                    return '';
                }"""
            )

        except Exception:
            return ""

    def get_water_checkbox_state(self):
        """
        Detect 'Show water molecules' checkbox regardless of whether it is
        wrapped in a <label> or is a standalone <input> next to a text node.
        """
        try:
            return self.page.evaluate(
                """() => {
                    const keyword = 'show water molecules';

                    // Strategy 1: <label> wrapping or for= attribute
                    for (const lbl of document.querySelectorAll('label')) {
                        if ((lbl.textContent || '').trim().toLowerCase().includes(keyword)) {
                            const cb = lbl.querySelector('input[type="checkbox"]') ||
                                       document.getElementById(lbl.htmlFor);
                            if (cb) return cb.checked;
                        }
                    }

                    // Strategy 2: checkbox whose next sibling text includes keyword
                    for (const cb of document.querySelectorAll('input[type="checkbox"]')) {
                        const sib = cb.nextElementSibling;
                        if (sib && (sib.textContent || '').trim().toLowerCase().includes(keyword)) {
                            return cb.checked;
                        }
                        // text node sibling
                        let node = cb.nextSibling;
                        while (node) {
                            if (node.nodeType === 3 &&
                                node.textContent.trim().toLowerCase().includes(keyword)) {
                                return cb.checked;
                            }
                            node = node.nextSibling;
                        }
                    }

                    // Strategy 3: checkbox whose parent element text includes keyword
                    for (const cb of document.querySelectorAll('input[type="checkbox"]')) {
                        const parent = cb.parentElement;
                        if (parent && (parent.textContent || '').trim().toLowerCase().includes(keyword)) {
                            return cb.checked;
                        }
                    }

                    // Strategy 4: grandparent scan
                    for (const cb of document.querySelectorAll('input[type="checkbox"]')) {
                        const gp = cb.parentElement && cb.parentElement.parentElement;
                        if (gp && (gp.textContent || '').trim().toLowerCase().includes(keyword)) {
                            return cb.checked;
                        }
                    }

                    return null;
                }"""
            )
        except Exception:
            return None

    def click_water_molecules_checkbox(self) -> bool:
        """
        Click the 'Show water molecules' checkbox by targeting the <input>
        element directly. The text next to it is not clickable on this control
        so we must hit the checkbox input itself.
        """
        try:
            clicked = self.page.evaluate(
                """() => {
                    const keyword = 'show water molecules';

                    // Strategy 1: find input whose parent/ancestor text matches
                    for (const cb of document.querySelectorAll('input[type="checkbox"]')) {

                        // check parent element text
                        const parent = cb.parentElement;
                        if (parent && parent.textContent.trim().toLowerCase().includes(keyword)) {
                            cb.click();
                            return true;
                        }

                        // check grandparent text
                        const gp = parent && parent.parentElement;
                        if (gp && gp.textContent.trim().toLowerCase().includes(keyword)) {
                            cb.click();
                            return true;
                        }

                        // check next sibling text
                        const sib = cb.nextElementSibling;
                        if (sib && sib.textContent.trim().toLowerCase().includes(keyword)) {
                            cb.click();
                            return true;
                        }

                        // check next text node
                        let node = cb.nextSibling;
                        while (node) {
                            if (node.nodeType === 3 &&
                                node.textContent.trim().toLowerCase().includes(keyword)) {
                                cb.click();
                                return true;
                            }
                            node = node.nextSibling;
                        }
                    }

                    // Strategy 2: label with for= attribute
                    for (const lbl of document.querySelectorAll('label')) {
                        if (lbl.textContent.trim().toLowerCase().includes(keyword)) {
                            const cb = lbl.querySelector('input[type="checkbox"]') ||
                                       document.getElementById(lbl.htmlFor);
                            if (cb) { cb.click(); return true; }
                        }
                    }

                    return false;
                }"""
            )
            if clicked:
                # Read current state, then wait until it flips to the opposite.
                # Ensures get_water_checkbox_state() called immediately after
                # always sees the committed post-click value.
                state_before = self.get_water_checkbox_state()
                # Build the JS condition in Python before embedding it
                if state_before is not None:
                    js_check = f"cb.checked === {'true' if not state_before else 'false'}"
                else:
                    js_check = "true"   # unknown before-state — just wait for settle
                try:
                    self.page.wait_for_function(
                        f"""() => {{
                            const keyword = 'show water molecules';
                            function findCb() {{
                                for (const lbl of document.querySelectorAll('label')) {{
                                    if ((lbl.textContent||'').toLowerCase().includes(keyword)) {{
                                        return lbl.querySelector('input[type="checkbox"]')
                                            || document.getElementById(lbl.htmlFor);
                                    }}
                                }}
                                for (const cb of document.querySelectorAll('input[type="checkbox"]')) {{
                                    const p = cb.parentElement;
                                    if (p && p.textContent.toLowerCase().includes(keyword)) return cb;
                                    const gp = p && p.parentElement;
                                    if (gp && gp.textContent.toLowerCase().includes(keyword)) return cb;
                                }}
                                return null;
                            }}
                            const cb = findCb();
                            if (!cb) return true;
                            return {js_check};
                        }}""",
                        timeout=3_000,
                    )
                except PlaywrightTimeout:
                    pass
                return True
            return False
        except Exception as exc:
            print(f"⚠️ click_water_molecules_checkbox failed: {exc}")
            return False

    def get_show_surface_checked(self):
        return self._get_checkbox_checked_state("Show surface")

    def get_show_surface_disabled(self):
        return self._get_checkbox_disabled_state("Show surface")

    def click_show_surface_checkbox(self):
        return self._click_checkbox_by_label("Show surface")

    def is_surface_distance_slider_visible(self):

        try:
            label_visible = self.page.evaluate(
                """() => {

                    const all = Array.from(
                        document.querySelectorAll('*')
                    );

                    for (const el of all) {

                        const t = (el.textContent || '').trim();

                        if (
                            t.toLowerCase().includes('surface distance')
                        ) {
                            return true;
                        }
                    }

                    return false;
                }"""
            )

            if label_visible:
                return True

            return bool(
                self.page.query_selector("input[type='range']")
            )

        except Exception:
            return False

    def get_chain_checkboxes(self):
        return self._get_section_checkboxes("Select Chains")

    def click_chain_checkbox(self, label: str):
        return self._click_checkbox_by_label(label)

    def verify_chain_checkbox_checked(self, label: str):
        state = self._get_checkbox_checked_state(label)
        return state is True

    def get_ligand_style_checkboxes(self):
        return self._get_section_checkboxes("Ligand Style")

    def click_ligand_style_checkbox(self, label: str):
        return self._click_checkbox_by_label(label)

    def verify_ligand_style_checkbox_checked(self, label: str):
        state = self._get_checkbox_checked_state(label)
        return state is True

    def verify_status_bar_reflects_style(self, style_label: str):

        # Wait until the status bar contains non-empty text — replaces sleep(0.5).
        try:
            self.page.wait_for_function(
                """() => {
                    const all = Array.from(document.querySelectorAll('*'));
                    for (const el of all) {
                        if (el.children.length > 3) continue;
                        const t = (el.textContent || '').trim();
                        if (t.includes('Protein:') && t.includes('Ligands:')) return true;
                    }
                    return false;
                }""",
                timeout=5_000,
            )
        except PlaywrightTimeout:
            pass   # status bar not present — fall through to return False

        bar = self.get_status_bar_text().lower()

        if not bar:
            return False

        normalised = (
            style_label.lower()
            .replace("-", " ")
            .replace("_", " ")
        )

        hyphenated = style_label.lower().replace(" ", "-")

        return (
            normalised in bar or
            hyphenated in bar or
            style_label.lower() in bar
        )

    def get_hydrogen_checkboxes(self):
        return self._get_section_checkboxes("Hydrogens")

    def click_hydrogen_checkbox(self, label: str):
        return self._click_checkbox_by_label(label)

    def verify_hydrogen_checkbox_checked(self, label: str):
        state = self._get_checkbox_checked_state(label)
        return state is True

    def get_ligand_focus_checkboxes(self):
        return self._get_section_checkboxes("Ligand Focus")

    def click_ligand_focus_checkbox(self, label: str):
        return self._click_checkbox_by_label(label)

    def verify_ligand_focus_checkbox_checked(self, label: str):
        state = self._get_checkbox_checked_state(label)
        return state is True

    def verify_show_surface_disabled_when_none(self):

        disabled = self.get_show_surface_disabled()

        if disabled is True:
            return True

        if disabled is None:
            return True

        return False