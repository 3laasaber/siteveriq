"""Links to one report for people without an account.

Only an administrator makes one. The link holds a secret that is shown once and stored as a hash. It opens the finished report of
one scan in one language and nothing else, stops by itself on a set day, and can be stopped at any time.
"""
from __future__ import annotations

import re
import time
import uuid
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .auth import new_session_token, token_hash
from .db import TERMINAL
from .rate_limit import RateLimiter

MAX_ACTIVE = 20  # for one report
TOKEN = re.compile(r"[A-Za-z0-9_-]{20,128}")
GONE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="robots" content="noindex">
<title>Report not available</title><style>body{font:18px/1.6 system-ui,sans-serif;max-width:34em;margin:15vh auto;padding:0 20px;color:#261107;background:#fff3df}h1{font-size:1.5rem}</style>
<h1>This report link does not work any more</h1><p>It has expired or was stopped. Ask the person who sent it for a new one.</p>
<div lang="ar" dir="rtl"><h1>رابط التقرير لم يعد يعمل</h1><p>انتهت مدته أو أُوقف. اطلب رابطًا جديدًا ممن أرسله إليك.</p></div></html>"""


class ShareRequest(BaseModel):
    days: int = Field(default=14, ge=1, le=90)
    lang: Literal["en", "ar"] = "en"


def register(app: FastAPI, *, db, verified_admin, current, run_for, report, audit, client_ip) -> None:
    asked = RateLimiter(30, 300)  # by address: each opening puts a whole report together

    def shown(row) -> dict:
        return {"id": row["id"], "lang": row["lang"], "created_at": row["created_at"], "expires_at": row["expires_at"],
                "opened": row["opened"], "last_opened_at": row["last_opened_at"]}

    def active(org_id: str, run_id: str) -> list[dict]:
        return [shown(r) for r in db._exec("SELECT * FROM report_shares WHERE org_id=? AND run_id=? AND expires_at>? ORDER BY created_at DESC",
                                           (org_id, run_id, time.time())).fetchall()]

    @app.get("/api/runs/{run_id}/shares")
    def list_shares(run_id: str, p=Depends(current)):
        run_for(run_id, p)
        return {"shares": active(p.org_id, run_id)}

    @app.post("/api/runs/{run_id}/shares", status_code=201)
    def make_share(run_id: str, req: ShareRequest = ShareRequest(), p=Depends(verified_admin)):
        if run_for(run_id, p)["status"] not in TERMINAL:
            raise HTTPException(409, "The report is ready when the scan ends.")
        if len(active(p.org_id, run_id)) >= MAX_ACTIVE:
            raise HTTPException(409, {"code": "share_limit", "message": "This report has too many links. Stop one first."})
        token, digest = new_session_token()
        sid, now = uuid.uuid4().hex, time.time()
        db._exec("INSERT INTO report_shares (id,org_id,run_id,token_hash,lang,created_by,created_at,expires_at) VALUES (?,?,?,?,?,?,?,?)",
                 (sid, p.org_id, run_id, digest, req.lang, p.user_id, now, now + req.days * 86400))
        audit.log_event("report.shared", org_id=p.org_id, user_id=p.user_id, resource_type="run", resource_id=run_id, detail=f"{req.days} days")
        return {"share": next(s for s in active(p.org_id, run_id) if s["id"] == sid), "path": f"/api/shared/{token}"}

    @app.delete("/api/runs/{run_id}/shares/{share_id}")
    def stop_share(run_id: str, share_id: str, p=Depends(verified_admin)):
        run_for(run_id, p)
        if not db._exec("DELETE FROM report_shares WHERE id=? AND run_id=? AND org_id=?", (share_id, run_id, p.org_id)).rowcount:
            raise HTTPException(404, "Link not found.")
        audit.log_event("report.share_stopped", org_id=p.org_id, user_id=p.user_id, resource_type="run", resource_id=run_id)
        return {"ok": True}

    @app.get("/api/shared/{token}")
    def open_share(token: str, request: Request):
        """For anybody who has the link. Wrong, expired and stopped links look the same."""
        ok, info = asked.check(client_ip(request))
        if not ok:
            raise HTTPException(429, "Too many requests. Try again later.", headers={"Retry-After": str(info["retry_after"])})
        head = {"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "private, no-store",
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; "
                                           "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}
        row = db._exec("SELECT * FROM report_shares WHERE token_hash=? AND expires_at>?", (token_hash(token), time.time())).fetchone() if TOKEN.fullmatch(token) else None
        run = db.get_run_for_org(row["run_id"], row["org_id"]) if row else None
        if not run or run["status"] not in TERMINAL:
            return HTMLResponse(GONE, 404, headers=head)
        doc = report(run, row["org_id"], row["lang"])
        db._exec("UPDATE report_shares SET opened=opened+1, last_opened_at=? WHERE id=?", (time.time(), row["id"]))
        return HTMLResponse(doc, headers=head)
