import argparse
import time

from .app import Scout


def main() -> None:
    parser = argparse.ArgumentParser(prog="jobscout", description="Find freelance jobs that fit your skills.")
    parser.add_argument("command", choices=["run", "once", "report"])
    parser.add_argument("-c", "--config", default="config.json")
    parser.add_argument("--every", type=int, default=300, help="seconds between runs (run mode)")
    args = parser.parse_args()
    scout = Scout.from_config(args.config)
    if args.command == "report":
        print(scout.report())
    elif args.command == "once":
        print("new jobs %d, checked %d, alerts %d" % scout.run_once())
    else:
        while True:
            scout.run_once()
            time.sleep(args.every)


if __name__ == "__main__":
    main()
