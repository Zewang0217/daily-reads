from __future__ import annotations

import json
from datetime import timedelta

from digest import main
from digest.llm import build_digest
from support import make_digest, make_entry, make_settings


def _entries(settings, now, design_age):
    return [
        make_entry(
            title=f"Article {category.id}",
            url=f"https://example.com/{category.id}",
            category=category.id,
            published=now - timedelta(days=design_age if category.id == "design" else 1),
        )
        for category in settings.categories
    ]


def test_main_publishes_four_categories_when_one_needs_fallback(tmp_path, monkeypatch):
    settings = make_settings(tmp_path)
    monkeypatch.setattr(main, "load_settings", lambda root: settings)
    monkeypatch.setattr(main, "fetch_all", lambda settings, now: _entries(settings, now, 10))

    def select(settings, candidates, day):
        picks = [
            {
                "index": candidate.index,
                "category": candidate.entry.category,
                "title_zh": candidate.entry.title,
                "title_en": candidate.entry.title,
                "insight": "具体结论。具体取舍。",
                "value": "阅读价值。",
                "minutes": 10,
            }
            for candidate in candidates
        ]
        return build_digest(settings, candidates, {"picks": picks}, day, "test")

    monkeypatch.setattr(main, "select_digest", select)
    assert main.main(["--root", str(tmp_path), "--date", "2026-12-11", "--no-notify"]) == 0
    digest = json.loads((settings.digest_dir / "2026-12-11.json").read_text())
    assert [item["category_id"] for item in digest["items"]] == [
        category.id for category in settings.categories
    ]
    assert len(set(item["url"] for item in digest["items"])) == 4
    assert (settings.docs_dir / "feed.xml").exists()


def test_main_keeps_previous_digest_when_fallback_is_empty(tmp_path, monkeypatch):
    settings = make_settings(tmp_path)
    settings.digest_dir.mkdir(parents=True)
    settings.docs_dir.mkdir()
    old_digest = settings.digest_dir / "2026-12-10.json"
    previous = json.dumps(make_digest("2026-12-10"))
    old_digest.write_text(previous)
    feed = settings.docs_dir / "feed.xml"
    feed.write_text("previous feed")
    monkeypatch.setattr(main, "load_settings", lambda root: settings)
    monkeypatch.setattr(main, "fetch_all", lambda settings, now: _entries(settings, now, 15))

    def must_not_call(*args):
        raise AssertionError("LLM must not be called when a category is empty")

    monkeypatch.setattr(main, "select_digest", must_not_call)
    assert main.main(["--root", str(tmp_path), "--date", "2026-12-11", "--no-notify"]) == 1
    assert old_digest.read_text() == previous
    assert feed.read_text() == "previous feed"
    assert not (settings.digest_dir / "2026-12-11.json").exists()
