"""Looks, counts, tells, and carries out what was approved: once per interval, for as long as the program runs."""

from __future__ import annotations

import random
import signal
import threading
import time
from urllib.parse import urlsplit

from . import probe
from .config import HEADERS, Config
from .guard import ENDS, Guard
from .link import Link, Offline, Refused
from .provider import Provider, ProviderError
from .store import Store
from .watch import Settings, follow, judge

BATCH = 100
PROVIDER_EVERY_S = 600.0
MEASURE_OF = {name: m for m, (name, _) in HEADERS.items()}


def say(text: str) -> None:
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + text, flush=True)


class Agent:
    def __init__(self, cfg: Config, store: Store, now=time.time, link: Link | None = None):
        self.cfg, self.store, self.now = cfg, store, now
        self.link = link or Link(cfg.server, cfg.cafile)
        self.provider = Provider(cfg.provider_api, cfg.provider_token_file) if cfg.provider_api else None
        self.guard = Guard(cfg, store, self.look, self.provider)
        self.over = threading.Event()
        self.offline = ""

    def look(self, url: str) -> dict:
        return probe.get(url, cafile=self.cfg.cafile)

    @property
    def settings(self) -> Settings:
        return Settings.read(self.store.data["settings"])

    # ---- joining and leaving
    def enrol(self, code: str) -> None:
        if not self.cfg.server:
            raise Refused("alone", "Set IRONEYE_SERVER first: this connector works alone.")
        who = self.store.data["identity"]
        if who and who["server"] and not self.ended():
            raise Refused("enrolled", "This folder already belongs to a connector. Remove that one first.")
        got = self.link.post("/api/connector/enrol", {"code": code, "host": self.cfg.host, "mode": self.cfg.mode, "allow": list(self.cfg.allow)})
        if not isinstance(got.get("token"), str) or not isinstance(got.get("id"), str):
            raise Offline("no answer that can be read")
        self.store.data |= {"watch": {}, "ops": {}, "events": [], "next_event": 1, "dropped": 0, "settings": {}, "state": {}}
        self.store.data["identity"] = {"id": got["id"], "token": got["token"], "server": self.cfg.server, "host": self.cfg.host, "seq": 0}
        self.store.save()

    def ended(self) -> bool:
        """Removed, and nothing of it left to take back."""
        return bool(self.store.data["identity"].get("revoked")) and all(o["phase"] in ENDS for o in self.guard.ops.values())

    def bound(self) -> None:
        """An identity belongs to one server and one site. A changed configuration needs a new one."""
        who = self.store.data["identity"]
        if not self.cfg.server and not who:  # alone: this folder belongs to one site from now on
            who = self.store.data["identity"] = {"id": "alone", "token": "", "server": "", "host": self.cfg.host, "seq": 0}
            self.store.save()
        if not who:
            raise Refused("not_enrolled", "Not connected yet. Run enrol with the code from IronEye.")
        if who["server"] != self.cfg.server or who["host"] != self.cfg.host:
            raise Refused("other_site", f"This connector belongs to {who['host']}. For another site or server make a new one with a new folder.")

    # ---- one round
    def tick(self) -> None:
        now, d = self.now(), self.store.data
        site = self.look(self.cfg.site)
        health = self.look(self.cfg.health) if self.cfg.health else None
        seen = judge(site, health, d["watch"], self.guard.covered())
        for kind, key, numbers in follow(seen, d["watch"], self.settings, now):
            say(f"{kind}: {key}")
            self.store.emit(kind, key, now, **numbers)
            measure = MEASURE_OF.get(key.removeprefix("header:"))
            if kind == "opened" and key.startswith("header:") and measure in self.cfg.auto and not numbers.get("now"):
                self.guard.add(f"auto-{d['next_event']}", measure, now + 600, "configuration", now)
        d["state"] = {"looked_at": now, "provider": self.provider_state(now)}
        if self.cfg.flag("UNDO").exists():
            self.guard.undo_all(now, "asked_on_server")
            self.cfg.flag("UNDO").unlink(missing_ok=True)
        before = {k: o["phase"] for k, o in self.guard.ops.items()}
        self.guard.step(now, site_down=bool(d["watch"]["keys"]["site"]["open"]))
        for k, o in self.guard.ops.items():
            if before.get(k) != o["phase"]:
                say(f"change {k} ({o['measure']}): {o['phase']} {o['why']}".rstrip())
        self.store.save()
        self.sync(now)

    def provider_state(self, now: float) -> dict:
        was = self.store.data["state"].get("provider") or {"state": "none" if self.provider is None else "unknown", "at": 0}
        if self.provider is None:
            return {"state": "none", "at": now}
        if now - was["at"] < PROVIDER_EVERY_S and was["state"] == "connected":
            return was
        try:
            self.provider.zone_for(self.cfg.host)
            return {"state": "connected", "at": now}
        except ProviderError as exc:
            return {"state": exc.kind, "at": now}

    def sync(self, now: float) -> None:
        d = self.store.data
        who = d["identity"]
        if who.get("revoked") or not who["server"]:
            return
        who["seq"] += 1  # counted before it is sent: a copy of an old request is refused over there
        self.store.save()
        keys = {k: {"well": v.get("well"), "open": v["open"], "since": v["since"], "at": v.get("at"), "numbers": v.get("numbers", {})} for k, v in d["watch"].get("keys", {}).items()}
        ops = [{k: o[k] for k in ("id", "measure", "phase", "why", "by", "at")} for o in self.guard.ops.values()][-20:]
        body = {"seq": who["seq"], "at": now, "mode": self.cfg.mode, "allow": list(self.cfg.allow), "auto": list(self.cfg.auto), "stopped": self.cfg.flag("STOP").exists(),
                "interval_s": self.settings.interval_s, "looked_at": d["state"]["looked_at"], "provider": d["state"]["provider"], "state": keys, "changes": ops,
                "events": d["events"][:BATCH], "dropped": d["dropped"]}
        try:
            got = self.link.post("/api/connector/sync", body, who.get("next") or who["token"])
        except Offline as exc:
            if self.offline != str(exc):
                say(f"IronEye cannot be reached ({exc}). Watching goes on, and messages are kept.")
            self.offline = str(exc)
            return
        except Refused as exc:
            if exc.code == "bad_token" and who.get("next"):  # the new token was never taken over there
                del who["next"]
                return self.store.save()
            if exc.code == "replayed":
                who["seq"] += 1000  # an older copy of this folder was put back
                return self.store.save()
            if exc.code in ("bad_token", "revoked"):
                say("This connector was removed in IronEye. Its own changes are taken back, and it ends.")
                who["revoked"] = True
                self.guard.undo_all(now, "removed")
                return self.store.save()
            say(f"IronEye refused the message: {exc.code}")
            return
        if self.offline:
            say("IronEye can be reached again.")
            self.offline = ""
        self.take(got, now)

    def take(self, got: dict, now: float) -> None:
        """Orders from IronEye: each one is a known name with a checked value, and everything else is ignored."""
        d, who = self.store.data, self.store.data["identity"]
        if "next" in who:
            who["token"] = who.pop("next")  # it was accepted, so the old one is over
        if type(got.get("received")) is int:
            self.store.sent(got["received"])
        if isinstance(t := got.get("token"), str) and 20 < len(t) <= 128:
            who["next"] = t
        try:
            Settings.read(got.get("settings") or {})
            d["settings"] = got.get("settings") or {}
        except ValueError:
            say("Settings from IronEye were outside the limits and are not used.")
        for h in got.get("accept") or []:
            if isinstance(h, str) and h in (base := d["watch"].get("baseline") or {}):
                now_ = ((d["watch"]["keys"].get(f"header:{h}") or {}).get("numbers") or {}).get("now")
                if now_:
                    base[h] = now_
                else:
                    del base[h]
        for a in got.get("approved") or []:
            if isinstance(a, dict) and isinstance(a.get("id"), str) and a["id"].isalnum() and len(a["id"]) <= 40 and isinstance(a.get("until"), (int, float)):
                self.guard.add(a["id"], str(a.get("measure")), float(a["until"]), "approval", now)
        for id_ in got.get("withdrawn") or []:
            if op := self.guard.ops.get(id_):
                self.guard.undo(op, now, "withdrawn")
        self.store.save()

    # ---- for ever
    def run(self) -> int:
        self.bound()
        for s in (signal.SIGTERM, signal.SIGINT):
            signal.signal(s, lambda *_: self.over.set())
        if self.ended():
            return self.rest()
        say(f"Watching {self.cfg.host} every {self.settings.interval_s} s, mode {self.cfg.mode}. " + (f"Reporting to {urlsplit(self.cfg.server).hostname}." if self.cfg.server else "Alone: nobody is told, see history."))
        while not self.over.is_set():
            began = time.monotonic()
            if self.cfg.flag("LEAVE").exists() and not self.store.data["identity"].get("revoked"):
                self.leave()
            self.tick()
            self.cfg.flag("alive").write_text(str(time.time()))
            who = self.store.data["identity"]
            if self.ended():
                who["token"] = ""
                self.store.save()
                say("Ended. Nothing of it is left at the provider, except what somebody else changed.")
                return self.rest()
            wait = 5.0 if self.guard.busy() or who.get("revoked") else self.settings.interval_s * random.uniform(0.95, 1.05)
            self.over.wait(max(0.2, wait - (time.monotonic() - began)))
        return 0

    def rest(self) -> int:
        """A container that ends is started again by Docker, for ever. So there it stays, and does nothing."""
        if self.cfg.stay:
            say("Removed. It does nothing any more. Delete it with docker compose down -v, or connect it again with enrol and a restart.")
            self.over.wait()
        return 0

    def leave(self) -> None:
        who = self.store.data["identity"]
        try:
            if who["server"]:
                self.link.post("/api/connector/leave", {}, who.get("next") or who["token"])
        except (Offline, Refused):
            pass  # IronEye shows it as silent
        who["revoked"] = True
        self.guard.undo_all(self.now(), "removed")
        self.store.save()
