"""Poll pages, compare with the last good snapshot, and send alerts."""
from __future__ import annotations

import html
import json
import os
import re
import sqlite3
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from .diff import Change, compare, keyword_hits
from .extract import Snapshot, extract

USER_AGENT = "page-watch/0.1 (+https://github.com/nensinga/page-watch)"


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
    def __init__(self, path: str = "page-watch.sqlite3"):
        self.db = sqlite3.connect(path)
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
    def __init__(self, pages: list[Page], store: Store, send=None, log=print, fetcher=fetch):
        self.pages, self.store, self.log, self.fetch = pages, store, log, fetcher
        self.send = send or (lambda text: print("ALERT\n" + text + "\n"))

    @classmethod
    def from_config(cls, path: str) -> "Watcher":
        with open(path, encoding="utf-8") as handle:
            config = json.load(handle)
        pages = [Page(**p) for p in config["pages"]]
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        chat = str(config.get("telegram_chat_id", os.environ.get("TELEGRAM_CHAT_ID", "")))
        send = (lambda text: telegram(token, chat, text)) if token and chat else None
        return cls(pages, Store(config.get("database", "page-watch.sqlite3")), send)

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
        try:
            self.send(format_alert(page, change, hits))
        except Exception as error:
            self.log(f"[{page.name}] alert failed: {error!r}")
        return change

    def run_forever(self, tick: float = 5) -> None:
        self.log(f"watching {len(self.pages)} pages")
        while True:
            now = time.time()
            for page in self.pages:
                if self.store.due(page, now):
                    self.check(page)
            time.sleep(tick)


def telegram(token: str, chat_id: str, text: str) -> None:
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text, "parse_mode": "HTML"}).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=20) as response:
        if not json.load(response).get("ok"):
            raise RuntimeError("Telegram refused the message")
