"""Static site generation: index, per-day history, RSS feed."""

from __future__ import annotations

import json
import logging
import shutil
from datetime import UTC, datetime
from datetime import date as Date
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import Settings

log = logging.getLogger(__name__)

WEEKDAYS = "一二三四五六日"
TEMPLATE_DIR = Path(__file__).parent / "templates"
FEED_ITEM_LIMIT = 60
BEIJING = ZoneInfo("Asia/Shanghai")


def load_digests(digest_dir: Path) -> list[dict[str, Any]]:
    digests: list[dict[str, Any]] = []
    for path in sorted(digest_dir.glob("*.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("skip unreadable digest %s: %s", path.name, exc)
            continue
        if not isinstance(data, dict) or not data.get("date") or not data.get("items"):
            log.warning("skip malformed digest %s", path.name)
            continue
        digests.append(data)
    digests.sort(key=lambda item: item["date"], reverse=True)
    return digests


def _environment() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(["html", "htm", "xml", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )


def _decorate(digests: list[dict[str, Any]]) -> list[dict[str, Any]]:
    days: list[dict[str, Any]] = []
    for digest in digests:
        parsed = Date.fromisoformat(digest["date"])
        days.append(
            {
                "date": digest["date"],
                "weekday": f"周{WEEKDAYS[parsed.weekday()]}",
                "generated_at": digest.get("generated_at"),
                "items": digest["items"],
            }
        )
    return days


def _feed_items(days: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for day in days:
        stamp = datetime.fromisoformat(day["date"]).replace(hour=14, tzinfo=BEIJING)
        if generated_at := day.get("generated_at"):
            try:
                generated = datetime.fromisoformat(generated_at)
                if generated.tzinfo is not None:
                    local = generated.astimezone(BEIJING)
                    # A backfilled issue still belongs to its original edition date.
                    if local.date() == stamp.date():
                        stamp = local
            except (TypeError, ValueError):
                pass
        for item in day["items"]:
            items.append({**item, "pub_date": format_datetime(stamp)})
    return items[:FEED_ITEM_LIMIT]


def build_site(
    digests: list[dict[str, Any]],
    settings: Settings,
    docs_dir: Path,
    site_url: str = "",
) -> Path:
    days = _decorate(digests)
    docs_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = docs_dir / "assets"
    assets_dir.mkdir(exist_ok=True)
    shutil.copyfile(TEMPLATE_DIR / "static" / "style.css", assets_dir / "style.css")

    env = _environment()
    site_url = site_url.rstrip("/")

    index_html = env.get_template("index.html.j2").render(
        days=days,
        categories=settings.categories,
        total_days=len(days),
        total_items=sum(len(day["items"]) for day in days),
        site_url=site_url,
    )
    (docs_dir / "index.html").write_text(index_html, encoding="utf-8")

    feed_xml = env.get_template("feed.xml.j2").render(
        items=_feed_items(days),
        site_url=site_url,
        build_date=format_datetime(datetime.now(UTC)),
    )
    (docs_dir / "feed.xml").write_text(feed_xml, encoding="utf-8")
    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")

    log.info("site rebuilt: %d day(s), %d item(s)", len(days), sum(len(d["items"]) for d in days))
    return docs_dir / "index.html"
