"""The machine this service shares with other projects: what is free, and what the service must not do when little is.

* A scan waits in the queue while memory for another browser is missing, and new scans are refused when the disk is
  nearly full. The rest of the server keeps working.
* Pictures and recordings of old scans are deleted after SITEVERIQ_ARTIFACT_DAYS (findings and reports stay).
* The numbers are shown only to the operators named in SITEVERIQ_OPERATORS, not to customers.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

log = logging.getLogger("siteveriq.machine")
EVERY_S = 30.0
MB = 1024 * 1024


def _number(path: str) -> int | None:
    try:
        text = Path(path).read_text().strip()
    except OSError:
        return None
    return int(text) if text.isdigit() else None


def memory(proc: Path = Path("/proc/meminfo"), group: str = "/sys/fs/cgroup") -> tuple[int, int] | None:
    """(total, available) in MB: the smaller of what the machine and this container's limit leave. None: unknown here."""
    if sys.platform in ("win32", "darwin"):
        return elsewhere()
    try:
        text = proc.read_text()
    except OSError:
        return None
    got = {k: int(v) // 1024 for k, v in re.findall(r"^(MemTotal|MemAvailable):\s+(\d+) kB", text, re.M)}
    if len(got) < 2:
        return None
    total, free = got["MemTotal"], got["MemAvailable"]
    names = ("memory.max", "memory.current", "memory.stat", "inactive_file")
    if not Path(f"{group}/{names[0]}").exists():  # servers that still count memory the older way (cgroup v1)
        names = ("memory/memory.limit_in_bytes", "memory/memory.usage_in_bytes", "memory/memory.stat", "total_inactive_file")
    limit, used = _number(f"{group}/{names[0]}"), _number(f"{group}/{names[1]}")
    if limit and used is not None:
        cache = 0
        try:  # memory the kernel gives back at once is not used up
            m = re.search(rf"^{names[3]} (\d+)", Path(f"{group}/{names[2]}").read_text(), re.M)
            cache = int(m.group(1)) if m else 0
        except OSError:
            pass
        total, free = min(total, limit // MB), min(free, max(0, limit - used + cache) // MB)
    return total, free


def elsewhere() -> tuple[int, int] | None:
    """Windows and macOS, for the runner on a customer's computer."""
    if sys.platform == "win32":
        from .winjob import memory as windows
        return windows()
    try:
        total = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5).stdout)
        said = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout
        page = int(re.search(r"page size of (\d+)", said)[1])
        free = sum(int(m) for m in re.findall(r"^Pages (?:free|inactive|speculative|purgeable):\s+(\d+)", said, re.M)) * page
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return None
    return total // MB, min(total, free) // MB


def held_by(pid: int, proc: Path = Path("/proc")) -> int | None:
    """MB that a process and everything it started hold together (Linux). None: unknown here."""
    parent, held = {}, {}
    try:
        page = os.sysconf("SC_PAGE_SIZE")
        for d in proc.glob("[0-9]*"):
            try:
                rest = (d / "stat").read_text().rsplit(")", 1)[1].split()
            except OSError:  # it ended meanwhile
                continue
            parent[int(d.name)], held[int(d.name)] = int(rest[1]), int(rest[21]) * page
    except (AttributeError, ValueError, OSError):
        return None
    mine = {pid} & set(held)
    while more := {p for p, q in parent.items() if q in mine} - mine:
        mine |= more
    return sum(held[p] for p in mine) // MB if mine else None


class Machine:
    def __init__(self, data_dir: Path, memory_per_scan_mb: int, min_disk_mb: int, read_memory=memory):
        self.data_dir, self.need_mb, self.min_disk_mb, self._memory = data_dir, memory_per_scan_mb, min_disk_mb, read_memory
        self.samples: deque[dict] = deque(maxlen=int(24 * 3600 / EVERY_S))
        self._starting: list[float] = []  # scans admitted a moment ago, whose browser is not in the numbers yet
        self._guard = threading.Lock()

    def sample(self) -> dict:
        mem, disk = self._memory(), shutil.disk_usage(self.data_dir)
        load = os.getloadavg()[0] if hasattr(os, "getloadavg") else None
        return {"at": time.time(), "memory_total_mb": mem and mem[0], "memory_free_mb": mem and mem[1], "disk_total_mb": disk.total // MB,
                "disk_free_mb": disk.free // MB, "load": load and round(load, 2), "cpus": os.cpu_count()}

    def disk_full(self) -> bool:
        return shutil.disk_usage(self.data_dir).free // MB < self.min_disk_mb

    def admit(self) -> bool:
        """Is there memory for one more browser now? Counts the ones that were admitted in the last 20 seconds."""
        mem = self._memory()
        with self._guard:
            now = time.time()
            self._starting = [t for t in self._starting if now - t < 20]
            if mem and mem[1] < self.need_mb * (len(self._starting) + 1):
                return False
            self._starting.append(now)
            return True


def drop_media(data_dir: Path, run_id: str, seconds: float = 3.0) -> bool:
    """The pictures and the recording of one scan. Windows refuses while a page still reads one of them, so it is tried for a moment."""
    folder, until = data_dir / "artifacts" / run_id, time.monotonic() + seconds
    while True:
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return True
        if time.monotonic() > until:
            log.warning("pictures of a deleted scan are still in use; they are deleted at the next look")
            return False
        time.sleep(0.1)


def sweep_media(db, data_dir: Path) -> int:
    """Pictures whose scan is gone: what could not be deleted at once, or was left by a program that ended too early."""
    n = 0
    for folder in (data_dir / "artifacts").glob("*"):
        if re.fullmatch(r"[0-9a-f]{32}", folder.name) and not db._exec("SELECT 1 FROM runs WHERE id=?", (folder.name,)).fetchone():
            shutil.rmtree(folder, ignore_errors=True)
            n += not folder.exists()
    return n


def forget_old_media(db, data_dir: Path, days: int, now: float | None = None) -> int:
    """Deletes pictures and recordings of scans that ended more than `days` days ago; returns how many scans."""
    before, n = (now or time.time()) - days * 86400, 0
    for row in db._exec("SELECT id FROM runs WHERE finished_at IS NOT NULL AND finished_at<?", (before,)).fetchall():
        folder = data_dir / "artifacts" / row[0]
        if re.fullmatch(r"[0-9a-f]{32}", row[0]) and folder.is_dir():
            shutil.rmtree(folder, ignore_errors=True)
            n += 1
    return n


class Caretaker(threading.Thread):
    """Samples the machine and, once a day, forgets old pictures."""

    def __init__(self, machine: Machine, db, days: int):
        super().__init__(daemon=True, name="machine")
        self.machine, self.db, self.days, self.stop = machine, db, days, threading.Event()
        db.on_close.append(self.stop)

    def run(self) -> None:
        last = 0.0
        while not self.stop.is_set():
            try:
                self.machine.samples.append(self.machine.sample())
                sweep_media(self.db, self.machine.data_dir)
                if self.days and time.time() - last > 86400:
                    last = time.time()
                    if n := forget_old_media(self.db, self.machine.data_dir, self.days):
                        log.info("deleted the pictures of %d old scans", n)
            except Exception:
                if self.db.closed.is_set():
                    return
                log.exception("machine check failed")
            self.stop.wait(EVERY_S)
