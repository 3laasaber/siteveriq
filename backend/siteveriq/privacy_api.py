"""Public price list, organization data export, and account deletion.

Deletion removes the account and every organization of which it is the only member, with runs, pictures, domains
and monitors. Payment records stay for accounting; they hold ids and amounts, no name, email or card data.
"""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import billing as bl
from .auth import LoginThrottle, verify_password
from .config import Settings

PUBLIC_PLAN = ("code", "kind", "price_cents", "period_days", "max_steps", "max_seconds", "agent_max_steps", "agent_max_seconds", "monitoring_domains",
               "ai_budget_usd")
# Tables removed with an organization, children first. `payments` is kept on purpose (accounting).
ORG_TABLES = ("recommendation_events", "recommendations", "monitor_alerts", "monitor_checks", "monitors", "domains",
              "invitations", "run_charges", "credits", "subscriptions", "sessions", "memberships", "agent_memory", "finding_marks", "report_shares", "devices", "device_codes", "edge_changes", "load_tests",
              "assessments", "site_sources", "connectors", "connector_codes")
RUN_TABLES = ("events", "findings", "steps")


class DeleteAccount(BaseModel):
    password: str = Field(max_length=1024)


@dataclass
class PrivacyDeps:
    db: object
    settings: Settings
    current: Callable
    owner: Callable
    rates: bl.CostRates


def export_org(db, org_id: str) -> dict:
    """Everything the organization stored, without password hashes, tokens or proofs."""
    def rows(sql: str) -> list[dict]:
        out = []
        for r in db._exec(sql, (org_id,)):
            row = dict(r)
            for key in [k for k in row if k.endswith("_json")]:
                row[key[:-5]] = json.loads(row.pop(key) or "null")
            out.append(row)
        return out

    runs = db._exec("SELECT id FROM runs WHERE org_id=? ORDER BY created_at", (org_id,)).fetchall()
    return {
        "schema": "siteveriq.export.v1", "exported_at": time.time(), "organization": db.get_org(org_id),
        "members": db.members(org_id),
        "invitations": rows("SELECT email,role,created_at,expires_at,accepted_at,revoked_at FROM invitations WHERE org_id=?"),
        "domains": rows("SELECT hostname,status,method,created_at,verified_at,proof_expires_at FROM domains WHERE org_id=?"),
        "runs": [db.get_run(r["id"]) | {"steps": db.steps(r["id"]), "findings": db.findings(r["id"])} for r in runs],
        "devices": rows("SELECT name,created_at,last_seen_at,revoked_at,version FROM devices WHERE org_id=?"),
        "report_links": rows("SELECT run_id,lang,created_at,expires_at,opened,last_opened_at FROM report_shares WHERE org_id=?"),
        "connected_numbers": rows("SELECT hostname,kind,data_json,updated_at FROM site_sources WHERE org_id=?"),
        "connectors": rows("SELECT id,host,created_at,seen_at,revoked_at,version,report_json,settings_json FROM connectors WHERE org_id=?"),
        "connector_events": rows("SELECT connector_id,n,at,kind,key,detail_json FROM connector_events WHERE connector_id IN (SELECT id FROM connectors WHERE org_id=?)"),
        "connector_changes": rows("SELECT id,connector_id,measure,approved_at,withdrawn_at,phase,why,at FROM connector_changes WHERE connector_id IN (SELECT id FROM connectors WHERE org_id=?)"),
        "finding_marks": rows("SELECT origin,fingerprint,note,at FROM finding_marks WHERE org_id=?"),
        "monitors": rows("SELECT * FROM monitors WHERE org_id=?"),
        "monitor_checks": rows("SELECT * FROM monitor_checks WHERE org_id=?"),
        "monitor_alerts": rows("SELECT * FROM monitor_alerts WHERE org_id=?"),
        "recommendations": rows("SELECT * FROM recommendations WHERE org_id=?"),
        "recommendation_events": rows("SELECT * FROM recommendation_events WHERE org_id=?"),
        "payments": db.list_payments(org_id),
    }


