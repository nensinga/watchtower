"""Collect jobs, check fit, alert on good ones, and report what a week of jobs looked like."""
from __future__ import annotations

import html
import json
import os
import sqlite3
import time
import urllib.parse
import urllib.request

from . import sources
from .fit import DEFAULT_KEYWORDS, FitChecker, worth_checking
from .sources import Job


class Store:
    def __init__(self, path: str = "job-scout.sqlite3"):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            create table if not exists jobs(id text primary key, source text, title text, link text, text text,
              budget text, usd_max real, hourly integer, posted real, seen real, checked integer default 0,
              fit text, risk text, reason text, tries integer default 0, alerted real);
            create table if not exists meta(k text primary key, v real);""")

    def add(self, job: Job, checkable: bool) -> bool:
        return self.db.execute(
            "insert or ignore into jobs(id,source,title,link,text,budget,usd_max,hourly,posted,seen,checked) "
            "values(?,?,?,?,?,?,?,?,?,?,?)",
            (job.id, job.source, job.title, job.link, job.text, job.budget, job.usd_max, int(job.hourly),
             job.posted, time.time(), int(checkable))).rowcount == 1

    def ids(self, source: str) -> set[str]:
        return {r[0] for r in self.db.execute("select id from jobs where source=?", (source,))}

    def meta(self, key: str, default: float = 0) -> float:
        row = self.db.execute("select v from meta where k=?", (key,)).fetchone()
        return row[0] if row else default

    def set_meta(self, key: str, value: float) -> None:
        self.db.execute("insert or replace into meta values(?,?)", (key, value))


def telegram(token: str, chat_id: str, text: str) -> None:
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                                   "disable_web_page_preview": "true"}).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=20) as r:
        if not json.load(r).get("ok"):
            raise RuntimeError("Telegram refused the message")


def format_alert(row: sqlite3.Row) -> str:
    size = f" (~${row['usd_max']:.0f}{'/h' if row['hourly'] else ''})" if row["usd_max"] else ""
    return (f"<b>{html.escape(row['title'][:200])}</b>\n{row['fit'].upper()} fit · {row['source']}"
            f"{' · ' + html.escape(row['budget']) + size if row['budget'] else ''}\n"
            f"<i>{html.escape(row['reason'])}</i>\n{html.escape(row['link'])}")


class Scout:
    def __init__(self, config: dict, store: Store, checker: FitChecker | None, send=None, log=print):
        self.config, self.store, self.checker, self.log = config, store, checker, log
        self.send = send
        self.keywords = config.get("keywords", DEFAULT_KEYWORDS)
        self.cap = float(config.get("ai_budget_usd_per_month", 2.0))
        self.min_usd = float(config.get("min_budget_usd", 0))

    @classmethod
    def from_config(cls, path: str) -> "Scout":
        with open(path, encoding="utf-8") as handle:
            config = json.load(handle)
        key = os.environ.get("OPENAI_API_KEY", "")
        checker = FitChecker(key, config["profile"], config.get("model", "gpt-4o-mini")) if key else None
        token, chat = os.environ.get("TELEGRAM_BOT_TOKEN", ""), str(config.get("telegram_chat_id", ""))
        send = (lambda text: telegram(token, chat, text)) if token and chat else None
        return cls(config, Store(config.get("database", "job-scout.sqlite3")), checker, send)

    def collect(self) -> int:
        added = 0
        wanted = self.config.get("sources", ["freelancer", "hn"])
        batches = []
        if "freelancer" in wanted:
            batches.append(sources.freelancer)
        if "hn" in wanted and time.time() - self.store.meta("hn_last") > 3600:
            self.store.set_meta("hn_last", time.time())
            batches.append(lambda: sources.hacker_news(self.store.ids("hn")))
        for batch in batches:
            try:
                jobs = batch()
            except Exception as error:
                self.log(f"source failed: {error!r}")
                continue
            for job in jobs:
                too_small = job.usd_max is not None and not job.hourly and job.usd_max < self.min_usd
                added += self.store.add(job, worth_checking(job, self.keywords) and not too_small)
            self.store.db.commit()
        return added

    def check(self, limit: int = 40) -> int:
        if not self.checker:
            return 0
        month = time.strftime("%Y%m")
        rows = self.store.db.execute("select id,source,title,text,budget from jobs where checked=1 and fit is null "
                                     "and tries<3 order by posted desc limit ?", (limit,)).fetchall()
        done = 0
        for job_id, source, title, text, budget in rows:
            if self.store.meta(f"ai_usd_{month}") >= self.cap:
                self.log("monthly AI budget reached; pausing fit checks")
                break
            self.store.db.execute("update jobs set tries=tries+1 where id=?", (job_id,))
            try:
                fit = self.checker.check(Job(job_id, source, title, "", text, 0, budget))
            except Exception as error:
                self.log(f"fit check failed: {error!r}")
                break
            self.store.set_meta(f"ai_usd_{month}", self.store.meta(f"ai_usd_{month}") + fit.cost_usd)
            self.store.db.execute("update jobs set fit=?,risk=?,reason=? where id=?", (fit.fit, fit.risk, fit.reason, job_id))
            self.store.db.commit()
            done += 1
        return done

    def alert(self) -> int:
        self.store.db.row_factory = sqlite3.Row
        rows = self.store.db.execute("select * from jobs where fit in ('strong','buildable') and risk='none' "
                                     "and alerted is null order by posted").fetchall()
        self.store.db.row_factory = None
        sent = 0
        for row in rows:
            text = format_alert(row)
            try:
                self.send(text) if self.send else print("MATCH\n" + text + "\n")
            except Exception as error:
                self.log(f"alert failed, will retry: {error!r}")
                break
            self.store.db.execute("update jobs set alerted=? where id=?", (time.time(), row["id"]))
            self.store.db.commit()
            sent += 1
        return sent

    def run_once(self) -> tuple[int, int, int]:
        return self.collect(), self.check(), self.alert()

    def report(self) -> str:
        db = self.store.db
        out = []
        for source in ("freelancer", "hn"):
            total, checkable = db.execute("select count(*), coalesce(sum(checked),0) from jobs where source=?",
                                          (source,)).fetchone()
            out.append(f"{source}: {total} jobs seen, {checkable} worth an AI check")
            for fit, risk, count in db.execute("select fit,risk,count(*) from jobs where source=? and fit is not null "
                                               "group by 1,2 order by 3 desc", (source,)):
                out.append(f"   {fit:<9} {risk:<11} {count}")
        out.append(f"AI spend this month: ${self.store.meta('ai_usd_' + time.strftime('%Y%m')):.3f}")
        return "\n".join(out)
