"""SQLite state: seen stories and feed cache headers."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from ..db import connect

SCHEMA = """
create table if not exists seen(url text primary key, source text, first_seen real);
create table if not exists feed_state(source text primary key, etag text, last_modified text,
    last_poll real, failures integer default 0);
"""


class Store:
    def __init__(self, path: str | Path = "watchtower.sqlite3"):
        self.db = connect(path)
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


    def commit(self) -> None:
        self.db.commit()
