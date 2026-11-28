"""Sample separate process or container resource usage without extra dependencies."""
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
from time import monotonic


DOCKER = ("docker", "--context", "default")


@dataclass(frozen=True)
class ProcessUsage:
    cpu_seconds: float
    rss_bytes: int


class MemoryCounters(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in (
            "peak", "working_set", "peak_paged", "paged", "peak_nonpaged",
            "nonpaged", "pagefile", "peak_pagefile",
        )
    ]


def windows_usage(pid: int) -> ProcessUsage:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
    kernel.K32GetProcessMemoryInfo.argtypes = (
        wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD,
    )
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        raise OSError(ctypes.get_last_error(), "OpenProcess")
    try:
        created, exited, system, user = (wintypes.FILETIME() for _ in range(4))
        counters = MemoryCounters()
        counters.size = ctypes.sizeof(counters)
        if not kernel.GetProcessTimes(handle, *map(ctypes.byref, (created, exited, system, user))):
            raise OSError(ctypes.get_last_error(), "GetProcessTimes")
        if not kernel.K32GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.size):
            raise OSError(ctypes.get_last_error(), "GetProcessMemoryInfo")
        ticks = sum((value.dwHighDateTime << 32) + value.dwLowDateTime for value in (system, user))
        return ProcessUsage(ticks / 10_000_000, counters.working_set)
    finally:
        kernel.CloseHandle(handle)


def linux_usage(stat: str, ticks_per_second: int, page_size: int) -> ProcessUsage:
    # The executable name is enclosed in parentheses and can contain spaces or ')'.
    fields = stat[stat.rindex(")") + 2:].split()
    return ProcessUsage((int(fields[11]) + int(fields[12])) / ticks_per_second, int(fields[21]) * page_size)


def process_usage(pid: int) -> ProcessUsage:
    if sys.platform == "win32":
        return windows_usage(pid)
    if sys.platform == "linux":
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        return linux_usage(stat, os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE"))
    raise OSError("process sampling is unsupported on this platform")


def docker_usage(output: str) -> tuple[float, int]:
    stats = json.loads(output)
    memory = stats["MemUsage"].split(" / ", 1)[0]
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(B|KiB|MiB|GiB)", memory)
    if match is None or not stats["CPUPerc"].endswith("%"):
        raise ValueError("invalid Docker stats units")
    units = {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}
    return float(stats["CPUPerc"][:-1]), round(float(match[1]) * units[match[2]])


class Sampler:
    def __init__(self, generator_pid: int, target_pid: int | None, container: str | None, env: dict):
        self.generator_pid = generator_pid
        self.target_pid = target_pid
        self.container = container
        self.env = env
        self.interval = 2.0 if container else 0.5
        self.started = monotonic()
        self.previous = {}
        self.samples = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.collect, name="resource-sampler")

    def sample_process(self, component: str, pid: int) -> None:
        elapsed = monotonic() - self.started
        row = {"component": component, "elapsed_seconds": elapsed,
               "source": "win32-process" if sys.platform == "win32" else "linux-procfs",
               "cpu_percent": None, "rss_bytes": None}
        try:
            usage = process_usage(pid)
            row["rss_bytes"] = usage.rss_bytes
            previous = self.previous.get(component)
            if previous and elapsed > previous[0]:
                row["cpu_percent"] = max(0, 100 * (usage.cpu_seconds - previous[1]) / (elapsed - previous[0]))
            self.previous[component] = (elapsed, usage.cpu_seconds)
        except (OSError, ValueError, IndexError):
            # Process might have terminated between samples.
            self.previous.pop(component, None)
        self.samples.append(row)

    def sample_container(self) -> None:
        row = {"component": "target", "elapsed_seconds": monotonic() - self.started, "source": "docker-stats",
               "cpu_percent": None, "rss_bytes": None, "cgroup_memory_bytes": None}
        try:
            result = subprocess.run([*DOCKER, "stats", "--no-stream", "--format", "{{json .}}",
                                     self.container], env=self.env, capture_output=True, text=True,
                                    check=True, timeout=4)
            row["cpu_percent"], row["cgroup_memory_bytes"] = docker_usage(result.stdout)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            pass
        self.samples.append(row)

    def collect(self) -> None:
        deadline = monotonic()
        while not self.stop.is_set():
            self.sample_process("generator", self.generator_pid)
            if self.container:
                self.sample_container()
            else:
                self.sample_process("target", self.target_pid)
            deadline += self.interval
            self.stop.wait(max(0.0, deadline - monotonic()))

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exception):
        self.stop.set()
        self.thread.join()
