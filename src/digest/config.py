"""Configuration loading: feeds, categories, prompt, paths."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml


@dataclass(frozen=True)
class Category:
    id: str
    name: str
    hint: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Feed:
    name: str
    url: str
    category: str
    weight: float = 1.0


@dataclass(frozen=True)
class Settings:
    root: Path
    timezone: str
    window_days: int
    seen_retention_days: int
    max_per_feed: int
    categories: tuple[Category, ...]
    feeds: tuple[Feed, ...]
    prompt: str

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def digest_dir(self) -> Path:
        return self.data_dir / "digests"

    @property
    def markdown_dir(self) -> Path:
        return self.root / "digests"

    @property
    def docs_dir(self) -> Path:
        return self.root / "docs"

    def category(self, category_id: str) -> Category:
        for category in self.categories:
            if category.id == category_id:
                return category
        raise KeyError(category_id)


def find_root(explicit: str | None = None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    cwd = Path.cwd()
    if (cwd / "config" / "feeds.yaml").exists():
        return cwd
    packaged = Path(__file__).resolve().parents[2]
    if (packaged / "config" / "feeds.yaml").exists():
        return packaged
    raise FileNotFoundError("config/feeds.yaml not found from cwd; pass --root")


def load_settings(root: Path) -> Settings:
    config_path = root / "config" / "feeds.yaml"
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    categories = tuple(
        Category(
            id=str(item["id"]),
            name=str(item["name"]),
            hint=str(item.get("hint", "")),
            keywords=tuple(str(word) for word in item.get("keywords", [])),
        )
        for item in raw.get("categories", [])
    )
    if len(categories) != 4:
        raise ValueError(f"expected 4 categories, got {len(categories)}")

    category_ids = {category.id for category in categories}
    feeds = tuple(
        Feed(
            name=str(item["name"]),
            url=str(item["url"]),
            category=str(item["category"]),
            weight=float(item.get("weight", 1.0)),
        )
        for item in raw.get("feeds", [])
    )
    unknown = sorted({feed.category for feed in feeds} - category_ids)
    if unknown:
        raise ValueError(f"feeds reference unknown categories: {unknown}")
    if not feeds:
        raise ValueError("no feeds configured")

    prompt = (root / "config" / "prompt.md").read_text(encoding="utf-8")

    return Settings(
        root=root,
        timezone=str(raw.get("timezone", "Asia/Shanghai")),
        window_days=int(raw.get("window_days", 7)),
        seen_retention_days=int(raw.get("seen_retention_days", 45)),
        max_per_feed=int(raw.get("max_per_feed", 3)),
        categories=categories,
        feeds=feeds,
        prompt=prompt,
    )
