"""Optional chat push: Feishu/Lark, Telegram, or a generic webhook."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import time
from typing import Any

import httpx

log = logging.getLogger(__name__)


def build_message(digest: dict[str, Any], markdown: str, site_url: str = "") -> str:
    header = f"每日四篇 · {digest['date']}\n\n"
    footer = ""
    if site_url:
        footer = f"\n\n历史归档：{site_url.rstrip('/')}/"
    return header + markdown.strip() + footer


def _feishu_envelope(payload: dict[str, Any]) -> dict[str, Any]:
    secret = os.environ.get("FEISHU_SECRET", "").strip()
    if secret:
        timestamp = str(int(time.time()))
        string_to_sign = f"{timestamp}\n{secret}"
        digest = hmac.new(
            string_to_sign.encode("utf-8"), digestmod=hashlib.sha256
        ).digest()
        payload["timestamp"] = timestamp
        payload["sign"] = base64.b64encode(digest).decode("utf-8")
    return payload


def _feishu_payload(text: str) -> dict:
    return _feishu_envelope({"msg_type": "text", "content": {"text": text}})


def _feishu_card_payload(digest: dict[str, Any], site_url: str = "") -> dict:
    elements: list[dict[str, Any]] = []
    for index, item in enumerate(digest["items"]):
        if index:
            elements.append({"tag": "hr"})
        title = f"**{item['category']}** ｜ {item['title_zh']}"
        if item.get("title_en"):
            title += f"（{item['title_en']}）"
        body = "\n".join(
            [
                title,
                f"**核心洞察**：{item['insight']}",
                f"**阅读价值**：{item['value']}",
                f"[阅读原文 →]({item['url']}) · 预计 {item['minutes']} 分钟",
            ]
        )
        elements.append({"tag": "div", "text": {"tag": "lark_md", "content": body}})

    if site_url:
        elements.append({"tag": "hr"})
        elements.append(
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "查看全部历史"},
                        "url": site_url.rstrip("/") + "/",
                        "type": "default",
                    }
                ],
            }
        )

    card = {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": "blue",
            "title": {"tag": "plain_text", "content": f"每日四篇 · {digest['date']}"},
        },
        "elements": elements,
    }
    return _feishu_envelope({"msg_type": "interactive", "card": card})


def _feishu_ok(data: dict) -> bool:
    code = data.get("code", data.get("StatusCode", 0))
    return code in (0, None)


def _post(
    url: str,
    payload: dict,
    *,
    provider: str,
    timeout: float = 15.0,
    check_code: bool = False,
) -> bool:
    try:
        with httpx.Client(timeout=timeout, trust_env=True) as client:
            response = client.post(url, json=payload)
            response.raise_for_status()
            if check_code:
                data = response.json()
                if not _feishu_ok(data):
                    code = data.get("code", data.get("StatusCode"))
                    log.warning(
                        "%s rejected message: code=%s",
                        provider,
                        code if isinstance(code, int) else "unknown",
                    )
                    return False
        return True
    except httpx.HTTPStatusError as exc:
        log.warning("%s notification failed: HTTP %d", provider, exc.response.status_code)
        return False
    except Exception as exc:  # noqa: BLE001 - notification must not break publishing
        # The URL in an exception can contain a webhook or bot token.
        log.warning("%s notification failed: %s", provider, type(exc).__name__)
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
        return _post(
            url, _feishu_card_payload(digest, site_url), provider="feishu", check_code=True
        )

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
            provider="telegram",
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
        return _post(url, payload, provider="generic")

    log.warning("unknown NOTIFY_TYPE; skipping notification")
    return False
