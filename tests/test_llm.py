from __future__ import annotations

from datetime import date

import pytest

from digest.llm import SelectionError, build_digest, parse_json_response
from support import make_candidate, make_entry, make_settings

DAY = date(2026, 12, 10)
CATEGORY_IDS = ["engineering", "design", "management", "product"]


def _candidates():
    return [
        make_candidate(
            index + 1,
            make_entry(
                title=f"Article {category}",
                url=f"https://example.com/{category}",
                category=category,
                summary="A detailed production story with concrete architecture tradeoffs.",
            ),
        )
        for index, category in enumerate(CATEGORY_IDS)
    ]


def _pick(index: int, category: str, **overrides):
    pick = {
        "index": index,
        "category": category,
        "title_zh": f"中文标题 {index}",
        "title_en": f"Article {category}",
        "insight": "第一句结论。第二句取舍。",
        "value": "对高可用系统的具体启发。",
        "minutes": 12,
    }
    pick.update(overrides)
    return pick


def test_parse_json_response_strips_code_fences():
    raw = parse_json_response('```json\n{"picks": []}\n```')
    assert raw == {"picks": []}


def test_parse_json_response_finds_object_in_prose():
    raw = parse_json_response('好的：\n{"picks": []}\n以上。')
    assert raw == {"picks": []}


def test_parse_json_response_rejects_non_json():
    with pytest.raises(SelectionError):
        parse_json_response("no json here")


def test_build_digest_maps_indices_and_sorts_categories():
    raw = {"picks": [_pick(index + 1, category) for index, category in enumerate(CATEGORY_IDS)]}
    digest = build_digest(make_settings(), _candidates(), raw, DAY, "deepseek-chat")

    assert digest["date"] == "2026-12-10"
    assert digest["model"] == "deepseek-chat"
    assert [item["category_id"] for item in digest["items"]] == CATEGORY_IDS
    assert digest["items"][0]["url"] == "https://example.com/engineering"
    assert digest["items"][0]["category"] == "硬核工程与业务构建"


def test_build_digest_clamps_minutes_and_falls_back_to_source_title():
    raw = {
        "picks": [
            _pick(1, "engineering", minutes=99, title_zh=""),
            _pick(2, "design", minutes=1),
            _pick(3, "management"),
            _pick(4, "product"),
        ]
    }
    digest = build_digest(make_settings(), _candidates(), raw, DAY, "deepseek-chat")
    by_category = {item["category_id"]: item for item in digest["items"]}
    assert by_category["engineering"]["minutes"] == 40
    assert by_category["design"]["minutes"] == 5
    assert by_category["engineering"]["title_zh"] == "Article engineering"
    assert by_category["engineering"]["title_en"] == "Article engineering"


def test_build_digest_rejects_three_picks():
    raw = {"picks": [_pick(1, "engineering"), _pick(2, "design"), _pick(3, "management")]}
    with pytest.raises(SelectionError, match="exactly 4"):
        build_digest(make_settings(), _candidates(), raw, DAY, "deepseek-chat")


def test_build_digest_rejects_duplicate_category():
    raw = {
        "picks": [
            _pick(1, "engineering"),
            _pick(2, "engineering"),
            _pick(3, "management"),
            _pick(4, "product"),
        ]
    }
    with pytest.raises(SelectionError, match="duplicate category"):
        build_digest(make_settings(), _candidates(), raw, DAY, "deepseek-chat")


def test_build_digest_rejects_unknown_index():
    raw = {
        "picks": [
            _pick(1, "engineering"),
            _pick(2, "design"),
            _pick(3, "management"),
            _pick(99, "product"),
        ]
    }
    with pytest.raises(SelectionError, match="unknown candidate index"):
        build_digest(make_settings(), _candidates(), raw, DAY, "deepseek-chat")


def test_build_digest_rejects_duplicate_index():
    raw = {
        "picks": [
            _pick(1, "engineering"),
            _pick(1, "design"),
            _pick(3, "management"),
            _pick(4, "product"),
        ]
    }
    with pytest.raises(SelectionError, match="duplicate candidate index"):
        build_digest(make_settings(), _candidates(), raw, DAY, "deepseek-chat")


def test_build_digest_rejects_empty_insight():
    raw = {
        "picks": [
            _pick(index + 1, category, insight="短")
            for index, category in enumerate(CATEGORY_IDS)
        ]
    }
    with pytest.raises(SelectionError, match="insight too short"):
        build_digest(make_settings(), _candidates(), raw, DAY, "deepseek-chat")
