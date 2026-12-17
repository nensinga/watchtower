"""One way out for every alert: a SQLite outbox, then Telegram (or the console).

Watchers only add alerts to the outbox. Delivery retries with growing pauses, so alerts survive Telegram
outages, rate limits and restarts, in the order they were found.
"""
from __future__ import annotations

import html
import json
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from .db import connect

SCHEMA = """create table if not exists outbox(id integer primary key, tool text, text text, created real,
    attempts integer default 0, next_try real default 0, sent real, error text)"""
GIVE_UP_AFTER = 20   # attempts; with the pause capped at five minutes that is well over an hour


class Rejected(Exception):
    """Telegram refused this message itself (for example broken markup). Sending it again would not help."""


class Telegram:
    def __init__(self, token: str, chat_id: str, timeout: float = 20, opener=urllib.request.urlopen):
        self.token, self.chat_id, self.timeout, self.opener = token, chat_id, timeout, opener

    def send(self, text: str) -> None:
        data = urllib.parse.urlencode({"chat_id": self.chat_id, "text": text, "parse_mode": "HTML",
                                       "disable_web_page_preview": "true"}).encode()
        try:
            with self.opener(f"https://api.telegram.org/bot{self.token}/sendMessage", data,
                             timeout=self.timeout) as response:
                answer = json.load(response)
        except urllib.error.HTTPError as error:
            answer = json.loads(error.read() or b"{}")
            wait = answer.get("parameters", {}).get("retry_after")
            if error.code == 400:
                raise Rejected(answer.get("description", "bad request")) from None
            raise RuntimeError(f"Telegram refused the message: {answer.get('description', error.code)}"
                               + (f" (retry after {wait}s)" if wait else "")) from None
        if not answer.get("ok"):
            raise RuntimeError(f"Telegram refused the message: {answer.get('description')}")


class Console:
    """Prints alerts as plain text. Used until a Telegram bot is set up."""

    def send(self, text: str) -> None:
        plain = re.sub(r"</?(?:b|i|code)>|<a href=\"[^\"]*\">|</a>", "", text)
        print(html.unescape(plain) + "\n", flush=True)


class Outbox:
    def __init__(self, path: str, notifier, log=print, clock=time.time):
        self.db = connect(path)
        self.db.execute(SCHEMA)
        self.notifier, self.log, self.clock = notifier, log, clock

    def sender(self, tool: str):
        """A send function for one watcher: it queues, and deliver() does the sending."""
        def add(text: str) -> None:
            self.db.execute("insert into outbox(tool,text,created) values(?,?,?)", (tool, text, self.clock()))
            self.db.commit()
        return add

    def deliver(self) -> int:
        """Send waiting alerts, oldest first. An alert waiting for its retry holds back the newer ones, so
        alerts never arrive out of order."""
        sent = 0
        waiting = self.db.execute("select id, text, attempts, next_try from outbox where sent is null "
                                  "and attempts<? order by id", (GIVE_UP_AFTER,)).fetchall()
        for alert_id, text, attempts, next_try in waiting:
            if next_try > self.clock():
                break
            try:
                self.notifier.send(text)
            except Rejected as error:
                self.db.execute("update outbox set attempts=?, error=? where id=?",
                                (GIVE_UP_AFTER, repr(error)[:300], alert_id))
                self.db.commit()
                self.log(f"Telegram refused an alert, skipped it: {error}")
                continue
            except Exception as error:
                pause = min(300, 5 * 2 ** attempts)
                self.db.execute("update outbox set attempts=?, next_try=?, error=? where id=?",
                                (attempts + 1, self.clock() + pause, repr(error)[:300], alert_id))
                self.db.commit()
                self.log(f"delivery failed, retrying in {pause}s: {error!r}")
                break
            self.db.execute("update outbox set sent=? where id=?", (self.clock(), alert_id))
            self.db.commit()
            sent += 1
        return sent

    def waiting(self) -> int:
        return self.db.execute("select count(*) from outbox where sent is null and attempts<?",
                               (GIVE_UP_AFTER,)).fetchone()[0]
