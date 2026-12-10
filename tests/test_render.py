from __future__ import annotations

from digest.render import render_markdown
from support import make_digest, make_digest_item


def test_render_markdown_matches_requested_format():
    digest = make_digest(items=[make_digest_item()])
    expected = (
        "### 硬核工程与业务构建 | 把单体拆成两百个服务之后"
        "（After Splitting a Monolith into 200 Services）\n"
        "- **核心洞察**：先量化再拆分。团队按边界对齐。\n"
        "- **阅读价值**：拆分前先量化依赖与故障域。\n"
        "- **预计耗时**：12 分钟 | [阅读原文](https://example.com/a)\n"
    )
    assert render_markdown(digest) == expected


def test_render_markdown_omits_empty_english_title():
    digest = make_digest(items=[make_digest_item(title_en="")])
    markdown = render_markdown(digest)
    assert markdown.startswith("### 硬核工程与业务构建 | 把单体拆成两百个服务之后\n")


def test_render_markdown_keeps_four_sections_separated_by_blank_line():
    digest = make_digest(
        items=[
            make_digest_item(title_zh="一", title_en="One", url="https://example.com/1"),
            make_digest_item(title_zh="二", title_en="Two", url="https://example.com/2"),
        ]
    )
    markdown = render_markdown(digest)
    assert "\n\n### " in markdown
    assert markdown.count("### ") == 2
