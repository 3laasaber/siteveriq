"""What has to survive a restart: one file that only this program's user can read, replaced as a whole or not at all."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

MAX_HISTORY = 2000  # kept on this machine, whoever else was told
MAX_EVENTS = 500  # waiting for a server that does not answer; the oldest go first, and how many were lost is told


class Store:
    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "connector.json"
        self.data: dict = {"identity": None, "watch": {}, "ops": {}, "events": [], "next_event": 1, "dropped": 0, "settings": {}, "state": {}, "history": []}
        if self.path.exists():
            self.data |= json.loads(self.path.read_text("utf-8"))  # a damaged file stops the program: it must not enrol or change anything on a guess

    def save(self) -> None:
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".connector-")  # created for its user only (0600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            os.unlink(tmp)
            raise

    def emit(self, kind: str, key: str, now: float, /, **detail) -> None:
        d = self.data
        event = {"n": d["next_event"], "at": round(now, 3), "kind": kind, "key": key, "detail": detail}
        d["history"] = [*d["history"], event][-MAX_HISTORY:]
        if (d["identity"] or {}).get("server"):
            d["events"].append(event)
        d["next_event"] += 1
        if (over := len(d["events"]) - MAX_EVENTS) > 0:
            d["events"] = d["events"][over:]
            d["dropped"] += over
        self.save()

    def sent(self, up_to: int) -> None:
        self.data["events"] = [e for e in self.data["events"] if e["n"] > up_to]
        self.data["dropped"] = 0
        self.save()
