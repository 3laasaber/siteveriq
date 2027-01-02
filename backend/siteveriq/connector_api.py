"""IronEye's side of the connector (connector/): joining with a one-time code, its messages, and the orders that people give it.

Every connector belongs to one organization and one verified site. It may only report about that site. What it can be told is a
short list of names whose meaning it knows itself: settings within its own limits, a header that it may add, and to take one back.
"Silent" is said as soon as it is silent: what it last reported is then old news and never shown as well.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
import threading
import time
from typing import Annotated, Callable, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from .auth import LoginThrottle, token_hash
from .brand import BRAND
from .connector import PROTOCOL
from .connector.config import HEADERS
from .connector.watch import Settings as Tuning
from .domains import canonical_host, covers, fixture_port
from .mailer import Mail
from .rate_limit import RateLimiter

log = logging.getLogger(__name__)
CODE_TTL_S = 600.0
APPROVAL_TTL_S = 3600.0
ROTATE_S = 30 * 86400.0
MAX_CONNECTORS = 20  # per organization
MAX_BODY = 256 * 1024
KEEP_EVENTS = 2000
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # without what is easily misread
ENDED = ("undone", "refused", "not_applied", "changed")
KEY = r"^(site|certificate|health|errors|header:[a-z-]{3,40})$"

SCHEMA = """
CREATE TABLE IF NOT EXISTS connectors (
  id TEXT PRIMARY KEY, org_id TEXT NOT NULL, host TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, next_hash TEXT, token_at REAL NOT NULL,
  created_by TEXT NOT NULL, created_at REAL NOT NULL, seen_at REAL, seq INTEGER NOT NULL DEFAULT 0, received INTEGER NOT NULL DEFAULT 0,
  told_silent INTEGER NOT NULL DEFAULT 0, revoked_at REAL, version TEXT NOT NULL, report_json TEXT NOT NULL DEFAULT '{}', settings_json TEXT NOT NULL DEFAULT '{}', accept_json TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS connector_codes (
  code_hash TEXT PRIMARY KEY, org_id TEXT NOT NULL, host TEXT NOT NULL, created_by TEXT NOT NULL, expires_at REAL NOT NULL, used_at REAL);
CREATE TABLE IF NOT EXISTS connector_events (
  connector_id TEXT NOT NULL, n INTEGER NOT NULL, at REAL NOT NULL, received_at REAL NOT NULL, kind TEXT NOT NULL, key TEXT NOT NULL, detail_json TEXT NOT NULL,
  PRIMARY KEY (connector_id, n));
CREATE TABLE IF NOT EXISTS connector_changes (
  id TEXT PRIMARY KEY, connector_id TEXT NOT NULL, measure TEXT NOT NULL, approved_by TEXT, approved_at REAL NOT NULL, until REAL NOT NULL,
  withdrawn_by TEXT, withdrawn_at REAL, phase TEXT NOT NULL DEFAULT 'waiting', why TEXT NOT NULL DEFAULT '', at REAL NOT NULL);
"""

Measure = Annotated[str, StringConstraints(pattern=r"^[a-z]{1,20}$")]
Numbers = dict[Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,20}$")], Annotated[str, StringConstraints(max_length=500)] | int | float | bool | None]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Hello(_Strict):
    protocol: int
    version: str = Field(max_length=30)


class Enrol(Hello):
    code: str = Field(max_length=20)
    host: str = Field(min_length=1, max_length=253)
    mode: Literal["monitor", "propose", "guard"]
    allow: list[Measure] = Field([], max_length=10)


class Seen(_Strict):
    well: bool | None
    open: bool
    since: float | None = None
    at: float | None = None
    numbers: Numbers = Field({}, max_length=12)


class Event(_Strict):
    n: int = Field(ge=1)
    at: float
    kind: Literal["opened", "recovered", "change"]
    key: str = Field(max_length=60, pattern=r"^[A-Za-z0-9:-]+$")
    detail: Numbers = Field({}, max_length=12)


class Change(_Strict):
    id: str = Field(pattern=r"^[A-Za-z0-9-]{1,40}$")
    measure: str = Field(max_length=20)
    phase: Literal["queued", "applying", "verifying", "active", "undoing", "undone", "refused", "not_applied", "changed"]
    why: str = Field("", max_length=40)
    by: Literal["approval", "configuration"]
    at: float


class Provider(_Strict):
    state: Literal["none", "unknown", "connected", "refused", "unreachable", "error"]
    at: float


class Sync(Hello):
    seq: int = Field(ge=1)
    at: float
    mode: Literal["monitor", "propose", "guard"]
    allow: list[Measure] = Field([], max_length=10)
    auto: list[Measure] = Field([], max_length=10)
    stopped: bool
    interval_s: int = Field(ge=1, le=86_400)
    looked_at: float
    provider: Provider
    state: dict[Annotated[str, StringConstraints(pattern=KEY)], Seen] = Field(max_length=30)
    changes: list[Change] = Field([], max_length=20)
    events: list[Event] = Field([], max_length=100)
    dropped: int = Field(0, ge=0)


class CodeRequest(BaseModel):
    host: str = Field(min_length=1, max_length=253)


class Approve(BaseModel):
    measure: str


class Accept(BaseModel):
    header: str = Field(max_length=40)


class Tune(BaseModel):
    interval_s: int | None = None
    fail_after: int | None = None
    recover_after: int | None = None
    cooldown_s: int | None = None


def mail_of(to: str, host: str, kind: str, link: str) -> Mail:
    en, ar = {
        "site": (f"{host} does not answer", f"{host} لا يستجيب"),
        "health": (f"{host}: the application reports a problem", f"{host}: التطبيق يبلغ عن مشكلة"),
        "certificate": (f"{host}: certificate problem", f"{host}: مشكلة في الشهادة"),
        "errors": (f"{host}: many requests fail", f"{host}: طلبات كثيرة تفشل"),
        "undo_stuck": (f"{host}: a change could not be taken back", f"{host}: تعذر التراجع عن تغيير"),
        "silent": (f"{host}: the program on your server is silent", f"{host}: البرنامج على خادمك لا يرد"),
        "recovered": (f"{host} is well again", f"{host} عاد سليمًا"),
    }.get(kind, (f"{host}: a protection is missing", f"{host}: إحدى الحمايات مفقودة"))
    return Mail(to, f"{en} · {ar}", f"{en}.\nDetails: {link}\n\n{ar}.\nالتفاصيل: {link}\n\n{BRAND}\n", "monitor")


class Connectors:
    def __init__(self, db, settings, mailer):
        self.db, self.settings, self.mailer = db, settings, mailer
        with db._lock:
            db._conn.executescript(SCHEMA)

    # ---- who may
    def owned(self, org_id: str, host: str) -> bool:
        return fixture_port(host, self.settings) is not None or covers(self.db.verified_hostnames(org_id), host)

    def row(self, id_: str) -> dict | None:
        r = self.db._exec("SELECT * FROM connectors WHERE id=?", (id_,)).fetchone()
        return dict(r) if r else None

    def mine(self, org_id: str, id_: str) -> dict:
        r = self.row(id_)
        if not r or r["org_id"] != org_id or r["revoked_at"]:
            raise HTTPException(404, "This connector was not found.")
        return r

    def by_token(self, token: str) -> dict | None:
        if not 20 < len(token) <= 128:
            return None
        h = token_hash(token)
        r = self.db._exec("SELECT * FROM connectors WHERE token_hash=? OR next_hash=?", (h, h)).fetchone()
        return dict(r) | {"with_next": r["next_hash"] == h} if r else None

    # ---- joining
    def new_code(self, org_id: str, user_id: str, host: str) -> dict:
        now = time.time()
        self.db._exec("DELETE FROM connector_codes WHERE expires_at<? OR (org_id=? AND host=?)", (now, org_id, host))  # one open code for each site
        code = "".join(secrets.choice(ALPHABET) for _ in range(8))
        self.db._exec("INSERT INTO connector_codes (code_hash,org_id,host,created_by,expires_at) VALUES (?,?,?,?,?)", (token_hash(code), org_id, host, user_id, now + CODE_TTL_S))
        return {"code": f"{code[:4]}-{code[4:]}", "host": host, "expires_at": now + CODE_TTL_S}

    def enrol(self, req: Enrol) -> tuple[dict, str]:
        code, now = token_hash(re.sub(r"[\s-]", "", req.code).upper()), time.time()
        with self.db.transaction():
            c = self.db._exec("SELECT * FROM connector_codes WHERE code_hash=? AND used_at IS NULL AND expires_at>?", (code, now)).fetchone()
            if not c or c["host"] != canonical_host(req.host):  # the same answer: a code says nothing about whose it is
                raise HTTPException(404, {"code": "bad_code", "message": "This code is wrong, used, expired, or made for another site. Make a new one."})
            if not self.owned(c["org_id"], c["host"]):
                raise HTTPException(403, {"code": "domain_not_verified", "message": "The ownership of this site is no longer proved."})
            if self.db._exec("SELECT count(*) FROM connectors WHERE org_id=? AND revoked_at IS NULL", (c["org_id"],)).fetchone()[0] >= MAX_CONNECTORS:
                raise HTTPException(409, {"code": "too_many", "message": f"An organization can have at most {MAX_CONNECTORS} connectors."})
            self.db._exec("UPDATE connector_codes SET used_at=? WHERE code_hash=?", (now, code))
            id_, token = secrets.token_hex(12), secrets.token_urlsafe(32)
            self.db._exec("INSERT INTO connectors (id,org_id,host,token_hash,token_at,created_by,created_at,version) VALUES (?,?,?,?,?,?,?,?)",
                          (id_, c["org_id"], c["host"], token_hash(token), now, c["created_by"], now, req.version))
        return self.row(id_), token

    def revoke(self, c: dict) -> None:
        self.db._exec("UPDATE connectors SET revoked_at=? WHERE id=? AND revoked_at IS NULL", (time.time(), c["id"]))

    # ---- messages
    def sync(self, c: dict, m: Sync) -> dict:
        now = time.time()
        mails: list[str] = []
        with self.db.transaction():
            if self.db._exec("UPDATE connectors SET seq=? WHERE id=? AND seq<?", (m.seq, c["id"], m.seq)).rowcount != 1:
                raise HTTPException(409, {"code": "replayed", "message": "This message, or a later one, has already arrived."})
            token = None
            if c["with_next"]:  # the new secret has arrived there, so the old one is over
                self.db._exec("UPDATE connectors SET token_hash=next_hash, next_hash=NULL, token_at=? WHERE id=?", (now, c["id"]))
            elif now - c["token_at"] > ROTATE_S:
                token = secrets.token_urlsafe(32)
                self.db._exec("UPDATE connectors SET next_hash=? WHERE id=?", (token_hash(token), c["id"]))
            c |= dict(self.db._exec("SELECT received,settings_json,accept_json FROM connectors WHERE id=?", (c["id"],)).fetchone())
            received = c["received"]
            # An accepted header is repeated until the connector no longer calls it a problem: an answer may be lost.
            accept = [h for h in json.loads(c["accept_json"]) if (k := m.state.get(f"header:{h}")) and k.well is False]
            for e in sorted(m.events, key=lambda e: e.n):
                if e.n <= received:
                    continue  # it was told before, and the answer was lost
                received = e.n
                self.db._exec("INSERT INTO connector_events VALUES (?,?,?,?,?,?,?)", (c["id"], e.n, min(e.at, now), now, e.kind, e.key, json.dumps(e.detail)))
                if e.kind == "opened" and re.fullmatch(KEY, e.key):
                    mails.append(e.key)
                elif e.kind == "recovered" and e.key == "site":
                    mails.append("recovered")
                elif e.kind == "change" and e.detail.get("phase") == "undo_stuck":
                    mails.append("undo_stuck")
            self.db._exec("DELETE FROM connector_events WHERE connector_id=? AND n<=?", (c["id"], received - KEEP_EVENTS))
            for ch in m.changes:  # a change that its own configuration asked for is written down here too
                if ch.by == "configuration":
                    self.db._exec("INSERT OR IGNORE INTO connector_changes (id,connector_id,measure,approved_at,until,at) VALUES (?,?,?,?,?,?)", (f"{c['id']}:{ch.id}", c["id"], ch.measure, ch.at, ch.at, ch.at))
                self.db._exec("UPDATE connector_changes SET phase=?, why=?, at=? WHERE id=? AND connector_id=?", (ch.phase, ch.why, ch.at, ch.id if ch.by == "approval" else f"{c['id']}:{ch.id}", c["id"]))
            kept = m.model_dump(exclude={"events", "changes", "seq", "protocol"})
            self.db._exec("UPDATE connectors SET seen_at=?, received=?, version=?, report_json=?, accept_json=?, told_silent=0 WHERE id=?", (now, received, m.version, json.dumps(kept), json.dumps(accept), c["id"]))
            # Ownership is read again for every order. Without it the connector may still watch and take back, never change.
            allowed = self.owned(c["org_id"], c["host"])
            todo = self.db._exec("SELECT * FROM connector_changes WHERE connector_id=? AND approved_by IS NOT NULL", (c["id"],)).fetchall()
            approved = [{"id": x["id"], "measure": x["measure"], "until": x["until"]} for x in todo if x["phase"] == "waiting" and not x["withdrawn_at"] and x["until"] > now and allowed]
            withdrawn = [x["id"] for x in todo if x["withdrawn_at"] and x["phase"] not in (*ENDED, "waiting")]
        for kind in mails[:5]:
            self.tell(c, kind)
        return {"received": received, "settings": json.loads(c["settings_json"]), "accept": accept, "approved": approved, "withdrawn": withdrawn, "token": token}

    def find_silent(self, now: float | None = None) -> int:
        """Silence is a message too, and is told once."""
        now, told = now or time.time(), 0
        for r in self.db._exec("SELECT * FROM connectors WHERE revoked_at IS NULL AND seen_at IS NOT NULL AND told_silent=0").fetchall():
            if self.silent(dict(r), now) and self.db._exec("UPDATE connectors SET told_silent=1 WHERE id=? AND told_silent=0", (r["id"],)).rowcount:
                self.tell(dict(r), "silent")
                told += 1
        return told

    @staticmethod
    def silent(c: dict, now: float) -> bool:
        return not c["seen_at"] or now - c["seen_at"] > 3 * (json.loads(c["report_json"]).get("interval_s") or 60) + 60

    def start(self) -> None:
        self.over = threading.Event()
        self.db.on_close.append(self.over)

        def loop() -> None:
            while not self.over.wait(30):
                try:
                    self.find_silent()
                except Exception:  # noqa: BLE001 - the next turn tries again
                    if self.db.closed.is_set():
                        return
                    log.exception("looking for silent connectors failed")
        threading.Thread(target=loop, name="connectors", daemon=True).start()

    def tell(self, c: dict, kind: str) -> None:
        for to in self.db.alert_recipients(c["org_id"]):
            try:
                self.mailer.send(mail_of(to, c["host"], kind, f"{self.settings.public_url}/monitoring/server/{c['id']}"))
            except Exception as exc:  # noqa: BLE001 - a mail that fails must not lose the message
                log.warning("alert mail to a member failed: %s", exc.__class__.__name__)

    # ---- for people
    def status(self, c: dict, now: float | None = None) -> dict:
        """What can be said now. Each statement stands for itself: a running monitor does not mean that anything is protected."""
        now, r = now or time.time(), json.loads(c["report_json"])
        silent = self.silent(c, now)
        changes = [dict(x) for x in self.db._exec("SELECT * FROM connector_changes WHERE connector_id=? ORDER BY approved_at DESC LIMIT 50", (c["id"],)).fetchall()]
        for x in changes:
            x["header"] = HEADERS.get(x["measure"], (x["measure"],))[0]
            x["id"] = x["id"].removeprefix(c["id"] + ":")
            if x["phase"] == "waiting" and x["until"] < now:
                x["phase"], x["why"] = "refused", "expired"
            if x["phase"] == "waiting" and x["withdrawn_at"]:
                x["phase"], x["why"] = "refused", "withdrawn"
        keys = [{"key": k, "open": v["open"], "since": v["since"], "at": v["at"], "numbers": v["numbers"],
                 "state": "unknown" if silent or v["well"] is None else "well" if v["well"] and not v["open"] else "problem"} for k, v in (r.get("state") or {}).items()]
        provider = (r.get("provider") or {}).get("state", "unknown")
        live = [x for x in changes if x["phase"] not in ENDED]
        return {"id": c["id"], "host": c["host"], "version": c["version"], "created_at": c["created_at"], "seen_at": c["seen_at"], "looked_at": r.get("looked_at"),
                "monitor": "waiting" if not c["seen_at"] else "silent" if silent else "running",
                "provider": "unknown" if silent and provider != "none" else provider,
                "policy": "undoing" if any(x["phase"] == "undoing" for x in live) else "applying" if any(x["phase"] in ("queued", "applying", "verifying") for x in live)
                else "waiting" if live and all(x["phase"] == "waiting" for x in live) else ("unknown" if silent else "verified") if live else "none",
                "mode": r.get("mode"), "allow": r.get("allow") or [], "auto": r.get("auto") or [], "stopped": bool(r.get("stopped")), "interval_s": r.get("interval_s"),
                "dropped": r.get("dropped", 0), "keys": keys, "changes": changes, "settings": json.loads(c["settings_json"]), "owned": self.owned(c["org_id"], c["host"]),
                "proposals": self.proposals(r, changes, silent)}

    def proposals(self, r: dict, changes: list[dict], silent: bool) -> list[dict]:
        """A header that the site had and lost, and that the connector could put back: with exactly what would be added."""
        if silent or r.get("mode") not in ("propose", "guard"):
            return []
        out = []
        for measure, (name, value) in HEADERS.items():
            k = (r.get("state") or {}).get(f"header:{name}")
            if k and k["open"] and not k["numbers"].get("now") and not any(x["measure"] == measure and x["phase"] not in ENDED for x in changes):
                out.append({"measure": measure, "header": name, "value": value, "possible": r["mode"] == "guard" and measure in r["allow"] and not r["stopped"] and r["provider"]["state"] == "connected"})
        return out

    def of_org(self, org_id: str) -> list[dict]:
        return [self.status(dict(r)) for r in self.db._exec("SELECT * FROM connectors WHERE org_id=? AND revoked_at IS NULL ORDER BY created_at", (org_id,)).fetchall()]

    def events(self, c: dict, limit: int = 100) -> list[dict]:
        rows = self.db._exec("SELECT * FROM connector_events WHERE connector_id=? ORDER BY n DESC LIMIT ?", (c["id"], limit)).fetchall()
        return [{"n": r["n"], "at": r["at"], "received_at": r["received_at"], "kind": r["kind"], "key": r["key"], "detail": json.loads(r["detail_json"])} for r in rows]


def register(app: FastAPI, *, db, settings, mailer, current: Callable, verified_admin: Callable, audit, client_ip) -> Connectors:
    connectors = Connectors(db, settings, mailer)
    guesses = LoginThrottle(max_failures=10)  # per address: a code has 40 bits and lives for ten minutes
    limiter = RateLimiter(60, 1500)  # per connector

    def understood(m: Hello) -> None:
        if m.protocol != PROTOCOL:
            raise HTTPException(426, {"code": "update_needed", "message": f"This connector speaks version {m.protocol} and the server needs version {PROTOCOL}. Update it."})

    async def read(request: Request, model):
        raw = bytearray()
        async for part in request.stream():
            raw += part
            if len(raw) > MAX_BODY:
                raise HTTPException(413, "Too large.")
        try:
            return model.model_validate_json(bytes(raw))
        except ValidationError as exc:  # where and why, without repeating what was sent
            raise HTTPException(422, {"code": "bad_message", "message": "; ".join(f"{'.'.join(map(str, x['loc']))[:80]}: {x['msg'][:120]}" for x in exc.errors()[:3])}) from None

    def known(request: Request) -> dict:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        c = connectors.by_token(token.strip()) if scheme.lower() == "bearer" else None
        if not c:
            raise HTTPException(401, {"code": "bad_token", "message": "This connector is not known."})
        if c["revoked_at"]:
            raise HTTPException(401, {"code": "revoked", "message": "This connector was removed."})
        ok, info = limiter.check(c["id"])
        if not ok:
            raise HTTPException(429, "Too many requests.", headers={"Retry-After": str(info["retry_after"])})
        return c

    def note(event: str, p, c: dict, detail: str = "") -> None:
        audit.log_event(f"connector.{event}", org_id=p.org_id, user_id=p.user_id, resource_type="connector", resource_id=c["id"], detail=f"{c['host']} {detail}".strip())

    # ---- for the connector
    @app.post("/api/connector/enrol", status_code=201)
    async def enrol(request: Request):
        ip = client_ip(request)
        if guesses.blocked(ip):
            raise HTTPException(429, "Too many wrong codes. Try again later.")
        m = await read(request, Enrol)
        understood(m)
        try:
            c, token = connectors.enrol(m)
        except HTTPException as exc:
            if exc.status_code == 404:
                guesses.failure(ip)
            raise
        audit.log_event("connector.enrolled", org_id=c["org_id"], user_id=c["created_by"], resource_type="connector", resource_id=c["id"], detail=c["host"], ip=ip)
        return {"id": c["id"], "token": token}

    @app.post("/api/connector/sync")
    async def sync(request: Request):
        c = known(request)
        m = await read(request, Sync)
        understood(m)
        return connectors.sync(c, m)

    @app.post("/api/connector/leave")
    async def leave(request: Request):
        c = known(request)
        understood(await read(request, Hello))
        connectors.revoke(c)
        audit.log_event("connector.left", org_id=c["org_id"], user_id=None, resource_type="connector", resource_id=c["id"], detail=c["host"], ip=client_ip(request))
        return {"ok": True}

    # ---- for people
    @app.get("/api/connectors")
    def show_all(p=Depends(current)):
        return {"connectors": connectors.of_org(p.org_id), "max": MAX_CONNECTORS}

    @app.post("/api/connectors/codes", status_code=201)
    def make_code(req: CodeRequest, p=Depends(verified_admin)):
        host = canonical_host(req.host)
        if not connectors.owned(p.org_id, host):
            raise HTTPException(403, {"code": "domain_not_verified", "message": f"Prove that you control {host} first."})
        audit.log_event("connector.code_created", org_id=p.org_id, user_id=p.user_id, resource_type="site", resource_id=host)
        return connectors.new_code(p.org_id, p.user_id, host)

    @app.get("/api/connectors/{id_}")
    def show(id_: str, p=Depends(current)):
        c = connectors.mine(p.org_id, id_)
        return connectors.status(c) | {"events": connectors.events(c)}

    @app.delete("/api/connectors/{id_}")
    def remove(id_: str, p=Depends(verified_admin)):
        c = connectors.mine(p.org_id, id_)
        connectors.revoke(c)
        note("removed", p, c)
        return {"ok": True}

    @app.put("/api/connectors/{id_}/settings")
    def tune(id_: str, req: Tune, p=Depends(verified_admin)):
        c, wanted = connectors.mine(p.org_id, id_), req.model_dump(exclude_none=True)
        try:
            Tuning.read(wanted)
        except ValueError as exc:
            raise HTTPException(422, {"code": "bad_settings", "message": str(exc)}) from None
        db._exec("UPDATE connectors SET settings_json=? WHERE id=?", (json.dumps(wanted), id_))
        note("settings", p, c, json.dumps(wanted))
        return connectors.status(connectors.mine(p.org_id, id_))

    @app.post("/api/connectors/{id_}/accept")
    def accept(id_: str, req: Accept, p=Depends(verified_admin)):
        """The site sends this header differently from now on, and that is right."""
        c = connectors.mine(p.org_id, id_)
        if f"header:{req.header}" not in (json.loads(c["report_json"]).get("state") or {}):
            raise HTTPException(404, "This header is not watched.")
        db._exec("UPDATE connectors SET accept_json=? WHERE id=?", (json.dumps(sorted({*json.loads(c["accept_json"]), req.header})), id_))
        note("accepted", p, c, req.header)
        return {"ok": True}

    @app.post("/api/connectors/{id_}/changes", status_code=201)
    def approve(id_: str, req: Approve, p=Depends(verified_admin)):
        c = connectors.mine(p.org_id, id_)
        s = connectors.status(c)
        if not s["owned"]:
            raise HTTPException(403, {"code": "domain_not_verified", "message": f"Prove that you control {c['host']} first."})
        offer = next((x for x in s["proposals"] if x["measure"] == req.measure), None)
        if offer is None or not offer["possible"]:
            raise HTTPException(409, {"code": "not_possible", "message": "This change is not offered now, or the connector's own configuration does not allow it."})
        now, change = time.time(), secrets.token_hex(8)
        db._exec("INSERT INTO connector_changes (id,connector_id,measure,approved_by,approved_at,until,at) VALUES (?,?,?,?,?,?,?)", (change, id_, req.measure, p.user_id, now, now + APPROVAL_TTL_S, now))
        note("change_approved", p, c, f"{offer['header']}: {offer['value']} ({change})")
        return connectors.status(c)

    @app.delete("/api/connectors/{id_}/changes/{change}")
    def withdraw(id_: str, change: str, p=Depends(verified_admin)):
        c = connectors.mine(p.org_id, id_)
        if not db._exec("UPDATE connector_changes SET withdrawn_by=?, withdrawn_at=? WHERE id=? AND connector_id=? AND withdrawn_at IS NULL AND approved_by IS NOT NULL", (p.user_id, time.time(), change, id_)).rowcount:
            raise HTTPException(404, "This change was not found, or was taken back before.")
        note("change_withdrawn", p, c, change)
        return connectors.status(c)

    return connectors
