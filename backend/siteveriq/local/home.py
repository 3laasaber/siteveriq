"""Where this edition keeps its things, and what the person at this computer chose."""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
from pathlib import Path

ENV = "IRONEYE_DATA"
CHOICES = {
    "port": 47610, "practice_port": 47611,
    "practice": False,  # the practice shop runs beside the program
    "allow": [],  # host:port of sites on this computer or its network that may be tested with forms
    "days": 30,  # pictures and recordings are forgotten after so many days; 0 keeps them
    "model": "",  # name of the Ollama model; empty: rules only
    "user": "", "org": "", "version": "", "seen": False,
}


def folder() -> Path:
    if os.environ.get(ENV):
        return Path(os.environ[ENV]).expanduser().resolve()
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "IronEye"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "IronEye"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "ironeye"


def write_private(path: Path, text: str) -> None:
    """Readable by this user only; never half written. On Windows the folder is in the user's own profile."""
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(new, path)


class Home:
    def __init__(self, path: Path | None = None):
        self.path = path or folder()
        self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt":
            self.path.chmod(0o700)
        self.data, self.program = self.path / "data", self.path / "running.json"
        self._file, self._lock = self.path / "choices.json", threading.Lock()
        try:
            saved = json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        self.choices = {k: saved[k] if isinstance(saved.get(k), type(v)) else v for k, v in CHOICES.items()}
        self.choices["allow"] = [a for a in self.choices["allow"] if isinstance(a, str)]

    def __getattr__(self, name: str):
        try:
            return self.__dict__["choices"][name]
        except KeyError:
            raise AttributeError(name) from None

    def save(self, **changes) -> None:
        with self._lock:
            self.choices |= changes
            write_private(self._file, json.dumps(self.choices, indent=1))

    def running(self) -> dict | None:
        """What the program that runs now wrote down: port, process and the secret of the launcher."""
        try:
            got = json.loads(self.program.read_text(encoding="utf-8"))
            return got if isinstance(got["port"], int) and isinstance(got["secret"], str) else None
        except (OSError, ValueError, KeyError, TypeError):
            return None


def free_port(wanted: int, host: str = "127.0.0.1") -> int:
    for port in (wanted, 0):
        with socket.socket() as s:
            # Windows lets two programs listen on one port without the first; Linux keeps a port busy for a minute after use without the second.
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE if os.name == "nt" else socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise OSError("no port is free")
