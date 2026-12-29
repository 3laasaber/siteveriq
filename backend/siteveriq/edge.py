"""Auto defense: applies a protection the customer approved through Cloudflare's official API, and takes it back.

What keeps it safe:

* Only for a hostname this organization has proven it controls; the proof is read again right before every change.
* The API token stays in this process's memory for a few hours. It is never written to disk, logged or returned.
* One change is one new rule (or one setting) of our own. Existing rules are never edited, and a header the site
  already sends is never replaced.
* Before a change the site must answer. After it the site is read again from outside: when it answers differently,
  or the protection cannot be seen, the change is taken back at once and that is what the customer is told.
* Every change keeps what is needed to undo it, who approved it and what was measured before and after.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable

import httpx
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import audit
from . import monitoring as mon
from .brand import BRAND
from .config import Settings
from .domains import canonical_host, covers

log = logging.getLogger("siteveriq.edge")
PHASE = "http_response_headers_transform"
KEEP_S = 8 * 3600.0
WAIT_S = 20.0  # how long a change may take to reach the edge before it counts as "not visible"

@dataclass(frozen=True)
class Measure:
    key: str
    header: str = ""
    value: str = ""
    setting: str = ""  # a zone setting instead of a header: it covers every hostname of the zone
    https_only: bool = False


MEASURES = {m.key: m for m in (
    Measure("nosniff", "x-content-type-options", "nosniff"),
    Measure("frame", "x-frame-options", "SAMEORIGIN"),
    Measure("referrer", "referrer-policy", "strict-origin-when-cross-origin"),
    Measure("hsts", "strict-transport-security", "max-age=86400", https_only=True),  # one day, so a mistake is short
    Measure("csp_report", "content-security-policy-report-only", "default-src 'self'; frame-ancestors 'self'"),  # blocks nothing
    Measure("https", value="on", setting="always_use_https", https_only=True),
    Measure("attack_mode", value="under_attack", setting="security_level"),
)}


class EdgeError(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code, self.status = code, status


class Cloudflare:
    """The few calls of the Cloudflare v4 API that are needed; https://developers.cloudflare.com/api/"""

    def __init__(self, base: str, token: str, client: httpx.Client | None = None):
        self._http = client or httpx.Client(timeout=15.0, follow_redirects=False)
        self._base, self._token = base.rstrip("/"), token

    def call(self, method: str, path: str, body: dict | None = None, params: dict | None = None, missing_ok: bool = False):
        try:
            r = self._http.request(method, self._base + path, json=body, params=params, headers={"Authorization": f"Bearer {self._token}"})
        except httpx.HTTPError as exc:
            raise EdgeError("provider_unreachable", f"Cloudflare could not be reached ({exc.__class__.__name__}).", 502) from None
        if r.status_code == 404 and missing_ok:
            return None
        if r.status_code == 204:
            return {}
        try:
            data = r.json()
        except ValueError:
            data = {}
        if not isinstance(data, dict) or r.status_code >= 400 or not data.get("success"):
            errors = data.get("errors") if isinstance(data, dict) else None
            why = "; ".join(str(e.get("message", ""))[:200] for e in errors or [] if isinstance(e, dict)) or f"HTTP {r.status_code}"
            if r.status_code in (401, 403):
                raise EdgeError("provider_refused", f"Cloudflare refused the token for this step: {why}", 409)
            raise EdgeError("provider_error", f"Cloudflare answered: {why}", 502)
        return data.get("result")

    def zone_for(self, host: str) -> dict:
        """The active zone this hostname belongs to: the longest name that is a suffix of it."""
        labels = host.split(".")
        for i in range(max(1, len(labels) - 1)):
            name = ".".join(labels[i:])
            for z in self.call("GET", "/zones", params={"name": name}) or []:
                if z.get("name") == name and re.fullmatch(r"[0-9a-f]{32}", str(z.get("id"))):
                    if z.get("status") != "active":
                        raise EdgeError("zone_inactive", f"The zone {name} is not active on Cloudflare yet.")
                    return z
        raise EdgeError("zone_missing", f"This token cannot see a Cloudflare zone for {host}.")

    def add_rule(self, zone: str, rule: dict) -> dict:
        """Adds one rule and returns what undoes it."""
        entry = self.call("GET", f"/zones/{zone}/rulesets/phases/{PHASE}/entrypoint", missing_ok=True)
        if entry is None:
            made = self.call("POST", f"/zones/{zone}/rulesets", {"name": "default", "kind": "zone", "phase": PHASE, "rules": [rule]})
        else:
            path = f"/zones/{zone}/rulesets/{entry['id']}/rules"
            self.call("POST", path, rule, params={"dry_run": "true"})  # Cloudflare checks it first, changing nothing
            made = self.call("POST", path, rule)
        ours = next((r for r in made.get("rules") or [] if r.get("ref") == rule["ref"]), None)
        if ours is None:
            raise EdgeError("provider_error", "Cloudflare did not confirm the new rule.", 502)
        return {"ruleset": made["id"], "rule": ours["id"]}

    def find_rule(self, zone: str, ref: str) -> dict | None:
        entry = self.call("GET", f"/zones/{zone}/rulesets/phases/{PHASE}/entrypoint", missing_ok=True) or {}
        ours = next((r for r in entry.get("rules") or [] if r.get("ref") == ref), None)
        return {"ruleset": entry["id"], "rule": ours["id"]} if ours else None

    def remove_rule(self, zone: str, where: dict) -> bool:
        return self.call("DELETE", f"/zones/{zone}/rulesets/{where['ruleset']}/rules/{where['rule']}", missing_ok=True) is not None

    def setting(self, zone: str, name: str, value: str | None = None) -> str:
        path = f"/zones/{zone}/settings/{name}"
        got = self.call("GET", path) if value is None else self.call("PATCH", path, {"value": value})
        return str((got or {}).get("value"))


