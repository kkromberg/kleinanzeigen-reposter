from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field


class Ad(BaseModel):
    """A single kleinanzeigen ad as scraped from the user's "Meine Anzeigen" page."""

    ad_id: str
    title: str
    url: str
    price: str | None = None
    description: str = ""
    category_path: list[str] = Field(default_factory=list)
    location: str | None = None
    posted_at: datetime | None = None
    image_paths: list[Path] = Field(default_factory=list)

    def age_days(self) -> int | None:
        if self.posted_at is None:
            return None
        return (datetime.now() - self.posted_at).days
