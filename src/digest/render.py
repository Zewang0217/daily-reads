"""Markdown rendering for the daily digest (the format pushed to chat)."""

from __future__ import annotations

from typing import Any


def _title(item: dict[str, Any]) -> str:
    title_en = (item.get("title_en") or "").strip()
    if title_en and title_en != item["title_zh"]:
        return f"{item['title_zh']}（{title_en}）"
    return str(item["title_zh"])


def render_markdown(digest: dict[str, Any]) -> str:
    lines: list[str] = []
    for item in digest["items"]:
        lines.append(f"### {item['category']} | {_title(item)}")
        lines.append(f"- **核心洞察**：{item['insight']}")
        lines.append(f"- **阅读价值**：{item['value']}")
        lines.append(
            f"- **预计耗时**：{item['minutes']} 分钟 | [阅读原文]({item['url']})"
        )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
