import io
import json
import os
import unittest
import urllib.error
from unittest import mock

from watchtower.__main__ import build
from watchtower.delivery import GIVE_UP_AFTER, Outbox, Rejected, Telegram


class Recorder:
    def __init__(self, fail=0, reject=()):
        self.sent, self.fail, self.reject = [], fail, reject

    def send(self, text):
        if text in self.reject:
            raise Rejected("can't parse entities")
        if self.fail:
            self.fail -= 1
            raise RuntimeError("telegram down")
        self.sent.append(text)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class OutboxTests(unittest.TestCase):
    def make(self, notifier):
        self.clock = Clock()
        return Outbox(":memory:", notifier, log=lambda *_: None, clock=self.clock)

    def test_alerts_from_every_tool_go_out_in_order(self):
        notifier = Recorder()
        outbox = self.make(notifier)
        outbox.sender("news")("a")
        outbox.sender("pages")("b")
        outbox.sender("jobs")("c")
        self.assertEqual((outbox.deliver(), notifier.sent), (3, ["a", "b", "c"]))
        self.assertEqual(outbox.deliver(), 0)

    def test_failed_alert_holds_back_newer_ones_until_it_is_sent(self):
        notifier = Recorder(fail=1)
        outbox = self.make(notifier)
        send = outbox.sender("news")
        send("first")
        send("second")
        self.assertEqual(outbox.deliver(), 0)
        self.assertEqual(outbox.deliver(), 0)   # still waiting for the retry
        self.clock.now += 6
        self.assertEqual((outbox.deliver(), notifier.sent), (2, ["first", "second"]))

    def test_message_telegram_refuses_is_skipped(self):
        notifier = Recorder(reject=("<b>broken",))
        outbox = self.make(notifier)
        send = outbox.sender("pages")
        send("<b>broken")
        send("fine")
        self.assertEqual((outbox.deliver(), notifier.sent, outbox.waiting()), (1, ["fine"], 0))

    def test_gives_up_after_many_attempts(self):
        outbox = self.make(Recorder(fail=10 ** 6))
        outbox.sender("news")("x")
        for _ in range(GIVE_UP_AFTER + 2):
            outbox.deliver()
            self.clock.now += 301
        self.assertEqual(outbox.waiting(), 0)


class TelegramTests(unittest.TestCase):
    def reply(self, code, body):
        def opener(*args, **kwargs):
            if code == 200:
                return io.BytesIO(json.dumps(body).encode())
            raise urllib.error.HTTPError("url", code, "error", {}, io.BytesIO(json.dumps(body).encode()))
        return opener

    def test_ok(self):
        Telegram("t", "1", opener=self.reply(200, {"ok": True})).send("hi")

    def test_bad_markup_is_rejected_for_good(self):
        with self.assertRaises(Rejected):
            Telegram("t", "1", opener=self.reply(400, {"description": "can't parse entities"})).send("<b>")

    def test_rate_limit_is_retried(self):
        with self.assertRaisesRegex(RuntimeError, "retry after 7s"):
            Telegram("t", "1", opener=self.reply(429, {"description": "Too Many Requests",
                                                       "parameters": {"retry_after": 7}})).send("x")


class BuildTests(unittest.TestCase):
    def test_one_config_builds_every_section_it_has(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            config = {"database": ":memory:",
                      "news": {"sources": [{"name": "HN", "url": "https://hnrss.org/frontpage"}]},
                      "pages": [{"name": "Shop", "url": "https://shop.test/"}]}
            watchers, outbox = build(config, log=lambda *_: None)
            self.assertEqual(list(watchers), ["news", "pages"])
            self.assertEqual(list(build(config, only=["pages"], log=lambda *_: None)[0]), ["pages"])
            watchers["pages"].send("hello")
            self.assertEqual(outbox.waiting(), 1)

    def test_empty_config_stops(self):
        with self.assertRaises(SystemExit):
            build({"database": ":memory:"}, log=lambda *_: None)


if __name__ == "__main__":
    unittest.main()
