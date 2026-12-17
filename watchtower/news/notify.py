"""Alert text for a news story."""
from __future__ import annotations

import html

from .feeds import Item


def format_alert(source: str, item: Item, matched: str | None = None, reason: str | None = None) -> str:
    lines = [f"<b>{html.escape(item.title or item.url)}</b>", f"{html.escape(source)}"]
    if matched and matched != "*":
        lines[-1] += f" · keyword: {html.escape(matched)}"
    if reason:
        lines.append(f"<i>{html.escape(reason)}</i>")
    lines.append(html.escape(item.url))
    return "\n".join(lines)

