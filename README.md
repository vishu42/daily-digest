# Engineering Content Discovery Engine

Backend-first MVP for discovering high-signal engineering writing: postmortems, RCAs, outages, migrations, scaling stories, debugging deep dives, and infra lessons.

The V1 shape is intentionally simple and production-shaped:

- Postgres is the source of truth for sources, articles, extracted content, scores, and digests.
- Redis/RQ queues dispatch small jobs only: `{ "source_id": ... }` and `{ "article_id": ... }`.
- Workers are idempotent around DB state and URL dedupe.
- Article text never moves through queues.
- Source discovery is optional and controlled by env flags.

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
    source_discovery.py  # high-score article -> source candidates -> promoted sources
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

This starts Postgres, Redis, runs the schema migration, loads seed sources, starts the scheduler, and starts all workers.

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

If source discovery is enabled, high-scoring articles also trigger:

```text
scorer -> source_discovery_queue -> source_discovery_worker
-> source_candidates -> promoted sources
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
- `SOURCE_DISCOVERY_ENABLED`, default `false`
- `SOURCE_AUTO_PROMOTION_ENABLED`, default `true`
- `SOURCE_DISCOVERY_ARTICLE_SCORE_THRESHOLD`, default `70`
- `SOURCE_PROMOTION_CONFIDENCE_THRESHOLD`, default `80`
- `SOURCE_CANDIDATE_STORE_THRESHOLD`, default `40`

## Source Discovery

Source discovery expands the source graph from high-scoring articles. The scorer enqueues `{ "article_id": ... }` for articles with `final_score >= SOURCE_DISCOVERY_ARTICLE_SCORE_THRESHOLD`. The `source_discovery_worker` checks `SOURCE_DISCOVERY_ENABLED` before doing discovery work.

The source discovery worker extracts outbound links from the article HTML, evaluates RSS/Atom feeds and article-rich blog indexes, stores promising rows in `source_candidates`, and promotes high-confidence candidates into `sources`.

Manual modes:

```text
Discovery off:
SOURCE_DISCOVERY_ENABLED=false

Discovery on, promotion on:
SOURCE_DISCOVERY_ENABLED=true
SOURCE_AUTO_PROMOTION_ENABLED=true

Discovery on, promotion off:
SOURCE_DISCOVERY_ENABLED=true
SOURCE_AUTO_PROMOTION_ENABLED=false
```

V1 is intentionally aggressive: there is no fixed outbound-link cap, no daily discovery cap, and no daily promotion cap. Use `SOURCE_DISCOVERY_ENABLED=false` on `source_discovery_worker` as the kill switch if the graph is growing too noisily.

## Worker Commands

```bash
rq worker crawler_queue --url redis://localhost:6379/0
rq worker extractor_queue --url redis://localhost:6379/0
rq worker scorer_queue --url redis://localhost:6379/0
rq worker source_discovery_queue --url redis://localhost:6379/0
python -m app.scheduler --loop
python -m app.workers.digest
```

## Scoring Heuristic

The V1 scorer is deterministic. It rewards first-hand language, technical depth, production relevance, and sufficient length. It penalizes marketing and SEO/tutorial phrasing. Scores and explanations are stored in `article_scores`, so an LLM scorer can replace or augment the heuristic later without changing queue payloads.
