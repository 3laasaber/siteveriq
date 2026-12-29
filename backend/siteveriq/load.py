"""Authorized load test: how many visitors at once can the site serve before it slows down?

It is a measurement, not an attack. Limits a customer cannot change: only a hostname whose control is proven, one test
per site and per organization at a time, few visitors for a short time, GET requests for pages of the same site only,
no redirects to other sites, pinned addresses. It stops by itself as soon as the site is in trouble, when the proof
of ownership is gone, and when anyone in the organization presses stop.
"""

from __future__ import annotations

import http.client
import json
import logging
import random
import socket
import ssl
import threading
import time
import uuid
from collections import deque
from typing import Callable
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import audit
from . import monitoring as mon
from .config import Settings
from .domains import canonical_host, covers
from .scope import ScopeError, Target, looks_destructive, same_origin, validate_target

log = logging.getLogger("siteveriq.load")
SHARES = (0.0, 0.25, 0.5, 1.0)  # one visitor first (what "normal" is), then growing groups
TIMEOUT_S = 10.0
WINDOW_S = 5.0
MAX_BODY = 5_000_000
AGENT = "IronEye-LoadTest/1 (authorized by the site owner)"


def percentile(values: list[float], share: float) -> int | None:
    v = sorted(values)
    return round(v[min(len(v) - 1, int(share * len(v)))]) if v else None


def trouble(window: list[tuple[float, float, bool]]) -> str | None:
    """Why the test must stop now, if it must. `window`: the last seconds as (when, ms, ok)."""
    if len(window) < 5:
        return None
    if sum(1 for w in window if not w[2]) >= 0.2 * len(window):
        return "errors"
    return "very_slow" if (percentile([w[1] for w in window], 0.95) or 0) > 8000 else None


def verdict(stages: list[dict]) -> dict:
    """The largest group served well: under 1% errors and a 95th percentile that is quick, or at most double the first."""
    good, base = None, None
    for s in stages:
        if not s["requests"]:
            break
        base = base or s["p95"]
        if s["errors"] > 0.01 * s["requests"] or (s["p95"] > 1000 and s["p95"] > 2 * base):
            return {"served": good, "limit": s["visitors"], "why": "errors" if s["errors"] > 0.01 * s["requests"] else "slow"}
        good = s["visitors"]
    return {"served": good, "limit": None, "why": None}


