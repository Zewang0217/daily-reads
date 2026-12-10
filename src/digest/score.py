"""Heuristic pre-scoring and candidate selection before the LLM call."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from .config import Settings
from .fetch import Entry

# 版本更新、发布通告、营销口径：用户明确要求剔除。
_LOW_SIGNAL_RE = re.compile(
    r"(release notes|changelog|what'?s new|what is new|now available|now in beta|"
    r"public beta|generally available|funding round|series [a-e]\b|"
    r"version \d|v\d+\.\d+(\.\d+)?\b|"
    r"更新日志|版本发布|正式发布|重磅发布)",
    re.IGNORECASE,
)
_NON_ARTICLE_RE = re.compile(
    r"^(podcast|episode|newsletter|weekly|issue|ep\d+)\b|"
    r"\b(we'?re hiring|now hiring|webinar|meetup|aicon|conference|summit)\b|"
    r"(大会|峰会|报名|直播预告)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Candidate:
    index: int
    entry: Entry
    score: float


def is_low_signal(entry: Entry) -> bool:
    if _NON_ARTICLE_RE.search(entry.title):
        return True
    haystack = f"{entry.title} {entry.summary[:120]}"
    return bool(_LOW_SIGNAL_RE.search(haystack))


def score_entry(entry: Entry, keywords: tuple[str, ...], now: datetime) -> float:
    score = entry.weight * 10.0

    if entry.published is not None:
        age_days = max((now - entry.published).total_seconds() / 86400.0, 0.0)
        score += max(0.0, 6.0 - age_days) * 1.5
    else:
        score -= 2.0

    score += min(len(entry.summary) / 150.0, 4.0)

    haystack = f"{entry.title} {entry.summary}".lower()
    hits = sum(1 for keyword in keywords if keyword.lower() in haystack)
    score += min(hits, 4) * 1.5
    return score


def _within_window(entry: Entry, settings: Settings, now: datetime) -> bool:
    if entry.published is None:
        return True  # 部分 Atom 源无日期，交给模型按标题判断
    return entry.published >= now - timedelta(days=settings.window_days)


def select_candidates(
    entries: list[Entry],
    settings: Settings,
    now: datetime,
    seen: set[str],
    per_category: int | None = None,
) -> list[Candidate]:
    """Filter, dedupe, and cap per category. Returns candidates in category order."""
    pool = per_category or max(8, math.ceil(48 / len(settings.categories)))
    seen_titles: set[str] = set()
    by_category: dict[str, list[tuple[float, Entry]]] = {c.id: [] for c in settings.categories}

    for entry in entries:
        if entry.url in seen:
            continue
        if not _within_window(entry, settings, now):
            continue
        if is_low_signal(entry):
            continue

        title_key = re.sub(r"\W+", "", entry.title.lower())
        if not title_key or title_key in seen_titles:
            continue
        seen_titles.add(title_key)

        category = next((c for c in settings.categories if c.id == entry.category), None)
        if category is None:
            continue

        score = score_entry(entry, category.keywords, now)
        by_category[category.id].append((score, entry))

    selected: list[Candidate] = []
    index = 1
    for category in settings.categories:
        rows = sorted(
            by_category[category.id],
            key=lambda row: (row[0], row[1].published or now),
            reverse=True,
        )
        per_feed: dict[str, int] = {}
        limited: list[tuple[float, Entry]] = []
        for score, entry in rows:
            if per_feed.get(entry.source, 0) >= settings.max_per_feed:
                continue
            per_feed[entry.source] = per_feed.get(entry.source, 0) + 1
            limited.append((score, entry))
            if len(limited) >= pool:
                break
        for score, entry in limited:
            selected.append(Candidate(index=index, entry=entry, score=round(score, 2)))
            index += 1

    return selected


def category_counts(candidates: list[Candidate]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for candidate in candidates:
        counts[candidate.entry.category] = counts.get(candidate.entry.category, 0) + 1
    return counts
