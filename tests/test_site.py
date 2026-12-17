from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime

from digest.config import Feed
from digest.fetch import normalize_url, parse_feed
from digest.site import build_site
from support import make_digest, make_digest_item, make_settings

RSS = b"""<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>Example</title>
<item>
  <title>Hello &amp; World</title>
  <link>https://Example.com/post/?utm_source=rss&amp;utm_medium=feed&amp;id=3</link>
  <pubDate>Tue, 09 Dec 2026 06:00:00 GMT</pubDate>
  <description>&lt;p&gt;Body &lt;b&gt;text&lt;/b&gt; here.&lt;/p&gt;</description>
</item>
</channel></rss>
"""

NOW = datetime(2026, 12, 10, 22, 0, tzinfo=UTC)
FEED = Feed("Example", "https://example.com/feed", "engineering", 1.0)


def test_normalize_url_drops_tracking_and_trailing_slash():
    assert normalize_url("https://Example.com/post/?utm_source=rss&id=3#top") == (
        "https://example.com/post?id=3"
    )


def test_parse_feed_extracts_clean_entry():
    entries = parse_feed(FEED, RSS, NOW)
    assert len(entries) == 1
    entry = entries[0]
    assert entry.title == "Hello & World"
    assert entry.url == "https://example.com/post?id=3"
    assert entry.summary == "Body text here."
    assert entry.published == datetime(2026, 12, 9, 6, 0, tzinfo=UTC)


def test_parse_feed_drops_entries_without_http_link():
    payload = b"""<rss version="2.0"><channel><item><title>No link</title></item></channel></rss>"""
    assert parse_feed(FEED, payload, NOW) == []


def test_build_site_lists_every_digest_and_escapes_html(tmp_path):
    settings = make_settings()
    digests = [
        {**make_digest("2026-12-10"), "generated_at": "2026-12-10T07:13:00+00:00"},
        make_digest(
            "2026-12-09",
            [
                make_digest_item(
                    title_zh="昨天的文章 <script>alert(1)</script>",
                    title_en="Yesterday",
                    url="https://example.com/b",
                )
            ],
        ),
    ]
    digests[1].pop("generated_at", None)
    build_site(digests, settings, tmp_path, site_url="https://example.com/reads")

    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'id="2026-12-10"' in html
    assert 'id="2026-12-09"' in html
    assert "昨天的文章 &lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>alert(1)</script>" not in html
    assert "硬核工程与业务构建" in html
    assert "每日北京时间 14:00 计划生成" in html
    assert "2026-12-10" in html
    assert (tmp_path / "assets" / "style.css").exists()
    assert (tmp_path / ".nojekyll").exists()

    feed = ET.parse(tmp_path / "feed.xml").getroot()
    items = feed.findall("./channel/item")
    assert len(items) == 2
    assert items[0].findtext("link") == "https://example.com/a"
    assert items[0].findtext("category") == "硬核工程与业务构建"
    assert items[0].findtext("pubDate") == "Thu, 10 Dec 2026 15:13:00 +0800"
    assert items[1].findtext("pubDate") == "Wed, 09 Dec 2026 14:00:00 +0800"


def test_build_site_empty_state(tmp_path):
    build_site([], make_settings(), tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "还没有生成记录" in html
    assert ET.parse(tmp_path / "feed.xml").getroot().findall("./channel/item") == []
