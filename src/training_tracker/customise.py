"""The Customise screen: tick what you want to see. Nothing has to be typed."""

import os
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from training_tracker.chart import INK
from training_tracker.pc import RESOURCES
from training_tracker.sources import LogFile

AUTOMATIC = "#5a5a5a"  # shown for a graph whose colour the window picks itself


class Customise(tk.Toplevel):
    def __init__(self, root, settings: dict, folder: Path, done: Callable[[dict], None]):
        super().__init__(root)
        self.title("Customise")
        self.transient(root)
        self.settings = settings
        self.folder, self.done = folder, done
        self.logs: list[str] = list(settings["logs"])
        self.rows: list[tuple[dict, tk.BooleanVar, tk.StringVar, tk.StringVar]] = []

        names = ttk.Frame(self, padding=12)
        names.pack(fill="x")
        self.name = tk.StringVar(value=settings["title"])
        self.refresh = tk.StringVar(value=f"{settings['refresh_seconds']:g}")
        self.minutes = tk.StringVar(value=f"{settings['minutes']:g}")
        for column, (text, variable, width) in enumerate(
            (("Window title", self.name, 24), ("Look every (seconds)", self.refresh, 6),
             ("PC graphs show (minutes)", self.minutes, 6))
        ):  # fmt: skip
            ttk.Label(names, text=text).grid(row=0, column=column, sticky="w", padx=(0, 12))
            ttk.Entry(names, textvariable=variable, width=width).grid(
                row=1, column=column, sticky="w"
            )

        self.main = tk.StringVar(value=settings["main"])
        ttk.Label(names, text="Bigger").grid(row=0, column=3, sticky="w")
        for column, (text, value) in enumerate((("This PC", "pc"), ("Training", "training")), 3):
            ttk.Radiobutton(names, text=text, value=value, variable=self.main).grid(
                row=1, column=column, sticky="w", padx=(0, 8)
            )

        pc = ttk.LabelFrame(self, text="This PC", padding=8)
        pc.pack(fill="x", padx=12, pady=4)
        self.resources, self.warn_at, self.colors = {}, {}, dict(settings["colors"])
        for number, (key, resource) in enumerate(RESOURCES.items()):
            row, side = divmod(number, 2)
            self.resources[key] = tk.BooleanVar(value=key in settings["resources"])
            at = settings["warn_at"].get(key, resource.warn)
            self.warn_at[key] = tk.StringVar(value="" if at is None else f"{at:g}")
            parts = (
                ttk.Checkbutton(pc, text=resource.title, variable=self.resources[key]),
                self.swatch(pc, self.colors, key, resource.color),
                ttk.Label(pc, text="Red below" if resource.warn_below else "Red from"),
                ttk.Entry(pc, textvariable=self.warn_at[key], width=5),
                ttk.Label(pc, text=resource.warn_unit),
            )
            for column, part in enumerate(parts):
                part.grid(row=row, column=column + 6 * side, sticky="w", padx=4, pady=1)
            pc.columnconfigure(5, minsize=40)

        files = ttk.Frame(self, padding=(12, 8))
        files.pack(fill="x")
        ttk.Button(files, text="Add a log file...", command=self.add_log).pack(side="left")
        self.status = settings["status"]
        self.status_button = ttk.Button(files, command=self.choose_status)
        self.status_button.pack(side="left", padx=8)
        self.name_status()

        holder = ttk.LabelFrame(self, text="Numbers found in your logs", padding=4)
        holder.pack(fill="both", expand=True, padx=12, pady=4)
        self.canvas = tk.Canvas(holder, width=800, height=300, highlightthickness=0)
        scroll = ttk.Scrollbar(holder, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.list = ttk.Frame(self.canvas)
        self.canvas.create_window(0, 0, window=self.list, anchor="nw")
        self.list.bind(
            "<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        self.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-e.delta // 120, "units"))
        self.fill(settings["graphs"])

        buttons = ttk.Frame(self, padding=12)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Save", command=self.save).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=8)

    def swatch(self, parent, colors: dict, key: str, usual: str) -> tk.Button:
        """A small coloured button that opens the colour picker."""
        button = tk.Button(parent, bg=colors.get(key, usual), width=4, relief="flat", bd=1, fg=INK)
        if usual == AUTOMATIC and key not in colors:
            button.configure(text="auto")

        def pick() -> None:
            color = colorchooser.askcolor(button["bg"], parent=self, title="Colour")[1]
            if color:
                colors[key] = color
                button.configure(bg=color, activebackground=color, text="")

        button.configure(command=pick, activebackground=button["bg"])
        return button

    def fill(self, graphs: list[dict]) -> None:
        for child in self.list.winfo_children():
            child.destroy()
        self.rows.clear()
        row = 0
        for log in self.logs:
            ttk.Label(self.list, text=log, font=("Segoe UI Semibold", 9)).grid(
                row=row, column=0, columnspan=4, sticky="w", pady=(8, 0)
            )
            ttk.Button(self.list, text="Remove", command=lambda log=log: self.remove(log)).grid(
                row=row, column=4, sticky="e"
            )
            for column, text in enumerate(("Show", "Title", "Target line", "Colour")):
                ttk.Label(self.list, text=text).grid(row=row + 1, column=column, sticky="w")
            row += 2
            chosen = [dict(graph) for graph in graphs if graph["file"] == log]
            used = {name for graph in chosen for name in graph["names"]}
            source = LogFile(self.folder / log)
            source.news()
            others = [
                {"file": log, "names": [name], "title": name.replace("_", " ").capitalize()}
                for name in sorted(source.names - used)
            ]
            if not chosen and not others:
                text = "No numbers in it yet. Come back when the training has started."
                ttk.Label(self.list, text=text).grid(row=row, column=0, columnspan=4, sticky="w")
                row += 1
            for graph in [*chosen, *others]:
                on = tk.BooleanVar(value=any(graph is one for one in chosen))
                title = tk.StringVar(value=graph["title"])
                target = graph.get("target")
                target = tk.StringVar(value="" if target is None else f"{target:g}")
                ttk.Checkbutton(self.list, text=" + ".join(graph["names"]), variable=on).grid(
                    row=row, column=0, sticky="w", padx=(0, 10)
                )
                ttk.Entry(self.list, textvariable=title, width=32).grid(row=row, column=1, padx=4)
                ttk.Entry(self.list, textvariable=target, width=8).grid(row=row, column=2, padx=4)
                self.swatch(self.list, graph, "color", AUTOMATIC).grid(row=row, column=3)
                self.rows.append((graph, on, title, target))
                row += 1

    def graphs(self) -> list[dict]:
        """The ticked rows. Options that were written by hand are kept."""
        found = []
        for graph, on, title, target in self.rows:
            if on.get():
                graph = graph | {"title": title.get().strip() or graph["names"][0]}
                graph.pop("target", None)
                if target.get().strip():
                    graph["target"] = float(target.get())
                found.append(graph)
        return found

    def short(self, path: str) -> str:
        """Relative when it is near, so the settings still work after moving the folder."""
        try:
            near = os.path.relpath(path, self.folder)
        except ValueError:  # another drive
            return path
        return path if near.count("..") > 2 else near.replace("\\", "/")

    def add_log(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Choose the log your training writes",
            filetypes=[("Logs", "*.jsonl *.ndjson *.csv *.tsv *.log *.txt"), ("All files", "*")],
        )
        if path and self.short(path) not in self.logs:
            self.logs.append(self.short(path))
            self.refill()

    def remove(self, log: str) -> None:
        self.logs.remove(log)
        self.refill()

    def refill(self) -> None:
        try:
            self.fill(self.graphs())
        except ValueError:
            self.complain()

    def choose_status(self) -> None:
        if self.status:
            self.status = None
        elif path := filedialog.askopenfilename(
            parent=self, title="Choose the status file", filetypes=[("JSON", "*.json")]
        ):
            self.status = self.short(path)
        self.name_status()

    def name_status(self) -> None:
        text = f"Forget status file ({self.status})" if self.status else "Add a status file..."
        self.status_button.configure(text=text)

    def complain(self) -> None:
        messagebox.showerror("Customise", "Targets, limits and times must be numbers.", parent=self)

    def save(self) -> None:
        try:
            new = self.settings | {
                "title": self.name.get().strip() or "Training",
                "refresh_seconds": max(0.5, float(self.refresh.get())),
                "minutes": max(1.0, min(120.0, float(self.minutes.get()))),
                "main": self.main.get(),
                "status": self.status,
                "logs": self.logs,
                "graphs": self.graphs(),
                "colors": self.colors,
                "warn_at": {
                    key: float(at.get()) if at.get().strip() else None
                    for key, at in self.warn_at.items()
                },
                "resources": [key for key, on in self.resources.items() if on.get()],
            }
        except ValueError:
            self.complain()
            return
        self.done(new)
        self.destroy()