@dataclass
class Connection:
    api: Cloudflare = field(repr=False)
    zone_id: str
    zone: str
    until: float


class Edge:
    def __init__(self, db, settings: Settings, probe: Callable[[str, Settings], dict] = mon.http_probe, wait_s: float = WAIT_S):
        self.db, self.settings, self.probe, self.wait_s = db, settings, probe, wait_s
        self._open: dict[tuple[str, str], Connection] = {}
        self._guard, self._locks = threading.Lock(), {}
        # A change that was interrupted by a restart: we do not know whether it reached Cloudflare, so say exactly that.
        self._write("UPDATE edge_changes SET status='failed', reason='interrupted' WHERE status='applying'", ())

    # ---------- records ----------
    def _rows(self, sql: str, args: tuple) -> list[dict]:
        rows = [dict(r) for r in self.db._exec(sql, args).fetchall()]
        return [{k.removesuffix("_json"): json.loads(v or "null") if k.endswith("_json") else v for k, v in r.items()} for r in rows]

    def _write(self, sql: str, args: tuple) -> None:
        self.db._exec(sql, args)

    def changes(self, org: str, host: str) -> list[dict]:
        return self._rows("SELECT * FROM edge_changes WHERE org_id=? AND hostname=? ORDER BY created_at DESC LIMIT 50", (org, host))

    def change(self, org: str, cid: str) -> dict | None:
        return next(iter(self._rows("SELECT * FROM edge_changes WHERE org_id=? AND id=?", (org, cid))), None)

    # ---------- connection ----------
    def lock(self, org: str, host: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault((org, host), threading.Lock())

    def connection(self, org: str, host: str) -> Connection | None:
        with self._guard:
            c = self._open.get((org, host))
            if c and c.until < time.time():
                del self._open[(org, host)]
                c = None
            return c

    def need(self, org: str, host: str) -> Connection:
        if c := self.connection(org, host):
            return c
        raise EdgeError("not_connected", "Connect Cloudflare first: the token is kept for a few hours only.")

    def owned(self, org: str, host: str) -> None:
        if not covers(self.db.verified_hostnames(org), host):
            raise EdgeError("not_verified", f"Prove that you control {host} first.", 403)

    def connect(self, org: str, host: str, token: str) -> Connection:
        self.owned(org, host)
        api = Cloudflare(self.settings.cloudflare_api, token)
        zone = api.zone_for(host)
        c = Connection(api, zone["id"], zone["name"], time.time() + KEEP_S)
        with self._guard:
            self._open[(org, host)] = c
        return c

    def disconnect(self, org: str, host: str) -> None:
        with self._guard:
            self._open.pop((org, host), None)

    # ---------- what the site does now ----------
    def look(self, host: str) -> dict:
        obs = self.probe(mon.probe_url(host, self.settings), self.settings)
        return {"ok": obs["ok"], "status": obs["status"], "error": obs["error"], "https": obs["url"].startswith("https:"), "at": time.time(),
                "csp": obs["headers"].get("content-security-policy", ""),
                "headers": {m.header: obs["headers"][m.header] for m in MEASURES.values() if m.header and m.header in obs["headers"]}}

    def measures(self, org: str, host: str, seen: dict) -> list[dict]:
        """Every protection with its state: active (ours), present (the site has it), possible, or why it cannot be applied."""
        ours = {k for c in self.changes(org, host) if c["status"] == "active" for k in c["measures"]}
        conn = self.connection(org, host)
        out = []
        for m in MEASURES.values():
            covered = m.key == "csp_report" and seen["csp"] or m.key == "frame" and "frame-ancestors" in seen["csp"]  # the site has the stronger form
            state = "active" if m.key in ours else "present" if m.header in seen["headers"] or covered else "possible"
            if state == "possible" and m.https_only and not seen["https"]:
                state = "needs_https"
            elif state == "possible" and m.setting and conn and conn.zone != host:
                state = "whole_zone"  # it would change other hostnames, whose ownership was not proven here
            out.append({"key": m.key, "header": m.header, "value": m.value, "setting": m.setting, "state": state, "now": seen["headers"].get(m.header)})
        return out

    # ---------- apply ----------
    def apply(self, org: str, host: str, keys: list[str], user: str, name: str) -> dict:
        self.owned(org, host)
        conn = self.need(org, host)
        with self.lock(org, host):
            before = self.look(host)
            if not before["ok"]:
                raise EdgeError("site_down", "The site does not answer now, so a change could not be checked. Nothing was changed.")
            states = {m["key"]: m["state"] for m in self.measures(org, host, before)}
            if bad := [k for k in keys if states.get(k) != "possible"]:
                raise EdgeError("not_possible", f"Cannot be applied now: {', '.join(bad)}.")
            cid, picked = uuid.uuid4().hex, [MEASURES[k] for k in keys]
            undo: dict = {"ref": f"ironeye_{cid[:16]}", "rule": None, "settings": {}}
            self._write("INSERT INTO edge_changes (id,org_id,hostname,zone_id,measures_json,undo_json,status,before_json,by_user,by_name,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (cid, org, host, conn.zone_id, json.dumps(keys), json.dumps(undo), "applying", json.dumps(before), user, name, time.time()))

            def keep() -> None:
                self._write("UPDATE edge_changes SET undo_json=? WHERE id=?", (json.dumps(undo), cid))

            try:
                for m in picked:  # written down before the change is sent, so it can be undone whatever happens next
                    if m.setting:
                        undo["settings"][m.setting] = conn.api.setting(conn.zone_id, m.setting)
                keep()
                if heads := {m.header: {"operation": "set", "value": m.value} for m in picked if m.header}:
                    undo["rule"] = conn.api.add_rule(conn.zone_id, {
                        "ref": undo["ref"], "description": f"{BRAND}: approved protection {cid[:8]}", "enabled": True,
                        "expression": f'(http.host eq "{host}")', "action": "rewrite", "action_parameters": {"headers": heads}})
                    keep()
                for m in picked:
                    if m.setting and conn.api.setting(conn.zone_id, m.setting, m.value) != m.value:
                        raise EdgeError("provider_error", "Cloudflare did not take the new setting.", 502)
                after, why = self.confirm(conn, host, before, picked)
            except EdgeError as exc:
                after, why = None, str(exc)
            except Exception:
                log.exception("applying a protection failed")
                after, why = None, "internal error"
            if why is None:
                self._write("UPDATE edge_changes SET status='active', after_json=? WHERE id=?", (json.dumps(after), cid))
            else:
                self.undo(conn, cid, undo, why, after)
            return self.change(org, cid)

    def confirm(self, conn: Connection, host: str, before: dict, picked: list[Measure]) -> tuple[dict, str | None]:
        """Reads the site from outside until the protection is seen. Returns what was seen and why it is not good, if it is not."""
        shield = any(m.key == "attack_mode" for m in picked)  # visitors get a check page first, so another status is expected
        end = time.monotonic() + self.wait_s
        while True:
            after = self.look(host)
            missing = [m.header for m in picked if m.header and after["headers"].get(m.header) != m.value]
            if not shield and (not after["ok"] or after["status"] != before["status"]):
                time.sleep(min(1.0, self.wait_s / 4))
                again = self.look(host)  # one bad answer can be chance
                if not again["ok"] or again["status"] != before["status"]:
                    return again, f"the site answered {again['status'] or again['error']} instead of {before['status']}"
                continue
            if not missing:
                return after, None
            if time.monotonic() > end:
                return after, f"not visible from outside: {', '.join(missing)}. Does this hostname really go through Cloudflare?"
            time.sleep(min(2.0, self.wait_s / 4))

    # ---------- undo ----------
    def undo(self, conn: Connection, cid: str, undo: dict, reason: str, after: dict | None) -> None:
        try:
            for name, value in undo["settings"].items():
                conn.api.setting(conn.zone_id, name, value)
            if where := undo["rule"] or conn.api.find_rule(conn.zone_id, undo["ref"]):
                conn.api.remove_rule(conn.zone_id, where)
        except EdgeError as exc:
            self._write("UPDATE edge_changes SET status='failed', reason=?, after_json=? WHERE id=?",
                        (f"{reason}; taking it back also failed: {exc}", json.dumps(after), cid))
            return
        self._write("UPDATE edge_changes SET status='rolled_back', reason=?, after_json=?, ended_at=? WHERE id=?", (reason, json.dumps(after), time.time(), cid))

    def rollback(self, org: str, cid: str, name: str) -> dict:
        ch = self.change(org, cid)
        if ch is None:
            raise EdgeError("not_found", "Change not found.", 404)
        host = ch["hostname"]
        self.owned(org, host)
        conn = self.need(org, host)
        with self.lock(org, host):
            ch = self.change(org, cid)
            if ch["status"] not in ("active", "failed"):
                raise EdgeError("already_undone", "This change is not active.")
            if conn.zone_id != ch["zone_id"]:
                raise EdgeError("other_zone", "The connected Cloudflare zone is not the one that was changed.")
            for setting in ch["undo"]["settings"]:
                now = conn.api.setting(conn.zone_id, setting)
                ours = next(m.value for m in MEASURES.values() if m.setting == setting)
                if now != ours:  # changed by someone after us: theirs stays
                    ch["undo"]["settings"] = {k: v for k, v in ch["undo"]["settings"].items() if k != setting}
            self.undo(conn, cid, ch["undo"], f"by {name}", self.look(host))
            return self.change(org, cid)


# ---------- routes ----------
class ConnectBody(BaseModel):
    token: str = Field(min_length=20, max_length=200, pattern=r"^[A-Za-z0-9_\-]+$")


class ApplyBody(BaseModel):
    measures: list[str] = Field(min_length=1, max_length=len(MEASURES))
    approved: bool = False


def register_edge_routes(app: FastAPI, db, settings: Settings, current: Callable, verified_admin: Callable) -> Edge:
    edge = Edge(db, settings)

    def wrap(fn: Callable):
        try:
            return fn()
        except EdgeError as exc:
            raise HTTPException(exc.status, {"code": exc.code, "message": str(exc)}) from None

    def public(c: dict) -> dict:
        return {k: c[k] for k in ("id", "hostname", "measures", "status", "reason", "before", "after", "by_name", "created_at", "ended_at")}

    def view(org: str, host: str) -> dict:
        edge.owned(org, host)
        seen, conn = edge.look(host), edge.connection(org, host)
        return {"hostname": host, "seen": seen, "connected": bool(conn), "zone": conn.zone if conn else None, "until": conn.until if conn else None,
                "measures": edge.measures(org, host, seen), "changes": [public(c) for c in edge.changes(org, host)]}

    @app.get("/api/edge/{host}")
    def edge_view(host: str, p=Depends(current)):
        return wrap(lambda: view(p.org_id, canonical_host(host)))

    @app.post("/api/edge/{host}/connect")
    def edge_connect(host: str, body: ConnectBody, p=Depends(verified_admin)):
        host = canonical_host(host)
        wrap(lambda: edge.connect(p.org_id, host, body.token))
        audit.log_event("edge.connected", org_id=p.org_id, user_id=p.user_id, resource_type="domain", resource_id=host)
        return wrap(lambda: view(p.org_id, host))

    @app.delete("/api/edge/{host}/connect")
    def edge_disconnect(host: str, p=Depends(verified_admin)):
        host = canonical_host(host)
        edge.disconnect(p.org_id, host)
        audit.log_event("edge.disconnected", org_id=p.org_id, user_id=p.user_id, resource_type="domain", resource_id=host)
        return wrap(lambda: view(p.org_id, host))

    @app.post("/api/edge/{host}/apply")
    def edge_apply(host: str, body: ApplyBody, p=Depends(verified_admin)):
        host, keys = canonical_host(host), list(dict.fromkeys(body.measures))
        if not body.approved:
            raise HTTPException(422, {"code": "approval_needed", "message": "A person has to approve the exact change."})
        ch = wrap(lambda: edge.apply(p.org_id, host, keys, p.user_id, p.display_name or p.email))
        audit.log_event("edge.applied", org_id=p.org_id, user_id=p.user_id, resource_type="domain", resource_id=host,
                        detail=f"{','.join(keys)}: {ch['status']}")
        return wrap(lambda: view(p.org_id, host)) | {"change": public(ch)}

    @app.post("/api/edge/changes/{cid}/rollback")
    def edge_rollback(cid: str, p=Depends(verified_admin)):
        ch = wrap(lambda: edge.rollback(p.org_id, cid, p.display_name or p.email))
        audit.log_event("edge.rolled_back", org_id=p.org_id, user_id=p.user_id, resource_type="domain", resource_id=ch["hostname"],
                        detail=f"{','.join(ch['measures'])}: {ch['status']}")
        return wrap(lambda: view(p.org_id, ch["hostname"])) | {"change": public(ch)}

    return edge
