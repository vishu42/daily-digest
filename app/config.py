from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://daily_digest:daily_digest@localhost:5432/daily_digest",
)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
SCHEDULER_INTERVAL_SECONDS = int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "300"))
HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "20"))
MAX_LINKS_PER_SOURCE = int(os.getenv("MAX_LINKS_PER_SOURCE", "30"))
DIGEST_OUTPUT_DIR = os.getenv("DIGEST_OUTPUT_DIR", "digests")
SOURCE_DISCOVERY_ENABLED = _env_bool("SOURCE_DISCOVERY_ENABLED", False)
SOURCE_AUTO_PROMOTION_ENABLED = _env_bool("SOURCE_AUTO_PROMOTION_ENABLED", True)
SOURCE_DISCOVERY_ARTICLE_SCORE_THRESHOLD = int(os.getenv("SOURCE_DISCOVERY_ARTICLE_SCORE_THRESHOLD", "70"))
SOURCE_PROMOTION_CONFIDENCE_THRESHOLD = int(os.getenv("SOURCE_PROMOTION_CONFIDENCE_THRESHOLD", "80"))
SOURCE_CANDIDATE_STORE_THRESHOLD = int(os.getenv("SOURCE_CANDIDATE_STORE_THRESHOLD", "40"))
