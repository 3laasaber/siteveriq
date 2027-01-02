"""Optional: short summaries of chosen websites in an online list, for looking at away from this computer. Off until the person joins.

* Only what `summary` returns is ever sent: nine values, and the name is one that the person chose. No address, page, finding or picture.
* This side begins every call, and reads nothing from an answer except whether it was taken. An order from there cannot exist.
* Nothing is asked at intervals. Something is sent after a scan, at the start when something waits, or when the person presses a button.
* When the online list is full, out of its free quota or away, scans and history here go on. Nothing is bought and nothing is upgraded.
"""

from __future__ import annotations

import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from base64 import urlsafe_b64decode
from pathlib import Path
from urllib.parse import urlsplit

from ..connector.config import near
from ..connector.link import _NoRedirect
from .home import write_private

BATCH, WAITING = 50, 500
TOGETHER_S = 900.0  # scans that end within a quarter of an hour go in one call
AGAIN_S = (3600.0, 6 * 3600.0, 24 * 3600.0)  # the shortest wait after the first, second and every later failure
EMPTY = {"server": "", "key": "", "token": "", "seq": 0, "sites": {}, "waiting": [], "not_before": 0.0, "failed": 0, "why": "", "sent_at": 0.0, "sent": 0, "bytes": 0, "lost": 0}


class Trouble(Exception):
    """`code` is what the person is told: removed, bad_code, quota, busy, away, refused, private_key, bad_line, not_https."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def privileged(key: str) -> bool:
    """A key that may do everything must never reach a customer's computer."""
    if key.startswith("sb_secret_"):
        return True
    try:
        middle = key.split(".")[1]
        return json.loads(urlsafe_b64decode(middle + "=" * (-len(middle) % 4))).get("role") != "anon"
    except (IndexError, ValueError, AttributeError):
        return not key.startswith("sb_publishable_")


def read_line(line: str) -> tuple[str, str, str]:
    """The one line that the online page shows: address, public key, code."""
    parts = line.split()
    if len(parts) != 3 or not re.fullmatch(r"[0-9A-Fa-f]{4}-?[0-9A-Fa-f]{4}-?[0-9A-Fa-f]{4}", parts[2]) or len(line) > 1000:
        raise Trouble("bad_line")
    u = urlsplit(parts[0])
    if not u.hostname or u.username or u.password or u.query or u.fragment or u.path.strip("/"):
        raise Trouble("bad_line")
    if u.scheme != "https" and not (u.scheme == "http" and near(parts[0])):
        raise Trouble("not_https")
    if privileged(parts[1]):
        raise Trouble("private_key")
    return f"{u.scheme}://{u.netloc}", parts[1], parts[2]


def summary(run: dict, overall: dict, findings: list[dict], site: str) -> dict:
    """Everything that is sent about a scan. The time is cut to the hour."""
    bad = [f["severity"] for f in findings if f.get("standing") not in ("false_positive", "fixed")]
    return {"id": str(uuid.uuid5(uuid.NAMESPACE_OID, run["id"])), "site": site, "scanned_at": time.strftime("%Y-%m-%dT%H:00:00Z", time.gmtime(run["finished_at"])),
            "score": overall["score"], "checked": overall["coverage"], "measured": len(overall["areas"]),
            "high": sum(s in ("critical", "high") for s in bad), "medium": bad.count("medium"), "low": bad.count("low")}


