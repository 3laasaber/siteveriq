"""The local runner: scans run on this computer, with its own browser and its own AI model, and are shown on the server.

    python -m siteveriq.companion pair https://your-server      asks for the code that the server shows
    python -m siteveriq.companion allow http://localhost:3000   opens a site of this computer or its network for tests
    python -m siteveriq.companion run                           waits for scans until it is stopped
    python -m siteveriq.companion status | disallow URL | unpair

This program calls the server; nothing can connect to this computer. It decides by itself what may be tested: public
websites are only read, and an address of the private network is tested only when it was opened here with `allow`.
The model's questions, the memory of earlier scans and the browser stay here. Steps, findings and pictures are sent.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import signal
import sys
import threading
import time
from collections import deque
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from . import __version__
from .agent.model import make_model
from .agent.runner import Account, AgentRun
from .budget import BudgetLimits
from .config import Settings, load_settings
from .db import Database
from .device_api import FILE, FROM_DEVICE, PROTOCOL
from .machine import Machine
from .orchestrator import RunContext
from .scope import ScopeError, Target, is_public_address, resolve, validate_target

GIVE_UP_S = 80.0  # without the server; it ends the scan on its side after 90 seconds
FRAME_GAP_S = 0.2
BATCH_BYTES = 3 * 1024 * 1024
MODES = ("local", "none")  # a paid model needs the server's budget, so it does not run from here


class Unpaired(RuntimeError):
    pass


class Gone(RuntimeError):
    """The server ended this scan."""


class Home:
    """What this computer remembers, readable by its user only."""

    def __init__(self, path: Path | None = None):
        self.path = path or Path(os.environ.get("IRONEYE_HOME") or Path.home() / ".ironeye")
        self.file = self.path / "runner.json"
        self.data: dict = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}

    def save(self, **changes) -> None:
        self.data |= changes
        self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
        new = self.file.with_suffix(".new")
        with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, indent=1)
        os.replace(new, self.file)

    @property
    def allow(self) -> list[str]:
        return self.data.get("allow") or []


def checked_server(url: str) -> str:
    p = urlsplit(url.strip().rstrip("/"))
    if p.scheme != "https" and not (p.scheme == "http" and p.hostname in ("localhost", "127.0.0.1", "::1")):
        raise SystemExit("The server's address must begin with https://")
    if not p.hostname or p.username or p.query:
        raise SystemExit("This is not the address of a server.")
    return f"{p.scheme}://{p.netloc}"


def private_address(url: str) -> str:
    """host:port of a site on this computer or its private network. A public website is never opened for changes."""
    p = urlsplit(url if "://" in url else f"http://{url}")
    if p.scheme not in ("http", "https") or not p.hostname:
        raise SystemExit("Give an address such as http://localhost:3000")
    host, port = p.hostname.lower(), p.port or (443 if p.scheme == "https" else 80)
    if any(is_public_address(a) for a in resolve(host, port)):
        raise SystemExit(f"{host} is a public website. It can be scanned without this, and is then only read.")
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def settings_of(home: Home) -> Settings:
    s = load_settings()
    ports = sorted({80, 443, *(int(a.rpartition(":")[2]) for a in home.allow)})
    agent = s.agent if s.agent.provider != "none" else replace(s.agent, provider="ollama")
    return replace(s, data_dir=home.path / "data", allowed_private_targets=home.allow, allowed_ports=ports, agent=agent, fixture_only=False)


class Server:
    def __init__(self, url: str, token: str = "", client: httpx.Client | None = None):
        self.http = client or httpx.Client(base_url=url, timeout=httpx.Timeout(20, read=45), follow_redirects=False)
        self.head = {"X-Requested-With": "siteveriq", "User-Agent": f"ironeye-runner/{__version__}", **({"Authorization": f"Bearer {token}"} if token else {})}

    def call(self, method: str, path: str, **kw) -> dict:
        r = self.http.request(method, path, headers=self.head, **kw)
        if r.status_code >= 500 or r.status_code == 429:
            raise httpx.TransportError(f"The server answered {r.status_code}.")
        got = r.json() if "json" in r.headers.get("content-type", "") else {}
        why = got.get("detail") if isinstance(got, dict) else None
        text = (why.get("message") if isinstance(why, dict) else str(why)) or f"HTTP {r.status_code}"
        if r.status_code == 401:
            raise Unpaired(text)
        if r.status_code == 409 and isinstance(why, dict) and why.get("code") == "gone":
            raise Gone(text)
        if r.status_code >= 300:
            raise SystemExit(text)
        return got


class LocalDb(Database):
    """The runner's own database. What belongs to a scan's result is also put into the outbox."""
    out: "Outbox | None" = None

    def _also(self, name: str, data: dict) -> None:
        if self.out is not None:
            self.out.row(name, data)

    def add_step(self, run_id: str, step: dict) -> None:
        super().add_step(run_id, step)
        self._also("add_step", step)

    def upsert_finding(self, run_id: str, f: dict) -> bool:
        new = super().upsert_finding(run_id, f)
        self._also("upsert_finding", {k: f.get(k) for k in ("fingerprint", "kind", "severity", "title", "detail", "url", "step_idx", "msg", "params")} | {"evidence": f.get("evidence") or {}})
        return new

    def add_event(self, run_id: str, level: str, message: str, data: dict | None = None) -> None:
        super().add_event(run_id, level, message, data)
        self._also("add_event", {"level": level, "message": message[:1000], "data": data or {}})

    def update_run(self, run_id: str, **fields) -> None:
        super().update_run(run_id, **fields)
        if told := {k: fields[k] for k in ("status", "stop_reason", "error", "usage", "agent") if fields.get(k) is not None}:
            self._also("update_run", json.loads(json.dumps(told)))


class Outbox:
    """What the server has not confirmed yet. Of the pictures of the live view only the newest is worth sending."""

    def __init__(self):
        self.lock = threading.Lock()
        self.rows: deque = deque()
        self.live: deque = deque()
        self.frame: dict | None = None
        self.frame_at = 0.0

    def row(self, name: str, data: dict) -> None:
        with self.lock:
            if name == "update_run" and self.rows and self.rows[-1][0] == name:  # only the last state counts
                self.rows[-1] = (name, self.rows[-1][1] | data)
            else:
                self.rows.append((name, data))

    def event(self, e: dict) -> None:
        if e["type"] not in FROM_DEVICE:
            return
        with self.lock:
            if e["type"] == "frame":
                self.frame = e
                return
            if self.frame and e["type"] in ("action", "finding", "suspect"):  # the picture that belongs to what just happened
                self.live.append(self.frame)
                self.frame = None
            self.live.append(e)
            while len(self.live) > 5000:  # a long time without the server: rows are kept, the live view is not
                self.live.popleft()

    def take(self, last: bool = False) -> dict | None:
        rows, live, size = [], [], 0
        with self.lock:
            for source, into in ((self.rows, rows), (self.live, live)):
                while source and size < BATCH_BYTES and len(into) < 1000:
                    into.append(source.popleft())
                    size += len(json.dumps(into[-1]))
            if self.frame and not self.live and (last or time.monotonic() - self.frame_at > FRAME_GAP_S):
                live.append(self.frame)
                self.frame, self.frame_at = None, time.monotonic()
        return {"rows": rows, "live": live} if rows or live else None

    def empty(self) -> bool:
        with self.lock:
            return not (self.rows or self.live)


class Job:
    """One scan: it runs in a thread while this object keeps the server informed and passes on what people ask for."""

    def __init__(self, server: Server, settings: Settings, db: LocalDb, job: dict, machine: Machine, max_minutes: int = 0):
        self.server, self.settings, self.db, self.job, self.machine = server, settings, db, job, machine
        self.id, self.n, self.turn = job["id"], 0, 0
        self.out, self.sent_files = Outbox(), set()
        self.stop = ""
        self.max_minutes = max_minutes
        self.ctx: RunContext | None = None
        self.answered = time.monotonic()

    def target(self) -> Target:
        t = validate_target(self.job["target_url"], self.settings)
        if t.private_allowed and any(is_public_address(a) for a in t.addresses):
            raise ScopeError("This address was opened as a local site and is now a public one. It is not tested.")
        if t.origin != self.job["origin"] or t.private_allowed != self.job["local"]:
            raise ScopeError("This address is not open for tests on this computer. Open it there with: allow")
        return replace(t, private_allowed=False) if self.job.get("read_only") else t

    def prepare(self) -> RunContext:
        j, t = self.job, self.target()
        seconds = min(j["max_seconds"], self.max_minutes * 60) if self.max_minutes else j["max_seconds"]
        limits = BudgetLimits(j["max_steps"], seconds, 0.0)
        self.db.create_run(org_id="local", created_by="local", target_url=t.url, origin=t.origin, planner=j["planner"], limits=limits, run_id=self.id)
        self.db.out = self.out
        if j["planner"] == "agent":
            if j.get("mode") not in (None, *MODES):
                raise ScopeError("Only the local model runs on this computer.")
            ctx = AgentRun(self.id, t, limits, "agent", self.settings, self.db, agent=self.settings.agent, lang=j.get("lang", "en"), goal=j.get("goal", ""),
                           mode=j.get("mode"), accounts=[Account(**a) for a in j.get("accounts") or []])
        else:
            ctx = RunContext(self.id, t, limits, "heuristic", self.settings, self.db)
        ctx.org_id = "local"  # the memory of earlier scans of this site stays here
        ctx.live.tap = self.out.event
        return ctx

    def scan(self) -> None:
        try:
            end = time.monotonic() + 600
            while not self.machine.admit():
                if self.stop or time.monotonic() > end:
                    self.db.update_run(self.id, status="cancelled" if self.stop else "failed", stop_reason="cancelled" if self.stop else "server_busy")
                    return
                time.sleep(2)
            self.ctx.run()
        except Exception as exc:  # noqa: BLE001 - told to the server, never hidden
            self.db.update_run(self.id, status="failed", stop_reason="error", error=f"{type(exc).__name__}: {exc}"[:2000])

    def halt(self, why: str) -> None:
        self.stop = self.stop or why
        if self.ctx is None:
            return
        if why == "authorization_revoked":
            self.ctx.revoke("the server no longer sees this website as verified")
        else:
            self.db.request_cancel(self.id)
            self.ctx.kill_worker()

    def obey(self, a: dict) -> None:
        if a.get("stop") and not self.stop:
            self.halt(a["stop"])
        if self.ctx is None:
            return
        live = self.ctx.live
        with live.changed:
            if a["turn"] > self.turn:
                self.turn = a["turn"]
                if live.state != "finished":
                    live.wanted, live.holder = a["wanted"], "server" if a["wanted"] == "user_control" else None
            live.inputs.extend(a["inputs"])
            live.goals.extend(a["goals"])
            live.skip = a["skip"] or live.skip
            live.changed.notify_all()

    def reach(self, method: str, path: str, **kw) -> dict:
        """Calls until the server answers. The scan goes on meanwhile, for as long as the server waits for it."""
        wait = 0.5
        while True:
            try:
                got = self.server.call(method, path, **kw)
                self.answered = time.monotonic()
                return got
            except httpx.TransportError as exc:
                if time.monotonic() - self.answered > GIVE_UP_S:
                    raise Gone(f"no connection for {GIVE_UP_S:.0f} seconds ({exc.__class__.__name__})") from exc
                time.sleep(wait)
                wait = min(5.0, wait * 2)

    def sync(self, batch: dict, done: bool = False) -> None:
        self.n += 1
        self.obey(self.reach("POST", f"/api/runner/runs/{self.id}/sync", json={"n": self.n, **batch, "done": done}))

    def send_files(self, all_: bool = False) -> None:
        folder = self.settings.data_dir / "artifacts" / self.id
        for f in sorted(folder.glob("*.jpg")) if folder.is_dir() else []:
            if f.name in self.sent_files or not FILE.fullmatch(f.name) or (not all_ and time.time() - f.stat().st_mtime < 1):
                continue
            try:
                self.reach("PUT", f"/api/runner/runs/{self.id}/files/{f.name}", content=f.read_bytes())
            except SystemExit as exc:  # refused: the scan matters more than one picture
                print(f"  picture {f.name} was not taken: {exc}")
            self.sent_files.add(f.name)

    def run(self) -> str:
        try:
            self.ctx = self.prepare()
        except (ScopeError, ValueError) as exc:
            self.db.out = None
            self.sync({"rows": [("add_event", {"level": "error", "message": "This computer refused the scan.", "data": {"reason": str(exc)}}),
                                ("update_run", {"status": "failed", "stop_reason": "device_refused", "error": str(exc)})]}, done=True)
            return "refused"
        work = threading.Thread(target=self.scan, name="scan", daemon=True)
        work.start()
        try:
            said = 0.0
            while work.is_alive() or not self.out.empty():
                batch = self.out.take()
                if batch or time.monotonic() - said > 1:
                    self.sync(batch or {})
                    said = time.monotonic()
                self.send_files()
                work.join(0.15)
            self.send_files(all_=True)
            self.sync(self.out.take(last=True) or {}, done=True)
        except (Unpaired, Gone):
            self.halt("cancelled")
            work.join(20)
            raise
        finally:
            self.db.out = None
        return self.db.get_run(self.id)["status"]


class Companion:
    def __init__(self, home: Home, server: Server | None = None, say=print):
        self.home, self.say = home, say
        self.settings = settings_of(home)
        self.settings.data_dir.mkdir(parents=True, exist_ok=True)
        self.db = LocalDb(self.settings.data_dir / "runner.sqlite")
        self.machine = Machine(self.settings.data_dir, home.data.get("memory_mb") or self.settings.memory_per_scan_mb, self.settings.min_disk_mb)
        self.server = server or Server(home.data["server"], home.data["token"])
        self.job: Job | None = None
        self.stopping = threading.Event()
        self._model: tuple[float, dict] = (0.0, {})

    def info(self) -> dict:
        at, got = self._model
        if time.monotonic() - at > 30 or not got:
            ready = {}
            for m in MODES:
                model = make_model(self.settings.agent, self.settings.ai, mode=m)
                ready[m] = "no_model" if model is None else model.problem()
            got = {"modes": [m for m in MODES if ready[m] is None], "model": self.settings.agent.model, "problem": ready["local"] or ""}
            self._model = (time.monotonic(), got)
        s = self.machine.sample()
        return {"system": f"{platform.system()} {platform.release()}"[:80], "cpus": s["cpus"] or 0, "memory_mb": s["memory_total_mb"] or 0,
                "memory_free_mb": s["memory_free_mb"] or 0, "disk_free_mb": s["disk_free_mb"], "allow": self.home.allow, **got}

    def turn(self) -> bool:
        """Ask for work once, and do it. True when there was some."""
        got = self.server.call("POST", "/api/runner/next", json={"protocol": PROTOCOL, "version": __version__, "info": self.info()})
        if got.get("server_version") != __version__:
            self.say(f"The server is version {got.get('server_version')} and this program is version {__version__}.") if not self._told else None
            self._told = True
        if not got.get("job"):
            return False
        self.job = Job(self.server, self.settings, self.db, got["job"], self.machine, self.home.data.get("max_minutes") or 0)
        self.say(f"Scan of {got['job']['origin']} begins.")
        try:
            self.say(f"  {self.job.run()}")
        except Gone as exc:
            self.say(f"  stopped: {exc}")
        finally:
            self.job = None
        return True

    _told = False

    def stop(self, *_) -> None:
        self.stopping.set()
        if self.job:
            self.job.halt("cancelled")

    def run(self) -> None:
        wait = 1.0
        while not self.stopping.is_set():
            try:
                self.turn()
                wait = 1.0
            except httpx.TransportError as exc:
                self.say(f"No connection to the server ({exc.__class__.__name__}). Trying again.") if wait == 1.0 else None
                self.stopping.wait(wait)
                wait = min(30.0, wait * 2)


def pair(home: Home, server_url: str, code: str, name: str, server: Server | None = None) -> dict:
    url = checked_server(server_url)
    got = (server or Server(url)).call("POST", "/api/runner/pair", json={"code": code, "name": name, "protocol": PROTOCOL, "version": __version__,
                                                                       "info": {"system": f"{platform.system()} {platform.release()}"[:80]}})
    home.save(server=url, token=got["token"], device_id=got["device_id"], organization=got["organization"], name=name)
    return got


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="ironeye-runner", description="Runs IronEye scans on this computer.")
    sub = ap.add_subparsers(dest="do", required=True)
    p = sub.add_parser("pair", help="connect this computer to your organization")
    p.add_argument("server")
    p.add_argument("--name", default=platform.node()[:60] or "My computer")
    for name, help_ in (("run", "wait for scans"), ("status", "what is set up here"), ("unpair", "forget the server")):
        sub.add_parser(name, help=help_)
    for name, help_ in (("allow", "open a site of this computer or its network for tests"), ("disallow", "close it again")):
        sub.add_parser(name, help=help_).add_argument("url")
    lim = sub.add_parser("limit", help="what a scan may use here")
    lim.add_argument("--minutes", type=int, help="longest scan; 0: as long as the server allows")
    lim.add_argument("--memory-mb", type=int, help="free memory that a scan needs before it begins")
    a = ap.parse_args(argv)
    home = Home()
    if a.do == "pair":
        print(f"Scans that members of your organization start on {checked_server(a.server)} will run on this computer.\n"
              "They use its browser, processor, memory and internet connection. Public websites are only read.\n"
              "Sites of this computer and its network stay closed until you open them with: allow")
        if input("Do you agree? [y/N] ").strip().lower() not in ("y", "yes", "نعم"):
            raise SystemExit("Not connected.")
        print(f"Connected to {pair(home, a.server, input('Code: '), a.name)['organization']}. Start with: run")
    elif a.do in ("allow", "disallow"):
        if a.do == "allow":
            at = private_address(a.url)
            print(f"Tests may fill in forms and change data on {at}. Use a copy with invented data, not one that people work with.")
            home.save(allow=sorted({*home.allow, at}))
        else:
            p_ = urlsplit(a.url if "://" in a.url else f"http://{a.url}")
            at = f"{(p_.hostname or '').lower()}:{p_.port or (443 if p_.scheme == 'https' else 80)}"
            home.save(allow=[x for x in home.allow if x.replace("[", "").replace("]", "") != at])
        print("Open for tests: " + (", ".join(home.allow) or "nothing"))
    elif a.do == "limit":
        home.save(**{k: max(0, v) for k, v in (("max_minutes", a.minutes), ("memory_mb", a.memory_mb)) if v is not None})
        print(f"Longest scan: {home.data.get('max_minutes') or 'as the server allows'} minutes. Free memory needed: {home.data.get('memory_mb') or 'default'} MB.")
    elif a.do == "unpair":
        home.save(token="", server="", device_id="")
        print("Forgotten here. Remove this computer on the server too, under Settings.")
    elif not home.data.get("token"):
        raise SystemExit("This computer is not connected yet. Use: pair")
    elif a.do == "status":
        print(json.dumps({k: home.data.get(k) for k in ("server", "organization", "name", "max_minutes", "memory_mb")} | Companion(home).info(), indent=1, ensure_ascii=False))
    else:
        c = Companion(home)
        for s in (signal.SIGINT, signal.SIGTERM):
            signal.signal(s, c.stop)
        print(f"Waiting for scans from {home.data['server']} ({home.data.get('organization')}). Stop with Ctrl+C.")
        try:
            c.run()
        except Unpaired:
            raise SystemExit("The server no longer knows this computer. Pair it again.") from None


if __name__ == "__main__":
    main(sys.argv[1:])
