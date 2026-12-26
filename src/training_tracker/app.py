"""The window. Start it with:  training-tracker my-settings.json"""

import ctypes
import json
import os
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

from training_tracker import settings as saved
from training_tracker.chart import CARD, GRID, INK, LINE, PAGE, SMALL, SOFT, Chart
from training_tracker.pc import COLORS, RESOURCES, Meter, be_gentle, too_high
from training_tracker.sources import LogFile, Series, read_status

STATES = {
    "running": "#0aac23", "finished": "#0aac23", "paused": "#fbb315", "stopped": "#fbb315",
    "failed": "#dc3c3d", "not responding": "#dc3c3d",
}  # fmt: skip
STALE_AFTER = 30  # seconds without an update while it says "running"


def simple_time(seconds: float) -> str:
    if seconds < 90:
        return f"{seconds:.0f} sec"
    return f"{seconds / 60:.0f} min" if seconds < 5400 else f"{seconds / 3600:.1f} hours"


def age(updated: object, now: float) -> float:
    """Seconds since a time, written as ISO 8601 or as seconds since 1970. 0 if unknown."""
    try:
        if isinstance(updated, (int, float)):
            return now - updated
        return now - datetime.fromisoformat(str(updated)).timestamp()
    except ValueError:
        return 0


def describe(status: dict | None, options: dict, now: float) -> dict:
    """Turns any program's status file into what the top of the window shows."""
    if status is None:
        return {"state": "Waiting", "message": "No status yet.", "done": 0.0, "facts": ""}
    names = saved.STATUS_FIELDS | options.get("fields", {})
    get = {key: status.get(name) for key, name in names.items()}
    state = str(get["state"] or "running")
    if state.lower() in ("running", "paused") and age(get["updated"], now) > STALE_AFTER:
        state = "Not responding"
    step, total = get["step"], get["total"]
    facts = []
    if step is not None:
        facts.append(f"Step: {step:g} of {total:g}" if total else f"Step: {step:g}")
    if get["seconds_left"] is not None:
        facts.append(f"Left: {simple_time(get['seconds_left'])}")
    for label, name in options.get("facts", {}).items():
        value = status.get(name)
        if value is not None:
            facts.append(f"{label}: {value:g}" if isinstance(value, float) else f"{label}: {value}")
    message = str(get["message"] or "")
    if get["error"]:
        message += f"\n{get['error']}"
    return {
        "state": state[:1].upper() + state[1:],
        "message": message,
        "done": min(1.0, step / total) if step and total else 0.0,
        "facts": "     ".join(facts),
    }


def open_window() -> tk.Tk:
    """Windows sometimes can't read Tk's own files for a moment. Trying again helps."""
    for _ in range(9):
        try:
            return tk.Tk()
        except tk.TclError:  # the message differs each time
            time.sleep(0.1)
    return tk.Tk()


