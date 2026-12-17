import unittest

from watchtower.jobs.sources import parse_budget, parse_freelancer

FEED = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title><![CDATA[Telegram bot for price alerts]]></title>
<link>https://www.freelancer.com/projects/python/telegram-bot.html</link>
<description><![CDATA[Need a bot that watches 5 shops... (Budget: $250 - $750 USD, Jobs: Python, Telegram API)]]></description>
<pubDate>Sun, 06 Dec 2026 20:52:29 -0500</pubDate><guid isPermaLink="false">Freelancer_project_1</guid></item>
</channel></rss>"""


class BudgetTests(unittest.TestCase):
    def test_fixed_and_hourly(self):
        self.assertEqual(parse_budget("x (Budget: $250 - $750 USD, Jobs: A)"), ("$250 - $750 USD", 750.0, False))
        self.assertEqual(parse_budget("x (Budget: $15 - $25 USD, Jobs: A)")[2], True)
        self.assertEqual(parse_budget("x (Budget: ₹750 - ₹1250 INR, Jobs: A)"), ("₹750 - ₹1250 INR", 14.38, True))
        self.assertEqual(parse_budget("x (Budget: $1,500 - $3,000 AUD, Jobs: A (B))")[1], 1950.0)
        self.assertEqual(parse_budget("no budget here"), ("", None, False))


class FeedTests(unittest.TestCase):
    def test_parse(self):
        (job,) = parse_freelancer(FEED)
        self.assertEqual(job.id, "Freelancer_project_1")
        self.assertEqual(job.title, "Telegram bot for price alerts")
        self.assertEqual(job.usd_max, 750.0)
        self.assertFalse(job.hourly)


if __name__ == "__main__":
    unittest.main()
