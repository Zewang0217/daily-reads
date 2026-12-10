"""DeepSeek selection: prompt construction, API call, strict validation."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import UTC, datetime
from datetime import date as Date
from typing import Any

import httpx

from .config import Settings
from .score import Candidate

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_FENCE_RE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$")


class SelectionError(RuntimeError):
    """The model output was unusable (bad JSON, unknown index, wrong categories)."""


def build_user_prompt(settings: Settings, candidates: list[Candidate], day: Date) -> str:
    lines = [f"日期：{day.isoformat()}", ""]
    for category in settings.categories:
        rows = [c for c in candidates if c.entry.category == category.id]
        lines.append(f"## {category.id} | {category.name}")
        lines.append(f"偏好：{category.hint}")
        if not rows:
            lines.append("（今日无候选）")
        for candidate in rows:
            entry = candidate.entry
            published = entry.published.date().isoformat() if entry.published else "日期未知"
            lines.append(
                f"[{candidate.index}] {entry.title} — {entry.source} — {published}"
            )
            if entry.summary:
                lines.append(f"摘要：{entry.summary[:420]}")
            lines.append("")
        lines.append("")
    return "\n".join(lines).strip()


def build_messages(settings: Settings, candidates: list[Candidate], day: Date) -> list[dict]:
    return [
        {"role": "system", "content": settings.prompt.strip()},
        {"role": "user", "content": build_user_prompt(settings, candidates, day)},
    ]


def call_deepseek(settings: Settings, messages: list[dict], timeout: float = 180.0) -> str:
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise SelectionError("DEEPSEEK_API_KEY is not set")

    base_url = os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    model = os.environ.get("DEEPSEEK_MODEL", DEFAULT_MODEL)
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": 2000,
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    last_error: Exception | None = None
    with httpx.Client(timeout=timeout, trust_env=True) as client:
        for attempt in range(3):
            try:
                response = client.post(
                    f"{base_url}/chat/completions", json=payload, headers=headers
                )
                if response.status_code in {429, 500, 502, 503, 504}:
                    raise httpx.HTTPStatusError(
                        f"transient status {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"] or ""
            except (httpx.TransportError, httpx.HTTPStatusError, KeyError, IndexError) as exc:
                last_error = exc
                log.warning("deepseek attempt %d failed: %s", attempt + 1, exc)
                time.sleep(2.0 * (attempt + 1))
    raise SelectionError(f"deepseek request failed: {last_error}")


def parse_json_response(text: str) -> dict[str, Any]:
    cleaned = _FENCE_RE.sub("", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise SelectionError("no JSON object in model output")
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise SelectionError(f"invalid JSON from model: {exc}") from exc


def _as_index(value: Any) -> int:
    if isinstance(value, bool):
        raise SelectionError("index must be an integer")
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip().strip("[]"))
    except (TypeError, ValueError) as exc:
        raise SelectionError(f"index is not an integer: {value!r}") from exc


def _clean_text(value: Any, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:limit]


def build_digest(
    settings: Settings,
    candidates: list[Candidate],
    raw: dict[str, Any],
    day: Date,
    model: str,
) -> dict[str, Any]:
    category_ids = [category.id for category in settings.categories]
    picks = raw.get("picks")
    if not isinstance(picks, list) or len(picks) != 4:
        raise SelectionError(f"expected exactly 4 picks, got {picks!r}")

    by_index = {candidate.index: candidate for candidate in candidates}
    used_indices: set[int] = set()
    used_categories: set[str] = set()
    items: list[dict[str, Any]] = []

    for pick in picks:
        if not isinstance(pick, dict):
            raise SelectionError(f"pick is not an object: {pick!r}")
        index = _as_index(pick.get("index"))
        candidate = by_index.get(index)
        if candidate is None:
            raise SelectionError(f"unknown candidate index: {index}")
        if index in used_indices:
            raise SelectionError(f"duplicate candidate index: {index}")
        used_indices.add(index)

        category_id = str(pick.get("category", "")).strip()
        if category_id not in category_ids:
            raise SelectionError(f"invalid category id: {category_id!r}")
        if category_id in used_categories:
            raise SelectionError(f"duplicate category: {category_id}")
        used_categories.add(category_id)

        entry = candidate.entry
        title_zh = _clean_text(pick.get("title_zh"), 200) or entry.title
        title_en = _clean_text(pick.get("title_en"), 200)
        if not title_en and not _CJK_RE.search(entry.title):
            title_en = entry.title
        insight = _clean_text(pick.get("insight"), 400)
        value = _clean_text(pick.get("value"), 200)
        if len(insight) < 10:
            raise SelectionError(f"insight too short for {entry.title!r}")
        if len(value) < 5:
            raise SelectionError(f"value too short for {entry.title!r}")

        try:
            minutes = int(pick.get("minutes", 10))
        except (TypeError, ValueError) as exc:
            raise SelectionError(f"minutes is not an integer: {pick.get('minutes')!r}") from exc
        minutes = max(5, min(40, minutes))

        items.append(
            {
                "category": settings.category(category_id).name,
                "category_id": category_id,
                "title_zh": title_zh,
                "title_en": title_en,
                "source": entry.source,
                "url": entry.url,
                "published": entry.published.date().isoformat() if entry.published else None,
                "insight": insight,
                "value": value,
                "minutes": minutes,
            }
        )

    missing = set(category_ids) - used_categories
    if missing:
        raise SelectionError(f"missing categories: {sorted(missing)}")

    order = {category_id: position for position, category_id in enumerate(category_ids)}
    items.sort(key=lambda item: order[item["category_id"]])

    return {
        "date": day.isoformat(),
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": model,
        "candidate_count": len(candidates),
        "items": items,
    }


def select_digest(settings: Settings, candidates: list[Candidate], day: Date) -> dict[str, Any]:
    model = os.environ.get("DEEPSEEK_MODEL", DEFAULT_MODEL)
    messages = build_messages(settings, candidates, day)
    last_error: Exception | None = None

    for attempt in range(2):
        content = call_deepseek(settings, messages)
        try:
            raw = parse_json_response(content)
            return build_digest(settings, candidates, raw, day, model)
        except SelectionError as exc:
            last_error = exc
            log.warning("selection validation failed (attempt %d): %s", attempt + 1, exc)
            messages = [
                *messages,
                {"role": "assistant", "content": content},
                {
                    "role": "user",
                    "content": (
                        f"上一次输出不合规：{exc}。"
                        "请严格按 JSON 格式重新输出，四个类别各一篇，索引必须来自候选池。"
                    ),
                },
            ]

    raise SelectionError(f"model failed to produce a valid digest: {last_error}")
