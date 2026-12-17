"""Decide what counts as a real change, so half-loaded pages and clocks don't alert."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .extract import Snapshot

NOISE = [
    re.compile(r"^\d{1,2}:\d{2}(:\d{2})?\s*(am|pm)?$", re.I),          # clocks
    re.compile(r"^(updated|last updated|as of)\b.{0,40}$", re.I),     # "updated 3 minutes ago"
    re.compile(r"^\d+\s*(seconds?|minutes?|hours?|days?)\s+ago$", re.I),
    re.compile(r"^[\d,.\s%$€£+-]+$"),                                # bare numbers, prices, counters
    re.compile(r"^[\W_]+$"),                                          # separators and icons only
]


@dataclass
class Change:
    added_lines: list[str] = field(default_factory=list)
    removed_lines: list[str] = field(default_factory=list)
    new_images: list[str] = field(default_factory=list)
    new_words: set[str] = field(default_factory=set)

    def __bool__(self) -> bool:
        return bool(self.added_lines or self.new_images)


def is_noise(line: str, ignore: list[re.Pattern] = ()) -> bool:
    return any(p.search(line) for p in [*NOISE, *ignore])


def compare(old: Snapshot, new: Snapshot, known_words: set[str], *, min_words: int = 10,
            new_words_only: bool = False, ignore: list[re.Pattern] = ()) -> Change | None:
    """None means the new snapshot looks broken (too little text) and should not replace the old one."""
    if len(new.words) < min_words:
        return None
    old_lines = set(old.lines)
    new_lines = set(new.lines)
    change = Change(
        added_lines=[l for l in new.lines if l not in old_lines and not is_noise(l, ignore)],
        removed_lines=[l for l in old.lines if l not in new_lines and not is_noise(l, ignore)],
        new_images=[i for i in new.images if i not in set(old.images)],
    )
    change.new_words = new.words - known_words
    if new_words_only:
        # Reordered or reworded content made of words the page has used before is not news.
        change.added_lines = [l for l in change.added_lines if Snapshot([l]).words & change.new_words]
    return change


def keyword_hits(change: Change, keywords: list[str]) -> list[str]:
    text = "\n".join(change.added_lines).lower()
    return [k for k in keywords if re.search(rf"\b{re.escape(k.lower())}\b", text)]
