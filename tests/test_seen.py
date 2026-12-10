from __future__ import annotations

from datetime import date

from digest.seen import load_seen, prune_seen, save_seen


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "seen.json"
    save_seen(path, {"https://example.com/a": "2026-12-10"})
    assert load_seen(path) == {"https://example.com/a": "2026-12-10"}


def test_load_seen_tolerates_corrupt_file(tmp_path):
    path = tmp_path / "seen.json"
    path.write_text("{not json", encoding="utf-8")
    assert load_seen(path) == {}


def test_prune_seen_drops_old_and_invalid_dates():
    seen = {
        "https://example.com/fresh": "2026-12-10",
        "https://example.com/edge": "2026-11-01",
        "https://example.com/old": "2026-09-01",
        "https://example.com/broken": "not-a-date",
    }
    pruned = prune_seen(seen, date(2026, 12, 10), retention_days=45)
    assert pruned == {
        "https://example.com/fresh": "2026-12-10",
        "https://example.com/edge": "2026-11-01",
    }
