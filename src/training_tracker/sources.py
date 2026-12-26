"""Reads numbers from log files while another program is still writing them.

Works with JSON lines, CSV, and any text log with things like "loss: 0.53" or "step 10".
"""

import csv
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

Record = dict[str, float]

NUMBER = re.compile(
    r"([A-Za-z_][\w./-]*)[\"']?\s*[:= ]\s*(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)(?![\w.]*[A-Za-z_])"
)
MOST_BYTES = 4_000_000  # read at once, so a huge log can't freeze the window


def numbers_in(data: object, before: str = "") -> Record:
    """All numbers in a JSON object. Inner ones get names like eval.loss."""
    found: Record = {}
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, dict):
                found |= numbers_in(value, f"{before}{key}.")
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                if math.isfinite(value):
                    found[f"{before}{key}"] = value
    return found


def parse_json(line: str) -> Record:
    try:
        data = json.loads(line)
    except ValueError:
        return {}
    found = numbers_in(data)
    # Some programs write {"name": "loss", "value": 0.5} instead of {"loss": 0.5}.
    if isinstance(data, dict) and isinstance(data.get("name"), str) and "value" in data:
        value = found.pop("value", None)
        if value is not None:
            found[data["name"]] = value
    return found


def parse_text(line: str) -> Record:
    return {name: float(value) for name, value in NUMBER.findall(line)}


class LogFile:
    """Remembers how far it has read, so every look reads only what is new."""

    def __init__(self, path: Path):
        self.path = path
        self.names: set[str] = set()  # every number seen so far, for the Customise screen
        self._forget()

    def _forget(self) -> None:
        self._at, self._half, self._id = 0, b"", None
        self._columns: list[str] | None = None

    def news(self) -> tuple[bool, list[Record]]:
        """(the file started again, new records)"""
        try:
            now = self.path.stat()
            restarted = self._id is not None and (now.st_ino != self._id or now.st_size < self._at)
            if restarted:
                self._forget()
            if now.st_size == self._at:
                return restarted, []
            with self.path.open("rb") as file:
                file.seek(self._at)
                data = file.read(MOST_BYTES)
        except OSError:  # not there yet, or busy: try again next time
            return False, []
        self._id = now.st_ino
        self._at += len(data)
        *lines, self._half = (self._half + data).split(b"\n")  # the last line may be half-written
        records = []
        for line in lines:
            record = self._parse(line.decode("utf-8-sig", errors="replace").strip())
            if record:
                self.names.update(record)
                records.append(record)
        return restarted, records

    def _parse(self, line: str) -> Record:
        if not line:
            return {}
        kind = self.path.suffix.lower()
        if kind in (".jsonl", ".ndjson", ".json"):
            return parse_json(line)
        if kind in (".csv", ".tsv"):
            cells = next(csv.reader([line], delimiter="\t" if kind == ".tsv" else ","))
            if self._columns is None:
                self._columns = [cell.strip() for cell in cells]
                return {}
            found = {}
            for name, cell in zip(self._columns, cells):
                try:
                    value = float(cell)
                except ValueError:
                    continue
                if math.isfinite(value):
                    found[name] = value
            return found
        return parse_text(line)


@dataclass
class Series:
    """The points of one graph. Long ones are thinned out, keeping their highs and lows."""

    names: list[str]  # usually one. Several are joined into one line.
    step: str = "step"
    group: str = "round"  # like a round or fold. A new one is marked in the graph.
    most: int = 2000
    values: list[float] = field(default_factory=list)
    places: list[tuple[float | None, float | None]] = field(default_factory=list)  # group, step
    version: int = 0  # goes up with every change, so nothing is drawn twice

    def clear(self) -> None:
        self.values.clear()
        self.places.clear()
        self.version += 1

    def add(self, record: Record) -> None:
        for name in self.names:
            if name not in record:
                continue
            group, step = record.get(self.group), record.get(self.step)
            if group is not None and step is not None:
                # After a crash a program repeats some steps. The newer values count.
                while (
                    self.places
                    and self.places[-1][0] == group
                    and (self.places[-1][1] is not None and self.places[-1][1] >= step)
                ):
                    self.places.pop()
                    self.values.pop()
            self.values.append(record[name])
            self.places.append((group, step))
            self.version += 1
        if len(self.values) > self.most:
            self._thin()

    def _thin(self) -> None:
        kept = []
        for start in range(0, len(self.values), 4):
            part = range(start, min(start + 4, len(self.values)))
            kept += sorted({min(part, key=self.values.__getitem__),
                            max(part, key=self.values.__getitem__)})  # fmt: skip
        self.values = [self.values[i] for i in kept]
        self.places = [self.places[i] for i in kept]

    def label(self, number: int) -> str:
        group, step = self.places[number]
        words = [f"{self.values[number]:.4g}"]
        if group is not None:
            words.append(f"{self.group} {group:g}")
        if step is not None:
            words.append(f"{self.step} {step:g}")
        return "   ".join(words)

    def starts(self) -> list[tuple[int, str]]:
        """Where each group begins."""
        found, before = [], None
        for number, (group, _) in enumerate(self.places):
            if group is not None and group != before:
                found.append((number, f"{self.group} {group:g}"))
                before = group
        return found


def read_status(path: Path) -> dict | None:
    """A small JSON file that says what the program is doing right now."""
    try:
        status = json.loads(path.read_bytes())  # opened only for an instant, so its owner can go on
    except (OSError, ValueError):
        return None
    return status if isinstance(status, dict) else None
