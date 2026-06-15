CREATE TABLE IF NOT EXISTS sources (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    source_type TEXT NOT NULL CHECK (source_type IN ('rss', 'blog')),
    domain TEXT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT true,
    trust_score NUMERIC(5,2) NOT NULL DEFAULT 0,
    crawl_interval_minutes INTEGER NOT NULL DEFAULT 1440,
    last_crawled_at TIMESTAMPTZ,
    last_success_at TIMESTAMPTZ,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS articles (
    id BIGSERIAL PRIMARY KEY,
    source_id BIGINT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    canonical_url TEXT NOT NULL UNIQUE,
    title TEXT,
    author TEXT,
    published_at TIMESTAMPTZ,
    discovered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status TEXT NOT NULL DEFAULT 'NEW' CHECK (status IN ('NEW', 'CRAWLED', 'EXTRACTED', 'SCORED', 'FAILED')),
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS article_contents (
    id BIGSERIAL PRIMARY KEY,
    article_id BIGINT NOT NULL UNIQUE REFERENCES articles(id) ON DELETE CASCADE,
    raw_html TEXT,
    extracted_text TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS article_scores (
    id BIGSERIAL PRIMARY KEY,
    article_id BIGINT NOT NULL UNIQUE REFERENCES articles(id) ON DELETE CASCADE,
    final_score INTEGER NOT NULL,
    first_hand_score INTEGER NOT NULL,
    technical_depth_score INTEGER NOT NULL,
    production_relevance_score INTEGER NOT NULL,
    marketing_penalty INTEGER NOT NULL,
    seo_penalty INTEGER NOT NULL,
    content_type TEXT NOT NULL,
    topics JSONB NOT NULL DEFAULT '[]'::jsonb,
    summary TEXT,
    score_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS daily_digests (
    id BIGSERIAL PRIMARY KEY,
    digest_date DATE NOT NULL UNIQUE,
    markdown_content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS saved_articles (
    id BIGSERIAL PRIMARY KEY,
    article_id BIGINT NOT NULL UNIQUE REFERENCES articles(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS source_candidates (
    id BIGSERIAL PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    domain TEXT NOT NULL,
    candidate_type TEXT NOT NULL CHECK (candidate_type IN ('rss', 'blog')),
    discovered_from_article_id BIGINT REFERENCES articles(id) ON DELETE SET NULL,
    discovered_from_source_id BIGINT REFERENCES sources(id) ON DELETE SET NULL,
    discovery_method TEXT NOT NULL,
    confidence_score INTEGER NOT NULL,
    reason TEXT,
    status TEXT NOT NULL DEFAULT 'NEW' CHECK (status IN ('NEW', 'PROMOTED', 'REJECTED', 'FAILED')),
    last_checked_at TIMESTAMPTZ,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sources_due
    ON sources (enabled, last_crawled_at);

CREATE INDEX IF NOT EXISTS idx_articles_status
    ON articles (status);

CREATE INDEX IF NOT EXISTS idx_articles_discovered_at
    ON articles (discovered_at);

CREATE INDEX IF NOT EXISTS idx_article_scores_final_score
    ON article_scores (final_score DESC);

CREATE INDEX IF NOT EXISTS idx_source_candidates_status_score
    ON source_candidates (status, confidence_score DESC);
