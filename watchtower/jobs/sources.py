"""Job sources that publish machine-readable listings: Freelancer.com's RSS feed and the Hacker News API."""
from __future__ import annotations

import html
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

USER_AGENT = "watchtower-alerts/1.0 (+https://github.com/nensinga/watchtower-alerts)"

# Rough conversion rates, only used to sort budgets into sizes.
TO_USD = {"USD": 1, "EUR": 1.15, "GBP": 1.33, "AUD": .65, "CAD": .72, "NZD": .58, "SGD": .77, "HKD": .128, "INR": .0115}
# Freelancer.com's feed doesn't say "hourly", but hourly jobs use these standard brackets.
HOURLY_BRACKETS = {(2, 8), (8, 15), (15, 25), (25, 50), (100, 400), (400, 750), (750, 1250), (1250, 2500)}


@dataclass
class Job:
    id: str
    source: str
    title: str
    link: str
    text: str
    posted: float
    budget: str = ""
    usd_max: float | None = None
    hourly: bool = False


def get(url: str, timeout: float = 30) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout) as r:
        return r.read(5_000_000)


def parse_budget(text: str) -> tuple[str, float | None, bool]:
    """('$30 - $250 USD', 250.0, False) from a Freelancer.com description."""
    match = re.search(r"\(Budget: (.*?)(?:, Jobs:|\)\s*$)", text, re.S)
    if not match:
        return "", None, False
    label = match.group(1).strip()
    numbers = [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", label)]
    currency = re.search(r"\b([A-Z]{3})\b", label)
    rate = TO_USD.get(currency.group(1)) if currency else None
    if not numbers or rate is None:
        return label, None, False
    is_inr = currency.group(1) == "INR"
    bracket = (numbers[0], numbers[-1])
    hourly = bracket in HOURLY_BRACKETS and (bracket[0] >= 100) == is_inr
    return label, round(numbers[-1] * rate, 2), hourly


def parse_freelancer(body: bytes) -> list[Job]:
    jobs = []
    for item in ET.fromstring(body.lstrip()).iter("item"):
        field = lambda name: html.unescape(item.findtext(name) or "").strip()
        text = field("description")
        label, usd, hourly = parse_budget(text)
        jobs.append(Job(field("guid"), "freelancer", field("title"), field("link"), text[:1500],
                        parsedate_to_datetime(field("pubDate")).timestamp(), label, usd, hourly))
    return jobs


def freelancer() -> list[Job]:
    return parse_freelancer(get("https://www.freelancer.com/rss.xml"))


HN = "https://hacker-news.firebaseio.com/v0/"
CONTRACT = re.compile(r"\b(contract(?:or|ors|ing)?|freelanc\w+|part[- ]time)\b", re.I)


def clean_comment(raw: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw or ""))).strip()


def hacker_news(known: set[str], limit: int = 500) -> list[Job]:
    """Contract and freelance posts from this month's 'Ask HN: Who is hiring?' thread."""
    for story_id in json.loads(get(HN + "user/whoishiring.json"))["submitted"][:6]:
        story = json.loads(get(f"{HN}item/{story_id}.json")) or {}
        if "who is hiring" in story.get("title", "").lower():
            break
    else:
        return []
    jobs = []
    for kid in story.get("kids", [])[:limit]:
        job_id = f"hn_{kid}"
        if job_id in known:
            continue
        comment = json.loads(get(f"{HN}item/{kid}.json")) or {}
        text = clean_comment(comment.get("text", ""))
        # Non-contract posts are kept as empty placeholders so they are not fetched again.
        jobs.append(Job(job_id, "hn", text[:140] if CONTRACT.search(text) else "",
                        f"https://news.ycombinator.com/item?id={kid}", text[:2500] if CONTRACT.search(text) else "",
                        comment.get("time", time.time())))
        time.sleep(.05)
    return jobs
