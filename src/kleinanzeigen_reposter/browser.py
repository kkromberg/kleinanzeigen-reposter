from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from playwright.sync_api import BrowserContext, Page, sync_playwright

from .config import Credentials, Settings

BASE_URL = "https://www.kleinanzeigen.de"
LOGIN_URL = f"{BASE_URL}/m-einloggen.html"
MY_ADS_URL = f"{BASE_URL}/m-meine-anzeigen.html"


@contextmanager
def browser_session(settings: Settings) -> Iterator[tuple[BrowserContext, Page]]:
    """Open a persistent Playwright browser session and yield (context, page)."""
    settings.user_data_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(settings.user_data_dir),
            headless=settings.headless,
            viewport={"width": 1280, "height": 900},
            locale="de-DE",
        )
        page = context.pages[0] if context.pages else context.new_page()
        try:
            yield context, page
        finally:
            context.close()


def ensure_logged_in(page: Page, creds: Credentials) -> None:
    """Make sure we are logged in. If not, perform the login flow."""
    page.goto(MY_ADS_URL, wait_until="domcontentloaded")
    # If kleinanzeigen redirected us to the login page, log in.
    if "einloggen" in page.url or page.locator("#login-email").count() > 0:
        page.goto(LOGIN_URL, wait_until="domcontentloaded")
        page.fill("#login-email", creds.username)
        page.fill("#login-password", creds.password)
        page.click("#login-submit")
        # The site may show a captcha here; if running headed, the user can solve it.
        page.wait_for_url(lambda url: "einloggen" not in url, timeout=120_000)
        page.goto(MY_ADS_URL, wait_until="domcontentloaded")
