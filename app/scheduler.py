from __future__ import annotations

import argparse
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.config import SCHEDULER_INTERVAL_SECONDS
from app.db import session_scope
from app.models import Source
from app.queues import crawler_queue
from app.workers.crawler import crawl_source


def enqueue_due_sources() -> int:
    now = datetime.now(UTC)
    count = 0
    with session_scope() as session:
        sources = session.scalars(
            select(Source).where(Source.enabled.is_(True))
        ).all()

        for source in sources:
            due_at = None
            if source.last_crawled_at is not None:
                due_at = source.last_crawled_at + timedelta(minutes=source.crawl_interval_minutes)
            if due_at is not None and due_at > now:
                continue
            crawler_queue.enqueue(crawl_source, {"source_id": source.id})
            count += 1
    print(f"Enqueued {count} crawl job(s).")
    return count


def main(loop: bool = False) -> None:
    while True:
        enqueue_due_sources()
        if not loop:
            return
        time.sleep(SCHEDULER_INTERVAL_SECONDS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true")
    args = parser.parse_args()
    main(loop=args.loop)
