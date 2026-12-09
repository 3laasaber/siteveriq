"""HTTP API for SiteVeriq runs."""

from __future__ import annotations

import hashlib
import hmac
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import __version__
from .budget import BudgetError, BudgetLimits
from .config import Settings, load_settings
from .db import TERMINAL, Database
from .orchestrator import RunContext
from .scope import ScopeError, validate_target

ARTIFACT_NAME = re.compile(r"^step-\d{3}\.jpg$")
RUN_ID = re.compile(r"^[0-9a-f]{32}$")


class RunRequest(BaseModel):
    target_url: str = Field(max_length=2048)
    planner: Literal["heuristic", "ai"] = "heuristic"
    max_steps: int = 20
    max_seconds: int = 180
    max_ai_cost_usd: float = 0.0
    authorization_confirmed: bool = Field(
        description="Caller confirms they own or are authorized to test the target."
    )


class Runner:
    def __init__(self, settings: Settings, db: Database, ai_client=None):
        self.settings = settings
        self.db = db
        self.ai_client = ai_client
        self.pool = ThreadPoolExecutor(max_workers=settings.max_concurrent_runs, thread_name_prefix="run")
        self.active: dict[str, RunContext] = {}
        self.lock = threading.Lock()

    def submit(self, ctx: RunContext) -> None:
        with self.lock:
            self.active[ctx.run_id] = ctx

        def job():
            try:
                if self.db.cancel_requested(ctx.run_id):
                    self.db.update_run(ctx.run_id, status="cancelled", stop_reason="cancelled")
                    return
                ctx.run()
            finally:
                with self.lock:
                    self.active.pop(ctx.run_id, None)

        self.pool.submit(job)

    def cancel(self, run_id: str) -> bool:
        ok = self.db.request_cancel(run_id)
        with self.lock:
            ctx = self.active.get(run_id)
        if ok and ctx is not None:
            ctx.kill_worker()  # stop immediately, even mid-command
        return ok


