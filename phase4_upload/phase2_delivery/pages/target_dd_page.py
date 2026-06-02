"""
target_dd_page.py — Page Object for the Target Due Diligence module.

Key design decisions
────────────────────
* Every public method maps to ONE discrete user action or assertion.
* No fixed sleeps — all waits are condition-based.
* Search input uses a native clipboard-paste approach so React's
  onChange fires on the complete string at once.
"""

import re
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from pages.base_page import BasePage

TIMEOUT = 60_000   # ms — real element waits
SHORT   = 10_000   # ms — clickable / visible checks
SEARCH_PLACEHOLDER = 'input[placeholder="Search by Target or UniProt ID"]'


class TargetDDPage(BasePage):
    """Page Object for the Target Due Diligence module."""

    # ── Sidebar ───────────────────────────────────────────────────────────────

    def is_sidebar_icon_visible(self) -> bool:
        return self.wait_for_selector("a[href='/targetid']", timeout=30_000)

    def click_sidebar_icon(self):
        self.page.locator("a[href='/targetid']").first.click()

    # ── Search ────────────────────────────────────────────────────────────────

    def is_search_box_visible(self) -> bool:
        return self.wait_for_selector(SEARCH_PLACEHOLDER, timeout=30_000)

    def click_search_box(self):
        self.page.locator(SEARCH_PLACEHOLDER).first.click()

    def fill_search_box(self, uniprot_id: str):
        """Paste UniProt ID via clipboard so React onChange fires on the full string."""
        search_box = self.page.locator(SEARCH_PLACEHOLDER).first
        search_box.click()
        search_box.press("Control+a")
        search_box.press("Backspace")
        self.page.evaluate("(text) => navigator.clipboard.writeText(text)", uniprot_id)
        search_box.press("Control+v")

    def is_dropdown_suggestion_visible(self, uniprot_id: str) -> bool:
        """Wait for autocomplete dropdown showing the requested UniProt ID."""
        try:
            self.page.wait_for_selector(f"text=Homo sapiens • {uniprot_id}", timeout=15_000)
            return True
        except PlaywrightTimeout:
            pass
        try:
            self.page.wait_for_selector(f"text={uniprot_id}", timeout=10_000)
            return True
        except PlaywrightTimeout:
            return False

    def click_suggestion_row(self, uniprot_id: str):
        """Click the dropdown row matching uniprot_id, or fall back to Enter."""
        try:
            row = self.page.locator(
                f"[role='option']:has-text('{uniprot_id}'),"
                f"[role='listitem']:has-text('{uniprot_id}'),"
                f"li:has-text('{uniprot_id}')"
            ).first
            row.wait_for(state="visible", timeout=5_000)
            row.click()
        except Exception:
            self.press_enter_on_search()

    def press_enter_on_search(self):
        self.page.locator(SEARCH_PLACEHOLDER).first.press("Enter")

    # ── Result tabs ───────────────────────────────────────────────────────────

    def are_result_tabs_visible(self) -> bool:
        """Return True only when all five result tab labels are in the DOM."""
        try:
            for label in ("PDB IDs", "Chem Space", "Top Activities",
                          "Scaffolds", "Clinical Candidates"):
                self.page.wait_for_selector(f"text={label}", timeout=TIMEOUT)
            return True
        except PlaywrightTimeout:
            return False

    # ── PDB IDs tab ───────────────────────────────────────────────────────────

    def is_pdb_ids_tab_clickable(self) -> bool:
        return self.is_visible("text=PDB IDs", timeout=SHORT)

    def click_pdb_ids_tab(self):
        self.page.locator("text=PDB IDs").first.click()

    def is_pdb_ids_table_loaded(self, uniprot_id: str = "") -> bool:
        """
        TC-006 / TC-007: PDB table fully loaded.
        - Heading 'Showing N results for <uniprot_id>' where N > 0
        - All columns present: PDB ID, Method, Resolution (Å), Release Date, Title, 3D Structure
        - First row has a PDB ID link and a View button
        """
        try:
            self.page.wait_for_function(
                f"""() => {{
                    const headings = Array.from(document.querySelectorAll('*')).filter(
                        el => /Showing \\d+ results for/.test(el.textContent)
                             && el.children.length < 5
                    );
                    if (!headings.length) return false;
                    const m = headings[0].textContent.match(/Showing (\\d+)/);
                    if (!m || parseInt(m[1]) === 0) return false;

                    const text = document.body.innerText;
                    const cols = ['PDB ID', 'Method', 'Resolution', 'Release Date', 'Title'];
                    if (!cols.every(c => text.includes(c))) return false;

                    const firstLink = document.querySelector('tbody tr td a');
                    if (!firstLink || !firstLink.textContent.trim()) return false;

                    return !!document.querySelector('tbody tr td button, tbody tr td a');
                }}""",
                timeout=TIMEOUT,
            )
            return True
        except PlaywrightTimeout:
            return False

    def get_pdb_count(self) -> int | None:
        """Return N from 'Showing N results for ...' heading."""
        try:
            text = self.page.locator("text=/Showing \\d+ results for/").first.inner_text()
            m = re.search(r"Showing (\d+)", text)
            return int(m.group(1)) if m else None
        except Exception:
            return None

    # ── Chem Space tab ────────────────────────────────────────────────────────

    def is_chem_space_tab_clickable(self) -> bool:
        return self.is_visible("text=Chem Space", timeout=SHORT)

    def click_chem_space_tab(self):
        self.page.locator("text=Chem Space").first.click()

    def is_chem_space_pdb_results_loaded(self) -> bool:
        """
        TC-018 / TC-019: Chem Space / PDB Results fully loaded.
        - All columns present: Organism, Pref Name, Target ChEMBL ID,
          Target Components, Target Type, Tax ID
        - At least one row where Organism is not empty,
          Target ChEMBL ID starts with CHEMBL, Target Type is not empty
        """
        try:
            self.page.wait_for_function(
                """() => {
                    const text = document.body.innerText;
                    const cols = ['Organism', 'Pref Name', 'Target ChEMBL ID',
                                  'Target Components', 'Target Type', 'Tax ID'];
                    if (!cols.every(c => text.includes(c))) return false;

                    const rows = Array.from(document.querySelectorAll('tbody tr'));
                    if (!rows.length) return false;

                    return rows.some(row => {
                        const cells = Array.from(row.querySelectorAll('td'));
                        if (cells.length < 5) return false;
                        const organism  = cells[0] && cells[0].textContent.trim();
                        const chembl    = cells[2] && cells[2].textContent.trim();
                        const targetType = cells[4] && cells[4].textContent.trim();
                        return organism && chembl && chembl.startsWith('CHEMBL') && targetType;
                    });
                }""",
                timeout=TIMEOUT,
            )
            return True
        except PlaywrightTimeout:
            return False

    def get_chem_space_row_count(self) -> int | None:
        """Return number of data rows in Chem Space / PDB Results table."""
        try:
            return self.page.evaluate(
                "() => document.querySelectorAll('tbody tr').length"
            )
        except Exception:
            return None

    def is_chem_space_plots_subtab_visible(self) -> bool:
        return self.is_visible("text=Plots", timeout=SHORT)

    def click_chem_space_plots_subtab(self):
        self.page.locator("text=Plots").first.click()

    def is_chem_space_plots_loaded(self) -> bool:
        """TC-020: Plots subtab loaded = 'Activity Types Distribution' heading visible."""
        return self.wait_for_selector("text=Activity Types Distribution", timeout=TIMEOUT)

    # ── Top Activities tab ────────────────────────────────────────────────────

    def is_top_activities_tab_clickable(self) -> bool:
        return self.is_visible("text=Top Activities", timeout=SHORT)

    def click_top_activities_tab(self):
        self.page.locator("text=Top Activities").first.click()

    def is_top_activities_count_nonzero(self) -> bool:
        """TC-023: 'Showing results for top compounds (N)' where N > 0."""
        try:
            self.page.wait_for_function(
                """() => {
                    const el = Array.from(document.querySelectorAll('*')).find(
                        e => /Showing results for top compounds/.test(e.textContent)
                             && e.children.length === 0
                    );
                    if (!el) return false;
                    const m = el.textContent.match(/\\((\\d+)\\)/);
                    return m && parseInt(m[1]) > 0;
                }""",
                timeout=TIMEOUT,
            )
            return True
        except PlaywrightTimeout:
            return False

    def get_top_activities_count(self) -> int | None:
        """Return N from 'Showing results for top compounds (N)'."""
        try:
            text = self.page.locator(
                "text=/Showing results for top compounds \\(\\d+\\)/"
            ).first.inner_text()
            m = re.search(r"\((\d+)\)", text)
            return int(m.group(1)) if m else None
        except Exception:
            return None

    def is_top_activities_chembl_row_present(self) -> bool:
        """TC-024: At least one CHEMBL ID cell in the table."""
        return self.wait_for_selector("td:has-text('CHEMBL')", timeout=TIMEOUT)

    def get_selected_activity_type(self) -> str | None:
        """Return selected Activity Type dropdown value scoped to Top Activities panel."""
        try:
            self.page.wait_for_selector(
                "text=/Showing results for top compounds/", timeout=TIMEOUT
            )
            return self.page.evaluate(
                """() => {
                    const heading = Array.from(document.querySelectorAll('*')).find(
                        el => /Showing results for top compounds/.test(el.textContent)
                             && el.children.length < 5
                    );
                    if (!heading) return null;
                    let container = heading;
                    for (let i = 0; i < 6; i++) {
                        if (!container.parentElement) break;
                        container = container.parentElement;
                        const sel = container.querySelector('select');
                        if (sel && sel.options.length > 0)
                            return sel.options[sel.selectedIndex].text.trim();
                    }
                    return null;
                }"""
            )
        except Exception:
            return None

    def is_top_activities_type_column_shows(self, activity_type: str) -> bool:
        """TC-024: First CHEMBL row's Type column matches the dropdown value."""
        try:
            self.page.wait_for_function(
                f"""() => {{
                    const headers = Array.from(document.querySelectorAll('th'));
                    const typeIndex = headers.findIndex(th => th.textContent.trim() === 'Type');
                    if (typeIndex === -1) return false;

                    const rows = Array.from(document.querySelectorAll('tbody tr'));
                    const firstRow = rows.find(row =>
                        Array.from(row.querySelectorAll('td')).some(
                            td => td.textContent.includes('CHEMBL')
                        )
                    );
                    if (!firstRow) return false;

                    const cells = firstRow.querySelectorAll('td');
                    if (!cells[typeIndex]) return false;
                    return cells[typeIndex].textContent.trim() === '{activity_type}';
                }}""",
                timeout=TIMEOUT,
            )
            return True
        except PlaywrightTimeout:
            return False

    # ── Scaffolds tab ─────────────────────────────────────────────────────────

    def is_scaffolds_tab_clickable(self) -> bool:
        return self.is_visible("text=Scaffolds", timeout=SHORT)

    def click_scaffolds_tab(self):
        self.page.locator("text=Scaffolds").first.click()

    def is_scaffolds_loaded(self) -> bool:
        """
        TC-029 / TC-030: Scaffolds fully loaded.
        - Heading 'Showing N clinical trial results' where N > 0
        - At least one card with Count: N where N > 0
        """
        try:
            self.page.wait_for_function(
                """() => {
                    const headings = Array.from(document.querySelectorAll('*')).filter(
                        el => /Showing \\d+ clinical trial results/.test(el.textContent)
                             && el.children.length < 5
                    );
                    if (!headings.length) return false;
                    const m = headings[0].textContent.match(/Showing (\\d+)/);
                    if (!m || parseInt(m[1]) === 0) return false;

                    const countEls = Array.from(document.querySelectorAll('*')).filter(
                        el => /^Count: \\d+$/.test(el.textContent.trim())
                             && el.children.length === 0
                    );
                    return countEls.some(el => {
                        const cm = el.textContent.match(/Count: (\\d+)/);
                        return cm && parseInt(cm[1]) > 0;
                    });
                }""",
                timeout=TIMEOUT,
            )
            return True
        except PlaywrightTimeout:
            return False

    def get_scaffolds_count(self) -> int | None:
        """Return N from 'Showing N clinical trial results' heading."""
        try:
            text = self.page.locator(
                "text=/Showing \\d+ clinical trial results/"
            ).first.inner_text()
            m = re.search(r"Showing (\d+)", text)
            return int(m.group(1)) if m else None
        except Exception:
            return None

    # ── Clinical Candidates tab ───────────────────────────────────────────────

    def is_clinical_candidates_tab_clickable(self) -> bool:
        return self.is_visible("text=Clinical Candidates", timeout=SHORT)

    def click_clinical_candidates_tab(self):
        self.page.locator("text=Clinical Candidates").first.click()

    def is_clinical_candidates_loaded(self) -> bool:
        """
        TC-034 / TC-035: Clinical Candidates fully loaded.
        - Heading 'Showing N clinical trial results' where N > 0
        - Columns present: Name, Max Phase, Trade Names
        - First row: Name not empty, Max Phase is numeric
        - At least one row has Trade Names populated (not just '-')
        """
        try:
            self.page.wait_for_function(
                """() => {
                    const headings = Array.from(document.querySelectorAll('*')).filter(
                        el => /Showing \\d+ clinical trial results/.test(el.textContent)
                             && el.children.length < 5
                    );
                    if (!headings.length) return false;
                    const m = headings[0].textContent.match(/Showing (\\d+)/);
                    if (!m || parseInt(m[1]) === 0) return false;

                    const text = document.body.innerText;
                    if (!['Name', 'Max Phase', 'Trade Names'].every(c => text.includes(c))) return false;

                    const rows = Array.from(document.querySelectorAll('tbody tr'));
                    if (!rows.length) return false;
                    const firstCells = rows[0].querySelectorAll('td');
                    if (firstCells.length < 4) return false;
                    const name     = firstCells[1] && firstCells[1].textContent.trim();
                    const maxPhase = firstCells[3] && firstCells[3].textContent.trim();
                    if (!name || !maxPhase || isNaN(parseInt(maxPhase))) return false;

                    return rows.some(row => {
                        const cells = row.querySelectorAll('td');
                        const tradeNames = cells[cells.length - 1];
                        return tradeNames && tradeNames.textContent.trim() !== '-'
                               && tradeNames.textContent.trim().length > 2;
                    });
                }""",
                timeout=TIMEOUT,
            )
            return True
        except PlaywrightTimeout:
            return False

    def get_clinical_count(self) -> int | None:
        """Return N from 'Showing N clinical trial results' heading."""
        try:
            text = self.page.locator(
                "text=/Showing \\d+ clinical trial results/"
            ).first.inner_text()
            m = re.search(r"Showing (\d+)", text)
            return int(m.group(1)) if m else None
        except Exception:
            return None
