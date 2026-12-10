from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from digest.config import Category, Feed, Settings
from digest.fetch import Entry
from digest.score import Candidate


def make_settings(root: Path | str = ".", window_days: int = 7) -> Settings:
    return Settings(
        root=Path(root),
        timezone="Asia/Shanghai",
        window_days=window_days,
        seen_retention_days=45,
        max_per_feed=2,
        categories=(
            Category("engineering", "硬核工程与业务构建", "架构", ("architecture", "scale")),
            Category("design", "系统设计与图解复刻", "原理", ("system design", "internals")),
            Category("management", "工程管理与团队交付", "管理", ("team", "leadership")),
            Category("product", "产品 Taste 与 Agent 前沿", "产品", ("agent", "product")),
        ),
        feeds=(
            Feed("Example", "https://example.com/feed", "engineering", 1.0),
        ),
        prompt="system prompt",
    )


def make_entry(
    title: str = "A production architecture story",
    url: str = "https://example.com/post",
    category: str = "engineering",
    summary: str = "A detailed production architecture story with concrete tradeoffs.",
    published: datetime | None = None,
    source: str = "Example",
    weight: float = 1.0,
) -> Entry:
    return Entry(
        title=title,
        url=url,
        source=source,
        category=category,
        published=published or datetime(2026, 12, 9, 6, 0, tzinfo=UTC),
        summary=summary,
        weight=weight,
    )


def make_candidate(
    index: int,
    entry: Entry | None = None,
    score: float = 10.0,
) -> Candidate:
    return Candidate(index=index, entry=entry or make_entry(), score=score)


def make_digest_item(
    category: str = "硬核工程与业务构建",
    category_id: str = "engineering",
    title_zh: str = "把单体拆成两百个服务之后",
    title_en: str = "After Splitting a Monolith into 200 Services",
    url: str = "https://example.com/a",
    source: str = "Example",
    insight: str = "先量化再拆分。团队按边界对齐。",
    value: str = "拆分前先量化依赖与故障域。",
    minutes: int = 12,
) -> dict:
    return {
        "category": category,
        "category_id": category_id,
        "title_zh": title_zh,
        "title_en": title_en,
        "source": source,
        "url": url,
        "published": "2026-12-09",
        "insight": insight,
        "value": value,
        "minutes": minutes,
    }


def make_digest(day: str = "2026-12-10", items: list[dict] | None = None) -> dict:
    return {
        "date": day,
        "generated_at": "2026-12-10T22:00:00+00:00",
        "model": "deepseek-chat",
        "candidate_count": 4,
        "items": items or [make_digest_item()],
    }
