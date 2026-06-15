from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlparse, urlunparse

import feedparser
from bs4 import BeautifulSoup
from sqlalchemy.dialects.postgresql import insert

from app.config import (
    SOURCE_AUTO_PROMOTION_ENABLED,
    SOURCE_CANDIDATE_STORE_THRESHOLD,
    SOURCE_DISCOVERY_ENABLED,
    SOURCE_PROMOTION_CONFIDENCE_THRESHOLD,
)
from app.db import session_scope
from app.http import fetch_text
from app.models import Article, Source, SourceCandidate
from app.url_utils import looks_like_article, normalize_url


ENGINEERING_TERMS = (
    "engineering",
    "tech blog",
    "technical blog",
    "platform",
    "infra",
    "infrastructure",
    "reliability",
    "systems",
    "architecture",
)
MARKETING_TERMS = (
    "book a demo",
    "pricing",
    "contact sales",
    "webinar",
    "whitepaper",
    "gartner",
    "customer story",
    "case study",
)
SOURCE_PATHS = ("/", "/blog", "/engineering", "/tech", "/posts", "/feed", "/rss", "/atom.xml", "/feed.xml")
ASSET_EXTENSIONS = (
    ".css",
    ".js",
    ".json",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".svg",
    ".ico",
    ".pdf",
    ".zip",
    ".gz",
    ".tar",
    ".mp4",
    ".mp3",
)
NON_SOURCE_PATH_PARTS = (
    "/pricing",
    "/product",
    "/products",
    "/docs",
    "/documentation",
    "/careers",
    "/jobs",
    "/login",
    "/signup",
    "/sign-up",
    "/contact",
    "/demo",
    "/customers",
    "/case-studies",
)


@dataclass(frozen=True)
class CandidateEvaluation:
    url: str
    domain: str
    candidate_type: str
    discovery_method: str
    confidence_score: int
    reason: str


def discover_sources_from_article(payload: dict[str, Any]) -> dict[str, int]:
    article_id = int(payload["article_id"])
    if not SOURCE_DISCOVERY_ENABLED:
        print(f"Source discovery disabled; skipping article_id={article_id}")
        return {"article_id": article_id, "checked": 0, "stored": 0, "promoted": 0}

    stored = 0
    promoted = 0
    checked = 0

    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is None or article.content is None:
            return {"article_id": article_id, "checked": 0, "stored": 0, "promoted": 0}

        source_domain = article.source.domain.lower()
        source_id = article.source_id
        source_trust_score = article.source.trust_score
        outbound_links = extract_outbound_links(article.content.raw_html or "", article.canonical_url)

    for outbound_url in outbound_links:
        if should_skip_source_url(outbound_url, source_domain):
            continue

        checked += 1
        evaluation = evaluate_source_candidate(outbound_url, source_trust_score)
        if evaluation is None:
            continue

        if evaluation.confidence_score < SOURCE_CANDIDATE_STORE_THRESHOLD:
            continue

        candidate_id = _upsert_candidate(
            evaluation=evaluation,
            article_id=article_id,
            source_id=source_id,
        )
        stored += 1

        if (
            SOURCE_AUTO_PROMOTION_ENABLED
            and evaluation.confidence_score >= SOURCE_PROMOTION_CONFIDENCE_THRESHOLD
        ):
            did_promote = _promote_candidate(evaluation)
            _mark_candidate_promoted(candidate_id)
            if did_promote:
                promoted += 1

    print(
        f"Source discovery article_id={article_id}: checked={checked}, stored={stored}, promoted={promoted}"
    )
    return {"article_id": article_id, "checked": checked, "stored": stored, "promoted": promoted}


def extract_outbound_links(raw_html: str, base_url: str) -> list[str]:
    soup = BeautifulSoup(raw_html, "html.parser")
    links: list[str] = []
    seen: set[str] = set()

    for anchor in soup.select("a[href]"):
        normalized = normalize_url(anchor.get("href", ""), base_url)
        if normalized is None or normalized in seen:
            continue
        seen.add(normalized)
        links.append(normalized)

    return links