class LoadTest:
    def __init__(self, tid: str, target: Target, paths: list[str], visitors: int, seconds: int, allowed: Callable[[], bool], save: Callable[..., None]):
        self.id, self.target, self.paths, self.visitors, self.seconds = tid, target, paths, visitors, seconds
        self.allowed, self.save = allowed, save
        self.stop, self.why = threading.Event(), "finished"
        self.guard, self.results = threading.Lock(), deque()  # (when, ms, ok) of the current stage

    def halt(self, why: str) -> None:
        with self.guard:
            if not self.stop.is_set():
                self.why = why
                self.stop.set()

    def connect(self) -> http.client.HTTPConnection:
        t = self.target
        sock = socket.create_connection((t.addresses[0], t.port), timeout=TIMEOUT_S)  # the address that was checked
        if t.scheme == "https":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=t.host)
        conn = http.client.HTTPConnection(t.host, t.port, timeout=TIMEOUT_S)
        conn.sock = sock
        return conn

    def visitor(self, until: float) -> None:
        """One person: opens a page, looks at it for about a second, opens the next."""
        conn, rnd = None, random.Random()
        default = {"http": 80, "https": 443}[self.target.scheme]
        host = self.target.host + ("" if self.target.port == default else f":{self.target.port}")
        while not self.stop.is_set() and time.monotonic() < until:
            began, ok = time.monotonic(), False
            try:
                conn = conn or self.connect()
                conn.request("GET", rnd.choice(self.paths), headers={"Host": host, "User-Agent": AGENT, "Accept": "text/html,*/*;q=0.5"})
                r = conn.getresponse()
                r.read(MAX_BODY)
                ok = r.status < 500 and r.status != 429
                if r.will_close or r.status >= 500 or not r.isclosed():
                    conn.close()
                    conn = None
            except (OSError, http.client.HTTPException):
                conn = conn and conn.close()
            with self.guard:
                self.results.append((time.monotonic(), (time.monotonic() - began) * 1000, ok))
            self.stop.wait(rnd.uniform(0.5, 1.5))
        if conn:
            conn.close()

    def stage(self, visitors: int, seconds: float) -> dict:
        with self.guard:
            self.results.clear()
        began, until = time.monotonic(), time.monotonic() + seconds
        people = [threading.Thread(target=self.visitor, args=(until,), daemon=True) for _ in range(visitors)]
        for p in people:
            p.start()
            self.stop.wait(min(0.05, seconds / (4 * visitors)))  # they do not all arrive in the same instant
        asked = time.monotonic()
        while time.monotonic() < until and not self.stop.wait(0.5):
            now = time.monotonic()
            with self.guard:
                window = [r for r in self.results if r[0] > now - WINDOW_S]
            if why := trouble(window):
                self.halt(why)
            if now - asked > 5:
                asked = now
                if not self.allowed():
                    self.halt("not_verified")
            self.save(self.summary(visitors, began))
        for p in people:
            p.join(TIMEOUT_S + 2)
        return self.summary(visitors, began)

    def summary(self, visitors: int, began: float) -> dict:
        with self.guard:
            rows = list(self.results)
        ms, took = [r[1] for r in rows if r[2]], max(0.1, time.monotonic() - began)
        return {"visitors": visitors, "requests": len(rows), "errors": sum(1 for r in rows if not r[2]), "p50": percentile(ms, 0.5) or 0,
                "p95": percentile(ms, 0.95) or 0, "per_second": round(len(rows) / took, 1), "seconds": round(took, 1)}

    def run(self) -> tuple[str, list[dict]]:
        done: list[dict] = []
        sizes = list(dict.fromkeys(max(1, round(self.visitors * s)) for s in SHARES))
        for n in sizes:
            keep = self.save
            self.save = lambda s, keep=keep, before=tuple(done): keep([*before, s])
            done.append(self.stage(n, self.seconds / len(sizes)))
            self.save = keep
            if self.stop.is_set():
                break
        return self.why, done