class Tracker:
    def __init__(self, path: Path):
        self.path = path
        self.settings = saved.load(path)
        if os.name == "nt":
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp text on scaled screens
            # Its own button on the taskbar, with its own icon.
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("training-tracker")
        be_gentle()
        self.root = open_window()
        self.scale = self.root.winfo_fpixels("1i") / 96
        self.root.configure(bg=PAGE)
        if os.name == "nt":
            self.root.iconbitmap(default=str(Path(__file__).with_name("icon.ico")))
        self.root.minsize(int(620 * self.scale), int(420 * self.scale))
        wide = min(int(1080 * self.scale), self.root.winfo_screenwidth() - 40)
        high = min(int(700 * self.scale), self.root.winfo_screenheight() - 100)
        self.root.geometry(f"{wide}x{high}")
        self.body: tk.Frame | None = None
        self.hidden = False
        try:
            self.build()
        except Exception:
            self.root.destroy()  # don't leave an empty window behind
            raise
        self.root.bind("<Map>", self.back)
        self.tick()

    # --- building the window from the settings ---

    def build(self) -> None:
        if self.body:
            self.body.destroy()
        options, gap = self.settings, int(6 * self.scale)
        self.root.title(options["title"])
        self.body = tk.Frame(self.root, bg=PAGE, padx=gap, pady=gap)
        self.body.pack(fill="both", expand=True)
        self.build_top(gap)

        folder = self.path.parent
        self.status_path = folder / options["status"] if options["status"] else None
        self.status: dict | None = None
        self.misses = 0
        self.logs = {name: LogFile(folder / name) for name in options["logs"]}
        self.graphs: list[tuple[str, Series, Chart]] = []
        self.drawn: dict[Chart, object] = {}
        self.slots = max(2, round(options["minutes"] * 60 / options["refresh_seconds"]))
        self.history: dict[str, list[float | None]] = {}
        self.meter = Meter(options["resources"], str(folder))
        self.resources: dict[str, Chart] = {}

        area = tk.Frame(self.body, bg=PAGE)
        area.pack(fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        pc, training = tk.Frame(area, bg=PAGE), tk.Frame(area, bg=PAGE)
        pc_first = options["main"] == "pc"
        first, second = (pc, training) if pc_first else (training, pc)
        sizes = {pc: options["resources"], training: options["graphs"]}
        for column, (frame, weight) in enumerate(((first, 3), (second, 2))):
            if sizes[frame]:
                frame.grid(row=0, column=column, sticky="nsew")
                area.columnconfigure(column, weight=weight, uniform="side")

        # Training graphs get the colours that the PC graphs don't use, as long as there are any.
        used = [RESOURCES[name].color for name in options["resources"]]
        colors = sorted(COLORS, key=lambda color: color in used)
        for number, graph in enumerate(options["graphs"]):
            series = Series(graph["names"], graph.get("step", "step"), graph.get("group", "round"))
            chart = Chart(
                training, graph["title"], self.scale, "Nothing to show yet", main=not pc_first
            )
            chart.limit, chart.target = graph.get("max"), graph.get("target")
            chart.label = series.label
            chart.color = graph.get("color", colors[number % len(colors)])
            self.place(chart, number, len(options["graphs"]), 4 if pc_first else 3, gap)
            self.graphs.append((graph["file"], series, chart))
        for number, name in enumerate(options["resources"]):
            resource = RESOURCES[name]
            chart = Chart(
                pc, f"{resource.title}, {resource.unit}", self.scale, "Not measured", main=pc_first
            )
            chart.slots = self.slots
            chart.color = options["colors"].get(name, resource.color)
            self.place(chart, number, len(options["resources"]), 2 if pc_first else 5, gap)
            self.resources[name], self.history[name] = chart, []

    @staticmethod
    def place(chart: Chart, number: int, total: int, tall: int, gap: int) -> None:
        """One column up to `tall` graphs, then two. An odd first one gets the full width."""
        parent = chart.master
        columns = 1 if total <= tall else 2
        odd = columns == 2 and total % 2
        row, column = divmod(number + 1 if odd and number else number, columns)
        span = 2 if odd and number == 0 else 1
        parent.rowconfigure(row, weight=1, uniform="row")
        parent.columnconfigure(column, weight=1, uniform="column")
        chart.grid(row=row, column=column, columnspan=span, sticky="nsew", padx=gap, pady=gap)

    def build_top(self, gap: int) -> None:
        top = tk.Frame(self.body, bg=CARD, padx=2 * gap, pady=gap)
        top.pack(fill="x", padx=gap, pady=gap)
        line = tk.Frame(top, bg=CARD)
        line.pack(fill="x")
        big = ("Segoe UI Semibold", 16)
        self.light = tk.Label(line, text="●", bg=CARD, fg=SOFT, font=big)
        self.state = tk.Label(line, bg=CARD, fg=INK, font=big, text=self.settings["title"])
        self.light.pack(side="left")
        self.state.pack(side="left", padx=gap)
        for text, action in (("Customise", self.customise), ("Projects", self.show_projects)):
            tk.Button(
                line, text=text, command=action, bg=GRID, fg=INK, relief="flat",
                activebackground=SOFT, font=SMALL, padx=10,
            ).pack(side="right", padx=(gap, 0))  # fmt: skip
        self.message = tk.Label(
            top, bg=CARD, fg=INK, font=("Segoe UI", 11), anchor="w", justify="left"
        )
        self.message.pack(fill="x")
        self.bar = tk.Frame(top, bg=GRID, height=int(6 * self.scale))
        self.done = tk.Frame(self.bar, bg=LINE)
        self.facts = tk.Label(top, bg=CARD, fg=SOFT, font=SMALL, anchor="w", justify="left")
        if self.settings["status"]:
            self.bar.pack(fill="x", pady=gap)
            self.facts.pack(fill="x")
        elif not self.settings["graphs"]:
            self.message.config(text="Press Customise and add the log file your training writes.")
        self.shown: dict = {}

    def customise(self) -> None:
        from training_tracker.customise import Customise

        Customise(self.root, self.settings, self.path.parent, self.use)

    def show_projects(self) -> None:
        menu = tk.Menu(self.root, tearoff=False)
        for path in saved.projects():
            here = "●  " if path == self.path else "     "
            menu.add_command(label=here + saved.title(path), command=lambda p=path: self.open(p))
        menu.add_separator()
        menu.add_command(label="     New project...", command=self.new_project)
        menu.add_command(label="     Open a settings file...", command=self.open_file)
        menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def new_project(self) -> None:
        name = simpledialog.askstring("New project", "Name of the project:", parent=self.root)
        if name and name.strip():
            path = saved.new_project(name)
            saved.save(path, saved.START | {"title": name.strip()})
            self.open(path)
            self.customise()

    def open_file(self) -> None:
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("Settings", "*.json")])
        if path:
            self.open(Path(path).resolve())

    def open(self, path: Path) -> None:
        """Switches to another project. A file that can't be used changes nothing."""
        before = self.path, self.settings
        try:
            self.path, self.settings = path, saved.load(path)
            self.build()
        except PROBLEMS as problem:
            self.path, self.settings = before
            self.build()
            messagebox.showerror("Training Tracker", explain(path, problem), parent=self.root)
        else:
            saved.remember(path)
        self.update_status()
        self.update_graphs()

    def use(self, new: dict) -> None:
        self.settings = new
        saved.save(self.path, new)
        saved.remember(self.path)
        self.build()
        self.update_status()
        self.update_graphs()

    # --- keeping it up to date ---

    def tick(self) -> None:
        self.hidden = self.root.state() == "iconic"
        if not self.hidden:  # nothing is lost: the logs are read from where it stopped
            self.update_status()
            self.update_graphs()
        self.update_resources()
        self.root.after(int(self.settings["refresh_seconds"] * 1000), self.tick)

    def back(self, event) -> None:
        """Opened again after being minimised: show the newest at once."""
        if event.widget is self.root and self.hidden:
            self.hidden = False
            self.update_status()
            self.update_graphs()
            for chart in self.resources.values():
                chart.draw()

    def update_status(self) -> None:
        if not self.status_path:
            return
        status = read_status(self.status_path)
        # It can be missing for a moment while it is replaced, so one miss means nothing.
        self.misses = 0 if status else self.misses + 1
        if status or self.misses > 3:
            self.status = status
        new = describe(self.status, self.settings, time.time())
        if new == self.shown:
            return
        self.shown = new
        self.state.config(text=new["state"])
        self.light.config(fg=STATES.get(new["state"].lower(), SOFT))
        self.message.config(text=new["message"], wraplength=max(300, self.root.winfo_width() - 80))
        self.done.place(relwidth=new["done"], relheight=1)
        self.facts.config(text=new["facts"])

    def update_graphs(self) -> None:
        for name, log in self.logs.items():
            restarted, records = log.news()
            for file, series, _ in self.graphs:
                if file == name:
                    if restarted:
                        series.clear()
                    for record in records:
                        series.add(record)
        for _, series, chart in self.graphs:
            if self.drawn.get(chart) != series.version:
                self.drawn[chart] = series.version
                chart.values = series.values
                chart.marks = series.starts()
                chart.now = f"{series.values[-1]:.4g}" if series.values else ""
                chart.draw()

    def update_resources(self) -> None:
        for name, (value, limit) in self.meter.measure().items():
            chart, history = self.resources[name], self.history[name]
            if value is None:
                continue
            history.append(value)
            del history[: -self.slots]
            unit = RESOURCES[name].unit
            chart.limit = limit
            at = self.settings["warn_at"].get(name, RESOURCES[name].warn)
            chart.warning = too_high(name, value, limit, at, chart.warning)
            chart.values = history
            chart.label = lambda number, h=history, unit=unit: self.resource_label(h, number, unit)
            shown = f"{value:.1f}" if unit == "GB" else f"{value:.0f}"
            full = f" of {limit:.1f}" if unit == "GB" and limit else ""
            chart.now = f"{shown}{full} {unit}"
            if not self.hidden:
                chart.draw()

    def resource_label(self, history: list[float], number: int, unit: str) -> str:
        ago = (len(history) - 1 - number) * self.settings["refresh_seconds"]
        return f"{history[number]:.3g} {unit}   " + (f"{simple_time(ago)} ago" if ago else "now")


PROBLEMS = (OSError, ValueError, KeyError, TypeError, AttributeError)


def explain(path: Path, problem: Exception) -> str:
    # json's own message says which line is wrong.
    kind = "isn't valid JSON" if isinstance(problem, json.JSONDecodeError) else "can't be used"
    return f"{path.name} {kind}: {problem}"


def run(path: Path | None) -> None:
    """Opens this settings file. Without one: the last project, or an empty one."""
    choices = [path] if path else [*saved.projects(), saved.new_project("Training")]
    for number, choice in enumerate(choices, 1):
        try:
            tracker = Tracker(choice)
            break
        except PROBLEMS as problem:
            if number == len(choices):
                raise SystemExit(explain(choice, problem)) from None
    if choice.exists():
        saved.remember(choice)
    tracker.root.mainloop()
