from __future__ import annotations

from datetime import UTC, datetime, timedelta

from digest.score import category_counts, select_candidates
from support import make_entry, make_settings

NOW = datetime(2026, 12, 10, 22, 0, tzinfo=UTC)


def test_filters_seen_release_notes_and_stale_entries():
    settings = make_settings()
    entries = [
        make_entry(title="Good architecture writeup", url="https://example.com/good"),
        make_entry(title="Seen before", url="https://example.com/seen"),
        make_entry(title="Release Notes v2.4.0", url="https://example.com/release"),
        make_entry(
            title="Old but still listed",
            url="https://example.com/old",
            published=NOW - timedelta(days=30),
        ),
    ]
    candidates = select_candidates(entries, settings, NOW, {"https://example.com/seen"})
    urls = [candidate.entry.url for candidate in candidates]
    assert urls == ["https://example.com/good"]


def test_dedupes_same_title_from_different_urls():
    settings = make_settings()
    entries = [
        make_entry(title="Same Headline", url="https://example.com/a"),
        make_entry(title="Same Headline!", url="https://example.com/b"),
    ]
    candidates = select_candidates(entries, settings, NOW, set())
    assert len(candidates) == 1


def test_caps_candidates_per_category():
    settings = make_settings()
    entries = [
        make_entry(
            title=f"Post {index}",
            url=f"https://example.com/{index}",
            source=f"Source {index}",
        )
        for index in range(20)
    ]
    candidates = select_candidates(entries, settings, NOW, set(), per_category=3)
    assert len(candidates) == 3
    assert [candidate.index for candidate in candidates] == [1, 2, 3]


def test_caps_entries_per_feed_to_keep_pool_diverse():
    settings = make_settings()
    entries = [
        make_entry(title=f"Same source {index}", url=f"https://example.com/s{index}")
        for index in range(5)
    ] + [
        make_entry(title="Other source", url="https://example.com/other", source="Other")
    ]
    candidates = select_candidates(entries, settings, NOW, set(), per_category=10)
    sources = [candidate.entry.source for candidate in candidates]
    assert sources.count("Example") == 2
    assert "Other" in sources


def test_scores_newer_and_relevant_articles_higher():
    settings = make_settings()
    older = make_entry(
        title="Generic update",
        url="https://example.com/older",
        summary="Short note.",
        published=NOW - timedelta(days=5),
    )
    newer = make_entry(
        title="Architecture scale migration",
        url="https://example.com/newer",
        summary="How we migrated a distributed architecture and cut latency in production.",
        published=NOW - timedelta(hours=2),
    )
    candidates = select_candidates([older, newer], settings, NOW, set())
    assert candidates[0].entry.url == "https://example.com/newer"


def test_counts_by_category():
    settings = make_settings()
    entries = [
        make_entry(url="https://example.com/1", category="engineering"),
        make_entry(title="Design piece", url="https://example.com/2", category="design"),
    ]
    candidates = select_candidates(entries, settings, NOW, set())
    assert category_counts(candidates) == {"engineering": 1, "design": 1}
