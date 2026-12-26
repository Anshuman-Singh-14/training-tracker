import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="training-tracker", description="Plots a training log and this PC."
    )
    parser.add_argument("settings", nargs="?", help="a settings file. Default: the last project")
    parser.add_argument("--test", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.test:
        test()
        return

    from training_tracker import run

    try:
        run(options.settings)
    except SystemExit as problem:
        if sys.stderr is not None or not isinstance(problem.code, str):
            raise
        # The installed app has no terminal, so it says it in a box.
        from tkinter import messagebox

        messagebox.showerror("Training Tracker", problem.code)


def test() -> None:
    """Used by the release build: does the finished app open, draw and close?"""
    import tempfile
    from pathlib import Path

    from training_tracker import customise  # noqa: F401  is it packed too?
    from training_tracker.app import Tracker

    with tempfile.TemporaryDirectory() as folder:
        tracker = Tracker(Path(folder) / "test.json")
        tracker.root.update()
        assert tracker.history["memory"], "it should have measured the RAM"
        tracker.root.destroy()


if __name__ == "__main__":
    main()
