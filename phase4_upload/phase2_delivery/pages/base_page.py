"""
base_page.py — Foundation Page Object.

All page objects inherit from this class.  It owns the raw Playwright
`page` handle and exposes shared navigation / wait helpers so individual
page objects never import `Page` directly.
"""

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout


class BasePage:
    """Base class shared by every Page Object in this project."""

    def __init__(self, page: Page):
        self.page = page

    # ── Navigation ────────────────────────────────────────────────────────────

    def goto(self, url: str):
        """Navigate to *url* and wait for the network to settle."""
        self.page.goto(url)
        self.page.wait_for_load_state("domcontentloaded")

    # ── Generic wait helpers ──────────────────────────────────────────────────

    def wait_for_text(self, text: str, timeout: int = 30_000) -> bool:
        """Return True when *text* appears anywhere on the page."""
        try:
            self.page.wait_for_selector(f"text={text}", timeout=timeout)
            return True
        except PlaywrightTimeout:
            return False

    def wait_for_selector(self, selector: str, timeout: int = 30_000) -> bool:
        """Return True when *selector* is visible in the DOM."""
        try:
            self.page.wait_for_selector(selector, timeout=timeout)
            return True
        except PlaywrightTimeout:
            return False

    def is_visible(self, selector: str, timeout: int = 10_000) -> bool:
        """Return True when the element matching *selector* is visible."""
        try:
            self.page.locator(selector).first.wait_for(
                state="visible", timeout=timeout
            )
            return True
        except PlaywrightTimeout:
            return False