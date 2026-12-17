# news-watch

**Know about a story minutes after it's published, not hours later.**

news-watch polls RSS, Atom and Google News sitemaps, filters new stories with keyword rules and an optional AI check, and pushes the ones that matter to Telegram.

![Python](https://img.shields.io/badge/python-3.10+-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-none-success)
![Tests](https://github.com/nensinga/news-watch/actions/workflows/tests.yml/badge.svg)
![License](https://img.shields.io/badge/license-MIT-blue)

```
 feeds ──► poll (ETag / Last-Modified) ──► new? ──► keyword rule ──► AI check (optional) ──► outbox ──► Telegram
                                              │            │                 │                  │
                                         SQLite seen   drop early      one narrow question   retries with backoff
```

## Why it's built this way

| Design choice | Why |
|---|---|
| **Conditional requests** (ETag, If-Modified-Since) | An unchanged feed costs the publisher a `304`, so you can poll every minute politely. |
| **Keywords first, AI second** | Cheap regex rules drop most stories; the model only sees candidates, which keeps cost near zero. |
| **One narrow AI question** with a strict JSON schema | Yes/no answers with a reason are far more reliable than long rulebooks. Feed text is treated as untrusted. |
| **First poll learns, never alerts** | Adding a feed doesn't flood you with its back catalogue. |
| **Outbox with exponential backoff** | A Telegram outage delays alerts instead of losing them. |
| **Per-feed backoff** | A broken feed is retried less often and never blocks the others. |
| **Zero dependencies** | Standard library only. Copy it to any server with Python 3.10+. |

## Quick start

```bash
git clone https://github.com/nensinga/news-watch && cd news-watch
cp config.example.json config.json        # pick your feeds and keywords
python -m newswatch once                  # first poll: learns existing stories
python -m newswatch run                   # keep watching
```

Without a Telegram token, alerts print to the console, which is handy for tuning keywords.

### Telegram alerts

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy the token.
2. Send your bot a message, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` to find your chat id.
3. `export TELEGRAM_BOT_TOKEN=...` and put the chat id in `config.json`.

### AI filtering (optional)

Set `"ai": {"enabled": true, "question": "..."}` and `export OPENAI_API_KEY=...`. Ask one specific question, for example:

> Is this story about a brand-new product launch (not a review, update or rumour)?

Each source can switch the AI check on or off and override the keyword list.

## Configuration

```json
{
  "keywords": {"include": ["launch(es|ed)?", "unveil(s|ed)?"], "exclude": ["opinion"]},
  "sources": [
    {"name": "Hacker News", "url": "https://hnrss.org/frontpage", "poll_seconds": 120},
    {"name": "BBC Technology", "url": "https://feeds.bbci.co.uk/news/technology/rss.xml",
     "keywords": {"include": ["AI", "robot(s)?"]}}
  ]
}
```

Keywords are case-insensitive regular expressions matched as whole words against the title and summary.

## Run it as a service

```ini
# /etc/systemd/system/news-watch.service
[Service]
WorkingDirectory=/opt/news-watch
EnvironmentFile=/opt/news-watch/.env
ExecStart=/usr/bin/python3 -m newswatch run
Restart=always
```

## Tests

```bash
python -m unittest discover -s tests -t .
```

## Background

This is a cleaned-up, general version of the pipeline behind a private monitoring system I run 24/7: 250+ sources, typically 10–30 seconds from publication to alert.

Please respect each site's terms and robots rules. Use feeds that publishers offer, and don't poll faster than you need.

## License

MIT
