from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://daily_digest:daily_digest@localhost:5432/daily_digest",
)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
SCHEDULER_INTERVAL_SECONDS = int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "300"))
HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "20"))
MAX_LINKS_PER_SOURCE = int(os.getenv("MAX_LINKS_PER_SOURCE", "30"))
DIGEST_OUTPUT_DIR = os.getenv("DIGEST_OUTPUT_DIR", "digests")
