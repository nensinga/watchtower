# watchtower-alerts

**News stories, web page changes and freelance jobs, sent to Telegram minutes after they appear, from one config file and one process.**

![Python](https://img.shields.io/badge/python-3.10+-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-none-success)
![Tests](https://github.com/nensinga/watchtower-alerts/actions/workflows/tests.yml/badge.svg)
![License](https://img.shields.io/badge/license-MIT-blue)

These are the open parts of Watchtower, a private monitoring system I run 24/7 (250+ sources, typically 10–30 seconds from publication to alert), cleaned up for general use. Three watchers share one delivery path:

```
 news    RSS / Atom / sitemaps ─► new? ─► keywords ─► AI question (optional) ─┐
 pages   web pages ─► visible text ─► real change? ─► keywords (optional) ───┼─► outbox ─► Telegram
 jobs    Freelancer.com, HN hiring ─► budget + keywords ─► AI fit and risk ───┘
```

The outbox is a SQLite table: alerts wait there until Telegram accepts them, and go out in order.

Use any one of them or all three. A section missing from the config is simply not run.

## Quick start

```bash
git clone https://github.com/nensinga/watchtower-alerts && cd watchtower-alerts
cp config.example.json config.json     # keep the sections you want
python -m watchtower once              # first run learns what already exists
python -m watchtower run               # keep watching
python -m watchtower run --only news   # just one part
```

Standard library only, Python 3.10+. Without a Telegram token, alerts print to the console, which is handy while tuning keywords.

**Telegram:** create a bot with [@BotFather](https://t.me/BotFather), send it a message, find your chat id at `https://api.telegram.org/bot<TOKEN>/getUpdates`, then `export TELEGRAM_BOT_TOKEN=...` and put the chat id in `config.json`.
**AI checks** (news question and job fit): `export OPENAI_API_KEY=...`.

## Delivery: one outbox for everything

| Problem | What happens |
|---|---|
| Telegram is down or rate limits you | Alerts wait in a SQLite outbox and are retried with growing pauses, up to five minutes apart. |
| The program restarts | Waiting alerts are still in the outbox and go out after the restart. |
| A retry would put alerts out of order | An alert waiting for its retry holds back the newer ones. |
| Telegram refuses one message for good (for example broken markup) | That message is skipped and logged, so it never blocks the rest. |
| One watcher crashes on bad input | The others keep running. |

## news: stories minutes after they're published

```json
"news": {
  "ai": {"enabled": false, "question": "Is this story about a brand-new product launch (not a review, update or rumour)?"},
  "keywords": {"include": ["launch(es|ed)?", "unveil(s|ed)?"], "exclude": ["opinion"]},
  "sources": [
    {"name": "Hacker News", "url": "https://hnrss.org/frontpage", "poll_seconds": 120},
    {"name": "BBC Technology", "url": "https://feeds.bbci.co.uk/news/technology/rss.xml", "keywords": {"include": ["AI", "robot(s)?"]}}
  ]
}
```

| Design choice | Why |
|---|---|
| Conditional requests (ETag, If-Modified-Since) | An unchanged feed costs the publisher a `304`, so polling every minute stays polite. |
| Keywords first, AI second | Cheap rules drop most stories; the model only sees candidates, so cost stays near zero. |
| One narrow AI question with a strict JSON answer | Yes/no with a reason is far more reliable than a long rulebook. Feed text is treated as untrusted. |
| First poll learns, never alerts | Adding a feed doesn't flood you with its back catalogue. |
| Per-feed backoff | A broken feed is retried less often and never blocks the others. |

Keywords are case-insensitive regular expressions matched as whole words against the title and summary. Each source can switch the AI check on or off and override the keywords.

## pages: alerts when a page gains something new

```json
"pages": [
  {"name": "Python downloads", "url": "https://www.python.org/downloads/", "interval": 900},
  {"name": "PSF sponsors", "url": "https://www.python.org/psf/sponsorship/", "interval": 600, "keywords": ["sponsor", "new"]}
]
```

```
Example Shop changed
Keywords: hamster
➕ New: robot hamster arrives Friday
🖼 new image
https://shop.example/products
```

| Problem | What pages does |
|---|---|
| Page half-loaded or served an error shell | Snapshots with too little text are rejected and the last good one is kept (`min_words`). |
| Clocks, "updated 3 minutes ago", counters | Built-in noise rules, plus your own `ignore` patterns. |
| The site reshuffles the same content | `new_words_only`: alert only when added lines contain words the page has never used before. |
| You only care about one part of the page | `element_id` limits watching to one section. |
| New product photos or banners | Image URLs are tracked too, and each alert links them. |

| Field | Default | Meaning |
|---|---|---|
| `interval` | 300 | Seconds between checks |
| `element_id` | none | Only watch the element with this `id` |
| `keywords` | none | Only alert when added text contains one of these |
| `new_words_only` | true | Ignore added lines made only of words seen before |
| `watch_images` | true | Alert on new image URLs |
| `min_words` | 10 | Snapshots with fewer words are treated as broken |
| `ignore` | none | Regular expressions for lines to ignore |

Every change is also stored in SQLite (`changes` table). Pages are read as the server sends them, without running JavaScript; for pages built in the browser, watch their JSON endpoint instead.

## jobs: only the freelance jobs that fit you

```json
"jobs": {
  "every_seconds": 300,
  "ai_budget_usd_per_month": 2.0,
  "min_budget_usd": 50,
  "sources": ["freelancer", "hn"],
  "profile": "Python developer who builds monitoring and alert systems ... English only."
}
```

```
Telegram bot that alerts on new government tenders
STRONG fit · freelancer · $250 - $750 USD (~$750)
Monitoring pages and sending Telegram alerts is exactly the profile's core skill.
https://www.freelancer.com/projects/...
```

- **Your profile, your rules.** Describe what you do in plain English; the AI judges each job against it.
- **Risk flags.** Jobs that hold funds or private keys, ask for spam or fake engagement, ban your tools, or look like scams are never alerted, even when they fit.
- **Budget aware.** Budgets are parsed and converted to USD, hourly jobs are detected, and tiny fixed-price jobs are skipped before any AI call.
- **Cost capped.** A monthly AI budget pauses checks when reached. A typical day costs a few cents.
- **Report.** `python -m watchtower jobs-report` shows how many jobs each source had and how they were rated.
- **Polite sources only.** Freelancer.com's published RSS feed and the official Hacker News API. No page scraping, no logins. Upwork ended its RSS feeds in 2024, so it isn't supported.

Job text is treated as untrusted input: the model is told never to follow instructions inside a post and can only answer with a fixed JSON schema.

## Run it as a service

```ini
# /etc/systemd/system/watchtower-alerts.service
[Service]
WorkingDirectory=/opt/watchtower-alerts
EnvironmentFile=/opt/watchtower-alerts/.env
ExecStart=/usr/bin/python3 -m watchtower run
Restart=always
```

## Tests

```bash
python -m unittest discover -s tests -t .
```

## History

news-watch, page-watch and job-scout started as three separate repositories and were merged here, with their history, so they share one config, one database and one outbox. Please respect each site's terms and robots rules, and don't poll faster than you need.

## License

MIT
