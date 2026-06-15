from __future__ import annotations

from rq import SimpleWorker

from app.queues import crawler_queue, extractor_queue, redis_conn, scorer_queue, source_discovery_queue
from app.scheduler import enqueue_due_sources
from app.workers.digest import generate_daily_digest


def main() -> None:
    enqueue_due_sources()
    worker = SimpleWorker(
        [crawler_queue, extractor_queue, scorer_queue, source_discovery_queue],
        connection=redis_conn,
    )
    worker.work(burst=True)
    generate_daily_digest()


if __name__ == "__main__":
    main()
