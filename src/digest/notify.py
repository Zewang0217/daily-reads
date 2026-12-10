"""Optional chat push: Feishu/Lark, Telegram, or a generic webhook."""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

log = logging.getLogger(__name__)


def build_message(digest: dict[str, Any], markdown: str, site_url: str = "") -> str:
    header = f"每日四篇 · {digest['date']}\n\n"
    footer = ""
    if site_url:
        footer = f"\n\n历史归档：{site_url.rstrip('/')}/"
    return header + markdown.strip() + footer


def _post(url: str, payload: dict, timeout: float = 15.0) -> bool:
    try:
        with httpx.Client(timeout=timeout, trust_env=True) as client:
            response = client.post(url, json=payload)
            response.raise_for_status()
        return True
    except Exception as exc:  # noqa: BLE001 - notification must not break publishing
        log.warning("notification failed: %s", exc)
        return False


def _resolve_kind() -> str:
    kind = os.environ.get("NOTIFY_TYPE", "").strip().lower()
    if kind:
        return kind
    if os.environ.get("FEISHU_WEBHOOK", "").strip():
        return "feishu"
    if os.environ.get("TELEGRAM_BOT_TOKEN", "").strip():
        return "telegram"
    if os.environ.get("NOTIFY_WEBHOOK", "").strip():
        return "generic"
    return "none"


def notify(digest: dict[str, Any], markdown: str, site_url: str = "") -> bool:
    kind = _resolve_kind()
    if kind in {"", "none", "off"}:
        log.info("no push channel configured; skipping")
        return False

    text = build_message(digest, markdown, site_url)

    if kind in {"feishu", "lark"}:
        url = os.environ.get("FEISHU_WEBHOOK", "").strip()
        if not url:
            log.warning("FEISHU_WEBHOOK is not set")
            return False
        return _post(url, {"msg_type": "text", "content": {"text": text}})

    if kind == "telegram":
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        if not token or not chat_id:
            log.warning("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID are not set")
            return False
        html = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return _post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            {"chat_id": chat_id, "text": html, "parse_mode": "HTML"},
        )

    if kind == "generic":
        url = os.environ.get("NOTIFY_WEBHOOK", "").strip()
        if not url:
            log.warning("NOTIFY_WEBHOOK is not set")
            return False
        payload = {
            "date": digest["date"],
            "markdown": markdown,
            "site_url": site_url,
            "items": [
                {"title": item["title_zh"], "url": item["url"], "category": item["category"]}
                for item in digest["items"]
            ],
        }
        return _post(url, payload)

    log.warning("unknown NOTIFY_TYPE: %s", kind)
    return False
