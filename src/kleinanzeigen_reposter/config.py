from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class Settings(BaseModel):
    min_age_days: int = 7
    max_per_run: int = 5
    delay_between_actions: float = 3.0
    dry_run: bool = True
    headless: bool = False
    user_data_dir: Path = Path(".browser-profile")
    title_filters: list[str] = Field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> "Settings":
        if not path.exists():
            return cls()
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls.model_validate(data)


class Credentials(BaseModel):
    username: str
    password: str

    @classmethod
    def from_env(cls) -> "Credentials":
        import os

        username = os.getenv("KLEINANZEIGEN_USERNAME")
        password = os.getenv("KLEINANZEIGEN_PASSWORD")
        if not username or not password:
            raise RuntimeError(
                "KLEINANZEIGEN_USERNAME and KLEINANZEIGEN_PASSWORD must be set "
                "(e.g. in a .env file)."
            )
        return cls(username=username, password=password)
