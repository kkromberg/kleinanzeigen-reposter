"""Core reposter logic: scrape -> delete -> recreate.

NOTE: kleinanzeigen.de's HTML changes occasionally. All page selectors live near
the top of this file as `SEL_*` constants so they are easy to adjust.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Iterable

from playwright.sync_api import Page, TimeoutError as PWTimeout
from rich.console import Console

from .browser import BASE_URL, MY_ADS_URL
from .config import Settings
from .models import Ad

console = Console()

# --- Selectors (update if kleinanzeigen changes its DOM) -----------------------
SEL_AD_ITEM = "section.aditem, li.ad-listitem"
SEL_AD_LINK = "a.ellipsis, a[data-href*='/s-anzeige/']"
SEL_AD_TITLE = "h2 a, .text-module-begin a"
SEL_AD_PRICE = ".aditem-main--middle--price-shipping--price"
SEL_AD_DATE = ".aditem-main--top--right"
SEL_DELETE_LINK = "a:has-text('Löschen'), button:has-text('Löschen')"
SEL_CONFIRM_DELETE = (
    "button:has-text('Anzeige löschen'), button:has-text('Ja, löschen')"
)
SEL_DETAIL_TITLE = "#viewad-title"
SEL_DETAIL_PRICE = "#viewad-price"
SEL_DETAIL_DESC = "#viewad-description-text"
SEL_DETAIL_LOCATION = "#viewad-locality"
SEL_DETAIL_IMAGES = "#viewad-product img, .galleryimage-element img"
SEL_NEW_AD_BUTTON = "a[href*='p-anzeige-aufgeben']"

# --- Public API ---------------------------------------------------------------


def list_ads(page: Page) -> list[Ad]:
    """Return all ads currently visible in 'Meine Anzeigen'."""
    page.goto(MY_ADS_URL, wait_until="domcontentloaded")
    page.wait_for_selector(SEL_AD_ITEM, timeout=30_000)
    items = page.locator(SEL_AD_ITEM)
    ads: list[Ad] = []
    for i in range(items.count()):
        item = items.nth(i)
        link = item.locator(SEL_AD_LINK).first
        href = link.get_attribute("href") or ""
        if "/s-anzeige/" not in href:
            continue
        ad_id_match = re.search(r"/(\d+)-(\d+)-(\d+)$", href) or re.search(
            r"/(\d+)$", href
        )
        ad_id = ad_id_match.group(0).strip("/") if ad_id_match else href

        title = (link.inner_text() or "").strip()
        price = _safe_text(item.locator(SEL_AD_PRICE).first)
        url = href if href.startswith("http") else BASE_URL + href

        ads.append(Ad(ad_id=ad_id, title=title, url=url, price=price))
    return ads


def repost_ads(page: Page, settings: Settings, downloads_dir: Path) -> None:
    """Top-level repost workflow."""
    ads = list_ads(page)
    console.print(f"[bold]Found {len(ads)} ads in your account.[/bold]")

    eligible = list(_filter_eligible(ads, settings))
    console.print(f"[bold]{len(eligible)} eligible for reposting in this run.[/bold]")

    for ad in eligible[: settings.max_per_run]:
        console.rule(f"[cyan]{ad.title}")
        if settings.dry_run:
            console.print("[yellow]dry-run: would repost this ad.[/yellow]")
            continue

        try:
            full = _scrape_ad_details(page, ad, downloads_dir)
            _delete_ad(page, full)
            _wait(settings)
            _recreate_ad(page, full)
            _wait(settings)
            console.print("[green]reposted.[/green]")
        except Exception as exc:  # noqa: BLE001 - want to continue with next ad
            console.print(f"[red]failed to repost {ad.title!r}: {exc}[/red]")


# --- Internals ----------------------------------------------------------------


def _filter_eligible(ads: Iterable[Ad], settings: Settings) -> Iterable[Ad]:
    filters = [f.lower() for f in settings.title_filters]
    for ad in ads:
        if filters and not any(f in ad.title.lower() for f in filters):
            continue
        # Age check requires posted_at; we only have it after detail-scrape, so we
        # don't filter on age here. The dry-run output will tell you what is selected.
        yield ad


def _safe_text(locator) -> str | None:
    try:
        if locator.count() == 0:
            return None
        text = locator.inner_text(timeout=2_000)
        return text.strip() or None
    except PWTimeout:
        return None


def _scrape_ad_details(page: Page, ad: Ad, downloads_dir: Path) -> Ad:
    """Open an ad and capture title, price, description, location and images."""
    page.goto(ad.url, wait_until="domcontentloaded")
    page.wait_for_selector(SEL_DETAIL_TITLE, timeout=30_000)

    ad.title = (page.locator(SEL_DETAIL_TITLE).inner_text() or ad.title).strip()
    ad.price = _safe_text(page.locator(SEL_DETAIL_PRICE).first) or ad.price
    ad.description = _safe_text(page.locator(SEL_DETAIL_DESC).first) or ""
    ad.location = _safe_text(page.locator(SEL_DETAIL_LOCATION).first)

    downloads_dir.mkdir(parents=True, exist_ok=True)
    ad_dir = downloads_dir / ad.ad_id
    ad_dir.mkdir(parents=True, exist_ok=True)

    images = page.locator(SEL_DETAIL_IMAGES)
    saved: list[Path] = []
    for i in range(images.count()):
        src = images.nth(i).get_attribute("src") or ""
        if not src.startswith("http"):
            continue
        target = ad_dir / f"image_{i:02d}.jpg"
        try:
            response = page.request.get(src)
            target.write_bytes(response.body())
            saved.append(target)
        except Exception:
            continue
    ad.image_paths = saved
    return ad


def _delete_ad(page: Page, ad: Ad) -> None:
    """Delete the ad currently in the user's account."""
    page.goto(MY_ADS_URL, wait_until="domcontentloaded")
    item = page.locator(SEL_AD_ITEM).filter(has_text=ad.title).first
    item.locator(SEL_DELETE_LINK).first.click()
    page.locator(SEL_CONFIRM_DELETE).first.click()
    page.wait_for_load_state("domcontentloaded")


