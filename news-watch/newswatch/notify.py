"""Telegram delivery with an outbox, so alerts survive Telegram outages and restarts."""
from __future__ import annotations

import html
import json
import urllib.parse
import urllib.request

from .feeds import Item


def format_alert(source: str, item: Item, matched: str | None = None, reason: str | None = None) -> str:
    lines = [f"<b>{html.escape(item.title or item.url)}</b>", f"{html.escape(source)}"]
    if matched and matched != "*":
        lines[-1] += f" · keyword: {html.escape(matched)}"
    if reason:
        lines.append(f"<i>{html.escape(reason)}</i>")
    lines.append(html.escape(item.url))
    return "\n".join(lines)


class Telegram:
    def __init__(self, token: str, chat_id: str, timeout: float = 20):
        self.token, self.chat_id, self.timeout = token, chat_id, timeout

    def send(self, text: str) -> None:
        data = urllib.parse.urlencode({"chat_id": self.chat_id, "text": text, "parse_mode": "HTML",
                                       "disable_web_page_preview": "false"}).encode()
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        with urllib.request.urlopen(urllib.request.Request(url, data), timeout=self.timeout) as response:
            result = json.load(response)
        if not result.get("ok"):
            raise RuntimeError(f"Telegram refused the message: {result.get('description')}")


class ConsoleNotifier:
    """Used when no Telegram token is configured: prints alerts instead."""

    def send(self, text: str) -> None:
        print("ALERT\n" + text + "\n")
