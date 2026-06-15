from __future__ import annotations

from redis import Redis
from rq import Queue

from app.config import REDIS_URL


redis_conn = Redis.from_url(REDIS_URL)
crawler_queue = Queue("crawler_queue", connection=redis_conn)
extractor_queue = Queue("extractor_queue", connection=redis_conn)
scorer_queue = Queue("scorer_queue", connection=redis_conn)
source_discovery_queue = Queue("source_discovery_queue", connection=redis_conn)
