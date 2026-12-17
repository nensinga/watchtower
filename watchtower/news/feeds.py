"""Fetch and parse RSS 2.0, Atom and Google News sitemaps into one item shape."""
from __future__ import annotations

import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

USER_AGENT = "watchtower-alerts/1.0 (+https://github.com/nensinga/watchtower-alerts)"
MAX_BYTES = 10_000_000


@dataclass(frozen=True)
class Item:
    url: str
    title: str
    summary: str = ""
    published: float | None = None


@dataclass
class FetchResult:
    status: int
    body: bytes = b""
    etag: str | None = None
    last_modified: str | None = None


def fetch(url: str, etag: str | None = None, last_modified: str | None = None, timeout: float = 20) -> FetchResult:
    """Conditional GET: unchanged feeds cost the publisher a 304 instead of a full download."""
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return FetchResult(response.status, response.read(MAX_BYTES),
                               response.headers.get("ETag"), response.headers.get("Last-Modified"))
    except urllib.error.HTTPError as error:
        if error.code == 304:
            return FetchResult(304, etag=etag, last_modified=last_modified)
        raise


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    raw = "".join(element.itertext())
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()


def _child(element: ET.Element, *names: str) -> ET.Element | None:
    for child in element.iter():
        if child is not element and _local(child.tag) in names:
            return child
    return None


def _date(value: str) -> float | None:
    value = value.strip()
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).timestamp()
    except (TypeError, ValueError):
        pass
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def parse(body: bytes) -> list[Item]:
    """Return items newest-first where dates are known. Unknown formats return []."""
    root = ET.fromstring(body.lstrip())
    kind = _local(root.tag)
    items: list[Item] = []
    if kind == "rss" or kind == "rdf":
        for node in (n for n in root.iter() if _local(n.tag) == "item"):
            link = _text(_child(node, "link")) or _text(_child(node, "guid"))
            items.append(Item(link, _text(_child(node, "title")), _text(_child(node, "description"))[:600],
                              _date(_text(_child(node, "pubdate", "date")))))
    elif kind == "feed":
        for node in (n for n in root if _local(n.tag) == "entry"):
            link_node = next((n for n in node if _local(n.tag) == "link" and n.get("rel", "alternate") == "alternate"), None)
            link = link_node.get("href", "") if link_node is not None else ""
            items.append(Item(link, _text(_child(node, "title")), _text(_child(node, "summary", "content"))[:600],
                              _date(_text(_child(node, "published", "updated")))))
    elif kind == "urlset":
        for node in (n for n in root if _local(n.tag) == "url"):
            news = _child(node, "news")
            title = _text(_child(news, "title")) if news is not None else ""
            date = _text(_child(news, "publication_date")) if news is not None else _text(_child(node, "lastmod"))
            items.append(Item(_text(_child(node, "loc")), title, "", _date(date)))
    items = [item for item in items if item.url.startswith(("http://", "https://"))]
    return sorted(items, key=lambda item: item.published or 0, reverse=True)
