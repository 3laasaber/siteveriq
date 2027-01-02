"""Scans that run on a customer's own computer (the local runner, companion.py) and are shown and controlled here.

A computer is paired once with a short code that an administrator makes here and types there. After that it signs every
request with its own secret, of which only a hash is stored. It asks for work; nothing ever connects to it. What it sends
is a customer's data like any other: it can only fill the scan it was given, and sizes, names and fields are checked.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
import threading
import time
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from . import __version__
from .auth import token_hash
from .live import LiveRun

log = logging.getLogger(__name__)
PROTOCOL = 1  # raised when an older runner can no longer be understood
CODE_TTL_S = 600.0
MAX_DEVICES = 10  # per organization
ONLINE_S = 60.0
LEASE_S = 90.0  # a scan whose computer is silent for longer has ended
WAIT_S = 900.0  # how long a scan waits for its computer to fetch it
POLL_S = 25.0
MAX_BATCH = 6 * 1024 * 1024
MAX_FILE = 8 * 1024 * 1024
MAX_FILES = 1500
MAX_ROWS = {"add_step": 2000, "upsert_finding": 1000, "add_event": 5000}
FILE = re.compile(r"^(step|focus|mobile)-\d{3,5}\.jpg$")
FROM_DEVICE = {"frame", "cursor", "target", "plan", "mission", "action", "suspect", "finding", "note", "thinking", "state", "use", "net", "console", "tabs"}
TERMINAL = ("completed", "cancelled", "failed")
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # without what is easily misread

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL,
  name TEXT NOT NULL,
  token_hash TEXT NOT NULL UNIQUE,
  created_by TEXT NOT NULL,
  created_at REAL NOT NULL,
  last_seen_at REAL,
  revoked_at REAL,
  version TEXT NOT NULL,
  info_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS device_codes (
  code_hash TEXT PRIMARY KEY,
  org_id TEXT NOT NULL,
  created_by TEXT NOT NULL,
  expires_at REAL NOT NULL,
  used_at REAL
);
"""


class Info(BaseModel):
    """What a computer says about itself. It is shown to its own organization and decides nothing but what is offered."""
    system: str = Field("", max_length=80)
    cpus: int = Field(0, ge=0, le=4096)
    memory_mb: int = Field(0, ge=0)
    memory_free_mb: int = Field(0, ge=0)
    disk_free_mb: int = Field(0, ge=0)
    allow: list[str] = Field([], max_length=20)  # addresses of its own network that its user opened for tests
    modes: list[str] = Field([], max_length=4)
    model: str = Field("", max_length=120)
    problem: str = Field("", max_length=200)


class PairRequest(BaseModel):
    code: str = Field(max_length=20)
    name: str = Field(min_length=1, max_length=60)
    protocol: int
    version: str = Field(max_length=30)
    info: Info = Info()


class NextRequest(BaseModel):
    protocol: int
    version: str = Field(max_length=30)
    info: Info = Info()


class Batch(BaseModel):
    n: int = Field(ge=1)  # a batch that arrives twice (its answer was lost) counts once
    live: list[dict] = Field([], max_length=2000)
    rows: list[tuple[Literal["add_step", "upsert_finding", "add_event", "update_run"], dict]] = Field([], max_length=2000)
    done: bool = False


class _Step(BaseModel):
    idx: int = Field(ge=0, le=100_000)
    action: dict
    planner: str = Field(max_length=40)
    rationale: str = Field("", max_length=4000)
    outcome: dict
    url: str | None = Field(None, max_length=4096)
    status_code: int | None = None
    screenshot: str | None = Field(None, pattern=FILE.pattern)
    screenshot_sha256: str | None = Field(None, pattern=r"^[0-9a-f]{64}$")
    started_at: float
    duration_ms: float


class _Finding(BaseModel):
    fingerprint: str = Field(pattern=r"^[0-9a-zA-Z_-]{1,64}$")
    kind: str = Field(pattern=r"^[a-z0-9_]{1,60}$")
    severity: Literal["critical", "high", "medium", "low", "info"]
    title: str = Field(max_length=1000)
    detail: str = Field(max_length=8000)
    url: str | None = Field(None, max_length=4096)
    step_idx: int | None = None
    evidence: dict = {}
    msg: str | None = Field(None, max_length=60)
    params: dict | None = None


