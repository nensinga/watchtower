"""News feeds: due sources -> new items -> keyword and AI filters -> alert."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from . import feeds
from .filters import AIFilter, KeywordRule
from .notify import format_alert
from .store import Store


@dataclass
class Source:
    name: str
    url: str
    poll_seconds: int = 120
    rule: KeywordRule = field(default_factory=KeywordRule)
    ai: bool = False


def load_config(config: dict) -> dict:
    """Turn the "news" section of the config into Source objects."""
    config = dict(config)
    default = config.get("keywords", {})
    config["sources"] = [
        Source(s["name"], s["url"], int(s.get("poll_seconds", 120)),
               KeywordRule(**s.get("keywords", default)), bool(s.get("ai", config.get("ai", {}).get("enabled"))))
        for s in config["sources"]]
    return config


class Watcher:
    def __init__(self, config: dict, store: Store, send, ai: AIFilter | None = None, log=print):
        self.sources: list[Source] = config["sources"]
        self.store, self.send, self.ai, self.log = store, send, ai, log

    @classmethod
    def from_config(cls, section: dict, database: str, send, log=print) -> "Watcher":
        config = load_config(section)
        ai_cfg = config.get("ai", {})
        key = os.environ.get(ai_cfg.get("api_key_env", "OPENAI_API_KEY"), "")
        ai = AIFilter(key, ai_cfg["question"], ai_cfg.get("model", "gpt-4o-mini")) if key and ai_cfg.get("question") else None
        return cls(config, Store(database), send, ai, log)

    def due(self, now: float) -> list[Source]:
        due = []
        for source in self.sources:
            state = self.store.feed_state(source.name)
            failures = state["failures"] if state else 0
            wait = source.poll_seconds * min(2 ** failures, 16)  # back off from failing feeds
            if not state or now - (state["last_poll"] or 0) >= wait:
                due.append(source)
        return due

    def poll(self, source: Source) -> int:
        state = self.store.feed_state(source.name)
        try:
            result = feeds.fetch(source.url, state["etag"] if state else None, state["last_modified"] if state else None)
            items = [] if result.status == 304 else feeds.parse(result.body)
        except Exception as error:  # one broken feed must never stop the others
            self.store.save_feed_state(source.name, state["etag"] if state else None,
                                       state["last_modified"] if state else None, ok=False)
            self.log(f"[{source.name}] fetch failed: {error!r}")
            return 0
        first_run = not self.store.has_seen_source(source.name)
        alerts = 0
        for item in reversed(items):  # oldest first, so alerts arrive in publishing order
            if not self.store.is_new(item.url):
                continue
            self.store.mark_seen(item.url, source.name)
            if first_run:
                continue  # the first poll only learns what already exists
            matched = source.rule.match(item)
            if not matched:
                continue
            reason = None
            if source.ai and self.ai:
                try:
                    verdict = self.ai.judge(item)
                except Exception as error:
                    self.log(f"[{source.name}] AI check failed, alerting anyway: {error!r}")
                else:
                    if not verdict.keep:
                        self.log(f"[{source.name}] AI rejected: {item.title} ({verdict.reason})")
                        continue
                    reason = verdict.reason
            self.send(format_alert(source.name, item, matched, reason))
            alerts += 1
        self.store.save_feed_state(source.name, result.etag, result.last_modified, ok=True)
        self.store.commit()
        if first_run:
            self.log(f"[{source.name}] learned {len(items)} existing stories")
        return alerts

    def tick(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        for source in self.due(now):
            self.poll(source)
