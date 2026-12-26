"""The tracker. Tests of the real window are skipped where there is no screen."""

import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from training_tracker import pc, settings
from training_tracker.app import describe
from training_tracker.pc import RESOURCES, Meter
from training_tracker.sources import LogFile, Series, parse_json, parse_text, read_status

ROOT = Path(__file__).parents[1]


def add(path, text):
    with path.open("a", encoding="utf-8", newline="") as file:
        file.write(text)


@pytest.fixture(autouse=True)
def own_home(tmp_path, monkeypatch):
    """The tests must never touch the projects of the person who runs them."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))


# --- reading logs ---


@pytest.mark.parametrize(
    "line, found",
    [
        ('{"loss": 0.5, "epoch": 1}', {"loss": 0.5, "epoch": 1}),
        ('{"eval": {"loss": 0.4}, "ok": true, "x": NaN}', {"eval.loss": 0.4}),
        ('{"name": "train_loss", "value": 0.3, "step": 10}', {"train_loss": 0.3, "step": 10}),
        ('{"name": "started", "value": null, "round": 1}', {"round": 1}),
        ("[1, 2]", {}),
        ("not json", {}),
    ],
)
def test_json_lines(line, found):
    assert parse_json(line) == found


@pytest.mark.parametrize(
    "line, found",
    [
        ("step 10 loss: 0.53 lr=2e-4", {"step": 10, "loss": 0.53, "lr": 2e-4}),
        ("{'loss': 1.25, 'epoch': 0.5}", {"loss": 1.25, "epoch": 0.5}),
        ("Epoch 3/10, val_acc = 0.91", {"Epoch": 3, "val_acc": 0.91}),
        ("temp: -4.5 done", {"temp": -4.5}),
        ("nothing here", {}),
    ],
)
def test_any_text_log(line, found):
    assert parse_text(line) == found


def test_reads_only_what_is_new_and_waits_for_half_lines(tmp_path):
    path = tmp_path / "log.jsonl"
    log = LogFile(path)
    assert log.news() == (False, [])  # not there yet
    add(path, '{"loss": 3}\n{"lo')
    assert log.news() == (False, [{"loss": 3}])
    assert log.news() == (False, [])
    add(path, 'ss": 2}\n')
    assert log.news() == (False, [{"loss": 2}])
    assert log.names == {"loss"}


def test_a_log_that_starts_again_is_noticed(tmp_path):
    path = tmp_path / "log.jsonl"
    add(path, '{"loss": 3}\n{"loss": 2}\n')
    log = LogFile(path)
    log.news()
    path.write_text('{"loss": 9}\n')
    assert log.news() == (True, [{"loss": 9}])
    # Another file with the same name, even when it is longer.
    path.rename(tmp_path / "old.jsonl")
    add(path, '{"loss": 1}\n' * 5)
    assert log.news() == (True, [{"loss": 1}] * 5)


def test_csv(tmp_path):
    path = tmp_path / "log.csv"
    add(path, "\ufeffepoch,loss,note\r\n1,0.5,good\r\n2,,\r\n")
    assert LogFile(path).news()[1] == [{"epoch": 1, "loss": 0.5}, {"epoch": 2}]


# --- the points of a graph ---


def series(*rows, **options):
    found = Series(["loss"], **options)
    for round, step, loss in rows:
        found.add({"round": round, "step": step, "loss": loss})
    return found


def test_steps_redone_after_a_crash_count_once():
    found = series((1, 10, 0.9), (1, 20, 0.8), (1, 10, 0.7), (2, 10, 0.5))
    assert found.values == [0.7, 0.5]
    assert found.starts() == [(0, "round 1"), (1, "round 2")]
    assert found.label(1) == "0.5   round 2   step 10"


def test_several_names_make_one_line():
    found = Series(["before", "score"])
    for record in ({"before": 5}, {"other": 1}, {"score": 60, "round": 1}):
        found.add(record)
    assert found.values == [5, 60]


def test_a_huge_log_stays_small_and_keeps_its_peak():
    found = Series(["loss"], most=100)
    for number in range(20_000):
        found.add({"loss": 99 if number == 12_345 else number % 7})
    assert len(found.values) <= 100 and 99 in found.values
    assert len(found.values) == len(found.places)


# --- status, PC and settings ---


def test_status_file(tmp_path):
    path = tmp_path / "status.json"
    assert read_status(path) is None
    path.write_text('{"state": "run')
    assert read_status(path) is None  # half-written
    path.write_text(
        '{"state": "running", "message": "Training.", "step": 25, "total_steps": 100, '
        '"eta_seconds": 300, "updated_at": "2026-12-26T09:00:00Z", "best": 61.5}'
    )
    clock = datetime(2026, 12, 26, 9, 0, 5, tzinfo=UTC).timestamp()
    shown = describe(read_status(path), {"facts": {"Best": "best"}}, clock)
    assert (shown["state"], shown["message"], shown["done"]) == ("Running", "Training.", 0.25)
    assert shown["facts"].split("     ") == ["Step: 25 of 100", "Left: 5 min", "Best: 61.5"]
    assert describe(read_status(path), {}, clock + 60)["state"] == "Not responding"


def test_status_of_another_program():
    names = {"fields": {"step": "iter", "total": "max_iter", "updated": "ts"}}
    shown = describe({"iter": 5, "max_iter": 10, "ts": 1000.0}, names, 1010.0)
    assert (shown["state"], shown["done"]) == ("Running", 0.5)
    assert describe(None, {}, 0)["state"] == "Waiting"


def test_measures_only_what_is_asked():
    found = Meter(["cpu", "disk_free"]).measure()
    assert list(found) == ["cpu", "disk_free"] and found["disk_free"][0] > 0
    assert set(Meter(list(RESOURCES)).measure()) == set(RESOURCES)


def test_no_graphics_card_is_fine(monkeypatch):
    def missing(_):
        raise OSError

    monkeypatch.setattr(pc.ctypes, "CDLL", missing)
    assert Meter(["gpu_load", "gpu_memory"]).measure()["gpu_memory"] == (None, None)


def test_settings_are_filled_in_and_kept(tmp_path):
    path = tmp_path / "deep" / "x.json"
    assert settings.load(path) == settings.START
    settings.save(path, settings.START | {"title": "Mine"})
    assert settings.load(path)["title"] == "Mine"


def test_the_demo_works():
    folder = ROOT / "examples"
    demo = settings.load(folder / "demo.json")
    for graph in demo["graphs"]:
        log = LogFile(folder / graph["file"])
        log.news()
        assert set(graph["names"]) | {graph["step"]} <= log.names


def test_other_programs_can_import_it_without_a_screen():
    code = "import sys, training_tracker; print('tkinter' in sys.modules)"
    found = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert found.stdout.strip() == "False"


def test_only_the_settings_are_ever_written():
    for path in (ROOT / "src" / "training_tracker").glob("*.py"):
        source = path.read_text(encoding="utf-8")
        if path.name != "settings.py":
            assert not re.search(
                r"write_|\.write\(|open\([^)]*\"[wa]|unlink|remove\(path", source
            ), path.name


# --- the real window ---


@pytest.fixture
def window(tmp_path):
    import tkinter

    from training_tracker.app import Tracker

    log = tmp_path / "log.csv"
    add(log, "step,loss,acc\n" + "".join(f"{n},{9 - n},{n}\n" for n in range(9)))
    graph = {"title": "Loss", "file": "log.csv", "names": ["loss"], "step": "step"}
    settings.save(tmp_path / "t.json", {"logs": ["log.csv"], "graphs": [graph]})
    try:
        found = Tracker(tmp_path / "t.json")
    except tkinter.TclError as error:
        if "display" not in str(error):
            raise
        pytest.skip("no screen here")
    found.root.update()
    yield found
    found.root.destroy()


def test_the_window_draws_and_follows_the_log(window, tmp_path):
    _, series, chart = window.graphs[0]
    assert series.values[-1] == 1 and chart.find_all()
    add(tmp_path / "log.csv", "9,0.25,9\n")
    window.update_graphs()
    assert series.values[-1] == 0.25 and chart.now == "0.25"


def test_minimised_it_draws_nothing_and_catches_up(window, tmp_path):
    _, series, chart = window.graphs[0]
    window.hidden = True
    drawn = []
    for resource in window.resources.values():
        resource.draw = lambda: drawn.append(1)
    window.update_resources()
    assert not drawn
    add(tmp_path / "log.csv", "9,0.5,9\n")
    window.back(type("Event", (), {"widget": window.root}))
    assert series.values[-1] == 0.5 and chart.now == "0.5" and drawn


def test_only_the_line_moves_when_nothing_else_changed(window):
    _, series, chart = window.graphs[0]
    chart.draw()
    axis, line = chart.find_all()[0], chart._line
    series.values[-1] = 5
    chart.draw()
    assert (chart.find_all()[0], chart._line) == (axis, line)
    assert chart.coords(line)[-1] == pytest.approx(chart._place(8)[1], abs=0.1)


def test_pc_graphs_are_readable_from_the_start(window):
    chart = window.resources["memory"]
    chart.values = [1.0, 2.0]
    width = chart._place(1)[0] - chart._place(0)[0]
    assert width * 9 == pytest.approx(chart._area()[2] - chart._area()[0])  # not 1 of 150
    chart.values = [1.0] * 500
    assert chart._slots() == window.slots


def test_the_pc_can_come_first_or_the_training(window):
    assert window.resources["cpu"].main and not window.graphs[0][2].main
    window.use(window.settings | {"main": "training"})
    assert window.graphs[0][2].main and not window.resources["cpu"].main


def test_opening_the_window_is_tried_again(monkeypatch):
    from training_tracker import app

    answers = [app.tk.TclError("Can't find a usable tk.tcl"), app.tk.TclError("x"), "window"]

    def flaky():
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(app.tk, "Tk", flaky)
    assert app.open_window() == "window"


@pytest.mark.parametrize(
    "name, value, limit, at, was, warns",
    [
        ("gpu_temperature", 79, 100, 80, False, False),
        ("gpu_temperature", 80, 100, 80, False, True),
        ("gpu_temperature", 78, 100, 80, True, True),  # no flickering around the limit
        ("gpu_temperature", 77, 100, 80, True, False),
        ("memory", 14.0, 15.7, 85, False, True),  # percent of all the RAM
        ("memory", 10.0, 15.7, 85, False, False),
        ("disk_free", 12, 500, 15, False, True),
        ("disk_free", 80, 500, 15, False, False),
        ("gpu_load", 100, 100, None, False, False),
    ],
)
def test_when_a_card_turns_red(name, value, limit, at, was, warns):
    assert pc.too_high(name, value, limit, at, was) == warns


def test_a_hot_card_is_red_and_says_so(window):
    chart = window.resources["memory"]
    window.settings["warn_at"] = {"memory": 1}
    window.update_resources()
    assert chart["bg"] == "#3b1218"
    assert any(
        "⚠" in chart.itemcget(i, "text") for i in chart.find_all() if chart.type(i) == "text"
    )
    window.settings["warn_at"] = {"memory": None}
    window.update_resources()
    assert chart["bg"] == "#191919"


def test_every_graph_has_its_own_colour(window):
    charts = [*window.resources.values(), *(chart for *_, chart in window.graphs)]
    assert len({chart.color for chart in charts}) == len(charts)


def test_customise_changes_what_is_tracked(window, tmp_path):
    from training_tracker.customise import Customise

    screen = Customise(window.root, window.settings, tmp_path, window.use)
    rows = {row[0]["names"][0]: row for row in screen.rows}
    assert set(rows) == {"loss", "acc", "step"}
    rows["loss"][1].set(False)
    rows["acc"][1].set(True)
    rows["acc"][2].set("Accuracy")
    rows["acc"][3].set("8")
    screen.resources["gpu_load"].set(False)
    screen.warn_at["cpu"].set("50")
    screen.warn_at["memory"].set("")
    screen.colors["cpu"] = rows["acc"][0]["color"] = "#ffffff"
    screen.save()
    window.root.update()
    assert window.settings["warn_at"]["cpu"] == 50 and window.settings["warn_at"]["memory"] is None
    assert window.resources["cpu"].color == window.graphs[0][2].color == "#ffffff"
    kept = settings.load(tmp_path / "t.json")
    assert [(g["title"], g["target"]) for g in kept["graphs"]] == [("Accuracy", 8)]
    assert "gpu_load" not in kept["resources"]
    assert window.graphs[0][1].values == list(range(9)) or window.update_graphs() is None
    assert window.graphs[0][1].values == list(range(9))


# --- the app ---


def project(path, title="Mine", **more):
    settings.save(path, settings.START | {"title": title} | more)
    return path


def test_projects_are_remembered_newest_first_and_deleted_ones_are_forgotten(tmp_path):
    assert settings.projects() == []
    a, b = project(tmp_path / "a.json"), project(tmp_path / "b.json")
    for path in (a, b, a):
        settings.remember(path)
    assert settings.projects() == [a, b] and settings.title(a) == "Mine"
    a.unlink()
    assert settings.projects() == [b]
    (settings.home() / "projects.json").write_text("broken")
    assert settings.projects() == []


def test_new_projects_get_a_safe_free_file():
    first = settings.new_project('my: "net" / v2')
    assert first.name == "my net  v2.json"
    project(first)
    assert settings.new_project('my: "net" / v2').name == "my net  v2 2.json"


def test_switching_projects(window, tmp_path, monkeypatch):
    from training_tracker import app

    said = []
    monkeypatch.setattr(app.messagebox, "showerror", lambda *text, **_: said.append(text[1]))
    first = window.path
    window.open(project(tmp_path / "other.json", "Other", resources=["memory"]))
    assert window.root.title() == "Other" and list(window.resources) == ["memory"]
    assert settings.projects()[0].name == "other.json"

    (tmp_path / "bad.json").write_text("{oops")
    project(tmp_path / "odd.json", resources=["moon"])
    for name in ("bad.json", "odd.json"):
        window.open(tmp_path / name)
        assert window.root.title() == "Other"  # the good one stays
    assert "valid JSON" in said[0] and "odd.json" in said[1]
    window.open(first)
    assert window.graphs


def test_starting_without_a_file_opens_the_last_good_project(tmp_path, monkeypatch):
    from training_tracker import app

    opened = []

    class Fake:
        def __init__(self, path):
            settings.load(path)
            opened.append(path)
            self.root = type("Root", (), {"mainloop": lambda self: None})()

    monkeypatch.setattr(app, "Tracker", Fake)
    app.run(None)
    assert opened[-1].name == "Training.json"  # the very first start
    good, bad = project(tmp_path / "good.json"), project(tmp_path / "bad.json")
    settings.remember(good)
    settings.remember(bad)
    bad.write_text("{oops")
    app.run(None)
    assert opened[-1] == good
    with pytest.raises(SystemExit, match="valid JSON"):
        app.run(bad)