class _Event(BaseModel):
    level: Literal["info", "warning", "error"]
    message: str = Field(max_length=1000)
    data: dict = {}


class _Update(BaseModel):
    status: Literal["running", "completed", "cancelled", "failed"] | None = None
    stop_reason: str | None = Field(None, max_length=60)
    error: str | None = Field(None, max_length=2000)
    usage: dict | None = None
    agent: dict | None = None


class RemoteLive(LiveRun):
    """The picture and the controls of a scan elsewhere: events come from its computer, and requests wait to be fetched."""
    turn = 0  # counts what people asked for, so that an old answer never undoes a newer one

    def request(self, action: str, user_id: str, name: str = "") -> None:
        super().request(action, user_id, name)
        self.turn += 1

    def relay(self, e: dict) -> None:
        type_ = e.pop("type")
        e = {k: v for k, v in e.items() if k not in ("at", "seq", "type_")}  # this server's clock and count
        if type_ == "state":
            if e.get("state") not in ("running", "paused", "user_control"):
                return
            self.state = e["state"]
        if type_ == "note" and e.get("text") in ("control_limit", "pause_limit"):  # its own limits ended the pause
            with self.changed:
                self.wanted, self.holder = "running", None
        self.publish(type_, **e)

    def orders(self) -> dict:
        """What people asked for since the last time."""
        with self.changed:
            inputs, goals, skip = list(self.inputs), list(self.goals), self.skip
            self.inputs.clear()
            self.goals.clear()
            self.skip = ""
            return {"turn": self.turn, "wanted": self.wanted, "inputs": inputs, "goals": goals, "skip": skip}


class RemoteRun:
    """Stands in the list of active scans for one that runs on a customer's computer."""

    def __init__(self, run_id: str, org_id: str, device_id: str, job: dict, artifact_dir, max_pause_s: float):
        self.run_id, self.org_id, self.device_id, self.job = run_id, org_id, device_id, job
        self.live = RemoteLive(run_id, artifact_dir, max_pause_s)
        self.live.guided = job["planner"] == "agent" and job.get("mode") != "none"
        self.authorize = None
        self.artifact_dir = artifact_dir
        self.made_at, self.heard_at = time.monotonic(), None  # heard: once its computer has the job
        self.batch, self.answer = 0, None
        self.files = 0
        self.counts: dict[str, int] = {}
        self.stop = ""  # why the computer is told to stop
        self.lock = threading.Lock()

    def kill_worker(self) -> None:
        self.stop = self.stop or "cancelled"

    def revoke(self, reason: str) -> None:
        self.stop = "authorization_revoked"


