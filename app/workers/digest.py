from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.config import DIGEST_OUTPUT_DIR
from app.db import session_scope
from app.models import Article, ArticleScore, DailyDigest


def generate_daily_digest(digest_date: date | None = None, min_score: int = 55) -> str:
    digest_date = digest_date or datetime.now(UTC).date()
    start = datetime.combine(digest_date, datetime.min.time(), tzinfo=UTC) - timedelta(days=1)
    end = datetime.combine(digest_date, datetime.min.time(), tzinfo=UTC) + timedelta(days=1)

    with session_scope() as session:
        articles = session.scalars(
            select(Article)
            .options(joinedload(Article.score), joinedload(Article.source))
            .where(Article.status == "SCORED")
            .where(Article.discovered_at >= start)
            .where(Article.discovered_at < end)
            .join(ArticleScore, ArticleScore.article_id == Article.id)
            .where(ArticleScore.final_score >= min_score)
            .order_by(ArticleScore.final_score.desc())
            .limit(20)
        ).all()

        markdown = _render_digest(digest_date, articles)
        existing = session.scalar(select(DailyDigest).where(DailyDigest.digest_date == digest_date))
        if existing is None:
            session.add(DailyDigest(digest_date=digest_date, markdown_content=markdown))
        else:
            existing.markdown_content = markdown

    output_dir = Path(DIGEST_OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{digest_date.isoformat()}.md"
    output_path.write_text(markdown, encoding="utf-8")
    print(markdown)
    print(f"\nSaved digest to {output_path}")
    return markdown


def _render_digest(digest_date: date, articles: list[Article]) -> str:
    lines = [f"# Engineering Content Digest - {digest_date.isoformat()}", ""]
    if not articles:
        lines.append("No high-signal articles found for this window.")
        return "\n".join(lines)

    for article in articles:
        score = article.score
        if score is None:
            continue
        lines.extend(
            [
                f"## {article.title or article.canonical_url}",
                "",
                f"- Score: {score.final_score}/100",
                f"- Source: {article.source.name}",
                f"- Type: {score.content_type}",
                f"- Topics: {', '.join(score.topics) if score.topics else 'uncategorized'}",
                f"- URL: {article.canonical_url}",
                "",
                score.summary or "No summary available.",
                "",
                f"Reason: {score.score_reason}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


if __name__ == "__main__":
    generate_daily_digest()
