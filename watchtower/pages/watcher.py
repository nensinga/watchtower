"""Poll pages, compare with the last good snapshot, and send alerts."""
from __future__ import annotations

import html
import json
import re
import sqlite3
import time
import urllib.request
from dataclasses import dataclass, field

from .diff import Change, compare, keyword_hits
from .extract import Snapshot, extract
from ..db import connect

USER_AGENT = "watchtower-alerts/1.0 (+https://github.com/nensinga/watchtower-alerts)"


@dataclass
class Page:
    name: str
    url: str
    interval: int = 300
    element_id: str | None = None
    keywords: list[str] = field(default_factory=list)
    new_words_only: bool = True
    watch_images: bool = True
    min_words: int = 10
    ignore: list[str] = field(default_factory=list)


def fetch(url: str, timeout: float = 30) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read(8_000_000).decode(charset, "replace")


class Store:
    def __init__(self, path: str = "watchtower.sqlite3"):
        self.db = connect(path)
        self.db.executescript("""
            create table if not exists snapshots(page text primary key, lines text, images text, taken real);
            create table if not exists words(page text, word text, primary key(page, word));
            create table if not exists checks(page text primary key, last real, failures integer default 0);
            create table if not exists changes(id integer primary key, page text, at real, added text, images text);""")

    def snapshot(self, page: str) -> Snapshot | None:
        row = self.db.execute("select lines, images from snapshots where page=?", (page,)).fetchone()
        return Snapshot(json.loads(row[0]), json.loads(row[1])) if row else None

    def save(self, page: str, snap: Snapshot) -> None:
        self.db.execute("insert or replace into snapshots values(?,?,?,?)",
                        (page, json.dumps(snap.lines), json.dumps(snap.images), time.time()))
        self.db.executemany("insert or ignore into words values(?,?)", [(page, w) for w in snap.words])

    def known_words(self, page: str) -> set[str]:
        return {r[0] for r in self.db.execute("select word from words where page=?", (page,))}

    def record(self, page: str, change: Change) -> None:
        self.db.execute("insert into changes(page,at,added,images) values(?,?,?,?)",
                        (page, time.time(), json.dumps(change.added_lines), json.dumps(change.new_images)))

    def checked(self, page: str, ok: bool) -> None:
        self.db.execute("insert into checks values(?,?,?) on conflict(page) do update set last=excluded.last, "
                        "failures=case when ? then 0 else checks.failures+1 end", (page, time.time(), 0 if ok else 1, ok))
        self.db.commit()

    def due(self, page: Page, now: float) -> bool:
        row = self.db.execute("select last, failures from checks where page=?", (page.name,)).fetchone()
        return not row or now - row[0] >= page.interval * min(2 ** row[1], 12)


def format_alert(page: Page, change: Change, hits: list[str]) -> str:
    out = [f"<b>{html.escape(page.name)} changed</b>"]
    if hits:
        out.append("Keywords: " + ", ".join(html.escape(h) for h in hits))
    for line in change.added_lines[:8]:
        out.append("➕ " + html.escape(line[:300]))
    if len(change.added_lines) > 8:
        out.append(f"…and {len(change.added_lines) - 8} more lines")
    for image in change.new_images[:3]:
        out.append(f'🖼 <a href="{html.escape(image)}">new image</a>')
    out.append(html.escape(page.url))
    return "\n".join(out)


class Watcher:
    def __init__(self, pages: list[Page], store: Store, send, log=print, fetcher=fetch):
        self.pages, self.store, self.send, self.log, self.fetch = pages, store, send, log, fetcher

    @classmethod
    def from_config(cls, section: list, database: str, send, log=print) -> "Watcher":
        return cls([Page(**p) for p in section], Store(database), send, log)

    def check(self, page: Page) -> Change | None:
        try:
            new = extract(self.fetch(page.url), page.url, page.element_id)
        except Exception as error:
            self.store.checked(page.name, ok=False)
            self.log(f"[{page.name}] fetch failed: {error!r}")
            return None
        old = self.store.snapshot(page.name)
        if old is None:
            self.store.save(page.name, new)
            self.store.checked(page.name, ok=True)
            self.log(f"[{page.name}] first snapshot: {len(new.lines)} lines, {len(new.images)} images")
            return None
        change = compare(old, new, self.store.known_words(page.name), min_words=page.min_words,
                         new_words_only=page.new_words_only, ignore=[re.compile(p, re.I) for p in page.ignore])
        if change is None:
            self.log(f"[{page.name}] page looked incomplete, kept the previous snapshot")
            self.store.checked(page.name, ok=False)
            return None
        if not page.watch_images:
            change.new_images = []
        hits = keyword_hits(change, page.keywords) if page.keywords else []
        self.store.save(page.name, new)
        self.store.checked(page.name, ok=True)
        if not change or (page.keywords and not hits):
            return None
        self.store.record(page.name, change)
        self.store.db.commit()
        self.send(format_alert(page, change, hits))
        return change

    def tick(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        for page in self.pages:
            if self.store.due(page, now):
                self.check(page)
