from __future__ import annotations

import hashlib
from typing import Any

import trafilatura
from bs4 import BeautifulSoup

from app.db import session_scope
from app.http import fetch_text
from app.models import Article, ArticleContent
from app.queues import scorer_queue
from app.workers.scorer import score_article


def extract_article(payload: dict[str, Any]) -> dict[str, int]:
    article_id = int(payload["article_id"])

    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is None:
            return {"article_id": article_id, "extracted": 0}

        try:
            raw_html = fetch_text(article.canonical_url)
            extracted_text = _extract_text(raw_html)
        except Exception as exc:
            article.status = "FAILED"
            article.last_error = str(exc)[:2000]
            print(f"Failed to extract article_id={article_id}: {article.last_error[:500]}")
            return {"article_id": article_id, "extracted": 0}

        if not extracted_text:
            article.status = "FAILED"
            article.last_error = "No readable text extracted"
            print(f"Failed to extract article_id={article_id}: no readable text")
            return {"article_id": article_id, "extracted": 0}

        content_hash = hashlib.sha256(extracted_text.encode("utf-8")).hexdigest()
        content = article.content
        if content is None:
            content = ArticleContent(
                article_id=article.id,
                raw_html=raw_html,
                extracted_text=extracted_text,
                content_hash=content_hash,
            )
            session.add(content)
        else:
            content.raw_html = raw_html
            content.extracted_text = extracted_text
            content.content_hash = content_hash

        article.status = "EXTRACTED"
        article.last_error = None
        session.flush()
        scorer_queue.enqueue(score_article, {"article_id": article.id})

    print(f"Extracted article_id={article_id}")
    return {"article_id": article_id, "extracted": 1}


def _extract_text(raw_html: str) -> str:
    extracted = trafilatura.extract(
        raw_html,
        include_comments=False,
        include_tables=True,
        output_format="txt",
    )
    if extracted:
        return _clean_text(extracted)

    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()
    return _clean_text(soup.get_text("\n", strip=True))


def _clean_text(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()