def should_skip_source_url(url: str, source_domain: str | None = None) -> bool:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    path = parsed.path.lower()

    if parsed.scheme not in {"http", "https"} or not host:
        return True
    if source_domain and host.lower().removeprefix("www.") == source_domain.lower().removeprefix("www."):
        return True
    if _is_local_or_private_host(host):
        return True
    if path.endswith(ASSET_EXTENSIONS):
        return True
    return any(part in path for part in NON_SOURCE_PATH_PARTS)


def evaluate_source_candidate(url: str, source_trust_score: float | int) -> CandidateEvaluation | None:
    for candidate_url in source_probe_urls(url):
        try:
            html = fetch_text(candidate_url)
        except Exception:
            continue

        feed_evaluation = evaluate_feed(candidate_url, html, source_trust_score, "direct_feed")
        if feed_evaluation is not None:
            return feed_evaluation

        alternate_feed = discover_alternate_feed(candidate_url, html)
        if alternate_feed is not None:
            try:
                feed_html = fetch_text(alternate_feed)
            except Exception:
                feed_html = ""
            feed_evaluation = evaluate_feed(alternate_feed, feed_html, source_trust_score, "html_alternate_feed")
            if feed_evaluation is not None:
                return feed_evaluation

        blog_evaluation = evaluate_blog_index(candidate_url, html, source_trust_score)
        if blog_evaluation is not None:
            return blog_evaluation

    return None


def source_probe_urls(url: str) -> list[str]:
    parsed = urlparse(url)
    if not parsed.hostname:
        return []

    origin = urlunparse((parsed.scheme, parsed.netloc, "", "", "", ""))
    candidates = [url]
    candidates.extend(f"{origin}{path}" for path in SOURCE_PATHS)

    seen: set[str] = set()
    normalized_candidates: list[str] = []
    for candidate in candidates:
        normalized = normalize_url(candidate)
        if normalized is None or normalized in seen:
            continue
        seen.add(normalized)
        normalized_candidates.append(normalized)
    return normalized_candidates


def evaluate_feed(
    url: str,
    content: str,
    source_trust_score: float | int,
    discovery_method: str,
) -> CandidateEvaluation | None:
    feed = feedparser.parse(content)
    entries = getattr(feed, "entries", [])
    if len(entries) < 1:
        return None

    score = 35
    reasons = ["valid RSS/Atom feed with entries +35"]
    feed_text = " ".join(
        str(value).lower()
        for value in (
            feed.feed.get("title"),
            feed.feed.get("subtitle"),
            feed.feed.get("description"),
        )
        if value
    )
    if any(term in feed_text for term in ENGINEERING_TERMS):
        score += 20
        reasons.append("engineering feed metadata +20")
    trust_bonus = _trust_bonus(source_trust_score)
    if trust_bonus:
        score += trust_bonus
        reasons.append(f"trusted referring source +{trust_bonus}")
    if len(entries) >= 5:
        score += 15
        reasons.append("5+ feed entries +15")
    if _feed_has_recent_dates(entries):
        score += 10
        reasons.append("recent-looking feed entries +10")

    return CandidateEvaluation(
        url=url,
        domain=_domain(url),
        candidate_type="rss",
        discovery_method=discovery_method,
        confidence_score=_clamp_score(score),
        reason=", ".join(reasons),
    )