class Devices:
    def __init__(self, db, runner, settings):
        self.db, self.runner, self.settings = db, runner, settings
        with db._lock:
            db._conn.executescript(SCHEMA)
            if "device_id" not in {r[1] for r in db._conn.execute("PRAGMA table_info(runs)")}:
                db._conn.execute("ALTER TABLE runs ADD COLUMN device_id TEXT")
        self._stop = threading.Event()

    # pairing
    def new_code(self, org_id: str, user_id: str) -> dict:
        self.db._exec("DELETE FROM device_codes WHERE org_id=? OR expires_at<?", (org_id, time.time()))  # one open code at a time
        code = "".join(secrets.choice(ALPHABET) for _ in range(8))
        until = time.time() + CODE_TTL_S
        self.db._exec("INSERT INTO device_codes (code_hash,org_id,created_by,expires_at) VALUES (?,?,?,?)", (token_hash(code), org_id, user_id, until))
        return {"code": f"{code[:4]}-{code[4:]}", "expires_at": until}

    def pair(self, req: PairRequest) -> tuple[dict, str]:
        code = re.sub(r"[\s-]", "", req.code).upper()
        with self.db.transaction():
            row = self.db._exec("SELECT * FROM device_codes WHERE code_hash=? AND used_at IS NULL AND expires_at>?", (token_hash(code), time.time())).fetchone()
            if not row:
                raise HTTPException(404, {"code": "bad_code", "message": "This code is wrong, used or expired. Make a new one."})
            if len([d for d in self.of_org(row["org_id"])]) >= MAX_DEVICES:
                raise HTTPException(409, {"code": "too_many", "message": f"An organization can pair at most {MAX_DEVICES} computers."})
            self.db._exec("UPDATE device_codes SET used_at=? WHERE code_hash=?", (time.time(), row["code_hash"]))
            token, id_ = secrets.token_urlsafe(32), secrets.token_hex(16)
            self.db._exec("INSERT INTO devices (id,org_id,name,token_hash,created_by,created_at,last_seen_at,version,info_json) VALUES (?,?,?,?,?,?,?,?,?)",
                          (id_, row["org_id"], req.name, token_hash(token), row["created_by"], time.time(), time.time(), req.version, req.info.model_dump_json()))
        return self.get(id_), token

    def get(self, id_: str) -> dict | None:
        row = self.db._exec("SELECT * FROM devices WHERE id=?", (id_,)).fetchone()
        return dict(row) if row else None

    def of_org(self, org_id: str) -> list[dict]:
        busy = {c.device_id for c in self.running()}
        rows = self.db._exec("SELECT * FROM devices WHERE org_id=? AND revoked_at IS NULL ORDER BY created_at", (org_id,)).fetchall()
        return [{"id": r["id"], "name": r["name"], "created_at": r["created_at"], "last_seen_at": r["last_seen_at"], "version": r["version"], "info": json.loads(r["info_json"]),
                 "online": time.time() - (r["last_seen_at"] or 0) < ONLINE_S, "busy": r["id"] in busy} for r in rows]

    def by_token(self, token: str) -> dict | None:
        row = self.db._exec("SELECT * FROM devices WHERE token_hash=? AND revoked_at IS NULL", (token_hash(token),)).fetchone() if 20 < len(token) <= 128 else None
        return dict(row) if row else None

    def revoke(self, org_id: str, id_: str) -> bool:
        done = self.db._exec("UPDATE devices SET revoked_at=? WHERE id=? AND org_id=? AND revoked_at IS NULL", (time.time(), id_, org_id)).rowcount > 0
        for ctx in self.running() if done else []:
            if ctx.device_id == id_:
                self.end(ctx, "cancelled", "device_removed")
        return done

    def seen(self, device: dict, req: NextRequest) -> None:
        self.db._exec("UPDATE devices SET last_seen_at=?, version=?, info_json=? WHERE id=?", (time.time(), req.version, req.info.model_dump_json(), device["id"]))

    # work
    def running(self) -> list[RemoteRun]:
        with self.runner.lock:
            return [c for c in self.runner.active.values() if isinstance(c, RemoteRun)]

    def submit(self, ctx: RemoteRun) -> None:
        self.db._exec("UPDATE runs SET device_id=? WHERE id=?", (ctx.device_id, ctx.run_id))
        with self.runner.lock:
            self.runner.active[ctx.run_id] = ctx

    def take(self, device: dict) -> dict | None:
        """The next scan for this computer. One that it already has is given again: its answer may have been lost."""
        mine = sorted((c for c in self.running() if c.device_id == device["id"]), key=lambda c: c.made_at)
        for ctx in mine:
            if ctx.batch:  # it had begun, so the program was started again and lost it
                self.end(ctx, "failed", "device_lost")
                continue
            if self.db.cancel_requested(ctx.run_id) or ctx.stop:
                self.end(ctx, "cancelled", ctx.stop or "cancelled")
                continue
            if ctx.authorize and (reason := ctx.authorize()):
                self.db.add_event(ctx.run_id, "warning", "Run not started: ownership is no longer verified.", {"reason": reason})
                self.end(ctx, "cancelled", "authorization_revoked")
                continue
            ctx.heard_at = time.monotonic()
            return ctx.job
        return None

    def ctx_for(self, device: dict, run_id: str) -> RemoteRun:
        with self.runner.lock:
            ctx = self.runner.active.get(run_id)
        if not isinstance(ctx, RemoteRun) or ctx.device_id != device["id"]:
            raise HTTPException(409, {"code": "gone", "message": "This scan is not yours or has ended."})
        return ctx

    def sync(self, ctx: RemoteRun, b: Batch) -> dict:
        with ctx.lock:
            ctx.heard_at = time.monotonic()
            if b.n <= ctx.batch:
                return ctx.answer
            for name, data in b.rows:
                self.row(ctx, name, data)
            for e in b.live:
                if e.get("type") in FROM_DEVICE:
                    ctx.live.relay(dict(e))
            ctx.batch = b.n
            if ctx.authorize and not ctx.stop and ctx.authorize():
                ctx.stop = "authorization_revoked"
            stop = ctx.stop or ("cancelled" if self.db.cancel_requested(ctx.run_id) else "")
            ctx.answer = {"stop": stop, **ctx.live.orders()}
        if b.done:
            if stop == "authorization_revoked":
                self.end(ctx, "cancelled", stop)
            else:
                self.end(ctx, ctx.job.get("_status") or "failed", ctx.job.get("_reason") or "error")
        return ctx.answer

    def row(self, ctx: RemoteRun, name: str, data: dict) -> None:
        ctx.counts[name] = ctx.counts.get(name, 0) + 1
        if ctx.counts[name] > MAX_ROWS.get(name, 10**9):
            return
        if name == "add_step":
            self.db.add_step(ctx.run_id, _Step(**data).model_dump())
        elif name == "upsert_finding":
            self.db.upsert_finding(ctx.run_id, _Finding(**data).model_dump())
        elif name == "add_event":
            e = _Event(**data)
            self.db.add_event(ctx.run_id, e.level, e.message, e.data)
        else:
            u = _Update(**data).model_dump(exclude_none=True)
            if u.get("status") in TERMINAL:  # it counts when everything has arrived
                ctx.job["_status"], ctx.job["_reason"], ctx.job["_error"] = u.pop("status"), u.pop("stop_reason", None), u.pop("error", None)
            elif u.get("status") == "running":
                u["started_at"] = time.time()
            if u:
                self.db.update_run(ctx.run_id, **u)

    def end(self, ctx: RemoteRun, status: str, reason: str | None) -> None:
        with self.runner.lock:
            if self.runner.active.pop(ctx.run_id, None) is None:
                return
        if status not in TERMINAL:
            status, reason = "failed", "device_lost"
        self.db.update_run(ctx.run_id, status=status, stop_reason=reason, finished_at=time.time(),
                           error=ctx.job.get("_error") or ("The computer that ran this scan stopped answering." if reason == "device_lost" else
                                                           "The computer did not fetch this scan." if reason == "device_offline" else None))
        ctx.live.finish(status)
        self.runner._on_complete(ctx)

    def tidy(self) -> None:
        """End what nobody will finish."""
        now = time.monotonic()
        for ctx in self.running():
            if ctx.batch == 0 and (self.db.cancel_requested(ctx.run_id) or ctx.stop) and ctx.heard_at is None:
                self.end(ctx, "cancelled", ctx.stop or "cancelled")
            elif ctx.heard_at is None and now - ctx.made_at > WAIT_S:
                self.end(ctx, "failed", "device_offline")
            elif ctx.heard_at is not None and now - ctx.heard_at > LEASE_S:
                self.end(ctx, "cancelled" if ctx.stop else "failed", ctx.stop or "device_lost")

    def start(self) -> None:
        self.db.on_close.append(self._stop)

        def loop() -> None:
            while not self._stop.wait(3):
                try:
                    self.tidy()
                except Exception:  # noqa: BLE001 - the next turn tries again
                    if self.db.closed.is_set():
                        return
                    log.exception("tidying scans on customers' computers failed")
        threading.Thread(target=loop, name="devices", daemon=True).start()


