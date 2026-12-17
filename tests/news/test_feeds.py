import unittest

from watchtower.news.feeds import parse

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>T</title>
<item><title>Older &amp; wiser</title><link>https://example.com/a</link>
<description><![CDATA[<p>Hello <b>world</b></p>]]></description><pubDate>Mon, 07 Dec 2026 10:00:00 +0000</pubDate></item>
<item><title>Newer</title><link>https://example.com/b</link><pubDate>Mon, 07 Dec 2026 11:00:00 +0000</pubDate></item>
<item><title>No link</title></item>
</channel></rss>"""

ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom story</title>
<link rel="alternate" href="https://example.com/atom"/><updated>2026-12-07T09:30:00Z</updated>
<summary>Short</summary></entry></feed>"""

SITEMAP = b"""<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
 xmlns:news="http://www.google.com/schemas/sitemap-news/0.9"><url><loc>https://example.com/s</loc>
<news:news><news:publication_date>2026-12-07T08:00:00+01:00</news:publication_date>
<news:title>Sitemap story</news:title></news:news></url></urlset>"""


class ParseTests(unittest.TestCase):
    def test_rss_newest_first_and_cleaned(self):
        items = parse(RSS)
        self.assertEqual([i.url for i in items], ["https://example.com/b", "https://example.com/a"])
        self.assertEqual(items[1].title, "Older & wiser")
        self.assertEqual(items[1].summary, "Hello world")

    def test_atom(self):
        (item,) = parse(ATOM)
        self.assertEqual((item.url, item.title, item.summary), ("https://example.com/atom", "Atom story", "Short"))
        self.assertIsNotNone(item.published)

    def test_news_sitemap(self):
        (item,) = parse(SITEMAP)
        self.assertEqual((item.url, item.title), ("https://example.com/s", "Sitemap story"))
        self.assertEqual(item.published, 1796626800.0)


if __name__ == "__main__":
    unittest.main()
