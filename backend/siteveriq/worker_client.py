"""Parent-side handle for the isolated browser worker process."""

from __future__ import annotations

import json
import logging
import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

IS_WINDOWS = os.name == "nt"
if not IS_WINDOWS:
    import resource


def browsers_path() -> str:
    configured = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if configured and configured != "0":
        return configured
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Caches/ms-playwright")
    if sys.platform.startswith("win"):
        return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "ms-playwright")
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "ms-playwright")


class WorkerError(RuntimeError):
    pass


class WorkerTimeout(WorkerError):
    pass


def _limits(memory_mb: int):
    def apply() -> None:
        os.setsid()  # own process group: kill the browser tree in one call
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_FSIZE, (50 * 1024 * 1024, 50 * 1024 * 1024))
        if memory_mb > 0:
            limit = memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))

    return apply


class WorkerProcess:
    def __init__(self, memory_mb: int = 0):
        self._home = tempfile.TemporaryDirectory(prefix="siteveriq-worker-")
        env = {
            # Deliberately minimal: no API keys, tokens or proxy credentials.
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": self._home.name,
            "TMPDIR": self._home.name,
            "LANG": "C.UTF-8",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONPATH": str(Path(__file__).resolve().parent.parent),
        }
        # The worker's HOME is a throwaway directory, so Playwright's default
        # browser cache (~/.cache/ms-playwright) must be resolved from ours.
        env["PLAYWRIGHT_BROWSERS_PATH"] = browsers_path()
        if IS_WINDOWS:
            # Customers' own computers (companion.py). Windows has no setsid/rlimits: a job object holds the whole
            # browser tree, limits its memory and ends it together with this program (winjob.py).
            env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")
            env["LOCALAPPDATA"] = os.environ.get("LOCALAPPDATA", "")
            spawn = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        else:
            spawn = {"preexec_fn": _limits(memory_mb)}
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "siteveriq.worker.main"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=self._home.name,
            env=env,
            **spawn,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self.job = None
        if IS_WINDOWS:
            from .winjob import Job
            try:
                self.job = Job(self.proc.pid, memory_mb)
            except OSError as exc:
                self.proc.kill()
                self._safe_cleanup()
                raise WorkerError(f"the browser worker could not be limited: {exc}") from exc
        self._out: queue.Queue = queue.Queue()
        self.on_event = None  # called with live-view events (pictures, pointer), which are not replies
        self._stderr_tail: list[str] = []
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stdout(self) -> None:
        assert self.proc.stdout
        for line in self.proc.stdout:
            if line.startswith('{"event":'):
                if self.on_event is not None:
                    try:
                        self.on_event(json.loads(line))
                    except Exception:  # noqa: BLE001 - a viewer problem never stops a scan
                        pass
                continue
            self._out.put(line)
        self._out.put(None)

    def _read_stderr(self) -> None:
        assert self.proc.stderr
        for line in self.proc.stderr:
            self._stderr_tail.append(line.rstrip()[:300])
            del self._stderr_tail[:-20]

    @property
    def pid(self) -> int:
        return self.proc.pid

    def call(self, msg: dict, timeout: float) -> dict:
        if self.proc.poll() is not None:
            raise WorkerError(f"worker exited with code {self.proc.returncode}: {self.stderr_tail()}")
        assert self.proc.stdin
        try:
            self.proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise WorkerError(f"worker pipe closed: {self.stderr_tail()}") from exc
        try:
            line = self._out.get(timeout=max(0.1, timeout))
        except queue.Empty as exc:
            self.kill()
            raise WorkerTimeout(f"worker command '{msg.get('cmd')}' exceeded {timeout:.1f}s") from exc
        if line is None:
            raise WorkerError(f"worker exited: {self.stderr_tail()}")
        return json.loads(line)

    def stderr_tail(self) -> str:
        return " | ".join(self._stderr_tail[-5:])

    def kill(self) -> None:
        if self.proc.poll() is None:
            if IS_WINDOWS:
                subprocess.run(
                    ["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        if IS_WINDOWS:
            if self.job:
                self.job.close()
        self._safe_cleanup()

    def close(self, timeout: float = 10.0) -> dict | None:
        result = None
        try:
            if self.proc.poll() is None:
                result = self.call({"cmd": "close"}, timeout)
        except WorkerError:
            result = None
        finally:
            self.kill()
        return result

    def _safe_cleanup(self, seconds: float = 3.0) -> None:
        """Delete the worker's folder. The browser's own processes were stopped with the worker, but some need a moment to end: until then
        they still write here (Linux, macOS) or hold files open (Windows). That must not turn "stop this scan" into an error."""
        until = time.monotonic() + seconds
        while True:
            try:
                return self._home.cleanup()
            except OSError as exc:
                if time.monotonic() > until:
                    log.warning("the folder of a stopped browser could not be deleted: %s", exc.__class__.__name__)
                    return
                time.sleep(0.05)
