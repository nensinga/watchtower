# page-watch

**Get a Telegram alert the moment a web page gains something new: a product, a line of text, an image.**

page-watch fetches pages on a schedule, reduces them to what a visitor actually sees, and alerts only on real changes, not on clocks, counters or half-loaded renders.

![Python](https://img.shields.io/badge/python-3.10+-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-none-success)
![Tests](https://github.com/nensinga/page-watch/actions/workflows/tests.yml/badge.svg)
![License](https://img.shields.io/badge/license-MIT-blue)

Use it for: product and pricing pages, "coming soon" pages, job boards, documentation, event pages, store listings.

## What makes the alerts trustworthy

Naive change detectors fire all day. page-watch filters out the usual false alarms:

| Problem | What page-watch does |
|---|---|
| Page half-loaded or served an error shell | Snapshots with too little text are rejected and the last good one is kept (`min_words`). |
| Clocks, "updated 3 minutes ago", view counters, prices ticking | Built-in noise rules, plus your own `ignore` patterns. |
| The site reshuffles the same content | `new_words_only`: alert only when added lines contain words the page has **never** used before. |
| You only care about one part of the page | `element_id` limits watching to one section. |
| You only care about certain topics | `keywords` turns it into "alert only if new text mentions X". |
| New images (product photos, banners) | Image URLs are tracked too, and each alert links them. |
| A site goes down | Failing pages are retried with backoff and never block the others. |

Example alert:

```
Example Shop changed
Keywords: hamster
➕ New: robot hamster arrives Friday
🖼 new image
https://shop.example/products
```

## Quick start

```bash
git clone https://github.com/nensinga/page-watch && cd page-watch
cp config.example.json config.json
python -m pagewatch once      # first run saves a baseline snapshot
python -m pagewatch run       # keep watching
```

Alerts print to the console until you set `TELEGRAM_BOT_TOKEN` and `telegram_chat_id`.

## Configuration

```json
{
  "telegram_chat_id": "123456789",
  "pages": [
    {"name": "Python downloads", "url": "https://www.python.org/downloads/", "interval": 900},
    {"name": "Example pricing", "url": "https://example.com/pricing", "interval": 600,
     "element_id": "plans", "keywords": ["free", "new plan"], "ignore": ["^Sale ends"]}
  ]
}
```

| Field | Default | Meaning |
|---|---|---|
| `interval` | 300 | Seconds between checks |
| `element_id` | none | Only watch the element with this `id` |
| `keywords` | none | Only alert when added text contains one of these |
| `new_words_only` | true | Ignore added lines made only of words seen before |
| `watch_images` | true | Alert on new image URLs |
| `min_words` | 10 | Snapshots with fewer words are treated as broken |
| `ignore` | none | Regular expressions for lines to ignore |

Every change is also stored in SQLite (`changes` table), so you can look back at what changed and when.

## Limits

page-watch reads the HTML the server sends. It doesn't run JavaScript, so pages that build all their content in the browser need their JSON endpoint watched instead. It also respects blocks: if a site refuses automated requests, leave it out.

## Tests

```bash
python -m unittest discover -s tests -t .
```

## Background

A general version of the page-monitoring part of a private 24/7 alert system I run, where these rules were added to stop false alerts from mirror renders and half-loaded pages.

## License

MIT
