import unittest
from unittest import mock

from newswatch import feeds
from newswatch.filters import KeywordRule, Verdict
from newswatch.store import Store
from newswatch.watcher import Source, Watcher


def rss(*titles):
    items = "".join(f"<item><title>{t}</title><link>https://x.test/{i}</link>"
                    f"<pubDate>Mon, 07 Dec 2026 10:0{i}:00 +0000</pubDate></item>" for i, t in enumerate(titles))
    return f"<rss><channel>{items}</channel></rss>".encode()


class Recorder:
    def __init__(self, fail=0):
        self.sent, self.fail = [], fail

    def send(self, text):
        if self.fail:
            self.fail -= 1
            raise RuntimeError("telegram down")
        self.sent.append(text)


class FakeAI:
    def judge(self, item):
        return Verdict("launch" in item.title.lower(), "checked")


class WatcherTests(unittest.TestCase):
    def make(self, ai=False, notifier=None):
        source = Source("Test", "https://x.test/feed", rule=KeywordRule(include=["launch", "robot"]), ai=ai)
        return Watcher({"sources": [source]}, Store(":memory:"), notifier or Recorder(),
                       FakeAI() if ai else None, log=lambda *_: None)

    def poll(self, watcher, body):
        with mock.patch.object(feeds, "fetch", return_value=feeds.FetchResult(200, body)):
            return watcher.poll(watcher.sources[0])

    def test_first_poll_learns_without_alerting(self):
        watcher = self.make()
        self.assertEqual(self.poll(watcher, rss("Old launch")), 0)
        self.assertEqual(self.poll(watcher, rss("Old launch", "New launch", "Weather")), 1)
        watcher.deliver()
        self.assertIn("New launch", watcher.notifier.sent[0])

    def test_ai_rejects(self):
        watcher = self.make(ai=True)
        self.poll(watcher, rss("seed"))
        self.assertEqual(self.poll(watcher, rss("seed", "Robot dance", "Robot launch")), 1)

    def test_outbox_retries_after_failure(self):
        watcher = self.make(notifier=Recorder(fail=1))
        self.poll(watcher, rss("seed"))
        self.poll(watcher, rss("seed", "Big launch"))
        self.assertEqual(watcher.deliver(), 0)
        watcher.store.db.execute("update outbox set next_try=0")
        self.assertEqual(watcher.deliver(), 1)

    def test_broken_feed_backs_off(self):
        watcher = self.make()
        with mock.patch.object(feeds, "fetch", side_effect=OSError("down")):
            watcher.poll(watcher.sources[0])
        state = watcher.store.feed_state("Test")
        self.assertEqual(state["failures"], 1)
        self.assertEqual(watcher.due(state["last_poll"] + 130), [])
        self.assertEqual(len(watcher.due(state["last_poll"] + 250)), 1)


if __name__ == "__main__":
    unittest.main()
