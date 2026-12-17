import argparse

from .watcher import Watcher


def main() -> None:
    parser = argparse.ArgumentParser(prog="newswatch", description="Watch news feeds and send alerts.")
    parser.add_argument("command", choices=["run", "once"], help="run forever, or poll every source once")
    parser.add_argument("-c", "--config", default="config.json")
    args = parser.parse_args()
    watcher = Watcher.from_config(args.config)
    if args.command == "once":
        for source in watcher.sources:
            watcher.poll(source)
        print(f"sent {watcher.deliver()} alerts")
    else:
        watcher.run_forever()


if __name__ == "__main__":
    main()
