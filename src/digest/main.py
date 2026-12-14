"""Entry point: fetch -> pick -> render -> publish."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date as Date
from datetime import datetime

from .config import find_root, load_settings
from .fetch import fetch_all
from .llm import SelectionError, select_digest
from .notify import notify
from .render import render_markdown
from .score import category_counts, select_candidates
from .seen import load_seen, prune_seen, save_seen
from .site import build_site, load_digests

log = logging.getLogger("digest")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate the daily 4-article digest.")
    parser.add_argument("--date", help="digest date, YYYY-MM-DD (default: today in configured tz)")
    parser.add_argument("--root", help="repository root (default: auto-detected)")
    parser.add_argument("--force", action="store_true", help="regenerate even if the digest exists")
    parser.add_argument("--dry-run", action="store_true", help="fetch and score, skip the LLM call")
    parser.add_argument("--render-only", action="store_true", help="rebuild the site from data/")
    parser.add_argument("--no-notify", action="store_true", help="skip the chat push")
    return parser.parse_args(argv)


def _write_digest(settings, digest: dict, markdown: str) -> None:
    settings.digest_dir.mkdir(parents=True, exist_ok=True)
    settings.markdown_dir.mkdir(parents=True, exist_ok=True)
    json_path = settings.digest_dir / f"{digest['date']}.json"
    md_path = settings.markdown_dir / f"{digest['date']}.md"
    payload = json.dumps(digest, ensure_ascii=False, indent=2) + "\n"
    json_path.write_text(payload, encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")
    log.info(
        "wrote %s and %s",
        json_path.relative_to(settings.root),
        md_path.relative_to(settings.root),
    )


def _rebuild_site(settings) -> None:
    build_site(
        load_digests(settings.digest_dir),
        settings,
        settings.docs_dir,
        site_url=os.environ.get("SITE_URL", ""),
    )


def _print_candidates(candidates, counts: dict[str, int]) -> None:
    print(f"candidates: {len(candidates)} | per category: {counts}")
    for candidate in candidates:
        entry = candidate.entry
        published = entry.published.date().isoformat() if entry.published else "no-date"
        print(
            f"[{candidate.index:02d}] {entry.category:11s} {candidate.score:5.1f} "
            f"{published} {entry.source} | {entry.title}"
        )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )

    # HTTP client request logs include complete URLs, including webhook and bot tokens.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    settings = load_settings(find_root(args.root))
    now = datetime.now(settings.tz)
    day = Date.fromisoformat(args.date) if args.date else now.date()

    if args.render_only:
        _rebuild_site(settings)
        return 0

    digest_path = settings.digest_dir / f"{day.isoformat()}.json"
    if digest_path.exists() and not args.force:
        log.info("digest %s already exists; rebuilding site only", day)
        _rebuild_site(settings)
        return 0

    entries = fetch_all(settings, now)
    log.info("fetched %d unique entries from %d feeds", len(entries), len(settings.feeds))

    seen = load_seen(settings.data_dir / "seen.json")
    candidates = select_candidates(entries, settings, now, set(seen))
    counts = category_counts(candidates)
    if args.dry_run:
        _print_candidates(candidates, counts)
        return 0

    missing = [category.name for category in settings.categories if counts.get(category.id, 0) == 0]
    if missing:
        log.error("no candidates for categories: %s", ", ".join(missing))
        return 1

    try:
        digest = select_digest(settings, candidates, day)
    except SelectionError as exc:
        log.error("selection failed: %s", exc)
        return 1

    markdown = render_markdown(digest)
    _write_digest(settings, digest, markdown)

    for item in digest["items"]:
        seen[item["url"]] = day.isoformat()
    seen = prune_seen(seen, day, settings.seen_retention_days)
    save_seen(settings.data_dir / "seen.json", seen)

    _rebuild_site(settings)

    if not args.no_notify:
        notify(digest, markdown, site_url=os.environ.get("SITE_URL", ""))

    print(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