class Online:
    """`about(run_id)` gives (host, what `summary` needs) for a finished scan, or None when it is not one to tell."""

    def __init__(self, file: Path, about, now=time.time, timeout: float = 15.0):
        self.file, self.about, self.now, self.timeout = file, about, now, timeout
        self._lock, self._sending, self._timer = threading.RLock(), threading.Lock(), None
        try:
            saved = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        self.d = {k: saved[k] if type(saved.get(k)) is type(v) else v for k, v in json.loads(json.dumps(EMPTY)).items()}
        self._open = urllib.request.build_opener(_NoRedirect).open

    @property
    def on(self) -> bool:
        return bool(self.d["token"])

    def save(self, **changes) -> None:
        with self._lock:
            self.d |= changes
            write_private(self.file, json.dumps(self.d))

    # ---- talking ----
    def _post(self, server: str, key: str, name: str, body: dict, timeout: float | None = None):
        data = json.dumps(body).encode()
        req = urllib.request.Request(f"{server}/rest/v1/rpc/{name}", data=data, method="POST", headers={"Content-Type": "application/json", "apikey": key, "User-Agent": "IronEye"})
        if name == "send":
            with self._lock:
                self.d["bytes"] += len(data)
        try:
            with self._open(req, timeout=timeout or self.timeout) as r:
                text = r.read(10_000)
            return json.loads(text) if text.strip() else None
        except urllib.error.HTTPError as exc:
            try:
                why = json.loads(exc.read(10_000)).get("message")
            except (ValueError, AttributeError, OSError):
                why = None
            if why in ("removed", "bad_code", "replayed", "bad_items", "too_many_today"):
                raise Trouble({"too_many_today": "quota", "bad_items": "refused"}.get(why, why)) from None
            raise Trouble({402: "quota", 429: "busy", 401: "refused", 403: "refused", 404: "refused"}.get(exc.code, "away")) from None
        except (OSError, http.client.HTTPException, ValueError):
            raise Trouble("away") from None

    # ---- the person's choices ----
    def join(self, line: str, name: str, sites: dict[str, str]) -> None:
        if self.on:
            self.leave(False)
        server, key, code = read_line(line)
        got = self._post(server, key, "pair", {"code": code, "name": name[:40] or "Computer"})
        if not isinstance(got, dict) or not isinstance(got.get("token"), str) or not 20 < len(got["token"]) <= 200:
            raise Trouble("away")
        self.save(**json.loads(json.dumps(EMPTY)) | {"server": server, "key": key, "token": got["token"], "sites": sites})

    def choose(self, sites: dict[str, str]) -> None:
        """What waits is rebuilt from nothing: a site that is taken out is not sent any more."""
        with self._lock:
            names = set(sites.values())
            self.save(sites=sites, waiting=[w for w in self.d["waiting"] if w["site"] in names])

    def leave(self, erase: bool) -> bool:
        """Forgets the connection here in any case. True when the online list has heard of it."""
        d, heard = dict(self.d), False
        if self._timer:
            self._timer.cancel()
        self.save(**json.loads(json.dumps(EMPTY)))
        if d["token"]:
            try:
                self._post(d["server"], d["key"], "leave", {"token": d["token"], "erase": erase}, timeout=5)
                heard = True
            except Trouble as exc:
                heard = exc.code == "removed"
        return heard

    # ---- after a scan ----
    def scanned(self, run_id: str) -> None:
        if not self.on or not self.d["sites"] or not (got := self.about(run_id)) or not (site := self.d["sites"].get(got[0])):
            return
        with self._lock:
            one = summary(*got[1], site)
            kept = [w for w in self.d["waiting"] if w["id"] != one["id"]] + [one]
            self.save(waiting=kept[-WAITING:], lost=self.d["lost"] + max(0, len(kept) - WAITING))
        self.soon()

    def soon(self) -> None:
        """Sends once, now or when the last call is a quarter of an hour old. After a failure it waits longer, for the next scan or start."""
        now = self.now()
        if not self.on or not self.d["waiting"] or now < self.d["not_before"] or (self._timer and self._timer.is_alive()):
            return
        self._timer = threading.Timer(max(0.0, min(TOGETHER_S, self.d["sent_at"] + TOGETHER_S - now)), self.send)
        self._timer.daemon = True
        self._timer.start()

    def send(self) -> str:
        """Returns "" when nothing waits any more, or why it does."""
        with self._sending:
            while self.on and (batch := self.d["waiting"][:BATCH]):
                with self._lock:  # a clock that only goes forward: also right after an older copy of this folder was put back
                    self.save(seq=max(self.d["seq"] + 1, int(self.now() * 1000)))
                try:
                    self._post(self.d["server"], self.d["key"], "send", {"token": self.d["token"], "seq": self.d["seq"], "items": batch})
                except Trouble as exc:
                    if exc.code == "removed":
                        self.save(**json.loads(json.dumps(EMPTY)) | {"why": "removed"})
                        return "removed"
                    if exc.code == "refused":  # it will not be taken next time either
                        with self._lock:
                            gone = {w["id"] for w in batch}
                            self.save(waiting=[w for w in self.d["waiting"] if w["id"] not in gone], lost=self.d["lost"] + len(batch), why="refused")
                        return "refused"
                    n = self.d["failed"]
                    self.save(failed=n + 1, why=exc.code, not_before=self.now() + AGAIN_S[min(n, len(AGAIN_S) - 1)])
                    return exc.code
                with self._lock:
                    sent = {w["id"]: w for w in batch}
                    self.save(waiting=[w for w in self.d["waiting"] if sent.get(w["id"]) != w], sent=self.d["sent"] + len(batch), sent_at=self.now(), failed=0, why="", not_before=0.0)
            return ""

    def state(self) -> dict:
        d = self.d
        return {"on": self.on, "server": urlsplit(d["server"]).netloc, "sites": d["sites"], "waiting": d["waiting"], "sent": d["sent"], "bytes": d["bytes"], "lost": d["lost"],
                "sent_at": d["sent_at"] or None, "why": d["why"], "not_before": d["not_before"] if d["not_before"] > self.now() else None}
