"""RSS/Atom fetching and normalization."""

from __future__ import annotations

import concurrent.futures
import html
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
import httpx

from .config import Feed, Settings

log = logging.getLogger(__name__)

USER_AGENT = "daily-reads/1.0 (+https://github.com/Zewang0217/daily-reads)"
ACCEPT = "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8"
TRACKING_QUERY_PREFIXES = ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid")

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_SUMMARY_LIMIT = 700


@dataclass(frozen=True)
class Entry:
    title: str
    url: str
    source: str
    category: str
    published: datetime | None
    summary: str
    weight: float


def clean_html(value: str, limit: int = _SUMMARY_LIMIT) -> str:
    text = _TAG_RE.sub(" ", value or "")
    text = html.unescape(text)
    text = _WS_RE.sub(" ", text).strip()
    return text[:limit]


def normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith(TRACKING_QUERY_PREFIXES)
    ]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query), ""))


def _entry_datetime(entry: dict, now: datetime) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    try:
        value = datetime(*parsed[:6], tzinfo=UTC)
    except (TypeError, ValueError):
        return None
    if value > now + timedelta(hours=6):
        return now
    return value


def _entry_summary(entry: dict) -> str:
    summary = entry.get("summary") or ""
    if not summary:
        contents = entry.get("content") or []
        if contents:
            summary = contents[0].get("value", "")
    return clean_html(summary)


def parse_feed(feed: Feed, payload: bytes, now: datetime) -> list[Entry]:
    parsed = feedparser.parse(payload)
    if parsed.bozo and not parsed.entries:
        log.warning("feed unparsable: %s (%s)", feed.name, parsed.get("bozo_exception"))
        return []

    entries: list[Entry] = []
    for raw in parsed.entries:
        title = clean_html(raw.get("title", ""), 300)
        link = (raw.get("link") or "").strip()
        if not title or not link.startswith("http"):
            continue
        entries.append(
            Entry(
                title=title,
                url=normalize_url(link),
                source=feed.name,
                category=feed.category,
                published=_entry_datetime(raw, now),
                summary=_entry_summary(raw),
                weight=feed.weight,
            )
        )
    return entries


def fetch_all(settings: Settings, now: datetime, timeout: float = 25.0) -> list[Entry]:
    """Fetch every configured feed concurrently; failures are logged, not fatal."""
    collected: list[Entry] = []
    headers = {"User-Agent": USER_AGENT, "Accept": ACCEPT}

    def work(feed: Feed, client: httpx.Client) -> list[Entry]:
        try:
            response = client.get(feed.url, headers=headers)
            response.raise_for_status()
            entries = parse_feed(feed, response.content, now)
            log.info("%-24s %3d entries", feed.name, len(entries))
            return entries
        except Exception as exc:  # noqa: BLE001 - one bad feed must not kill the run
            log.warning("fetch failed: %s: %s", feed.name, exc)
            return []

    with httpx.Client(
        timeout=timeout, follow_redirects=True, headers=headers, trust_env=True
    ) as client, concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(work, feed, client) for feed in settings.feeds]
        for future in concurrent.futures.as_completed(futures):
            collected.extend(future.result())

    unique: dict[str, Entry] = {}
    for entry in collected:
        unique.setdefault(entry.url, entry)
    return list(unique.values())
