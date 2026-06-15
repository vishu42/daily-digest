from __future__ import annotations

import unittest

from app.workers.source_discovery import (
    discover_alternate_feed,
    evaluate_blog_index,
    evaluate_feed,
    extract_outbound_links,
    should_skip_source_url,
    source_probe_urls,
)


class SourceDiscoveryTest(unittest.TestCase):
    def test_extract_outbound_links_normalizes_and_dedupes(self) -> None:
        html = """
        <a href="https://example.com/post?utm_source=x#top">Post</a>
        <a href="https://example.com/post">Duplicate</a>
        <a href="/local">Local</a>
        """

        links = extract_outbound_links(html, "https://origin.test/blog/article")

        self.assertEqual(
            links,
            [
                "https://example.com/post",
                "https://origin.test/local",
            ],
        )

    def test_should_skip_source_url_filters_unsafe_and_non_source_urls(self) -> None:
        self.assertTrue(should_skip_source_url("http://localhost/blog"))
        self.assertTrue(should_skip_source_url("http://127.0.0.1/blog"))
        self.assertTrue(should_skip_source_url("https://example.com/pricing"))
        self.assertTrue(should_skip_source_url("https://example.com/app.js"))
        self.assertTrue(should_skip_source_url("https://same.test/blog", "same.test"))
        self.assertFalse(should_skip_source_url("https://engineering.example.com/blog", "origin.test"))

    def test_source_probe_urls_includes_common_source_paths(self) -> None:
        probes = source_probe_urls("https://example.com/team/post")

        self.assertIn("https://example.com/team/post", probes)
        self.assertIn("https://example.com/blog", probes)
        self.assertIn("https://example.com/feed.xml", probes)

    def test_discover_alternate_feed_finds_rss_link(self) -> None:
        html = '<link rel="alternate" type="application/rss+xml" href="/feed.xml">'

        self.assertEqual(
            discover_alternate_feed("https://example.com/blog", html),
            "https://example.com/feed.xml",
        )

    def test_evaluate_feed_scores_promotable_engineering_feed(self) -> None:
        feed_xml = """
        <rss version="2.0">
          <channel>
            <title>Example Engineering Blog</title>
            <item><title>A</title><link>https://example.com/a</link><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item>
            <item><title>B</title><link>https://example.com/b</link><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item>
            <item><title>C</title><link>https://example.com/c</link><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item>
            <item><title>D</title><link>https://example.com/d</link><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item>
            <item><title>E</title><link>https://example.com/e</link><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item>
          </channel>
        </rss>
        """

        evaluation = evaluate_feed("https://example.com/feed.xml", feed_xml, 8.0, "direct_feed")

        self.assertIsNotNone(evaluation)
        assert evaluation is not None
        self.assertEqual(evaluation.candidate_type, "rss")
        self.assertGreaterEqual(evaluation.confidence_score, 80)

    def test_evaluate_blog_index_scores_article_rich_engineering_blog(self) -> None:
        links = "\n".join(
            f'<a href="/engineering/2026/post-{index}">Post {index}</a>'
            for index in range(10)
        )
        html = f"""
        <html>
          <head><title>Example Engineering</title></head>
          <body>
            <h1>Engineering and infrastructure reliability</h1>
            <time>2026-01-01</time>
            {links}
          </body>
        </html>
        """

        evaluation = evaluate_blog_index("https://example.com/engineering", html, 8.0)

        self.assertIsNotNone(evaluation)
        assert evaluation is not None
        self.assertEqual(evaluation.candidate_type, "blog")
        self.assertGreaterEqual(evaluation.confidence_score, 80)


if __name__ == "__main__":
    unittest.main()