class LoadTests:
    def __init__(self, db, settings: Settings):
        self.db, self.settings = db, settings
        self.running: dict[str, tuple[str, str, LoadTest]] = {}
        self.guard = threading.Lock()
        db._exec("UPDATE load_tests SET status='stopped', reason='restart', ended_at=? WHERE status='running'", (time.time(),))

    def rows(self, sql: str, args: tuple) -> list[dict]:
        out = []
        for r in self.db._exec(sql, args).fetchall():
            d = dict(r)
            d["pages"], d["stages"] = json.loads(d.pop("pages_json")), json.loads(d.pop("stages_json"))
            d["verdict"] = verdict(d["stages"]) if d["status"] != "running" else None
            out.append(d)
        return out

    def owned(self, org: str, host: str) -> bool:
        return covers(self.db.verified_hostnames(org), host)

    def start(self, org: str, user: str, name: str, host: str, pages: list[str], visitors: int, seconds: int) -> dict:
        if not self.owned(org, host):
            raise HTTPException(403, {"code": "domain_not_verified", "message": f"Prove that you control {host} first.", "host": host})
        try:
            target = validate_target(mon.probe_url(host, self.settings), self.settings)
        except ScopeError as exc:
            raise HTTPException(400, str(exc)) from None
        paths = []
        for page in pages or ["/"]:
            url = page if "://" in page else target.url.rstrip("/") + "/" + page.lstrip("/")
            p = urlsplit(url)
            path = (p.path or "/") + (f"?{p.query}" if p.query else "")
            if not same_origin(url, target) or not path.isascii() or any(c.isspace() for c in path) or looks_destructive(path):
                raise HTTPException(422, {"code": "bad_page", "message": f"Only ordinary pages of {host} can be used: {page[:80]}"})
            paths.append(path)
        tid = uuid.uuid4().hex
        test = LoadTest(tid, target, list(dict.fromkeys(paths)), visitors, seconds, lambda: self.owned(org, host), lambda stages: self.save(tid, stages))
        with self.guard:
            if any(o == org or h == host for o, h, _ in self.running.values()) or len(self.running) >= self.settings.load_max_tests:
                raise HTTPException(409, {"code": "busy", "message": "Another load test is running. Try again when it has ended."})
            self.running[tid] = (org, host, test)
        self.db._exec("INSERT INTO load_tests (id,org_id,hostname,pages_json,visitors,seconds,status,stages_json,by_user,by_name,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (tid, org, host, json.dumps(test.paths), visitors, seconds, "running", "[]", user, name, time.time()))
        threading.Thread(target=self._run, args=(test,), daemon=True, name=f"load-{tid[:8]}").start()
        return self.get(org, tid)

    def _run(self, test: LoadTest) -> None:
        status, why, stages = "failed", "internal", []
        try:
            why, stages = test.run()
            status = "finished" if why == "finished" else "stopped"
        except Exception:
            log.exception("load test failed")
        finally:
            with self.guard:
                self.running.pop(test.id, None)
            self.db._exec("UPDATE load_tests SET status=?, reason=?, stages_json=?, ended_at=? WHERE id=?", (status, why, json.dumps(stages), time.time(), test.id))

    def save(self, tid: str, stages: list[dict]) -> None:
        self.db._exec("UPDATE load_tests SET stages_json=? WHERE id=? AND status='running'", (json.dumps(stages), tid))

    def get(self, org: str, tid: str) -> dict:
        if rows := self.rows("SELECT * FROM load_tests WHERE org_id=? AND id=?", (org, tid)):
            return rows[0]
        raise HTTPException(404, "Load test not found.")

    def halt(self, org: str, tid: str) -> dict:
        self.get(org, tid)
        with self.guard:
            test = self.running.get(tid)
        if test:
            test[2].halt("by_person")
        return self.get(org, tid)


class LoadRequest(BaseModel):
    host: str = Field(max_length=300)
    pages: list[str] = Field(default=[], max_length=10)
    visitors: int = Field(ge=1)
    seconds: int = Field(ge=20)
    authorization_confirmed: bool = False


def register_load_routes(app: FastAPI, db, settings: Settings, current: Callable, verified_admin: Callable) -> LoadTests:
    tests = LoadTests(db, settings)

    @app.get("/api/load")
    def load_list(p=Depends(current)):
        return {"tests": tests.rows("SELECT * FROM load_tests WHERE org_id=? ORDER BY created_at DESC LIMIT 30", (p.org_id,)),
                "max_visitors": settings.load_max_visitors, "max_seconds": settings.load_max_seconds, "verified_domains": db.verified_hostnames(p.org_id)}

    @app.post("/api/load", status_code=201)
    def load_start(req: LoadRequest, p=Depends(verified_admin)):
        if not req.authorization_confirmed:
            raise HTTPException(400, "You must confirm that you may put load on this website.")
        if req.visitors > settings.load_max_visitors or req.seconds > settings.load_max_seconds:
            raise HTTPException(422, {"code": "too_much", "message": f"At most {settings.load_max_visitors} visitors for {settings.load_max_seconds} seconds."})
        t = tests.start(p.org_id, p.user_id, p.display_name or p.email, canonical_host(req.host), req.pages, req.visitors, req.seconds)
        audit.log_event("load.started", org_id=p.org_id, user_id=p.user_id, resource_type="domain", resource_id=t["hostname"],
                        detail=f"{req.visitors} visitors, {req.seconds} s")
        return t

    @app.get("/api/load/{tid}")
    def load_get(tid: str, p=Depends(current)):
        return tests.get(p.org_id, tid)

    @app.post("/api/load/{tid}/stop")
    def load_stop(tid: str, p=Depends(current)):
        audit.log_event("load.stopped", org_id=p.org_id, user_id=p.user_id, resource_type="load_test", resource_id=tid)
        return tests.halt(p.org_id, tid)

    return tests