def _recreate_ad(page: Page, ad: Ad) -> None:
    """Recreate an ad from previously scraped data.

    The post-ad form on kleinanzeigen has many category-dependent fields, so we
    fill the safe common ones and leave you to confirm/submit in the browser if
    you wish. To fully automate, extend this function with category and
    condition selectors that match your inventory.
    """
    page.goto(f"{BASE_URL}/p-anzeige-aufgeben.html", wait_until="domcontentloaded")

    # Title
    page.fill("#postad-title", ad.title)
    # Best-effort: wait for category suggestions to appear and pick the first one.
    try:
        page.wait_for_selector(".categorysuggestion a", timeout=5_000)
        page.locator(".categorysuggestion a").first.click()
    except PWTimeout:
        pass

    # Description
    if page.locator("#pstad-descrptn").count():
        page.fill("#pstad-descrptn", ad.description)

    # Price
    if ad.price and page.locator("#pstad-price").count():
        digits = re.sub(r"[^\d]", "", ad.price)
        if digits:
            page.fill("#pstad-price", digits)

    # Location (zip code)
    if ad.location and page.locator("#pstad-zip").count():
        zip_match = re.search(r"\b\d{5}\b", ad.location)
        if zip_match:
            page.fill("#pstad-zip", zip_match.group(0))

    # Images
    if ad.image_paths:
        file_input = page.locator("input[type='file']").first
        if file_input.count():
            file_input.set_input_files([str(p) for p in ad.image_paths])

    # Submit. If kleinanzeigen requires manual confirmation, leave the page open.
    submit = page.locator("button:has-text('Anzeige aufgeben'), #pstad-submit").first
    if submit.count():
        submit.click()
        page.wait_for_load_state("domcontentloaded")


def _wait(settings: Settings) -> None:
    time.sleep(settings.delay_between_actions)