def create_app(settings: Settings | None = None, ai_client=None) -> FastAPI:
    settings = settings or load_settings()
    db = Database(settings.data_dir / "siteveriq.sqlite3")
    runner = Runner(settings, db, ai_client=ai_client)
    app = FastAPI(title="SiteVeriq API", version=__version__)
    app.state.settings, app.state.db, app.state.runner = settings, db, runner

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = resp.headers.get("Cache-Control", "no-store")
        resp.headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; frame-ancestors 'none'"
        return resp

    def auth(request: Request) -> None:
        if not settings.api_token:
            return
        header = request.headers.get("authorization", "")
        supplied = header[7:] if header.lower().startswith("bearer ") else ""
        if not hmac.compare_digest(supplied.encode(), settings.api_token.encode()):
            raise HTTPException(401, "Missing or invalid API token.")

    def get_run_or_404(run_id: str) -> dict:
        if not RUN_ID.match(run_id):
            raise HTTPException(404, "Run not found.")
        run = db.get_run(run_id)
        if not run:
            raise HTTPException(404, "Run not found.")
        return run

    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__}

    @app.get("/api/config", dependencies=[Depends(auth)])
    def config():
        ai = settings.ai
        return {
            "ai": {"provider": ai.provider, "model": ai.model, "configured": ai.configured, "missing": ai.missing,
                   "price_in_per_mtok": ai.price_in_per_mtok, "price_out_per_mtok": ai.price_out_per_mtok},
            "limits": {"max_steps": settings.max_steps_cap, "max_seconds": settings.max_seconds_cap,
                       "max_ai_cost_usd": settings.max_ai_cost_cap_usd,
                       "max_concurrent_runs": settings.max_concurrent_runs},
            "allowed_private_targets": settings.allowed_private_targets,
            "auth_required": bool(settings.api_token),
        }

    @app.post("/api/runs", status_code=201, dependencies=[Depends(auth)])
    def create_run(req: RunRequest):
        if not req.authorization_confirmed:
            raise HTTPException(400, "You must confirm you own or are authorized to test this website.")
        if req.planner == "ai" and not settings.ai.configured:
            raise HTTPException(409, {"message": "AI planner is not configured.", "missing": settings.ai.missing})
        try:
            limits = BudgetLimits.validated(req.max_steps, req.max_seconds, req.max_ai_cost_usd, settings)
            target = validate_target(req.target_url, settings)
        except (BudgetError, ScopeError) as exc:
            raise HTTPException(400, str(exc)) from exc
        if req.planner == "ai" and limits.max_ai_cost_usd <= 0:
            raise HTTPException(400, "AI planner needs max_ai_cost_usd > 0.")
        if db.count_active() >= settings.max_concurrent_runs + settings.max_queued_runs:
            raise HTTPException(429, "Too many active runs. Try again later.")
        run_id = db.create_run(target_url=target.url, origin=target.origin, planner=req.planner, limits=limits)
        db.add_event(run_id, "info", "Run accepted", {
            "origin": target.origin, "resolved": list(target.addresses), "approved_local_fixture": target.private_allowed,
        })
        runner.submit(RunContext(run_id, target, limits, req.planner, settings, db, ai_client=runner.ai_client))
        return db.get_run(run_id)

    @app.get("/api/overview", dependencies=[Depends(auth)])
    def overview():
        return db.overview()

    @app.get("/api/runs", dependencies=[Depends(auth)])
    def list_runs():
        return {"runs": db.list_runs()}

    @app.get("/api/runs/{run_id}", dependencies=[Depends(auth)])
    def get_run(run_id: str):
        run = get_run_or_404(run_id)
        return {**run, "steps": db.steps(run_id), "findings": db.findings(run_id), "events": db.events(run_id)}

    @app.post("/api/runs/{run_id}/cancel", dependencies=[Depends(auth)])
    def cancel_run(run_id: str):
        run = get_run_or_404(run_id)
        if run["status"] in TERMINAL:
            raise HTTPException(409, f"Run already {run['status']}.")
        runner.cancel(run_id)
        return db.get_run(run_id)

    @app.get("/api/runs/{run_id}/report.json", dependencies=[Depends(auth)])
    def report(run_id: str):
        run = get_run_or_404(run_id)
        steps = db.steps(run_id)
        artifacts = []
        art_dir = settings.data_dir / "artifacts" / run_id
        for s in steps:
            if s.get("screenshot"):
                p = art_dir / s["screenshot"]
                actual = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
                artifacts.append({"name": s["screenshot"], "sha256_recorded": s["screenshot_sha256"],
                                  "sha256_current": actual, "intact": actual == s["screenshot_sha256"]})
        body = {
            "schema": "siteveriq.report.v1",
            "generator": f"siteveriq {__version__}",
            "run": run,
            "findings": db.findings(run_id),
            "steps": steps,
            "events": db.events(run_id),
            "artifacts": artifacts,
            "notes": [
                "Findings are derived deterministically from browser observations; each carries its evidence.",
                "Accessibility checks are an automated subset (WCAG 1.1.1, 1.3.1, 2.4.2, 3.1.1, 4.1.2), not a full audit.",
            ],
        }
        return JSONResponse(body, headers={"Content-Disposition": f'attachment; filename="siteveriq-{run_id}.json"'})

    @app.get("/api/runs/{run_id}/artifacts/{name}", dependencies=[Depends(auth)])
    def artifact(run_id: str, name: str):
        get_run_or_404(run_id)
        if not ARTIFACT_NAME.match(name):
            raise HTTPException(404, "Artifact not found.")
        base = (settings.data_dir / "artifacts" / run_id).resolve()
        path = (base / name).resolve()
        if path.parent != base or not path.is_file():
            raise HTTPException(404, "Artifact not found.")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    return app


def app_factory() -> FastAPI:  # uvicorn --factory siteveriq.api:app_factory
    return create_app()
