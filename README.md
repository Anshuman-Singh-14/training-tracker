# training-tracker

A small window that shows how busy your PC is, and plots the log of any training while it runs.

![The window, with PC graphs on the left and training graphs on the right](docs/screenshot.png)

- **Works with any training** that writes a log: JSON lines, CSV or plain text.
- **Light:** it had no measurable effect on training speed ([numbers below](#how-it-stays-out-of-the-way)).
- **Only reads.** It never touches your training or its files.
- **An app or a package.** The app needs nothing else. The package needs only Python 3.11 or newer.

Made for 64-bit Windows 10 and 11. GPU graphs need an NVIDIA card. Other cards show "Not measured".

## Get the app

1. Download **Training-Tracker-Setup.exe** from the
   [latest release](https://github.com/Anshuman-Singh-14/training-tracker/releases/latest).
2. Open it. Windows may say "Windows protected your PC", because the app isn't signed. Choose
   **More info**, then **Run anyway**.
3. Open **Training Tracker** from the Start menu.
4. Press **Customise**, then **Add a log file**, and tick the numbers you want to see.

**Projects** switches between trainings, and the app opens the last one next time. To remove the app, use
Settings, Apps. Your projects are kept in `%APPDATA%\Training Tracker`.

## Or use it with Python

```powershell
uv tool install git+https://github.com/Anshuman-Singh-14/training-tracker
training-tracker                  # the last project
training-tracker my-project.json  # or this settings file
```

To see it with made-up numbers first, download this repo and run `training-tracker examples/demo.json`.

## Customise

Choose which PC graphs and which numbers are shown, their titles, colours and target lines, and whether
the PC or the training is bigger.

A PC card turns dark red when its value gets too high: GPU temperature from 80 °C, GPU memory from 95%,
CPU from 95%, RAM from 85%, and free disk space below 15 GB. Change the limits, or empty one to switch it
off. GPU load has none, because near 100% is what you want while training.

## What it can read

| File | Example |
|---|---|
| `.jsonl` | `{"step": 10, "loss": 0.5}` or `{"name": "loss", "value": 0.5, "step": 10}` |
| `.csv`, `.tsv` | The first line has the names |
| Any other text | `step 10 loss: 0.53 lr=2e-4` |

A log must be written to while the training runs. If a program only prints to the terminal, save that
to a file as well. A single JSON file that is rewritten as a whole is not a log.

## The settings file

Customise writes it. A few options exist only here:

| Option | Meaning |
|---|---|
| `status` | A JSON file saying what the program does now: state, message, step, time left |
| `fields` | Its names, if they differ, like `{"step": "iter", "total": "max_iter"}`. The usual names: `state`, `message`, `step`, `total_steps`, `eta_seconds`, `updated_at`, `last_error` |
| `facts` | More things to show from it, like `{"Best score": "best_score"}` |
| `max` (of a graph) | A fixed top for the axis |
| `names` (of a graph) | Several names are joined into one line |
| `step`, `group` (of a graph) | Names of the step and round numbers. The usual ones are `step` and `round` |

File names are relative to the settings file.

## How it stays out of the way

- It asks Windows and the NVIDIA driver directly, instead of starting `nvidia-smi` each time.
- It reads only what was added to a log, and keeps at most 2,000 points for each graph.
- It redraws only what changed, and draws nothing while it is minimised.
- It runs in Windows' efficiency mode, at a lower priority than your training.

Measured on an RTX 3050 laptop, 28 training steps each, taking turns: 1,278 ms a step without the window
and 1,276 ms with it. The difference is smaller than the normal variation.

## Use it from your own program

```python
from training_tracker import Gpu, run

Gpu().temperature()      # 64.0, or None without an NVIDIA card
run("my-project.json")   # opens the window, and returns when it is closed
```

Another program can also open the installed app with its own settings file:
`training-tracker.exe my-project.json`. [bolchaal](https://github.com/Anshuman-Singh-14/bolchaal) does both.

## Licence

MIT
