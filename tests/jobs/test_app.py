import json
import unittest
from unittest import mock

from watchtower.jobs import sources
from watchtower.jobs.app import Scout, Store
from watchtower.jobs.fit import Fit, parse_fit, worth_checking
from watchtower.jobs.sources import Job


def job(i, title, usd=300.0, hourly=False):
    return Job(f"j{i}", "freelancer", title, f"https://x.test/{i}", title, i, f"${usd}", usd, hourly)


class FakeChecker:
    def check(self, job):
        if "wallet" in job.title:
            return Fit("buildable", "holds_funds", "Moves money.", .001)
        if "bot" in job.title or "monitor" in job.title:
            return Fit("strong", "none", "Monitoring job.", .001)
        return Fit("no", "none", "Not a match.", .001)


class ScoutTests(unittest.TestCase):
    def scout(self, **config):
        sent = []
        scout = Scout({"sources": ["freelancer"], **config}, Store(":memory:"), FakeChecker(), sent.append,
                      log=lambda *_: None)
        return scout, sent

    def test_end_to_end(self):
        scout, sent = self.scout(min_budget_usd=100)
        jobs = [job(1, "Telegram bot for alerts"), job(2, "Logo design"), job(3, "Python wallet sweeper"),
                job(4, "Website monitor", usd=30), job(5, "Price monitor script", usd=25, hourly=True)]
        with mock.patch.object(sources, "freelancer", return_value=jobs):
            self.assertEqual(scout.run_once(), (5, 3, 2))
            self.assertEqual(scout.run_once(), (0, 0, 0))
        self.assertTrue(any("Telegram bot" in s for s in sent))
        self.assertFalse(any("wallet" in s for s in sent))
        self.assertIn("freelancer: 5 jobs seen, 3 worth an AI check", scout.report())

    def test_budget_cap_pauses_checks(self):
        scout, _ = self.scout(ai_budget_usd_per_month=0.0015)
        with mock.patch.object(sources, "freelancer", return_value=[job(i, f"bot {i}") for i in range(5)]):
            scout.collect()
        self.assertEqual(scout.check(), 2)


class FitTests(unittest.TestCase):
    def test_prefilter(self):
        self.assertTrue(worth_checking(job(1, "Build a Telegram bot")))
        self.assertFalse(worth_checking(job(1, "Write a film script")))
        self.assertFalse(worth_checking(job(1, "")))

    def test_parse_fit(self):
        payload = {"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(
            {"fit": "strong", "risk": "none", "reason": "Alerts job."})}]}],
            "usage": {"input_tokens": 1000, "output_tokens": 100}}
        fit = parse_fit(payload)
        self.assertTrue(fit.alert)
        self.assertAlmostEqual(fit.cost_usd, 0.00021)


if __name__ == "__main__":
    unittest.main()
