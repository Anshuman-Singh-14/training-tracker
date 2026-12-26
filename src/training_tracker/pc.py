"""Measures this PC. Asks Windows and the NVIDIA driver directly, which takes microseconds."""

import ctypes
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass

# Colours that stay easy to tell apart next to each other, also for colour-blind people.
# Red is missing on purpose: it is kept for warnings.
COLORS = ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef")


@dataclass(frozen=True)
class Resource:
    title: str
    unit: str
    color: str
    warn: float | None  # the card turns dark red from here. None = never
    warn_unit: str = "%"
    warn_below: bool = False


# GPU load has no warning: near 100% is what you want while training.
RESOURCES = {
    "gpu_load": Resource("GPU load", "%", COLORS[0], None),
    "gpu_temperature": Resource("GPU temperature", "°C", COLORS[1], 80, "°C"),
    "gpu_memory": Resource("GPU memory", "GB", COLORS[2], 95),
    "gpu_power": Resource("GPU power", "W", COLORS[3], None, "W"),
    "cpu": Resource("CPU load", "%", COLORS[4], 95),
    "memory": Resource("RAM", "GB", COLORS[5], 85),
    "disk_free": Resource("Free disk space", "GB", COLORS[6], 15, "GB", warn_below=True),
}


def too_high(name: str, value: float, limit: float | None, at: float | None, was: bool) -> bool:
    """Should the card warn? It stays on until the value is a bit better, so it can't flicker."""
    if at is None:
        return False
    resource = RESOURCES[name]
    if resource.warn_unit == "%" and limit:
        value = 100 * value / limit
    margin = at * 0.03 if was else 0
    return value <= at + margin if resource.warn_below else value >= at - margin


def be_gentle() -> None:
    """Windows' efficiency mode: use the small cores, slowly, and only after everything else."""
    if os.name != "nt":
        return
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    this = ctypes.c_void_p(kernel.GetCurrentProcess())
    kernel.SetPriorityClass(this, 0x4000)  # below normal
    power_throttling, on = 4, (ctypes.c_ulong * 3)(1, 1, 1)
    kernel.SetProcessInformation(this, power_throttling, ctypes.byref(on), ctypes.sizeof(on))


class _Rates(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _GpuMemory(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in ("total", "free", "used")]


class _Ram(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong) for name in ("total", "free", "a", "b", "c", "d", "e")
    ]


class Gpu:
    """The first NVIDIA card. Without one, every answer is None."""

    def __init__(self):
        self._card = ctypes.c_void_p()
        try:
            self._nvml = ctypes.CDLL("nvml.dll" if os.name == "nt" else "libnvidia-ml.so.1")
            self._works = (
                self._nvml.nvmlInit_v2() == 0
                and self._nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self._card)) == 0
            )
        except (OSError, AttributeError):
            self._works = False

    def _ask(self, function: str, answer, *extra):
        if not self._works:
            return None
        call = getattr(self._nvml, function, None)
        good = call is not None and call(self._card, *extra, ctypes.byref(answer)) == 0
        return answer if good else None

    def load(self) -> float | None:
        found = self._ask("nvmlDeviceGetUtilizationRates", _Rates())
        return None if found is None else float(found.gpu)

    def memory(self) -> tuple[float, float] | None:
        found = self._ask("nvmlDeviceGetMemoryInfo", _GpuMemory())
        return None if found is None else (found.used / 2**30, found.total / 2**30)

    def temperature(self) -> float | None:
        found = self._ask("nvmlDeviceGetTemperature", ctypes.c_uint(), 0)
        return None if found is None else float(found.value)

    def power(self) -> float | None:
        found = self._ask("nvmlDeviceGetPowerUsage", ctypes.c_uint())
        return None if found is None else found.value / 1000


class Meter:
    """measure() gives {name: (value, highest possible or None)} for the names asked for."""

    def __init__(self, names: list[str], folder: str = "."):
        self.gpu = Gpu() if any(name.startswith("gpu") for name in names) else None
        self._folder = folder
        self._cpu_before = (0, 0)
        ways: dict[str, Callable] = {
            "gpu_load": lambda: (self.gpu.load(), 100),
            "gpu_memory": lambda: self.gpu.memory() or (None, None),
            "gpu_temperature": lambda: (self.gpu.temperature(), 100),
            "gpu_power": lambda: (self.gpu.power(), None),
            "cpu": lambda: (self._cpu(), 100),
            "memory": _ram,
            "disk_free": self._disk,
        }
        self._ways = {name: ways[name] for name in names if name in ways}
        self._cpu()  # the first answer only starts the count

    def measure(self) -> dict[str, tuple[float | None, float | None]]:
        return {name: way() for name, way in self._ways.items()}

    def _disk(self) -> tuple[float, float]:
        usage = shutil.disk_usage(self._folder)
        return usage.free / 1e9, usage.total / 1e9

    def _cpu(self) -> float | None:
        if os.name != "nt":
            return None
        idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
        ctypes.windll.kernel32.GetSystemTimes(*map(ctypes.byref, (idle, kernel, user)))
        now = (idle.value, kernel.value + user.value)  # kernel time includes idle time
        (idle_before, all_before), self._cpu_before = self._cpu_before, now
        if not all_before or now[1] == all_before:
            return None
        return 100 * (1 - (now[0] - idle_before) / (now[1] - all_before))


def _ram() -> tuple[float | None, float | None]:
    status = _Ram(length=ctypes.sizeof(_Ram))
    if os.name != "nt" or not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None, None
    return (status.total - status.free) / 2**30, status.total / 2**30
