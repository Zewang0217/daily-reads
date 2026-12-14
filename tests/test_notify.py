from __future__ import annotations

import base64
import hashlib
import hmac

import httpx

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


def test_feishu_payload_has_no_signature_without_secret(monkeypatch):
    monkeypatch.delenv("FEISHU_SECRET", raising=False)
    payload = notify_module._feishu_payload("hello")
    assert payload["msg_type"] == "text"
    assert payload["content"] == {"text": "hello"}
    assert "sign" not in payload


def test_feishu_payload_signs_with_secret(monkeypatch):
    monkeypatch.setenv("FEISHU_SECRET", "s3cret")
    payload = notify_module._feishu_payload("hello")
    string_to_sign = f"{payload['timestamp']}\ns3cret"
    expected = base64.b64encode(
        hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
    ).decode("utf-8")
    assert payload["sign"] == expected
    assert payload["content"] == {"text": "hello"}


def test_feishu_ok_accepts_both_success_shapes():
    assert notify_module._feishu_ok({"code": 0, "msg": "success"})
    assert notify_module._feishu_ok({"StatusCode": 0, "StatusMessage": "success"})
    assert notify_module._feishu_ok({})


def test_feishu_ok_rejects_error_code():
    assert not notify_module._feishu_ok({"code": 19021, "msg": "sign match fail"})
    assert not notify_module._feishu_ok({"StatusCode": 19021, "StatusMessage": "sign match fail"})


def test_feishu_card_payload_formats_items_and_links():
    digest = make_digest(
        items=[
            make_digest_item(),
            make_digest_item(title_zh="第二篇", title_en="", url="https://example.com/b"),
        ]
    )
    payload = notify_module._feishu_card_payload(
        digest, site_url="https://example.com/reads"
    )
    assert payload["msg_type"] == "interactive"
    card = payload["card"]
    assert card["header"]["title"]["content"] == "每日四篇 · 2026-12-10"
    body = str(card["elements"])
    assert "硬核工程与业务构建" in body
    assert "把单体拆成两百个服务之后" in body
    assert "https://example.com/a" in body
    assert "第二篇" in body
    assert "查看全部历史" in body
    assert card["elements"][0]["text"]["tag"] == "lark_md"


def test_notification_http_failure_does_not_log_webhook_url(monkeypatch, caplog):
    secret = "sensitive-token-for-testing"
    url = f"https://example.invalid/hook/{secret}"

    def handler(request):
        assert request.url.path.endswith(secret)
        return httpx.Response(403, request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(notify_module.httpx, "Client", lambda **kwargs: client)
    assert not notify_module._post(url, {}, provider="generic")
    assert "generic notification failed: HTTP 403" in caplog.text
    assert secret not in caplog.text


def test_feishu_rejection_does_not_log_response_message(monkeypatch, caplog):
    secret = "sensitive-provider-response"

    def handler(request):
        return httpx.Response(200, json={"code": 19021, "msg": secret}, request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(notify_module.httpx, "Client", lambda **kwargs: client)
    assert not notify_module._post(
        "https://example.invalid/hook", {}, provider="feishu", check_code=True
    )
    assert "feishu rejected message: code=19021" in caplog.text
    assert secret not in caplog.text