def register(app: FastAPI, *, db, runner, settings, current, verified_admin, audit, client_ip) -> Devices:
    from .auth import LoginThrottle
    from .rate_limit import RateLimiter
    devices = Devices(db, runner, settings)
    guesses = LoginThrottle(max_failures=10)  # per address: a code has 40 bits and lives for ten minutes
    limiter = RateLimiter(1200, 72_000)  # per computer

    def device(request: Request) -> dict:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        d = devices.by_token(token.strip()) if scheme.lower() == "bearer" else None
        if not d:
            raise HTTPException(401, {"code": "unpaired", "message": "This computer is not paired."})
        ok, info = limiter.check(d["id"])
        if not ok:
            raise HTTPException(429, "Too many requests.", headers={"Retry-After": str(info["retry_after"])})
        return d

    def understood(protocol: int) -> None:
        if protocol != PROTOCOL:
            raise HTTPException(426, {"code": "update_needed", "message": f"This runner speaks version {protocol} and the server needs version {PROTOCOL}. Update it."})

    # for people
    @app.get("/api/devices")
    def list_devices(p=Depends(current)):
        return {"devices": devices.of_org(p.org_id), "max": MAX_DEVICES}

    @app.post("/api/devices/codes", status_code=201)
    def make_code(p=Depends(verified_admin)):
        audit.log_event("device.code_created", org_id=p.org_id, user_id=p.user_id, resource_type="device")
        return devices.new_code(p.org_id, p.user_id)

    @app.delete("/api/devices/{device_id}")
    def remove_device(device_id: str, p=Depends(verified_admin)):
        if not devices.revoke(p.org_id, device_id):
            raise HTTPException(404, "Computer not found.")
        audit.log_event("device.removed", org_id=p.org_id, user_id=p.user_id, resource_type="device", resource_id=device_id)
        return {"ok": True}

    # for the runner
    @app.post("/api/runner/pair", status_code=201)
    def pair(req: PairRequest, request: Request):
        understood(req.protocol)
        ip = client_ip(request)
        if guesses.blocked(ip):
            raise HTTPException(429, "Too many wrong codes. Try again later.")
        try:
            d, token = devices.pair(req)
        except HTTPException as exc:
            if exc.status_code == 404:
                guesses.failure(ip)
            raise
        audit.log_event("device.paired", org_id=d["org_id"], user_id=d["created_by"], resource_type="device", resource_id=d["id"], detail=d["name"], ip=ip)
        return {"device_id": d["id"], "token": token, "organization": (db.get_org(d["org_id"]) or {}).get("name"), "server_version": __version__}

    @app.post("/api/runner/next")
    async def next_job(req: NextRequest, request: Request):
        d = await asyncio.to_thread(device, request)
        understood(req.protocol)
        await asyncio.to_thread(devices.seen, d, req)
        end = time.monotonic() + POLL_S
        while True:
            if job := await asyncio.to_thread(devices.take, d):
                return {"job": {k: v for k, v in job.items() if not k.startswith("_")}, "server_version": __version__}
            if time.monotonic() > end or await request.is_disconnected():
                return {"job": None, "server_version": __version__}
            await asyncio.sleep(1)
            if not await asyncio.to_thread(lambda: (devices.get(d["id"]) or {"revoked_at": 1})["revoked_at"] is None):
                raise HTTPException(401, {"code": "unpaired", "message": "This computer is not paired."})

    async def body_of(request: Request, limit: int) -> bytes:
        out = bytearray()
        async for part in request.stream():
            out += part
            if len(out) > limit:
                raise HTTPException(413, "Too large.")
        return bytes(out)

    @app.post("/api/runner/runs/{run_id}/sync")
    async def sync(run_id: str, request: Request):
        d = await asyncio.to_thread(device, request)
        ctx = devices.ctx_for(d, run_id)
        raw = await body_of(request, MAX_BATCH)
        try:
            batch = Batch.model_validate_json(raw)
            answer = await asyncio.to_thread(devices.sync, ctx, batch)
        except ValueError as exc:  # pydantic's error is one; it may quote the data, so it is only counted
            raise HTTPException(422, {"code": "bad_batch", "message": f"The data is not in the agreed form ({exc.__class__.__name__})."}) from exc
        await asyncio.to_thread(db._exec, "UPDATE devices SET last_seen_at=? WHERE id=?", (time.time(), d["id"]))
        return answer

    @app.put("/api/runner/runs/{run_id}/files/{name}")
    async def upload(run_id: str, name: str, request: Request):
        d = await asyncio.to_thread(device, request)
        ctx = devices.ctx_for(d, run_id)
        if not FILE.fullmatch(name):
            raise HTTPException(400, "Not a name of a scan's picture.")
        if ctx.files >= MAX_FILES or runner.machine.disk_full():
            raise HTTPException(507, "No room for more pictures.")
        raw = await body_of(request, MAX_FILE)
        if not raw.startswith(b"\xff\xd8\xff"):
            raise HTTPException(415, "Only JPEG pictures are taken.")
        ctx.files += 1
        ctx.artifact_dir.mkdir(parents=True, exist_ok=True)
        (ctx.artifact_dir / name).write_bytes(raw)
        ctx.heard_at = time.monotonic()
        return {"ok": True}

    return devices
