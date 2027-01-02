"""What a customer may connect to make the report say more: a contract for their API, and numbers from their database, servers,
sales funnel and competitors. Totals only: every form below refuses anything that is not a number, a date or a short name, so no
customer row, query or log line can be sent here. Nothing connected means unknown in the report, never good."""

from __future__ import annotations

import json
import re
import time
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from . import audit
from .domains import canonical_host, covers, fixture_port
from .scope import looks_destructive

FRESH_S = 24 * 3600.0  # older numbers of a server or database say nothing about today
MIN_VISITORS = 100  # a funnel with fewer shows chance, not behaviour
MAX_BYTES = 20_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS site_sources (
  org_id TEXT NOT NULL, hostname TEXT NOT NULL, kind TEXT NOT NULL, data_json TEXT NOT NULL,
  updated_at REAL NOT NULL, updated_by TEXT NOT NULL, PRIMARY KEY (org_id, hostname, kind));
"""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Snapshot(_Strict):
    at: float = Field(gt=0)

    @field_validator("at")
    @classmethod
    def not_later(cls, v: float) -> float:
        if v > time.time() + 300:
            raise ValueError("the time lies in the future")
        return v


class Endpoint(_Strict):
    path: str = Field(max_length=300, pattern=r"^/([^\s\\/][^\s\\]*)?$")
    status: int = Field(200, ge=200, le=499)
    fields: list[str] = Field([], max_length=20)
    max_ms: int = Field(2000, ge=50, le=10_000)

    @field_validator("fields")
    @classmethod
    def names(cls, v: list[str]) -> list[str]:
        if any(not re.fullmatch(r"[\w.$-]{1,80}", x) for x in v):
            raise ValueError("a field is a name such as items or data.total")
        return v

    @model_validator(mode="after")
    def only_reading(self):
        if looks_destructive(self.path):
            raise ValueError("this address looks as if opening it changes something")
        return self


class Api(_Strict):
    endpoints: list[Endpoint] = Field(min_length=1, max_length=20)


class Database(Snapshot):
    connections_used: int | None = Field(None, ge=0)
    connections_max: int | None = Field(None, ge=1)
    cache_hit_percent: float | None = Field(None, ge=0, le=100)
    slow_queries_per_hour: float | None = Field(None, ge=0)
    replication_lag_s: float | None = Field(None, ge=0)
    disk_percent: float | None = Field(None, ge=0, le=100)
    last_backup_at: float | None = Field(None, gt=0)


class Infrastructure(Snapshot):
    period_hours: float = Field(gt=0, le=8760)
    samples: int = Field(ge=1)
    cpu_percent: float | None = Field(None, ge=0, le=100)
    memory_percent: float | None = Field(None, ge=0, le=100)
    disk_percent: float | None = Field(None, ge=0, le=100)
    uptime_percent: float | None = Field(None, ge=0, le=100)
    restarts: int | None = Field(None, ge=0)


class FunnelStep(_Strict):
    name: str = Field(min_length=1, max_length=60)
    visitors: int = Field(ge=0)


class Funnel(Snapshot):
    from_at: float = Field(gt=0)
    consent: Literal[True]  # the visitors agreed to be counted; without it nothing is taken
    device: Literal["all", "phone", "desktop"] = "all"
    steps: list[FunnelStep] = Field(min_length=2, max_length=10)

    @model_validator(mode="after")
    def falls(self):
        if self.from_at >= self.at:
            raise ValueError("the period ends before it begins")
        if any(b.visitors > a.visitors for a, b in zip(self.steps, self.steps[1:])):
            raise ValueError("a later step has more visitors than the one before it")
        return self


class Competitor(Snapshot):
    url: str = Field(max_length=300, pattern=r"^https?://[^\s@]+$")
    device: Literal["desktop", "phone"]
    loads: int = Field(ge=1, le=10_000)
    lcp_ms: int | None = Field(None, ge=0, le=600_000)
    cls: float | None = Field(None, ge=0, le=100)
    page_kb: int | None = Field(None, ge=0)


class Competitors(_Strict):
    observations: list[Competitor] = Field(min_length=1, max_length=5)


KINDS: dict[str, type[BaseModel]] = {"api": Api, "database": Database, "infrastructure": Infrastructure, "funnel": Funnel, "competitors": Competitors}


def contract_result(e: dict, got: dict, ms: int) -> dict:
    """One documented endpoint against what it answered. Only names of missing fields are kept, never the answer."""
    out = {"path": e["path"], "status": got.get("status"), "want": e["status"], "ms": ms, "max_ms": e["max_ms"], "missing": [], "well": None}
    if got.get("status") is None:
        return out  # no answer: nothing is known
    if got["status"] == e["status"] and e["fields"]:
        try:
            body = json.loads(got.get("body") or "")
        except ValueError:
            out["missing"] = e["fields"]
        else:
            out["missing"] = [f for f in e["fields"] if not _has(body, f.split("."))]
    out["well"] = got["status"] == e["status"] and not out["missing"] and ms <= e["max_ms"]
    return out


def _has(body, path: list[str]) -> bool:
    if isinstance(body, list):
        return bool(body) and all(_has(x, path) for x in body[:20])
    if not isinstance(body, dict) or path[0] not in body:
        return False
    return len(path) == 1 or _has(body[path[0]], path[1:])


class Sources:
    def __init__(self, db):
        self.db = db
        with db._lock:
            db._conn.executescript(SCHEMA)

    def of(self, org: str, host: str) -> dict[str, dict]:
        rows = self.db._exec("SELECT * FROM site_sources WHERE org_id=? AND hostname=?", (org, canonical_host(host))).fetchall()
        return {r["kind"]: {"data": json.loads(r["data_json"]), "updated_at": r["updated_at"]} for r in rows}


def register(app: FastAPI, db, settings, current, verified_admin, client_ip) -> Sources:
    sources = Sources(db)

    def mine(host: str, p) -> str:
        host = canonical_host(host)
        if fixture_port(host, settings) is None and not covers(db.verified_hostnames(p.org_id), host):
            raise HTTPException(403, {"code": "domain_not_verified", "message": f"Prove that you control {host} first."})
        return host

    @app.get("/api/sites/{host}/sources")
    def show(host: str, p=Depends(current)):
        return {"host": canonical_host(host), "sources": sources.of(p.org_id, host)}

    @app.put("/api/sites/{host}/sources/{kind}")
    async def connect(host: str, kind: str, request: Request, p=Depends(verified_admin)):
        if kind not in KINDS:
            raise HTTPException(404, "There is no such connection.")
        host, raw = mine(host, p), bytearray()
        async for part in request.stream():
            raw += part
            if len(raw) > MAX_BYTES:
                raise HTTPException(413, "Too large.")
        try:
            data = KINDS[kind].model_validate_json(bytes(raw))
        except ValidationError as exc:  # where and why, without repeating what was sent
            raise HTTPException(422, {"code": "bad_source", "message": "; ".join(f"{'.'.join(map(str, x['loc'])) or kind}: {x['msg']}" for x in exc.errors()[:5])}) from None
        db._exec("INSERT INTO site_sources VALUES (?,?,?,?,?,?) ON CONFLICT (org_id,hostname,kind) DO UPDATE SET data_json=excluded.data_json, updated_at=excluded.updated_at, updated_by=excluded.updated_by",
                 (p.org_id, host, kind, data.model_dump_json(exclude_none=True), time.time(), p.user_id))
        audit.log_event("source.connected", org_id=p.org_id, user_id=p.user_id, resource_type="site", resource_id=host, detail=kind, ip=client_ip(request))
        return {"host": host, "sources": sources.of(p.org_id, host)}

    @app.delete("/api/sites/{host}/sources/{kind}")
    def disconnect(host: str, kind: str, request: Request, p=Depends(verified_admin)):
        host = canonical_host(host)
        if not db._exec("DELETE FROM site_sources WHERE org_id=? AND hostname=? AND kind=?", (p.org_id, host, kind)).rowcount:
            raise HTTPException(404, "This is not connected.")
        audit.log_event("source.disconnected", org_id=p.org_id, user_id=p.user_id, resource_type="site", resource_id=host, detail=kind, ip=client_ip(request))
        return {"host": host, "sources": sources.of(p.org_id, host)}

    return sources


def host_of(url: str) -> str:
    return canonical_host(urlsplit(url).hostname or "")
