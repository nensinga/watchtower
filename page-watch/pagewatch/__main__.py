import argparse

from .watcher import Watcher


def main() -> None:
    parser = argparse.ArgumentParser(prog="pagewatch", description="Alert when web pages gain new content.")
    parser.add_argument("command", choices=["run", "once"])
    parser.add_argument("-c", "--config", default="config.json")
    args = parser.parse_args()
    watcher = Watcher.from_config(args.config)
    if args.command == "once":
        for page in watcher.pages:
            change = watcher.check(page)
            print(f"{page.name}: {'changed' if change else 'no alert'}")
    else:
        watcher.run_forever()


if __name__ == "__main__":
    main()
