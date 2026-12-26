"""What to show. One JSON file, written by the Customise screen. Editing it by hand works too.

See docs/TRACKER.md for every option.
"""

import json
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


def save(path: Path, settings: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)
