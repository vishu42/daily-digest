# Engineering Content Discovery Engine

Backend-first MVP for discovering high-signal engineering writing: postmortems, RCAs, outages, migrations, scaling stories, debugging deep dives, and infra lessons.

The V1 shape is intentionally simple and production-shaped:

- Postgres is the source of truth for sources, articles, extracted content, scores, and digests.
- Redis/RQ queues dispatch small jobs only: `{ "source_id": ... }` and `{ "article_id": ... }`.
- Workers are idempotent around DB state and URL dedupe.
- Article text never moves through queues.

## Project Structure

```text
app/
  config.py              # env-driven settings
  db.py                  # SQLAlchemy engine/session
  http.py                # shared HTTP fetcher
  models.py              # DB models
  queues.py              # RQ queue handles
  scheduler.py           # finds due sources and enqueues crawl jobs
  url_utils.py           # URL normalization and article-link filtering
  workers/
    crawler.py           # source -> article rows -> extractor jobs
    extractor.py         # article URL -> readable content -> scorer jobs
    scorer.py            # deterministic quality heuristic
    digest.py            # daily markdown digest
migrations/
  001_schema.sql
seeds/
  sources.sql
scripts/
  init_db.py
  seed_sources.py
  run_once.py            # local end-to-end burst runner
```

## Run Locally With Docker Compose

```bash
docker compose up --build
```

This starts Postgres, Redis, runs the schema migration, loads seed sources, starts the scheduler, and starts the crawler/extractor/scorer workers.

Generate a digest manually:

```bash
docker compose run --rm scheduler python -m app.workers.digest
```

The digest is stored in `daily_digests` and written to `digests/YYYY-MM-DD.md`.

## One-Shot End-to-End Run

For a quick smoke test after the database and Redis are up:

```bash
docker compose up -d postgres redis
docker compose run --rm migrate
docker compose run --rm seed
docker compose run --rm scheduler python -m scripts.run_once
```

That path does:

```text
seed source -> scheduler enqueues crawl -> crawler inserts article
-> extractor extracts text -> scorer scores -> digest generated
```

## Environment

Defaults are suitable for Compose. For local Python execution, set:

```bash
DATABASE_URL=postgresql+psycopg://daily_digest:daily_digest@localhost:5432/daily_digest
REDIS_URL=redis://localhost:6379/0
```

Optional settings:

- `SCHEDULER_INTERVAL_SECONDS`, default `300`
- `HTTP_TIMEOUT_SECONDS`, default `20`
- `MAX_LINKS_PER_SOURCE`, default `30`
- `DIGEST_OUTPUT_DIR`, default `digests`

## Worker Commands

```bash
rq worker crawler_queue --url redis://localhost:6379/0
rq worker extractor_queue --url redis://localhost:6379/0
rq worker scorer_queue --url redis://localhost:6379/0
python -m app.scheduler --loop
python -m app.workers.digest
```

## Scoring Heuristic

The V1 scorer is deterministic. It rewards first-hand language, technical depth, production relevance, and sufficient length. It penalizes marketing and SEO/tutorial phrasing. Scores and explanations are stored in `article_scores`, so an LLM scorer can replace or augment the heuristic later without changing queue payloads.
