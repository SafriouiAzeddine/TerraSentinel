"""Unit tests for news image extraction, winter filtering, dedupe, and SSRF guard."""

from unittest.mock import MagicMock, patch

from django.test import TestCase

from apps.news.services import (
    _extract_image_from_entry,
    extract_og_image_from_html,
    filter_and_dedupe_articles,
    is_html_article_url,
    is_safe_public_url,
)


class NewsSSRFGuardTests(TestCase):
    def test_blocks_localhost_private_and_non_http(self):
        self.assertFalse(is_safe_public_url("http://localhost/secret"))
        self.assertFalse(is_safe_public_url("http://127.0.0.1:8000/admin"))
        self.assertFalse(is_safe_public_url("http://169.254.169.254/latest/meta-data/"))
        self.assertFalse(is_safe_public_url("http://10.0.0.1/internal"))
        self.assertFalse(is_safe_public_url("http://192.168.1.1/"))
        self.assertFalse(is_safe_public_url("file:///etc/passwd"))
        self.assertFalse(is_safe_public_url("ftp://example.com/file"))

    @patch("apps.news.services.socket.getaddrinfo")
    def test_allows_public_ip_and_blocks_resolved_private_ip(self, mock_dns):
        mock_dns.return_value = [(2, 1, 6, "", ("93.184.216.34", 0))]
        self.assertTrue(is_safe_public_url("https://example.com/article"))

        mock_dns.return_value = [(2, 1, 6, "", ("10.20.30.40", 0))]
        self.assertFalse(is_safe_public_url("https://internal.example.com/article"))

    @patch("apps.news.services.requests.head")
    @patch("apps.news.services.socket.getaddrinfo")
    def test_rejects_api_weather_gov_and_json_responses(self, mock_dns, mock_head):
        mock_dns.return_value = [(2, 1, 6, "", ("93.184.216.34", 0))]
        self.assertFalse(is_html_article_url("https://api.weather.gov/alerts/123"))

        json_resp = MagicMock(status_code=200, url="https://example.com/feed.json", headers={"Content-Type": "application/geo+json"})
        mock_head.return_value = json_resp
        self.assertFalse(is_html_article_url("https://example.com/feed.json"))

        html_resp = MagicMock(status_code=200, url="https://example.com/story", headers={"Content-Type": "text/html; charset=utf-8"})
        mock_head.return_value = html_resp
        self.assertTrue(is_html_article_url("https://example.com/story"))


class NewsImageExtractionTests(TestCase):
    def test_extracts_media_content_and_enclosure_and_img(self):
        e1 = {"media_content": [{"url": "https://cdn.example.com/a.jpg"}]}
        self.assertEqual(_extract_image_from_entry(e1), "https://cdn.example.com/a.jpg")

        e2 = {"enclosures": [{"type": "image/jpeg", "href": "https://cdn.example.com/b.jpg"}]}
        self.assertEqual(_extract_image_from_entry(e2), "https://cdn.example.com/b.jpg")

        e3 = {"summary": '<p>Storm news <img src="/img/snow.png" alt="snow"></p>'}
        self.assertEqual(
            _extract_image_from_entry(e3, base_url="https://news.example.com"),
            "https://news.example.com/img/snow.png",
        )

    def test_extracts_og_and_twitter_image_from_html(self):
        html_doc = (
            '<html><head>'
            '<meta property="og:image" content="https://img.example.com/hero.jpg">'
            '</head></html>'
        )
        self.assertEqual(extract_og_image_from_html(html_doc), "https://img.example.com/hero.jpg")

        tw_doc = '<meta name="twitter:image" content="/assets/storm.jpg">'
        self.assertEqual(
            extract_og_image_from_html(tw_doc, page_url="https://site.example.com/story"),
            "https://site.example.com/assets/storm.jpg",
        )


class NewsFilterAndDedupeTests(TestCase):
    def test_filters_winter_and_dedupes_url_and_title(self):
        entries = [
            {
                "title": "Major winter storm brings heavy snow to Midwest",
                "description": "Blizzard warnings issued.",
                "url": "https://npr.org/story-1",
                "_ts": 200.0,
            },
            {
                "title": "Major winter storm brings heavy snow to Midwest",
                "description": "Duplicate title different URL.",
                "url": "https://cbs.com/story-1-copy",
                "_ts": 190.0,
            },
            {
                "title": "Celebrity awards show recap",
                "description": "Red carpet fashion.",
                "url": "https://npr.org/entertainment",
                "_ts": 300.0,
            },
            {
                "title": "Extreme cold wave triggers power outage risk",
                "description": "Warming centers open.",
                "url": "https://guardian.com/cold",
                "_ts": 250.0,
            },
        ]
        out = filter_and_dedupe_articles(entries, category="snowfall")
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["url"], "https://guardian.com/cold")
        self.assertEqual(out[1]["url"], "https://npr.org/story-1")
