"""SQLite state: seen stories, feed cache headers, and the alert outbox."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

SCHEMA = """
create table if not exists seen(url text primary key, source text, first_seen real);
create table if not exists feed_state(source text primary key, etag text, last_modified text,
    last_poll real, failures integer default 0);
create table if not exists outbox(id integer primary key, text text, created real, attempts integer default 0,
    next_try real default 0, sent real, error text);
"""


class Store:
    def __init__(self, path: str | Path = "news-watch.sqlite3"):
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def is_new(self, url: str) -> bool:
        return self.db.execute("select 1 from seen where url=?", (url,)).fetchone() is None

    def mark_seen(self, url: str, source: str) -> None:
        self.db.execute("insert or ignore into seen values(?,?,?)", (url, source, time.time()))

    def has_seen_source(self, source: str) -> bool:
        return self.db.execute("select 1 from seen where source=? limit 1", (source,)).fetchone() is not None

    def feed_state(self, source: str) -> sqlite3.Row | None:
        return self.db.execute("select * from feed_state where source=?", (source,)).fetchone()

    def save_feed_state(self, source: str, etag: str | None, last_modified: str | None, ok: bool) -> None:
        self.db.execute(
            "insert into feed_state(source,etag,last_modified,last_poll,failures) values(?,?,?,?,?) "
            "on conflict(source) do update set etag=excluded.etag, last_modified=excluded.last_modified, "
            "last_poll=excluded.last_poll, failures=case when ? then 0 else feed_state.failures+1 end",
            (source, etag, last_modified, time.time(), 0 if ok else 1, ok))

    def enqueue(self, text: str) -> None:
        self.db.execute("insert into outbox(text,created) values(?,?)", (text, time.time()))

    def due_alerts(self, now: float | None = None) -> list[sqlite3.Row]:
        now = time.time() if now is None else now
        return self.db.execute("select * from outbox where sent is null and next_try<=? and attempts<20 "
                               "order by id", (now,)).fetchall()

    def mark_sent(self, alert_id: int) -> None:
        self.db.execute("update outbox set sent=? where id=?", (time.time(), alert_id))

    def mark_failed(self, alert_id: int, error: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        attempts = self.db.execute("select attempts from outbox where id=?", (alert_id,)).fetchone()[0] + 1
        delay = min(300, 5 * 2 ** attempts)  # exponential backoff, capped at five minutes
        self.db.execute("update outbox set attempts=?, next_try=?, error=? where id=?",
                        (attempts, now + delay, error[:300], alert_id))

    def commit(self) -> None:
        self.db.commit()
