"""Seen-URL store so the same article is not recommended twice."""

from __future__ import annotations

import json
from datetime import date as Date
from datetime import timedelta
from pathlib import Path


def load_seen(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(url): str(day) for url, day in data.items()}


def prune_seen(seen: dict[str, str], today: Date, retention_days: int) -> dict[str, str]:
    cutoff = today - timedelta(days=retention_days)
    kept: dict[str, str] = {}
    for url, day_text in seen.items():
        try:
            day = Date.fromisoformat(day_text)
        except ValueError:
            continue
        if day >= cutoff:
            kept[url] = day_text
    return kept


def save_seen(path: Path, seen: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(dict(sorted(seen.items())), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
