import argparse

from training_tracker import run


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="training-tracker", description="Plots a training log and this PC."
    )
    parser.add_argument("settings", nargs="?", default="tracker.json", help="default: tracker.json")
    run(parser.parse_args().settings)


if __name__ == "__main__":
    main()
