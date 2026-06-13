INSERT INTO sources (name, url, source_type, domain, trust_score, crawl_interval_minutes)
VALUES
    ('Cloudflare Blog RSS', 'https://blog.cloudflare.com/rss/', 'rss', 'blog.cloudflare.com', 8.50, 720),
    ('GitHub Engineering RSS', 'https://github.blog/engineering/feed/', 'rss', 'github.blog', 8.00, 720),
    ('Netflix Tech Blog RSS', 'https://netflixtechblog.com/feed', 'rss', 'netflixtechblog.com', 8.50, 720),
    ('Slack Engineering RSS', 'https://slack.engineering/feed/', 'rss', 'slack.engineering', 8.00, 720),
    ('Honeycomb Blog', 'https://www.honeycomb.io/blog', 'blog', 'www.honeycomb.io', 7.50, 1440)
ON CONFLICT (url) DO UPDATE SET
    name = EXCLUDED.name,
    source_type = EXCLUDED.source_type,
    domain = EXCLUDED.domain,
    trust_score = EXCLUDED.trust_score,
    crawl_interval_minutes = EXCLUDED.crawl_interval_minutes,
    enabled = true,
    updated_at = now();
