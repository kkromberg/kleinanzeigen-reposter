# kleinanzeigen-reposter

A small Python app that reposts your ads on [kleinanzeigen.de](https://www.kleinanzeigen.de)
by deleting eligible ads and recreating them with the same content. Reposting brings
the ad back to the top of the search results without paying for "nach oben holen".

> **Disclaimer**: Kleinanzeigen.de does not offer a public API. This tool drives a real
> browser via [Playwright](https://playwright.dev/python/). Use it responsibly, respect
> the site's Terms of Service, and don't hammer the service. You alone are responsible
> for how you use it.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) as package manager
- A kleinanzeigen.de account

## Setup

```powershell
# 1. Install dependencies into a uv-managed venv
uv sync

# 2. Install the Chromium browser used by Playwright
uv run playwright install chromium

# 3. Copy and fill in credentials
Copy-Item .env.example .env
notepad .env

# 4. Review settings
notepad config.yaml
```

## Usage

```powershell
# List your ads (no changes made)
uv run kleinanzeigen-reposter list

# Dry-run: show which ads would be reposted (no changes made)
uv run kleinanzeigen-reposter repost

# Actually repost (set dry_run: false in config.yaml first)
uv run kleinanzeigen-reposter repost
```

On the first run keep `headless: false` so you can solve any captcha that appears
during login. The browser profile is persisted in `.browser-profile/` so subsequent
runs reuse cookies and you usually won't have to log in again.

## How reposting works

Kleinanzeigen prevents creating an "obvious duplicate" of an active ad. The standard
free workaround used by this tool is:

1. Open the ad and capture all of its data (title, description, price, category,
   location, images, ...).
2. Delete the ad.
3. Recreate it from the captured data.

This pushes it back to the top of the listings.

## Project structure

```
src/kleinanzeigen_reposter/
  cli.py          # Typer CLI entrypoint
  config.py       # Pydantic settings + YAML loader
  reposter.py     # Core scrape / delete / recreate logic
  browser.py      # Playwright session helpers
  models.py       # Ad data model
```

## Notes on selectors

Kleinanzeigen changes its DOM occasionally. CSS selectors used in
[reposter.py](src/kleinanzeigen_reposter/reposter.py) are isolated near the top of the
file (`SEL_*` constants) so they are easy to update when the page changes.
