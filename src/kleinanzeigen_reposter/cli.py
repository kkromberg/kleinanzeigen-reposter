from __future__ import annotations

from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from .browser import browser_session, ensure_logged_in
from .config import Credentials, Settings
from . import reposter as core

app = typer.Typer(help="Repost your kleinanzeigen.de ads.", no_args_is_help=True)
console = Console()


def _bootstrap(config_path: Path) -> tuple[Settings, Credentials]:
    load_dotenv()
    settings = Settings.load(config_path)
    creds = Credentials.from_env()
    return settings, creds


@app.command("list")
def list_cmd(
    config: Path = typer.Option(Path("config.yaml"), "--config", "-c"),
) -> None:
    """List your active ads (read-only)."""
    settings, creds = _bootstrap(config)
    with browser_session(settings) as (_, page):
        ensure_logged_in(page, creds)
        ads = core.list_ads(page)

    table = Table(title="Your kleinanzeigen ads")
    table.add_column("#", justify="right")
    table.add_column("Title")
    table.add_column("Price")
    table.add_column("URL", overflow="fold")
    for i, ad in enumerate(ads, start=1):
        table.add_row(str(i), ad.title, ad.price or "-", ad.url)
    console.print(table)


@app.command("repost")
def repost_cmd(
    config: Path = typer.Option(Path("config.yaml"), "--config", "-c"),
    downloads: Path = typer.Option(Path("downloads"), "--downloads"),
) -> None:
    """Repost eligible ads (delete + recreate)."""
    settings, creds = _bootstrap(config)
    with browser_session(settings) as (_, page):
        ensure_logged_in(page, creds)
        core.repost_ads(page, settings, downloads)


if __name__ == "__main__":
    app()
