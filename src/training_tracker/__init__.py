"""A small window that plots any training's log file and how busy the PC is.

It knows nothing about the program it watches. It only reads, and needs only Python itself.
Other programs can use its parts:

    from training_tracker import Gpu, run
    Gpu().temperature()      # 64.0, or None without an NVIDIA card
    run("my-project.json")   # opens the window
"""

from pathlib import Path

from training_tracker.pc import Gpu, Meter
from training_tracker.sources import LogFile, Series, read_status

__all__ = ["Gpu", "LogFile", "Meter", "Series", "read_status", "run"]


def run(settings: str | Path | None = None) -> None:
    """Opens the window and returns when it is closed. Without settings: the last project."""
    from training_tracker.app import run as open_app  # only now, because it needs a screen

    open_app(Path(settings).resolve() if settings else None)
