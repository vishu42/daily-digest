from __future__ import annotations

import re
from typing import Any

from app.config import SOURCE_DISCOVERY_ARTICLE_SCORE_THRESHOLD
from app.db import session_scope
from app.models import Article, ArticleScore
from app.queues import source_discovery_queue
from app.workers.source_discovery import discover_sources_from_article


FIRST_HAND_TERMS = (
    "we built",
    "we migrated",
    "we debugged",
    "we found",
    "we learned",
    "our incident",
    "our outage",
    "root cause",
    "postmortem",
)
TECHNICAL_TERMS = (
    "postgres",
    "kubernetes",
    "cache",
    "latency",
    "throughput",
    "database",
    "queue",
    "redis",
    "shard",
    "index",
    "replication",
    "observability",
    "trace",
    "deploy",
)
PRODUCTION_TERMS = (
    "incident",
    "outage",
    "production",
    "rollback",
    "migration",
    "scaling",
    "traffic",
    "availability",
    "reliability",
    "on-call",
    "postmortem",
)
MARKETING_TERMS = (
    "book a demo",
    "sign up",
    "customer success",
    "webinar",
    "whitepaper",
    "gartner",
    "solution",
)
SEO_TERMS = (
    "ultimate guide",
    "best practices",
    "top 10",
    "what is",
    "beginner",
    "tutorial",
)


def score_article(payload: dict[str, Any]) -> dict[str, int]:
    article_id = int(payload["article_id"])
    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is None:
            return {"article_id": article_id, "scored": 0}
        if article.content is None:
            article.status = "FAILED"
            article.last_error = "Cannot score article without extracted content"
            return {"article_id": article_id, "scored": 0}

        score_data = score_text(article.title or "", article.content.extracted_text)
        score = article.score
        if score is None:
            score = ArticleScore(article_id=article.id, **score_data)
            session.add(score)
        else:
            for key, value in score_data.items():
                setattr(score, key, value)

        article.status = "SCORED"
        article.last_error = None

        if score_data["final_score"] >= SOURCE_DISCOVERY_ARTICLE_SCORE_THRESHOLD:
            source_discovery_queue.enqueue(discover_sources_from_article, {"article_id": article.id})

    print(f"Scored article_id={article_id}: final_score={score_data['final_score']}")
    return {"article_id": article_id, "scored": 1}


def score_text(title: str, text: str) -> dict[str, Any]:
    haystack = f"{title}\n{text}".lower()
    first_hand_score = min(30, _term_score(haystack, FIRST_HAND_TERMS, 6) + _first_person_bonus(haystack))
    technical_depth_score = min(30, _term_score(haystack, TECHNICAL_TERMS, 3) + _code_bonus(text))
    production_relevance_score = min(30, _term_score(haystack, PRODUCTION_TERMS, 5))
    marketing_penalty = min(20, _term_score(haystack, MARKETING_TERMS, 5))
    seo_penalty = min(20, _term_score(haystack, SEO_TERMS, 5))
    length_bonus = 10 if len(text.split()) >= 900 else 5 if len(text.split()) >= 400 else 0
    final_score = max(
        0,
        min(
            100,
            first_hand_score
            + technical_depth_score
            + production_relevance_score
            + length_bonus
            - marketing_penalty
            - seo_penalty,
        ),
    )
    content_type = _content_type(haystack)
    topics = _topics(haystack)

    reasons = [
        f"first_hand={first_hand_score}",
        f"technical_depth={technical_depth_score}",
        f"production_relevance={production_relevance_score}",
        f"marketing_penalty={marketing_penalty}",
        f"seo_penalty={seo_penalty}",
    ]

    return {
        "final_score": final_score,
        "first_hand_score": first_hand_score,
        "technical_depth_score": technical_depth_score,
        "production_relevance_score": production_relevance_score,
        "marketing_penalty": marketing_penalty,
        "seo_penalty": seo_penalty,
        "content_type": content_type,
        "topics": topics,
        "summary": _summary(text),
        "score_reason": ", ".join(reasons),
    }


def _term_score(text: str, terms: tuple[str, ...], points: int) -> int:
    return sum(points for term in terms if term in text)


def _first_person_bonus(text: str) -> int:
    matches = len(re.findall(r"\b(we|our|i)\b", text))
    return min(12, matches // 8 * 3)


def _code_bonus(text: str) -> int:
    signals = text.count("{") + text.count("}") + text.count("=>") + text.count("::") + text.count("$ ")
    return min(12, signals * 2)


def _content_type(text: str) -> str:
    if "postmortem" in text or "root cause" in text or "incident" in text:
        return "postmortem"
    if "migration" in text or "migrated" in text:
        return "migration"
    if "scaling" in text or "scale" in text:
        return "scaling_story"
    if "debug" in text:
        return "debugging_deep_dive"
    return "engineering_article"


def _topics(text: str) -> list[str]:
    topic_map = {
        "postgres": "postgres",
        "database": "databases",
        "kubernetes": "kubernetes",
        "redis": "redis",
        "cache": "caching",
        "queue": "queues",
        "latency": "performance",
        "observability": "observability",
        "deploy": "deployments",
    }
    return sorted({topic for term, topic in topic_map.items() if term in text})


def _summary(text: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", " ".join(text.split()))
    return " ".join(sentences[:2])[:700]
