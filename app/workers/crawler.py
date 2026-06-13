from __future__ import annotations

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import feedparser
from bs4 import BeautifulSoup
from sqlalchemy.dialects.postgresql import insert

from app.config import MAX_LINKS_PER_SOURCE
from app.db import session_scope
from app.http import fetch_text
from app.models import Article, Source
from app.queues import extractor_queue
from app.url_utils import looks_like_article, normalize_url
from app.workers.extractor import extract_article


def crawl_source(payload: dict[str, Any]) -> dict[str, int]:
    source_id = int(payload["source_id"])
    inserted = 0
    skipped = 0

    with session_scope() as session:
        source = session.get(Source, source_id)
        if source is None or not source.enabled:
            return {"inserted": 0, "skipped": 0}

        source.last_crawled_at = datetime.now(UTC)
        session.flush()

        try:
            candidates = _discover_candidates(source)
        except Exception as exc:
            source.last_error = str(exc)[:2000]
            print(f"Failed to crawl source_id={source_id}: {source.last_error}")
            return {"inserted": 0, "skipped": 0}

        for candidate in candidates[:MAX_LINKS_PER_SOURCE]:
            canonical_url = normalize_url(candidate["url"], source.url)
            if not canonical_url:
                skipped += 1
                continue

            article_id = session.scalar(
                insert(Article)
                .values(
                    source_id=source.id,
                    canonical_url=canonical_url,
                    title=candidate.get("title"),
                    author=candidate.get("author"),
                    published_at=candidate.get("published_at"),
                    status="CRAWLED",
                )
                .on_conflict_do_nothing(index_elements=["canonical_url"])
                .returning(Article.id)
            )
            if article_id is None:
                skipped += 1
                continue

            extractor_queue.enqueue(extract_article, {"article_id": article_id})
            inserted += 1

        source.last_success_at = datetime.now(UTC)
        source.last_error = None

    print(f"Crawled source_id={source_id}: inserted={inserted}, skipped={skipped}")
    return {"inserted": inserted, "skipped": skipped}


def _discover_candidates(source: Source) -> list[dict[str, Any]]:
    if source.source_type == "rss":
        return _discover_from_rss(source.url)
    if source.source_type == "blog":
        return _discover_from_blog(source.url)
    raise ValueError(f"Unsupported source_type={source.source_type}")


def _discover_from_rss(url: str) -> list[dict[str, Any]]:
    feed = feedparser.parse(fetch_text(url))
    candidates: list[dict[str, Any]] = []
    for entry in feed.entries:
        link = entry.get("link")
        if not link:
            continue
        candidates.append(
            {
                "url": link,
                "title": entry.get("title"),
                "author": entry.get("author"),
                "published_at": _parse_feed_date(entry.get("published")),
            }
        )
    return candidates


def _discover_from_blog(url: str) -> list[dict[str, Any]]:
    html = fetch_text(url)
    soup = BeautifulSoup(html, "html.parser")
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    for anchor in soup.select("a[href]"):
        candidate_url = normalize_url(anchor.get("href", ""), url)
        if not candidate_url or candidate_url in seen or not looks_like_article(candidate_url):
            continue
        seen.add(candidate_url)
        title = " ".join(anchor.get_text(" ", strip=True).split()) or None
        candidates.append({"url": candidate_url, "title": title})

    return candidates


def _parse_feed_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed
