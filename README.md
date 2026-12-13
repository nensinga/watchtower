# job-scout

**Stop scrolling job boards. Get a Telegram ping only for freelance jobs that actually fit you.**

job-scout collects new freelance posts, drops the obvious misses with a cheap keyword pass, and asks an AI model one structured question per remaining job: *does this fit this freelancer, and is it risky?* Good fits go to Telegram with the budget and a one-line reason.

![Python](https://img.shields.io/badge/python-3.10+-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-none-success)
![Tests](https://github.com/nensinga/job-scout/actions/workflows/tests.yml/badge.svg)
![License](https://img.shields.io/badge/license-MIT-blue)

```
Freelancer.com RSS ─┐                                   ┌─ strong / buildable + no risk ──► Telegram
                    ├─► new? ─► keyword + budget filter ─► AI fit check ─┤
HN "Who is hiring" ─┘                                   └─ everything else ──► kept for the weekly report
```

## Features

- **Your profile, your rules.** Describe what you do in plain English in `config.json`; the AI judges fit against it.
- **Risk flags.** Jobs that hold funds or private keys, ask for spam or fake engagement, ban your tools, or look like scams are never alerted, even when they "fit".
- **Budget aware.** Freelancer.com budgets are parsed and converted to USD, hourly brackets are detected, and tiny fixed-price jobs can be skipped before any AI call.
- **Cost capped.** A monthly AI budget (default $2) pauses checks when reached. A typical day costs a few cents.
- **Weekly report.** `python -m jobscout report` shows how many jobs each source had and how they were rated, so you can tell whether a source is worth your time.
- **Polite sources only.** It reads Freelancer.com's published RSS feed and the official Hacker News API. No page scraping, no logins.

## Quick start

```bash
git clone https://github.com/nensinga/job-scout && cd job-scout
cp config.example.json config.json     # write your own profile
export OPENAI_API_KEY=...              # for the fit check
python -m jobscout once                # collect, check, alert once
python -m jobscout run --every 300     # keep going every 5 minutes
python -m jobscout report              # what did the week look like?
```

Set `TELEGRAM_BOT_TOKEN` and `telegram_chat_id` for Telegram alerts; otherwise matches print to the console.

## Configuration

```json
{
  "profile": "Python developer who builds monitoring and alert systems ... English only.",
  "model": "gpt-4o-mini",
  "ai_budget_usd_per_month": 2.0,
  "min_budget_usd": 50,
  "sources": ["freelancer", "hn"]
}
```

Optional `keywords` replaces the built-in pre-filter (a regular expression of skills worth an AI check).

## Example alert

```
Telegram bot that alerts on new government tenders
STRONG fit · freelancer · $250 - $750 USD (~$750)
Monitoring pages and sending Telegram alerts is exactly the profile's core skill.
https://www.freelancer.com/projects/...
```

## Notes

- Job text is treated as untrusted input: the model is told never to follow instructions inside a post, and it can only answer with a fixed JSON schema.
- Freelancer.com's terms don't allow showing its listings mixed with other sites', so the report keeps every source separate.
- Upwork isn't supported: it ended its RSS feeds in 2024 and its API needs approval.

## Tests

```bash
python -m unittest discover -s tests -t .
```

## License

MIT
