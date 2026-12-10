from __future__ import annotations

from digest import notify as notify_module
from digest.notify import build_message
from support import make_digest, make_digest_item


def test_resolve_kind_prefers_explicit_setting(monkeypatch):
    monkeypatch.setenv("NOTIFY_TYPE", "telegram")
    monkeypatch.setenv("FEISHU_WEBHOOK", "https://example.com/hook")
    assert notify_module._resolve_kind() == "telegram"


def test_resolve_kind_detects_feishu_webhook(monkeypatch):
    for name in ("NOTIFY_TYPE", "TELEGRAM_BOT_TOKEN", "NOTIFY_WEBHOOK"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FEISHU_WEBHOOK", "https://example.com/hook")
    assert notify_module._resolve_kind() == "feishu"


def test_resolve_kind_returns_none_without_configuration(monkeypatch):
    for name in (
        "NOTIFY_TYPE",
        "FEISHU_WEBHOOK",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "NOTIFY_WEBHOOK",
    ):
        monkeypatch.delenv(name, raising=False)
    assert notify_module._resolve_kind() == "none"


def test_build_message_contains_date_items_and_archive_link():
    digest = make_digest(items=[make_digest_item(url="https://example.com/a")])
    message = build_message(digest, "# body", site_url="https://example.com/reads/")
    assert "每日四篇 · 2026-12-10" in message
    assert "# body" in message
    assert "https://example.com/reads/" in message