def delete_account(db, data_dir: Path, user_id: str) -> int:
    """Delete the user and their single-member organizations; returns how many organizations went with them."""
    with db.transaction():
        user = db.get_user(user_id)
        alone = []
        for m in db.memberships_of(user_id):
            org_id = m["org_id"]
            if len(db.members(org_id)) == 1:
                if db.count_active(org_id):
                    raise HTTPException(409, "A scan is still running. Cancel it or wait for it to finish, then try again.")
                alone.append(org_id)
            elif m["role"] == "owner" and db.count_owners(org_id) <= 1:
                raise HTTPException(409, "You are the only owner of an organization with other members. "
                                         "Make someone else owner first.")
        run_ids, logos = [], []
        for org_id in alone:
            logos.append((db.get_org(org_id) or {}).get("logo_file"))
            run_ids += [r["id"] for r in db._exec("SELECT id FROM runs WHERE org_id=?", (org_id,))]
            for table in RUN_TABLES:
                db._exec(f"DELETE FROM {table} WHERE run_id IN (SELECT id FROM runs WHERE org_id=?)", (org_id,))
            db._exec("DELETE FROM runs WHERE org_id=?", (org_id,))
            for table in ("connector_events", "connector_changes"):
                db._exec(f"DELETE FROM {table} WHERE connector_id IN (SELECT id FROM connectors WHERE org_id=?)", (org_id,))
            for table in ORG_TABLES:
                db._exec(f"DELETE FROM {table} WHERE org_id=?", (org_id,))
            db._exec("DELETE FROM orgs WHERE id=?", (org_id,))
        # Traces in organizations that live on: the history stays, the name does not.
        db._exec("UPDATE recommendation_events SET actor_name=NULL WHERE actor_user_id=?", (user_id,))
        db._exec("DELETE FROM invitations WHERE email=?", (user["email"],))
        db._exec("DELETE FROM outbox WHERE lower(to_addr)=?", (user["email"].lower(),))
        for table in ("email_tokens", "user_prefs", "sessions", "memberships"):
            db._exec(f"DELETE FROM {table} WHERE user_id=?", (user_id,))
        db._exec("DELETE FROM users WHERE id=?", (user_id,))
    # Files go after the commit: a failed transaction must not leave runs without their pictures.
    for run_id in run_ids:
        shutil.rmtree(data_dir / "artifacts" / run_id, ignore_errors=True)
    for name in filter(None, logos):
        (data_dir / "logos" / Path(name).name).unlink(missing_ok=True)
    return len(alone)


def register_privacy_routes(app: FastAPI, d: PrivacyDeps) -> None:
    throttle = LoginThrottle()

    @app.get("/api/public/plans")
    def plans():
        out = []
        for item in bl.CATALOGUE.values():
            row = {k: getattr(item, k) for k in PUBLIC_PLAN} | {"runs": item.runs}
            if item.kind == "trial":
                row |= {"runs": d.rates.trial_runs, "period_days": d.rates.trial_days}
            out.append(row)
        return {"plans": out, "currency": "usd", "test_mode": True}

    @app.get("/api/org/export")
    def export(p=Depends(d.owner)):
        return JSONResponse(export_org(d.db, p.org_id), headers={
            "Content-Disposition": 'attachment; filename="organization-data.json"', "Cache-Control": "no-store"})

    @app.post("/api/me/delete")
    def delete_me(body: DeleteAccount, request: Request, response: Response, p=Depends(d.current)):
        if throttle.blocked(p.user_id):
            raise HTTPException(429, "Too many attempts. Wait 15 minutes and try again.")
        row = d.db.user_by_email(p.email)
        if not row or not verify_password(body.password, row["password_hash"]):
            throttle.failure(p.user_id)
            raise HTTPException(403, "The password is incorrect.")
        n = delete_account(d.db, d.settings.data_dir, p.user_id)
        for name in request.cookies:
            response.delete_cookie(name, path="/")
        return {"deleted": True, "organizations": n}