def discover_alternate_feed(url: str, html: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    for link in soup.select("link[rel~='alternate'][href]"):
        link_type = (link.get("type") or "").lower()
        if "rss" not in link_type and "atom" not in link_type:
            continue
        return normalize_url(link.get("href", ""), url)
    return None


def evaluate_blog_index(
    url: str,
    html: str,
    source_trust_score: float | int,
) -> CandidateEvaluation | None:
    soup = BeautifulSoup(html, "html.parser")
    text = " ".join(soup.get_text(" ", strip=True).split()).lower()
    internal_article_links = _internal_article_links(url, soup)

    score = 0
    reasons: list[str] = []
    if len(internal_article_links) >= 5:
        score += 35
        reasons.append("article-rich blog index +35")
    if any(term in text for term in ENGINEERING_TERMS):
        score += 20
        reasons.append("engineering/source language +20")
    trust_bonus = _trust_bonus(source_trust_score)
    if trust_bonus:
        score += trust_bonus
        reasons.append(f"trusted referring source +{trust_bonus}")
    if len(internal_article_links) >= 10:
        score += 15
        reasons.append("10+ article-looking internal links +15")
    if _has_recent_date_text(text):
        score += 10
        reasons.append("recent-looking posts +10")
    if any(term in text for term in MARKETING_TERMS):
        score -= 20
        reasons.append("marketing-heavy language -20")
    if len(internal_article_links) < 3:
        score -= 30
        reasons.append("fewer than 3 article-looking links -30")

    if score < SOURCE_CANDIDATE_STORE_THRESHOLD:
        return None

    return CandidateEvaluation(
        url=url,
        domain=_domain(url),
        candidate_type="blog",
        discovery_method="blog_index",
        confidence_score=_clamp_score(score),
        reason=", ".join(reasons) or "blog candidate",
    )


def _internal_article_links(url: str, soup: BeautifulSoup) -> set[str]:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    links: set[str] = set()
    for anchor in soup.select("a[href]"):
        normalized = normalize_url(anchor.get("href", ""), url)
        if normalized is None:
            continue
        parsed = urlparse(normalized)
        if (parsed.hostname or "").lower().removeprefix("www.") != host:
            continue
        if looks_like_article(normalized):
            links.add(normalized)
    return links


def _upsert_candidate(evaluation: CandidateEvaluation, article_id: int, source_id: int) -> int:
    with session_scope() as session:
        candidate_id = session.scalar(
            insert(SourceCandidate)
            .values(
                url=evaluation.url,
                domain=evaluation.domain,
                candidate_type=evaluation.candidate_type,
                discovered_from_article_id=article_id,
                discovered_from_source_id=source_id,
                discovery_method=evaluation.discovery_method,
                confidence_score=evaluation.confidence_score,
                reason=evaluation.reason,
                status="NEW",
                last_checked_at=datetime.now(UTC),
                last_error=None,
            )
            .on_conflict_do_update(
                index_elements=["url"],
                set_={
                    "confidence_score": evaluation.confidence_score,
                    "reason": evaluation.reason,
                    "candidate_type": evaluation.candidate_type,
                    "discovery_method": evaluation.discovery_method,
                    "last_checked_at": datetime.now(UTC),
                    "last_error": None,
                    "updated_at": datetime.now(UTC),
                },
            )
            .returning(SourceCandidate.id)
        )
        if candidate_id is None:
            raise RuntimeError("Failed to upsert source candidate")
        return candidate_id


def _promote_candidate(evaluation: CandidateEvaluation) -> bool:
    with session_scope() as session:
        source_id = session.scalar(
            insert(Source)
            .values(
                name=_source_name(evaluation),
                url=evaluation.url,
                source_type=evaluation.candidate_type,
                domain=evaluation.domain,
                enabled=True,
                trust_score=evaluation.confidence_score / 10,
                crawl_interval_minutes=1440,
                last_error=None,
            )
            .on_conflict_do_nothing(index_elements=["url"])
            .returning(Source.id)
        )
        return source_id is not None


def _mark_candidate_promoted(candidate_id: int) -> None:
    with session_scope() as session:
        candidate = session.get(SourceCandidate, candidate_id)
        if candidate is not None:
            candidate.status = "PROMOTED"
            candidate.updated_at = datetime.now(UTC)


def _source_name(evaluation: CandidateEvaluation) -> str:
    label = evaluation.domain.removeprefix("www.")
    suffix = "RSS" if evaluation.candidate_type == "rss" else "Blog"
    return f"{label} {suffix}"


def _trust_bonus(source_trust_score: float | int) -> int:
    try:
        trust = float(source_trust_score)
    except (TypeError, ValueError):
        return 0
    return 15 if trust >= 8 else 10 if trust >= 6 else 0


def _feed_has_recent_dates(entries: list[Any]) -> bool:
    return any(entry.get("published") or entry.get("updated") for entry in entries[:10])


def _has_recent_date_text(text: str) -> bool:
    current_year = datetime.now(UTC).year
    return any(str(year) in text for year in range(current_year - 1, current_year + 1))


def _domain(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _is_local_or_private_host(host: str) -> bool:
    normalized = host.lower()
    if normalized in {"localhost", "0.0.0.0"} or normalized.endswith(".local"):
        return True
    try:
        parsed_ip = ip_address(normalized)
    except ValueError:
        return False
    return parsed_ip.is_private or parsed_ip.is_loopback or parsed_ip.is_link_local


def _clamp_score(score: int) -> int:
    return max(0, min(100, score))
