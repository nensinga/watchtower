"""Turn HTML into what a visitor actually sees: text lines and image URLs."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin

SKIP = {"script", "style", "noscript", "template", "svg", "head"}
BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th", "section", "article",
         "header", "footer", "br", "dt", "dd", "blockquote", "figcaption", "button", "a", "span", "label"}


@dataclass
class Snapshot:
    lines: list[str] = field(default_factory=list)
    images: list[str] = field(default_factory=list)

    @property
    def words(self) -> set[str]:
        return {w.lower() for line in self.lines for w in re.findall(r"[\w'’-]{2,}", line)}


class _Parser(HTMLParser):
    def __init__(self, base_url: str, selector_id: str | None):
        super().__init__(convert_charrefs=True)
        self.base_url, self.selector_id = base_url, selector_id
        self.skip_depth = 0
        self.scope_depth = 0 if selector_id else 1  # >0 means "inside the watched part"
        self.stack: list[str] = []
        self.parts: list[str] = []
        self.snapshot = Snapshot()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("br", "img", "hr", "input", "meta", "link", "source"):
            self._void(tag, attrs)
            return
        self.stack.append(tag)
        if self.selector_id and attrs.get("id") == self.selector_id:
            self.scope_depth = len(self.stack)
        if tag in SKIP:
            self.skip_depth += 1
        if tag in BLOCK:
            self._flush()

    def _void(self, tag, attrs):
        if tag == "br":
            self._flush()
        if tag == "img" and self._in_scope() and not self.skip_depth:
            src = attrs.get("src") or attrs.get("data-src")
            if src and not src.startswith("data:"):
                self.snapshot.images.append(urljoin(self.base_url, src))
            if attrs.get("alt"):
                self.parts.append(" " + attrs["alt"] + " ")

    def handle_endtag(self, tag):
        if tag not in self.stack:
            return
        while self.stack:
            popped = self.stack.pop()
            if popped in SKIP:
                self.skip_depth -= 1
            if popped in BLOCK:
                self._flush()
            if self.selector_id and self.scope_depth > len(self.stack):
                self._flush()
                self.scope_depth = 0
            if popped == tag:
                break

    def handle_data(self, data):
        if self._in_scope() and not self.skip_depth:
            self.parts.append(data)

    def _in_scope(self):
        return self.scope_depth > 0

    def _flush(self):
        line = re.sub(r"\s+", " ", "".join(self.parts)).strip()
        self.parts = []
        if line and (not self.snapshot.lines or self.snapshot.lines[-1] != line):
            self.snapshot.lines.append(line)


def extract(html: str, base_url: str = "", element_id: str | None = None) -> Snapshot:
    """Visible text lines and image URLs. element_id limits it to one part of the page."""
    parser = _Parser(base_url, element_id)
    parser.feed(html)
    parser.close()
    parser._flush()
    parser.snapshot.images = list(dict.fromkeys(parser.snapshot.images))
    return parser.snapshot
