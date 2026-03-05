from pathlib import Path
from typing import Optional

from config import settings

try:
    from playwright.sync_api import BrowserContext, Page, Playwright, sync_playwright
except Exception:  # pragma: no cover
    BrowserContext = None  # type: ignore[assignment]
    Page = None  # type: ignore[assignment]
    Playwright = None  # type: ignore[assignment]
    sync_playwright = None  # type: ignore[assignment]


class BrowserSession:
    def __init__(self, email: str, password: str) -> None:
        self.email = email
        self.password = password
        self.logged_in = False
        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None

    def start(self) -> None:
        if sync_playwright is None:
            raise RuntimeError('Playwright is not installed. Run: pip install playwright && playwright install chromium')

        self._playwright = sync_playwright().start()
        browser = self._playwright.chromium.launch(
            headless=settings.browser_headless,
            slow_mo=settings.browser_slow_mo_ms,
        )

        storage_state = settings.session_state_path if Path(settings.session_state_path).exists() else None
        self._context = browser.new_context(storage_state=storage_state)
        self._context.set_default_timeout(settings.browser_timeout_ms)

    @property
    def context(self) -> BrowserContext:
        if self._context is None:
            raise RuntimeError('Browser session not started')
        return self._context

    def new_page(self) -> Page:
        return self.context.new_page()

    def ensure_login(self) -> bool:
        if self._context is None:
            self.start()

        page = self.new_page()
        try:
            page.goto('https://www.facebook.com/', wait_until='domcontentloaded')
            if self._is_logged_in(page):
                self.logged_in = True
                self._save_storage_state()
                return True

            if not (self.email and self.password):
                self.logged_in = False
                return False

            page.goto(settings.facebook_login_url, wait_until='domcontentloaded')
            page.fill('input[name="email"]', self.email)
            page.fill('input[name="pass"]', self.password)
            page.click('button[name="login"]')
            page.wait_for_load_state('networkidle')

            self.logged_in = self._is_logged_in(page)
            if self.logged_in:
                self._save_storage_state()
            return self.logged_in
        finally:
            page.close()

    def _is_logged_in(self, page: Page) -> bool:
        if page.locator('[aria-label="Your profile"]').first.count() > 0:
            return True
        if page.locator('[role="navigation"]').first.count() > 0 and '/login' not in page.url:
            return True
        if page.locator('input[name="email"]').count() > 0:
            return False
        return '/login' not in page.url

    def _save_storage_state(self) -> None:
        self.context.storage_state(path=settings.session_state_path)

    def close(self) -> None:
        self.logged_in = False
        if self._context is not None:
            self._context.close()
            self._context = None
        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None
