"""What to show. One JSON file, written by the Customise screen. Editing it by hand works too.

See docs/TRACKER.md for every option.
"""

import json
import os
import re
from pathlib import Path

START = {
    "title": "Training",
    "refresh_seconds": 2,
    "minutes": 5,  # how much history the resource graphs show
    "main": "pc",  # which side is big and comes first: "pc" or "training"
    "status": None,
    "logs": [],
    "graphs": [],
    "colors": {},  # of PC graphs, like {"cpu": "#338ced"}. A graph has its own "color".
    "warn_at": {},  # when a PC graph turns red, like {"gpu_temperature": 75}. null = never
    "resources": ["gpu_load", "gpu_memory", "gpu_temperature", "cpu", "memory"],
}

# Where to find things in a status file. "fields" in the settings can rename any of them.
STATUS_FIELDS = {
    "state": "state",
    "message": "message",
    "step": "step",
    "total": "total_steps",
    "seconds_left": "eta_seconds",
    "updated": "updated_at",
    "error": "last_error",
}


def load(path: Path) -> dict:
    """The settings, with everything that is missing filled in."""
    found = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(found, dict):
        raise ValueError("the settings must be a JSON object")
    return START | found


def save(path: Path, settings: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


# --- the projects the app remembers ---

MOST_PROJECTS = 10


def home() -> Path:
    """Where the app keeps its own things. Not used when it is given a settings file elsewhere."""
    return Path(os.environ.get("APPDATA") or Path.home()) / "Training Tracker"


def new_project(name: str) -> Path:
    """A free file for a project with this name."""
    simple = re.sub(r"[^\w -]", "", name).strip() or "Training"
    path, number = home() / "projects" / f"{simple}.json", 2
    while path.exists():
        path, number = path.with_name(f"{simple} {number}.json"), number + 1
    return path


def projects() -> list[Path]:
    """The settings files opened before, the last one first. Deleted ones are left out."""
    try:
        found = json.loads((home() / "projects.json").read_text(encoding="utf-8"))
        return [Path(path) for path in found if Path(path).is_file()]
    except (OSError, ValueError, TypeError):
        return []


def remember(path: Path) -> None:
    others = [str(other) for other in projects() if other != path]
    try:
        save(home() / "projects.json", [str(path), *others][:MOST_PROJECTS])
    except OSError:
        pass  # only a convenience, so it must never stop the window


def title(path: Path) -> str:
    try:
        return str(load(path)["title"])
    except (OSError, ValueError):
        return path.stem
