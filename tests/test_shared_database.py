"""Every watcher and the outbox in one SQLite file, the way `python -m watchtower` runs them."""
import os
import tempfile
import unittest
from unittest import mock

from watchtower.delivery import Outbox
from watchtower.jobs.app import Scout, Store as JobStore
from watchtower.news import feeds
from watchtower.news.filters import KeywordRule
from watchtower.news.store import Store as NewsStore
from watchtower.news.watcher import Source, Watcher as NewsWatcher
from watchtower.pages.watcher import Page, Store as PageStore, Watcher as PageWatcher

from .jobs.test_app import FakeChecker, job


def rss(*titles):
    items = "".join(f"<item><title>{t}</title><link>https://x.test/{i}</link></item>" for i, t in enumerate(titles))
    return f"<rss><channel>{items}</channel></rss>".encode()


class Recorder:
    def __init__(self):
        self.sent = []

    def send(self, text):
        self.sent.append(text)


class SharedDatabaseTests(unittest.TestCase):
    def test_all_watchers_and_the_outbox_write_to_one_file(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "watchtower.sqlite3")
        notifier = Recorder()
        outbox = Outbox(path, notifier, log=lambda *_: None)
        news = NewsWatcher({"sources": [Source("Feed", "https://x.test/feed", rule=KeywordRule(include=["launch"]))]},
                           NewsStore(path), outbox.sender("news"), log=lambda *_: None)
        html = {"page": "<html><body><p>" + "word " * 20 + "</p></body></html>"}
        pages = PageWatcher([Page("Shop", "https://shop.test/", min_words=5)], PageStore(path), outbox.sender("pages"),
                            log=lambda *_: None, fetcher=lambda url: html["page"])
        jobs = Scout({"sources": ["freelancer"]}, JobStore(path), FakeChecker(), outbox.sender("jobs"), log=lambda *_: None)
        try:
            for body in (rss("seed"), rss("seed", "Big launch")):
                with mock.patch.object(feeds, "fetch", return_value=feeds.FetchResult(200, body)):
                    news.poll(news.sources[0])   # used to fail with "database is locked"
            pages.check(pages.pages[0])
            html["page"] = html["page"].replace("</body>", "<p>New: robot hamster arrives Friday</p></body>")
            pages.check(pages.pages[0])
            with mock.patch("watchtower.jobs.sources.freelancer", return_value=[job(1, "Telegram bot for prices")]):
                jobs.run_once()
            self.assertEqual(outbox.deliver(), 3)
            self.assertEqual([t.split("\n")[0] for t in notifier.sent],
                             ["<b>Big launch</b>", "<b>Shop changed</b>", "<b>Telegram bot for prices</b>"])
        finally:
            for db in (outbox.db, news.store.db, pages.store.db, jobs.store.db):
                db.close()


if __name__ == "__main__":
    unittest.main()
