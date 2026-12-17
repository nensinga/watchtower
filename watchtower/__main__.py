"""python -m watchtower run | once | jobs-report

One config file, one process: every section present in the config (news, pages, jobs) is watched, and all
alerts leave through the same outbox.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from .delivery import Console, Outbox, Telegram
from .jobs.app import Scout
from .news.watcher import Watcher as NewsWatcher
from .pages.watcher import Watcher as PageWatcher

TOOLS = {"news": NewsWatcher, "pages": PageWatcher, "jobs": Scout}


def build(config: dict, only: list[str] | None = None, log=print):
    database = config.get("database", "watchtower.sqlite3")
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat = str(config.get("telegram_chat_id") or os.environ.get("TELEGRAM_CHAT_ID", ""))
    outbox = Outbox(database, Telegram(token, chat) if token and chat else Console(), log)
    if not (token and chat):
        log("no TELEGRAM_BOT_TOKEN or chat id: alerts are printed here")
    names = [name for name in TOOLS if name in config and (not only or name in only)]
    if not names:
        sys.exit('nothing to watch: add a "news", "pages" or "jobs" section to the config')
    watchers = {name: TOOLS[name].from_config(config[name], database, outbox.sender(name), log) for name in names}
    return watchers, outbox


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="watchtower", description="News, web page and freelance job alerts.")
    parser.add_argument("command", choices=["run", "once", "jobs-report"])
    parser.add_argument("-c", "--config", default="config.json")
    parser.add_argument("--only", help="comma-separated: news,pages,jobs (default: every section in the config)")
    args = parser.parse_args()
    with open(args.config, encoding="utf-8") as handle:
        config = json.load(handle)
    watchers, outbox = build(config, args.only.split(",") if args.only else None)
    if args.command == "jobs-report":
        if "jobs" not in watchers:
            sys.exit('no "jobs" section in the config')
        print(watchers["jobs"].report())
        return
    if args.command == "once":
        if "news" in watchers:
            for source in watchers["news"].sources:
                watchers["news"].poll(source)
        if "pages" in watchers:
            for page in watchers["pages"].pages:
                watchers["pages"].check(page)
        if "jobs" in watchers:
            print("jobs: new %d, checked %d, alerts %d" % watchers["jobs"].run_once())
        print(f"sent {outbox.deliver()} alerts")
        return
    print(f"watching: {', '.join(watchers)}")
    try:
        while True:
            for name, watcher in watchers.items():
                try:
                    watcher.tick()
                except Exception as error:   # one tool failing must not stop the others
                    print(f"{name}: {error!r}")
            outbox.deliver()
            time.sleep(5)
    except KeyboardInterrupt:
        print("stopped")


if __name__ == "__main__":
    main()
