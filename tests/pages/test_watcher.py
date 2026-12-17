import unittest

from watchtower.pages.watcher import Page, Store, Watcher

V1 = "<html><body><h1>Shop</h1><p>Robot dog costs 199 dollars today</p><p>Robot cat costs 149 dollars</p></body></html>"
V2 = V1.replace("</body>", "<p>New: robot hamster arrives Friday</p></body>")


class WatcherTests(unittest.TestCase):
    def test_first_snapshot_then_alert(self):
        pages = {"html": V1}
        sent = []
        watcher = Watcher([Page("Shop", "https://shop.test/", min_words=5)], Store(":memory:"), sent.append,
                          log=lambda *_: None, fetcher=lambda url: pages["html"])
        self.assertIsNone(watcher.check(watcher.pages[0]))
        self.assertFalse(watcher.check(watcher.pages[0]))
        pages["html"] = V2
        change = watcher.check(watcher.pages[0])
        self.assertEqual(change.added_lines, ["New: robot hamster arrives Friday"])
        self.assertIn("hamster", sent[0])

    def test_keywords_gate_alerts(self):
        pages = {"html": V1}
        sent = []
        watcher = Watcher([Page("Shop", "https://shop.test/", min_words=5, keywords=["parrot"])], Store(":memory:"),
                          sent.append, log=lambda *_: None, fetcher=lambda url: pages["html"])
        watcher.check(watcher.pages[0])
        pages["html"] = V2
        self.assertIsNone(watcher.check(watcher.pages[0]))
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
