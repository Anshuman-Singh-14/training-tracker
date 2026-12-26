"""One graph: one line, one axis. Move the pointer over it to read exact values."""

import tkinter as tk
from collections.abc import Callable

PAGE, CARD, GRID, AXIS = "#0b0b0b", "#191919", "#303030", "#474747"
INK, SOFT, LINE = "#efefef", "#9c9c9c", "#338ced"
WARNING = "#3b1218"  # the card itself, when a value is too high
SMALL, STRONG = ("Segoe UI", 9), ("Segoe UI Semibold", 12)
HUGE = ("Segoe UI Semibold", 20)
FIRST_LOOK = 10  # measurements that fill the width at the start, before there is more history


def thin(values: list[float], most: int) -> list[int]:
    """Which points to draw when there are more than fit. Every high and low stays."""
    if len(values) <= most:
        return list(range(len(values)))
    size = -(-2 * len(values) // most)
    kept: list[int] = []
    for start in range(0, len(values), size):
        part = range(start, min(start + size, len(values)))
        low, high = min(part, key=values.__getitem__), max(part, key=values.__getitem__)
        kept += sorted({low, high})
    return kept


def mix(back: str, front: str, part: float) -> str:
    """A soft version of a colour. Tk has no see-through colours."""
    pairs = ((int(back[i : i + 2], 16), int(front[i : i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(b + (f - b) * part):02x}" for b, f in pairs)


def short(value: float) -> str:
    return f"{value:.0f}" if 100 <= abs(value) < 1e6 else f"{value:.3g}"


class Chart(tk.Canvas):
    def __init__(self, parent, title: str, scale: float, empty: str, main: bool = False):
        super().__init__(parent, bg=CARD, height=60, width=100, highlightthickness=0)
        self.scale, self.empty, self.main = scale, empty, main
        self.values: list[float] = []
        self.label: Callable[[int], str] = lambda number: f"{self.values[number]:.3g}"
        self.marks: list[tuple[int, str]] = []
        self.slots = 0  # room for this many points, or 0 to fit what there is
        self.limit: float | None = None  # top of the axis, or None to fit the values
        self.target: float | None = None
        self.now = ""
        self.color = LINE
        self.warning = False
        self._title = title
        self._pointer: int | None = None
        self._line: int | None = None
        self._card = CARD
        self._fill: int | None = None  # the soft area under a graph over time
        self._still: object = None  # what the fixed parts were drawn for
        self._now_shown = ""
        self.bind("<Configure>", lambda _: self.draw())
        self.bind("<Motion>", lambda event: self._point(event.x))
        self.bind("<Leave>", lambda _: self._point(None))

    def _area(self) -> tuple[float, float, float, float]:
        unit = self.scale
        return (
            46 * unit,
            (52 if self.main else 40) * unit,
            self.winfo_width() - 16 * unit,
            self.winfo_height() - 14 * unit,
        )

    def _range(self) -> tuple[float, float]:
        low = min(0.0, min(self.values, default=0.0))
        high = self.limit or max([*self.values, self.target or 0], default=1.0) * 1.08
        return low * 1.08, high if high > low else low + 1

    def _slots(self) -> int:
        """A graph over time starts zoomed in and zooms out until it shows all the minutes."""
        if not self.slots:
            return len(self.values)
        return min(self.slots, max(FIRST_LOOK, len(self.values)))

    def _place(self, number: int) -> tuple[float, float]:
        left, top, right, bottom = self._area()
        low, high = self._range_now
        slots = self._slots()
        across = (slots - len(self.values) + number) / max(1, slots - 1)
        up = min(1.0, (self.values[number] - low) / (high - low))
        return left + across * (right - left), bottom - up * (bottom - top)

    def draw(self) -> None:
        """Usually only the line and the number on top move. The rest is drawn when it changes."""
        low, high = self._range_now = self._range()
        size = self.winfo_width(), self.winfo_height()
        still = (
            size,
            self.color,
            self.warning,
            low,
            high,
            self.target,
            self.marks and (len(self.values), self.marks),
        )
        if still != self._still or not self._line:
            self._still = still
            self._draw_all()
        elif self.now != self._now_shown:
            self.itemconfigure(self._now_text, text=self.now)
        self._now_shown = self.now
        if self._line:
            left, _, right, _ = self._area()
            spots = [self._place(i) for i in thin(self.values, int(right - left))]
            if len(spots) == 1:
                spots *= 2
            flat = [n for spot in spots for n in spot]
            self.coords(self._line, *flat)
            if self._fill:
                bottom = self._area()[3]
                self.coords(self._fill, spots[0][0], bottom, *flat, spots[-1][0], bottom)
            self._dots(spots)
        if self._pointer is not None:
            self._point(self._pointer)

    def _draw_all(self) -> None:
        self.delete("all")
        self._line = self._fill = None
        self._card = WARNING if self.warning else CARD
        self.configure(bg=self._card)
        unit = self.scale
        left, top, right, bottom = self._area()
        if right - left < 20 or bottom - top < 10:
            return
        low, high = self._range_now
        self.create_text(12 * unit, 10 * unit, text=("⚠ " if self.warning else "") + self._title,
                         fill=INK if self.warning else SOFT, anchor="nw", font=SMALL)  # fmt: skip
        self._now_text = self.create_text(
            right,
            6 * unit,
            text=self.now,
            fill=INK,
            anchor="ne",
            font=HUGE if self.main else STRONG,
        )
        if self.slots and self.values:
            self._fill = self.create_polygon(
                0, 0, 0, 0, 0, 0, fill=mix(self._card, self.color, 0.22)
            )
        grid = mix(self._card, INK, 0.12)
        for part in (0, 0.5, 1):
            y = bottom - part * (bottom - top)
            self.create_line(
                left, y, right, y, fill=grid if part else SOFT if self.warning else AXIS
            )
            text = short(low + part * (high - low))
            self.create_text(left - 6 * unit, y, text=text, fill=SOFT, anchor="e", font=SMALL)
        if not self.values:
            middle = (left + right) / 2, (top + bottom) / 2
            self.create_text(*middle, text=self.empty, fill=SOFT, font=SMALL)
            return
        if self.target is not None and low <= self.target <= high:
            y = bottom - (self.target - low) / (high - low) * (bottom - top)
            self.create_line(left, y, right, y, fill=SOFT, dash=(4, 4))
            text = f"target {self.target:g}"
            self.create_text(left + 4, y + 2, text=text, fill=SOFT, anchor="nw", font=SMALL)
        free_from = 0.0
        for number, name in self.marks:
            x = self._place(number)[0]
            self.create_line(x, top, x, bottom, fill=AXIS)
            if x >= free_from:  # many short rounds: names that would overlap are left out
                side = "se" if x > right - 50 * unit else "sw"
                text = self.create_text(x, top - 1, text=name, fill=SOFT, anchor=side, font=SMALL)
                free_from = self.bbox(text)[2] + 8
        self._line = self.create_line(0, 0, 0, 0, fill=self.color, width=2 * unit)

    def _dots(self, spots: list[tuple[float, float]]) -> None:
        if self.slots or len(self.values) > 12:
            return
        self.delete("dot")
        for spot in spots:
            self._dot(*spot, tags="dot")

    def _point(self, x: int | None) -> None:
        self._pointer = x
        self.delete("hover")
        self._hover()

    def _hover(self) -> None:
        if self._pointer is None or not self.values:
            return
        left, top, right, bottom = self._area()
        slots = self._slots()
        at = (self._pointer - left) / max(1, right - left) * max(1, slots - 1)
        number = round(at) - (slots - len(self.values))
        number = max(0, min(len(self.values) - 1, number))
        x, y = self._place(number)
        self.create_line(x, top, x, bottom, fill=SOFT, tags="hover")
        self._dot(x, y, tags="hover")
        on_right = x > (left + right) / 2
        text = self.create_text(
            x + (-10 if on_right else 10), top + 3, text=self.label(number), fill=INK,
            anchor="ne" if on_right else "nw", font=SMALL, tags="hover",
        )  # fmt: skip
        x1, y1, x2, y2 = self.bbox(text)
        box = (x1 - 5, y1 - 2, x2 + 5, y2 + 2)
        self.tag_raise(text, self.create_rectangle(box, fill=PAGE, outline=AXIS, tags="hover"))

    def _dot(self, x: float, y: float, **more) -> None:
        r = 4 * self.scale
        self.create_oval(
            x - r, y - r, x + r, y + r, fill=self.color, outline=self._card, width=2, **more
        )
