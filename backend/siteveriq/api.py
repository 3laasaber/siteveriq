"""HTTP API for SiteVeriq: accounts, tenant-scoped runs, evidence and reports."""

from __future__ import annotations

import hashlib
import json
import html
import logging
import ipaddress
import re
import shutil
import sqlite3
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field, SecretStr

from . import __version__, connector_api
from .agent.model import MODES, Hybrid, make_model, try_out
from .agent.runner import Account, AgentRun
from .auth import (
    AuthError,
    LoginThrottle,
    burn_password_check,
    check_password_policy,
    clean_name,
    hash_password,
    new_session_token,
    normalize_email,
    token_hash,
    verify_password,
)
from .budget import BudgetError, BudgetLimits
from .config import Settings, load_settings
from .db import TERMINAL, Database
from .not_run import checks_not_run, not_run_list
from .orchestrator import RunContext
from .privacy_api import PrivacyDeps, register_privacy_routes
from .prefs import DEFAULT_PREFS, PrefsError, validate_brand_accent, validate_prefs
from . import domains as dom
from . import areas, device_api, fix_prompt, images, live, recheck, shares, solutions, standing
from .device_api import RemoteRun
from .accounts_api import Deps, register_account_routes
from .billing import CostRates
from .billing_api import Billing, BillingDeps, register_billing_routes
from .assessment import register_assessment_routes
from .assistant_api import AssistantDeps, register_assistant_routes
from .ai_status import AIDeps, register_ai_routes
from .edge import register_edge_routes
from .sources import host_of as source_host, register as register_sources
from .load import register_load_routes
from .machine import Caretaker, Machine
from .monitoring_api import MonitoringDeps, MonitorScheduler, Monitoring, register_monitoring_routes
from .mailer import make_mailer
from .score import change, scored
from .redact import redacted
from .scope import ScopeError, is_public_address, same_origin, validate_target
from .showcase import register_showcase_routes
from .brand import BRAND

WEIGHT = ("critical", "high", "medium", "low", "info")
TELLS = ("functional", "security", "performance")  # at equal weight, what a customer runs into comes first

log = logging.getLogger(__name__)

ARTIFACT_NAME = re.compile(r"^(step|focus|mobile)-\d{3}\.jpg$")
RUN_ID = re.compile(r"^[0-9a-f]{32}$")
OBJ_ID = RUN_ID
SESSION_COOKIE = "sv_session"
CSRF_HEADER, CSRF_VALUE = "x-requested-with", "siteveriq"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
# Requests that follow a running scan: what the pages poll, screenshots, long-lived streams, and stopping the scan.
# They have their own, larger allowance, so watching a scan does not use up the normal one, nor the reverse.
PROGRESS = re.compile(r"GET /api/(runs|overview|demo)"
                      r"|GET /api/runs/[0-9a-f]{32}(/live|/recording|/clip/[^/]+|/rechecks|/artifacts/[^/]+|/compare/[0-9a-f]{32})?"
                      r"|POST /api/runs/[0-9a-f]{32}/(cancel|control|input|guide)")


class TestAccount(BaseModel):
    """A test account of the site under test. Kept in memory for one run: never stored, logged or sent to a model."""
    role: str = Field(min_length=1, max_length=40)
    username: str = Field(min_length=1, max_length=200)
    password: SecretStr = Field(max_length=200)
    login_url: str = Field(default="", max_length=2048)


class RunRequest(BaseModel):
    target_url: str = Field(max_length=2048)
    planner: Literal["heuristic", "ai", "agent"] = "heuristic"
    mode: Literal["local", "cloud", "hybrid", "none"] | None = None  # which AI leads an autonomous scan; without it, the server's first choice
    device: str | None = Field(default=None, max_length=40)  # one of the organization's own computers runs it (device_api.py)
    lang: Literal["en", "ar"] = "en"
    goal: str = Field(default="", max_length=300)
    accounts: list[TestAccount] = Field(default=[], max_length=4)
    max_steps: int = 20
    max_seconds: int = 180
    max_ai_cost_usd: float = 0.0
    read_only: bool = False  # only look, even on a local copy that allows changes; a live site is always only read
    authorization_confirmed: bool = Field(
        description="Caller confirms they own or are authorized to test the target."
    )


class ModelCheckRequest(BaseModel):
    mode: Literal["local", "cloud", "hybrid"]


class ScheduleRequest(BaseModel):
    domain: str = Field(min_length=3, max_length=2048)  # a host name or a full address
    cron_expr: Literal["every 1h", "every 6h", "every 12h", "every 24h", "every 7d"] = "every 24h"
    authorization_confirmed: bool = False


class MarkRequest(BaseModel):
    false_positive: bool
    note: str = Field(default="", max_length=300)


class DemoShopRequest(BaseModel):
    fixed: bool


class RegisterRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)
    display_name: str = Field(max_length=80)
    org_name: str = Field(max_length=80)


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class OrgUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    brand_accent: str | None = Field(default=None, max_length=7)
    clear_brand_accent: bool = False
    report_footer: str | None = Field(default=None, max_length=200)
    white_label: bool | None = None


class DomainRequest(BaseModel):
    domain: str = Field(max_length=300)


class VerifyRequest(BaseModel):
    method: Literal["dns", "http"]


DOMAIN_CHECK_INTERVAL_S = 10.0


@dataclass(frozen=True)
class Principal:
    user_id: str
    org_id: str
    role: str
    email: str
    display_name: str
    org_name: str
    email_verified: bool = True
    session_hash: str = field(default="", repr=False)

    @property
    def is_admin(self) -> bool:
        return self.role in ("owner", "admin")


class Runner:
    MAX_RETRIES = 2
    RETRY_DELAY_S = 5.0

    MEMORY_WAIT_S = 900.0

    def __init__(self, settings: Settings, db: Database, ai_client=None):
        self.settings = settings
        self.machine = Machine(settings.data_dir, settings.memory_per_scan_mb, settings.min_disk_mb)
        self.db = db
        self.ai_client = ai_client
        self.pool = ThreadPoolExecutor(max_workers=settings.max_concurrent_runs, thread_name_prefix="run")
        self.active: dict[str, RunContext] = {}
        self.lock = threading.Lock()
        self.on_finish = None  # called with the run id after every run (billing refunds)

    def submit(self, ctx: RunContext) -> None:
        with self.lock:
            self.active[ctx.run_id] = ctx

        def job():
            try:
                if self.db.cancel_requested(ctx.run_id):
                    self.db.update_run(ctx.run_id, status="cancelled", stop_reason="cancelled")
                    return
                if not self.wait_for_memory(ctx):
                    return
                reason = ctx.authorize() if ctx.authorize else None
                if reason:
                    self.db.add_event(ctx.run_id, "warning", "Run not started: ownership is no longer verified.",
                                      {"reason": reason})
                    self.db.update_run(ctx.run_id, status="cancelled", stop_reason="authorization_revoked",
                                       finished_at=time.time())
                    return
                self._run_with_retry(ctx)
            finally:
                with self.lock:
                    self.active.pop(ctx.run_id, None)
                self._on_complete(ctx)

        self.pool.submit(job)

    def wait_for_memory(self, ctx: RunContext) -> bool:
        """A browser is started only when the machine has room for it; until then the scan stays in the queue."""
        end, said = time.time() + self.MEMORY_WAIT_S, False
        while not self.machine.admit():
            if self.db.cancel_requested(ctx.run_id):
                self.db.update_run(ctx.run_id, status="cancelled", stop_reason="cancelled", finished_at=time.time())
                return False
            if time.time() > end:
                self.db.add_event(ctx.run_id, "error", "The server had no free memory for another browser. Please try again later.", {})
                self.db.update_run(ctx.run_id, status="failed", stop_reason="server_busy", error="server_busy", finished_at=time.time())
                return False
            if not said:
                said = True
                self.db.add_event(ctx.run_id, "info", "Waiting for free memory on the server.", {})
            time.sleep(2)
        return True

    def _run_with_retry(self, ctx: RunContext) -> None:
        from .worker_client import WorkerError
        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                ctx.run()
                return
            except WorkerError as exc:
                if attempt >= self.MAX_RETRIES:
                    raise
                ctx.event("warning", f"Worker failed (attempt {attempt}/{self.MAX_RETRIES}), retrying",
                          error=str(exc))
                time.sleep(self.RETRY_DELAY_S * attempt)

    def _on_complete(self, ctx: RunContext) -> None:
        if self.on_finish is not None:
            try:
                self.on_finish(ctx.run_id)
            except Exception:  # noqa: BLE001
                pass
        # Audit log
        try:
            from . import audit
            run = self.db.get_run(ctx.run_id)
            audit.log_event(audit.SCAN_COMPLETED, org_id=ctx.org_id,
                            resource_type="scan", resource_id=ctx.run_id,
                            detail=f"status={run.get('status', '?')}")
        except Exception:  # noqa: BLE001
            pass

    def revoke_unauthorized(self, org_id: str) -> list[str]:
        """Stop this organization's running runs whose target is no longer verified (e.g. domain removed)."""
        with self.lock:
            ctxs = [c for c in self.active.values() if c.org_id == org_id and c.authorize is not None]
        stopped = []
        for c in ctxs:
            reason = c.authorize()
            if reason:
                c.revoke(reason)
                stopped.append(c.run_id)
        return stopped

    def cancel(self, run_id: str) -> bool:
        ok = self.db.request_cancel(run_id)
        with self.lock:
            ctx = self.active.get(run_id)
        if ok and ctx is not None:
            ctx.kill_worker()  # stop immediately, even mid-command
        return ok

    def queue_status(self) -> dict:
        with self.lock:
            active = len(self.active)
        return {"active": active, "max_concurrent": self.settings.max_concurrent_runs}


def _client_ip(request: Request) -> str:
    """Peer address; behind the local Next.js proxy (loopback peer) use the first X-Forwarded-For hop."""
    peer = request.client.host if request.client else "unknown"
    try:
        loopback = ipaddress.ip_address(peer).is_loopback
    except ValueError:
        loopback = False
    if loopback:
        fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if fwd:
            return fwd
    return peer


def create_app(settings: Settings | None = None, ai_client=None) -> FastAPI:
    settings = settings or load_settings()
    db = Database(settings.data_dir / "siteveriq.sqlite3")
    runner = Runner(settings, db, ai_client=ai_client)
    checking = threading.Lock()  # one test of a model at a time
    mailer = make_mailer(settings.mail_backend, db)
    billing = Billing(db, settings, CostRates.from_env())

    def scan_finished(run_id: str) -> None:
        billing.after_run(run_id)
        mail_scheduled_result(run_id)

    def mail_scheduled_result(run_id: str) -> None:
        """Nobody is watching a scheduled scan, so owners and admins get its result by email."""
        from .assistant_api import previous_run
        from .comparison import compare_runs
        from .mailer import scan_mail
        run = db.get_run(run_id)
        if not run or run["status"] not in ("completed", "failed") or not scheduler_mod.started(run_id):
            return
        findings, old = db.findings(run_id), previous_run(db, run["org_id"], run)
        diff = compare_runs(db.findings(old["id"]), findings, change(db, old, run)) if old else {"new": [], "resolved": []}
        for to in db.alert_recipients(run["org_id"]):
            try:
                mailer.send(scan_mail(to, run, findings, diff["new"], diff["resolved"], bool(old),
                                      f"{settings.public_url}/runs/{run_id}", scored(db, run)["value"]))
            except Exception as exc:  # a mail problem never affects the scan
                log.warning("scheduled scan mail failed: %s", exc.__class__.__name__)

    runner.on_finish = scan_finished
    billing.recover_after_restart()
    throttle = LoginThrottle(max_failures=10)  # per email
    ip_throttle = LoginThrottle(max_failures=50)  # per client address (shared NATs need headroom)
    from .rate_limit import RateLimiter
    api_limiter = RateLimiter(settings.api_rate_per_minute, settings.api_rate_per_hour)
    progress_limiter = RateLimiter(settings.api_progress_per_minute, settings.api_progress_per_minute * 60)
    # Initialize Phase 4 modules
    from . import audit as audit_mod, scheduler as scheduler_mod
    audit_mod.init(db)
    scheduler_mod.init(db)
    app = FastAPI(title=f"{BRAND} API", version=__version__)
    app.state.settings, app.state.db, app.state.runner, app.state.throttle = settings, db, runner, (throttle, ip_throttle)
    # Verification checks are replaceable in tests (no real DNS in CI).
    app.state.check_dns, app.state.check_http = dom.check_dns, dom.check_http

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "X-Requested-With"],
    )

    @app.exception_handler(json.JSONDecodeError)
    async def invalid_json(request: Request, exc: json.JSONDecodeError):
        return JSONResponse({"detail": "The request body must be valid JSON."}, status_code=400)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # CSRF defence in depth (cookie is also SameSite=Lax): state-changing requests must carry a custom
        # header (cross-site pages cannot add it without a CORS preflight we refuse) and, when the browser
        # states an origin, it must be one we serve.
        # Provider webhooks are authenticated by their signature, not by cookies, so the CSRF checks do not apply.
        if (request.method in UNSAFE and request.url.path.startswith("/api/")
                and not request.url.path.startswith("/api/billing/webhook/")):
            origin = request.headers.get("origin")
            if request.headers.get(CSRF_HEADER, "").lower() != CSRF_VALUE:
                return JSONResponse({"detail": "Missing request header."}, status_code=403)
            if origin and origin not in settings.cors_origins:
                return JSONResponse({"detail": "Origin not allowed."}, status_code=403)
            if request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "Cross-site request refused."}, status_code=403)
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = resp.headers.get("Cache-Control", "no-store")
        resp.headers.setdefault("Content-Security-Policy", "default-src 'none'; img-src 'self'; frame-ancestors 'none'")
        return resp

    def signed_in(request: Request) -> Principal:
        token = request.cookies.get(SESSION_COOKIE)
        s = db.session(token_hash(token)) if token and len(token) <= 128 else None
        if not s:
            raise HTTPException(401, "Sign in required.")
        return Principal(s["user_id"], s["org_id"], s["role"], s["email"], s["display_name"], s["org_name"],
                         s["email_verified_at"] is not None, token_hash(token))

    def current(request: Request) -> Principal:
        """The signed-in caller. Every signed-in route depends on this, so the rate limit is enforced here only."""
        p = signed_in(request)
        progress = PROGRESS.fullmatch(f"{request.method} {request.url.path}")
        ok, info = (progress_limiter if progress else api_limiter).check(p.org_id)
        if not ok:
            raise HTTPException(429, f"Too many requests from your organization. Try again in {info['retry_after']} s.",
                                headers={"Retry-After": str(info["retry_after"])})
        request.state.rate_limit = info
        return p

    def optional_current(request: Request) -> Principal | None:
        try:
            return signed_in(request)
        except HTTPException:
            return None

    def verified(p: Principal = Depends(current)) -> Principal:
        if settings.require_verified_email and not p.email_verified:
            raise HTTPException(403, {"message": "Confirm your email address first. We sent you a link.",
                                      "code": "email_not_verified"})
        return p

    def verified_admin(p: Principal = Depends(verified)) -> Principal:
        return admin(p)

    def owner(p: Principal = Depends(current)) -> Principal:
        if p.role != "owner":
            raise HTTPException(403, "Only organization owners can do this.")
        return p

    def clear_session(request: Request) -> None:
        token = request.cookies.get(SESSION_COOKIE)
        if token and len(token) <= 128:
            db.delete_session(token_hash(token))

    def admin(p: Principal = Depends(current)) -> Principal:
        if not p.is_admin:
            raise HTTPException(403, "Only organization owners and admins can change this.")
        return p

    def run_for(run_id: str, p: Principal) -> dict:
        """The only way handlers reach a run: unknown and other-tenant runs are indistinguishable (404)."""
        run = db.get_run_for_org(run_id, p.org_id) if RUN_ID.match(run_id) else None
        if not run or run["recheck_of"]:  # a second look has no report of its own: it is part of the run it belongs to
            raise HTTPException(404, "Run not found.")
        return run

    def set_session(resp: Response, user_id: str, org_id: str) -> None:
        token, digest = new_session_token()
        db.create_session(digest, user_id, org_id, settings.session_ttl_s)
        resp.set_cookie(SESSION_COOKIE, token, max_age=int(settings.session_ttl_s), httponly=True,
                        secure=settings.cookie_secure, samesite="lax", path="/")

    def me_for(user_id: str, org_id: str) -> dict:
        user = db.get_user(user_id) or {}
        m = db.membership(user_id, org_id) or {}
        return me_payload(Principal(user_id, org_id, m.get("role", "member"), user.get("email", ""),
                                    user.get("display_name", ""), "", user.get("email_verified_at") is not None))

    def is_operator(p: Principal) -> bool:
        return p.email_verified and p.email.lower() in settings.operators

    def me_payload(p: Principal) -> dict:
        org = db.get_org(p.org_id) or {}
        return {
            "user": {"email": p.email, "display_name": p.display_name, "email_verified": p.email_verified,
                     "operator": is_operator(p)},
            "orgs": [{"id": m["org_id"], "name": m["name"], "role": m["role"]} for m in db.memberships_of(p.user_id)],
            "org": {"id": p.org_id, "name": org.get("name", p.org_name), "role": p.role,
                    "brand_accent": org.get("brand_accent"), "report_footer": org.get("report_footer", ""),
                    "white_label": org.get("white_label", False),
                    "logo": (org.get("logo_sha256") or "")[:16] or None},
            "prefs": db.get_prefs(p.user_id),
        }

    register_account_routes(app, Deps(
        db=db, settings=settings, mailer=mailer, current=current, optional_current=optional_current, admin=admin,
        verified_admin=verified_admin, set_session=set_session, clear_session=clear_session, me_for=me_for,
        client_ip=_client_ip,
    ))

    register_billing_routes(app, BillingDeps(db=db, settings=settings, current=current, admin=admin,
                                             verified_admin=verified_admin, owner=owner), billing)
    app.state.billing = billing
    sources = register_sources(app, db, settings, current, verified_admin, _client_ip)
    monitoring = Monitoring(db, settings, billing, mailer)
    register_monitoring_routes(app, MonitoringDeps(db=db, settings=settings, current=current, admin=admin,
                                                   verified_admin=verified_admin), monitoring)
    app.state.monitoring = monitoring
    app.state.load = register_load_routes(app, db, settings, current, verified_admin)
    app.state.assessments = register_assessment_routes(app, db, settings, current, verified_admin)
    app.state.edge = register_edge_routes(app, db, settings, current, verified_admin)
    register_ai_routes(app, AIDeps(settings=settings, admin=admin, owner=owner, billing=billing))
    register_showcase_routes(app, db, settings, billing)
    register_assistant_routes(app, AssistantDeps(settings=settings, db=db, current=current, admin=admin, run_for=run_for))
    app.state.caretaker = Caretaker(runner.machine, db, settings.artifact_days)
    app.state.caretaker.start()

    @app.get("/api/machine")
    def machine_view(p: Principal = Depends(current)):
        """For the operators of this service only."""
        if not is_operator(p):
            raise HTTPException(404, "Not Found")
        seen = list(runner.machine.samples)
        return {"now": runner.machine.sample(), "history": seen[:: max(1, len(seen) // 120)], "scans": runner.queue_status() | {"queued_or_running": db.count_active()},
                "limits": {"memory_per_scan_mb": settings.memory_per_scan_mb, "min_disk_mb": settings.min_disk_mb, "artifact_days": settings.artifact_days}}

    if settings.monitor_scheduler:
        app.state.monitor_scheduler = MonitorScheduler(monitoring)
        app.state.monitor_scheduler.start()

    register_privacy_routes(app, PrivacyDeps(db=db, settings=settings, current=current, owner=owner,
                                             rates=billing.rates))

    # ---------- public ----------
    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__,
                "demo_inbox": settings.dev_outbox and settings.mail_backend == "outbox",
                "fixture_only": settings.fixture_only, "signup": settings.allow_signup,
                "ai": settings.ai.provider != "none", "showcase": settings.showcase, "local": settings.local}

    @app.get("/api/auth/session")
    def session_state(request: Request):
        """Like /api/auth/me, but a signed-out visitor gets 200 and `null` instead of a 401 (public pages)."""
        p = optional_current(request)
        return {"me": me_payload(p) if p else None}

    @app.get("/api/auth/options")
    def auth_options():
        return {"signup": settings.allow_signup}

    # ---------- accounts ----------
    @app.post("/api/auth/register", status_code=201)
    def register(req: RegisterRequest, response: Response):
        if not settings.allow_signup:
            raise HTTPException(403, "Sign-up is closed. Ask an organization owner for access.")
        try:
            email = normalize_email(req.email)
            check_password_policy(req.password)
            display = clean_name(req.display_name, "Name")
            org_name = clean_name(req.org_name, "Organization name")
        except AuthError as exc:
            raise HTTPException(400, str(exc)) from exc
        try:
            ids = db.create_account(email=email, password_hash=hash_password(req.password),
                                    display_name=display, org_name=org_name)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "An account with this email already exists. Sign in instead.") from exc
        set_session(response, ids["user_id"], ids["org_id"])
        try:
            app.state.send_verification(ids["user_id"], email)
        except HTTPException:
            pass  # the account exists; the user can ask for another email from the app
        return me_for(ids["user_id"], ids["org_id"])

    @app.post("/api/auth/login")
    def login(req: LoginRequest, request: Request, response: Response):
        try:
            email = normalize_email(req.email)
        except AuthError:
            email = (req.email or "").strip().lower()[:254]
        keys = (f"email:{email}", f"ip:{_client_ip(request)}")
        if throttle.blocked(keys[0]) or ip_throttle.blocked(keys[1]):
            raise HTTPException(429, "Too many sign-in attempts. Wait 15 minutes and try again.")
        user = db.user_by_email(email)
        if user is None:
            burn_password_check(req.password)
            ok = False
        else:
            ok = verify_password(req.password, user["password_hash"])
        membership = db.primary_membership(user["id"]) if ok and user else None
        if not ok or not membership:
            throttle.failure(keys[0])
            ip_throttle.failure(keys[1])
            if user and (m := db.primary_membership(user["id"])):
                audit_mod.log_event("user.login_failed", org_id=m["org_id"], user_id=user["id"], ip=_client_ip(request))
            raise HTTPException(401, "Email or password is incorrect.")
        throttle.success(keys[0])
        set_session(response, user["id"], membership["org_id"])
        audit_mod.log_event(audit_mod.USER_LOGIN, org_id=membership["org_id"], user_id=user["id"], ip=_client_ip(request))
        return me_for(user["id"], membership["org_id"])

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response):
        token = request.cookies.get(SESSION_COOKIE)
        if token and len(token) <= 128:
            db.delete_session(token_hash(token))
        response.delete_cookie(SESSION_COOKIE, path="/", secure=settings.cookie_secure, httponly=True,
                               samesite="lax")
        return {"ok": True}

    @app.get("/api/auth/me")
    def me(p: Principal = Depends(current)):
        return me_payload(p)

    @app.get("/api/me/prefs")
    def get_prefs(p: Principal = Depends(current)):
        return {"prefs": db.get_prefs(p.user_id) or DEFAULT_PREFS, "stored": db.get_prefs(p.user_id) is not None}

    @app.put("/api/me/prefs")
    def put_prefs(body: dict, p: Principal = Depends(current)):
        try:
            prefs = validate_prefs(body)
        except PrefsError as exc:
            raise HTTPException(400, str(exc)) from exc
        db.set_prefs(p.user_id, prefs)
        return {"prefs": prefs, "stored": True}

    @app.get("/api/org")
    def get_org(p: Principal = Depends(current)):
        return me_payload(p)["org"]

    @app.put("/api/org")
    def update_org(body: OrgUpdate, p: Principal = Depends(admin)):
        fields: dict = {}
        try:
            if body.name is not None:
                fields["name"] = clean_name(body.name, "Organization name")
            if body.clear_brand_accent:
                fields["brand_accent"] = None
            elif body.brand_accent is not None:
                fields["brand_accent"] = validate_brand_accent(body.brand_accent.lower())
            if body.report_footer is not None:
                footer = " ".join(body.report_footer.split())
                if any(ord(ch) < 32 for ch in footer):
                    raise AuthError("Report footer contains control characters.")
                fields["report_footer"] = footer
            if body.white_label is not None:
                fields["white_label"] = int(body.white_label)
        except (AuthError, PrefsError) as exc:
            raise HTTPException(400, str(exc)) from exc
        if fields:
            db.update_org(p.org_id, **fields)
        return me_payload(p)["org"]

    # ---------- organization logo ----------
    logo_dir = settings.data_dir / "logos"

    def logo_path(org: dict) -> Path | None:
        name = org.get("logo_file") or ""
        # Stored names are generated here from the org id and the sniffed type; re-checked before use.
        if not re.fullmatch(r"[0-9a-f]{32}\.(png|jpeg|webp)", name):
            return None
        path = logo_dir / name
        return path if path.is_file() else None

    @app.put("/api/org/logo")
    async def upload_logo(request: Request, p: Principal = Depends(admin)):
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > images.MAX_BYTES:
                raise HTTPException(413, f"The logo must be at most {images.MAX_BYTES // 1024} KB.")
        try:
            info = images.identify(bytes(data))
        except images.ImageError as exc:
            raise HTTPException(400, str(exc)) from exc
        logo_dir.mkdir(parents=True, exist_ok=True)
        org = db.get_org(p.org_id) or {}
        old = logo_path(org)
        name = f"{p.org_id}.{info.kind}"
        tmp = logo_dir / f".{name}.tmp"
        tmp.write_bytes(bytes(data))
        tmp.replace(logo_dir / name)
        if old and old.name != name:
            old.unlink(missing_ok=True)
        db.update_org(p.org_id, logo_file=name, logo_sha256=hashlib.sha256(bytes(data)).hexdigest())
        return me_payload(p)["org"] | {"logo_size": [info.width, info.height]}

    @app.get("/api/org/logo")
    def get_logo(p: Principal = Depends(current)):
        org = db.get_org(p.org_id) or {}
        path = logo_path(org)
        if not path:
            raise HTTPException(404, "No logo.")
        kind = path.suffix[1:]
        return FileResponse(path, media_type=f"image/{kind}", headers={
            "Cache-Control": "private, max-age=3600", "Content-Disposition": "inline",
            "Content-Security-Policy": "default-src 'none'; sandbox"})

    @app.delete("/api/org/logo")
    def delete_logo(p: Principal = Depends(admin)):
        org = db.get_org(p.org_id) or {}
        path = logo_path(org)
        if path:
            path.unlink(missing_ok=True)
        db.update_org(p.org_id, logo_file=None, logo_sha256=None)
        return me_payload(p)["org"]

    # ---------- runs (always scoped to the caller's organization) ----------
    # ---------- domains (ownership verification) ----------
    def domain_view(d: dict) -> dict:
        out = {k: d[k] for k in ("id", "hostname", "status", "method", "created_at", "verified_at",
                                 "last_checked_at", "last_result", "proof_expires_at")}
        if d["status"] == "verified" and (d["proof_expires_at"] or 0) <= time.time():
            out["status"] = "expired"  # the proof must be checked again before runs or monitors use it
        out["instructions"] = dom.instructions(d["hostname"], d["token"], settings)
        out["approved_local_fixture"] = dom.fixture_port(d["hostname"], settings) is not None
        return out

    def domain_for(domain_id: str, p: Principal) -> dict:
        d = db.get_domain(p.org_id, domain_id) if OBJ_ID.match(domain_id) else None
        if not d:
            raise HTTPException(404, "Domain not found.")
        return d

    @app.get("/api/domains")
    def list_domains(p: Principal = Depends(current)):
        return {"domains": [domain_view(d) for d in db.list_domains(p.org_id)],
                "required": settings.require_domain_verification}

    @app.post("/api/domains", status_code=201)
    def add_domain(req: DomainRequest, p: Principal = Depends(verified_admin)):
        try:
            host = dom.normalize_domain(req.domain, settings)
        except dom.DomainError as exc:
            raise HTTPException(400, str(exc)) from exc
        if len(db.list_domains(p.org_id)) >= 50:
            raise HTTPException(429, "Your organization has reached the domain limit.")
        try:
            d = db.add_domain(p.org_id, host, dom.new_token(), p.user_id)
        except ValueError as exc:
            raise HTTPException(409, f"{host} is already in your list.") from exc
        return domain_view(d)

    @app.post("/api/domains/{domain_id}/verify")
    def verify_domain(domain_id: str, req: VerifyRequest, p: Principal = Depends(verified_admin)):
        d = domain_for(domain_id, p)
        # Verified domains can be re-checked: a pass renews the proof, a failure revokes it.
        if d["last_checked_at"] and time.time() - d["last_checked_at"] < DOMAIN_CHECK_INTERVAL_S:
            raise HTTPException(429, "Please wait a few seconds before checking again.")
        if req.method == "dns" and settings.fixture_only:
            raise HTTPException(409, "DNS lookups are turned off in this preview. Use the HTTP file method.")
        if req.method == "dns":
            result = app.state.check_dns(d["hostname"], d["token"])
        else:
            result = app.state.check_http(d["hostname"], d["token"], settings)
        db.record_domain_check(p.org_id, domain_id, result.ok, req.method, result.detail, settings.domain_proof_ttl_s)
        if not result.ok:
            runner.revoke_unauthorized(p.org_id)
        audit_mod.log_event(audit_mod.DOMAIN_VERIFIED if result.ok else "domain.verification_failed", org_id=p.org_id,
                            user_id=p.user_id, resource_type="domain", resource_id=domain_id,
                            detail=f"{d['hostname']} ({req.method})")
        return domain_view(domain_for(domain_id, p))

    @app.delete("/api/domains/{domain_id}")
    def delete_domain(domain_id: str, p: Principal = Depends(admin)):
        d = domain_for(domain_id, p)
        db.delete_domain(p.org_id, domain_id)
        # Monitoring stops for hosts that no remaining verified domain covers.
        remaining = db.verified_hostnames(p.org_id)
        for m in db.monitors_for_domain(p.org_id, d["hostname"]):
            if not dom.covers(remaining, m["domain"]):
                db.delete_monitor(p.org_id, m["id"])
        stopped = runner.revoke_unauthorized(p.org_id)
        return {"deleted": True, "stopped_runs": stopped}

    @app.get("/api/config")
    def config(p: Principal = Depends(current)):
        ai, e = settings.ai, billing.entitlement(p.org_id)
        steps, seconds = billing.scan_limits(e)
        return {
            "ai": {"provider": ai.provider, "model": ai.model, "configured": ai.configured, "missing": ai.missing,
                   "price_in_per_mtok": ai.price_in_per_mtok, "price_out_per_mtok": ai.price_out_per_mtok},
            "limits": {"max_steps": steps, "max_seconds": seconds,
                       "max_ai_cost_usd": settings.max_ai_cost_cap_usd,
                       "max_concurrent_runs": settings.max_concurrent_runs,
                       "max_active_runs_per_org": settings.max_active_runs_per_org},
            "agent": {**agent_status(modes=True), "max_steps": e["agent_max_steps"], "max_seconds": e["agent_max_seconds"]},
            "allowed_private_targets": settings.allowed_private_targets,
            "dev_outbox": settings.dev_outbox and settings.mail_backend == "outbox",
        }

    def agent_status(mode: str | None = None, modes: bool = False) -> dict:
        """Whether an autonomous scan can run right now, and if not, why."""
        a, model = settings.agent, make_model(settings.agent, settings.ai, mode=mode)
        reason = "no_model" if model is None else model.problem()
        if reason is None and settings.local and model.provider == "ollama":  # a model that does not fit would slow the whole computer down
            reason = app.state.local_model.problem(model.name)["reason"]
        return {"available": reason is None, "provider": model.provider if model else a.provider, "model": model.name if model else None,
                "local": bool(model and model.local), "reason": reason, "max_seconds": a.max_seconds, "max_steps": a.max_steps,
                **({"modes": [{"id": m, **{k: got[k] for k in ("available", "model", "local", "reason")}} for m in MODES if (got := agent_status(m))["reason"] != "no_model"]} if modes else {})}

    @app.post("/api/agent/check")
    def check_model(req: ModelCheckRequest, p: Principal = Depends(verified_admin)):
        """Ask the model one small real question. Nothing else counts as proof that it works."""
        model = make_model(settings.agent, settings.ai, mode=req.mode)
        if model is None:
            raise HTTPException(409, {"code": "agent_unavailable", "reason": "no_model", "message": "This server has no model of that kind."})
        if not model.local and not is_operator(p):
            raise HTTPException(403, "Only the operator of this service can test a model that costs money.")
        if not checking.acquire(blocking=False):
            raise HTTPException(429, "Another test of a model is running.")
        try:
            return {"models": [try_out(m) for m in ((model.near, model.far) if isinstance(model, Hybrid) else (model,))]}
        finally:
            checking.release()

    def not_verified(host: str) -> dict:
        return {"message": f"Verify that your organization owns {host} before testing it (Settings → Domains).",
                "code": "domain_not_verified", "host": host}

    @app.post("/api/runs", status_code=201)
    def create_run(req: RunRequest, p: Principal = Depends(verified)):
        return start_run(req, p.org_id, p.user_id)

    def start_run(req: RunRequest, org_id: str, user_id: str, via: str = "manual", again: tuple[str, dict] | None = None) -> dict:
        """Every scan starts here, by hand or on a schedule, and passes the same ownership, scope and plan checks.

        `again`: (run, finding) to look at once more. It uses no run of the plan; `recheck_finding` limits how many there are."""
        if not req.authorization_confirmed:
            raise HTTPException(400, "You must confirm you own or are authorized to test this website.")
        if req.planner == "ai" and not settings.ai.configured:
            raise HTTPException(409, {"message": "AI planner is not configured.", "missing": settings.ai.missing})
        remote = device_for(req, org_id) if req.device else None
        agent = (remote["agent"] if remote else agent_status(req.mode)) if req.planner == "agent" else None
        if agent and not agent["available"]:
            raise HTTPException(409, {"message": "The AI model for autonomous scans is not available.", "code": "agent_unavailable",
                                      "reason": agent["reason"]})
        # Capacity first: cheap, and it avoids resolving targets for requests that cannot run.
        if db.count_active(org_id) >= settings.max_active_runs_per_org:
            raise HTTPException(429, "Your organization already has the maximum number of active runs.")
        if db.count_active() >= settings.max_concurrent_runs + settings.max_queued_runs:
            raise HTTPException(429, "Too many active runs. Try again later.")
        inside = remote and dom.address_of(req.target_url) in remote["info"]["allow"]  # a site of the customer's own network, opened there
        if runner.machine.disk_full():
            raise HTTPException(503, {"code": "disk_full", "message": "The server is out of storage. Please try again later."})
        # Ownership before any network work: an unverified hostname is never resolved or contacted.
        host = (urlsplit(req.target_url.strip()).hostname or "").rstrip(".").lower()
        if settings.fixture_only and dom.fixture_port(host, settings) is None:
            raise HTTPException(400, "This preview only reaches its built-in demo shop; other sites are not contacted.")
        if remote and not inside and (dom.is_local_name(host) or dom.fixture_port(host, settings) is not None):
            raise HTTPException(400, {"code": "not_open", "message": "This address is not open for tests on that computer. Open it there with: allow"})
        must_verify = settings.require_domain_verification and dom.fixture_port(host, settings) is None and not inside
        resolvable_name = bool(host) and not dom.is_ip(host) and not dom.is_local_name(host)
        if must_verify and resolvable_name and not dom.covers(db.verified_hostnames(org_id), host):
            raise HTTPException(403, not_verified(host))
        try:
            limits = (BudgetLimits.for_agent if agent else BudgetLimits.validated)(req.max_steps, req.max_seconds, req.max_ai_cost_usd, settings)
            target = validate_target(req.target_url, settings, inside=bool(inside))
        except (BudgetError, ScopeError) as exc:
            raise HTTPException(400, str(exc)) from exc
        if must_verify and not target.private_allowed and not dom.covers(db.verified_hostnames(org_id), target.host):
            raise HTTPException(403, not_verified(target.host))  # e.g. a public IP literal: never verifiable
        if settings.local and target.private_allowed and any(is_public_address(a) for a in target.addresses):
            raise HTTPException(400, {"code": "now_public", "message": "This address was opened as a local site and now leads to the internet. It is not tested."})
        if (req.planner == "ai" or agent and not agent["local"]) and limits.max_ai_cost_usd <= 0:
            raise HTTPException(400, "AI planner needs max_ai_cost_usd > 0.")
        if len({a.role.strip().casefold() for a in req.accounts}) != len(req.accounts):
            raise HTTPException(400, "Give every test account a different role name.")
        for a in req.accounts:
            if not target.private_allowed or req.read_only:
                raise HTTPException(400, {"code": "live_read_only", "message": "Test accounts work on a local copy only. A live website is read, "
                                          "and signing in would send a form to it."})
            if a.login_url and not same_origin(a.login_url, target):
                raise HTTPException(400, "The sign-in page of a test account must be on the tested website.")
        # Entitlement check and charge commit together (BEGIN IMMEDIATE): concurrent requests, in this process
        # or another, cannot both spend the last run or the same AI budget.
        with db.transaction():
            source = None if again else billing.reserve_run(org_id, limits.max_steps, limits.max_seconds, limits.max_ai_cost_usd, agent=bool(agent))
            run_id = db.create_run(org_id=org_id, created_by=user_id, target_url=target.url, origin=target.origin,
                                   planner=recheck.PLANNER if again else req.planner, limits=limits,
                                   recheck=(again[0], again[1]["fingerprint"]) if again else None)
            if source:
                db.add_charge(run_id, org_id, source, limits.max_ai_cost_usd)
        needs_proof = must_verify and not target.private_allowed
        if linked := sources.of(org_id, target.host):  # as it is now, so that the report does not change later
            db.add_event(run_id, "info", "Connected data is used.", {"connected": linked})
        if req.read_only:
            target = replace(target, private_allowed=False)  # from here on it is treated like a live site
        db.add_event(run_id, "info", "Run accepted", {
            "origin": target.origin, "resolved": list(target.addresses), "approved_local_fixture": target.private_allowed,
        })
        if remote:
            job = {"id": run_id, "target_url": target.url, "origin": target.origin, "local": bool(inside), "planner": req.planner, "mode": req.mode, "lang": req.lang, "read_only": req.read_only,
                   "goal": req.goal.strip(), "max_steps": limits.max_steps, "max_seconds": limits.max_seconds,
                   "accounts": [{"role": a.role.strip(), "username": a.username, "password": a.password.get_secret_value(), "login_url": a.login_url} for a in req.accounts]}
            ctx = RemoteRun(run_id, org_id, remote["id"], job, settings.data_dir / "artifacts" / run_id, settings.max_pause_s)
        elif again:
            ctx = recheck.Recheck(run_id, target, limits, recheck.PLANNER, settings, db, finding=again[1])
        elif agent:
            ctx = AgentRun(run_id, target, limits, req.planner, settings, db, ai_client=runner.ai_client, agent=settings.agent, lang=req.lang, mode=req.mode,
                           goal=req.goal.strip(), accounts=[Account(a.role.strip(), a.username, a.password.get_secret_value(), a.login_url) for a in req.accounts])
        else:
            ctx = RunContext(run_id, target, limits, req.planner, settings, db, ai_client=runner.ai_client)
        ctx.org_id = org_id
        if not remote:
            ctx.sources = linked
        if needs_proof:
            run_host = target.host

            def authorize() -> str | None:
                if dom.covers(db.verified_hostnames(org_id), run_host):
                    return None
                return f"{run_host} is no longer verified for this organization (removed, re-check failed or expired)."

            ctx.authorize = authorize
        audit_mod.log_event(audit_mod.SCAN_STARTED, org_id=org_id, user_id=user_id, resource_type="scan",
                            resource_id=run_id, detail=f"{target.origin}; {via}; authorization confirmed")
        (devices if remote else runner).submit(ctx)
        return db.get_run_for_org(run_id, org_id)

    def device_for(req: RunRequest, org_id: str) -> dict:
        d = next((d for d in devices.of_org(org_id) if d["id"] == req.device), None)
        if not d:
            raise HTTPException(404, {"code": "no_device", "message": "This computer is not connected to your organization."})
        if not d["online"]:
            raise HTTPException(409, {"code": "device_offline", "message": "This computer is not connected right now. Start the runner on it."})
        if req.planner == "ai":
            raise HTTPException(400, "This kind of scan does not run on your own computer.")
        mode = req.mode or "local"
        reason = None if mode in d["info"]["modes"] else d["info"]["problem"] or "no_model"
        return {**d, "agent": {"available": reason is None, "reason": reason, "local": True}}

    @app.get("/api/overview")
    def overview(p: Principal = Depends(current)):
        return db.overview(p.org_id)

    @app.get("/api/runs")
    def list_runs(p: Principal = Depends(current)):
        runs = db.list_runs(p.org_id)
        found = db.severities([r["id"] for r in runs])
        return {"runs": [{**r, "findings": found[r["id"]],
                          "score": scored(db, r)["value"]} for r in runs]}

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str, p: Principal = Depends(current)):
        run = run_for(run_id, p)
        steps = db.steps(run_id)
        findings = standing.apply(run, db.findings(run_id), steps, db, p.org_id)
        for f in findings:
            f["code"] = solutions.for_kind(f["kind"])
            f["can_recheck"] = run["status"] in TERMINAL and not run["device_id"] and page_again(run, f, steps) is not None
        ctx = runner.active.get(run_id)
        score = scored(db, run)["value"]
        return {**run, "live": {"state": ctx.live.state} if ctx else None,
                "recording": ctx is None and (settings.data_dir / "artifacts" / run_id / live.RECORDING).is_file(),
                "steps": steps, "findings": findings, "events": db.events(run_id),
                "rechecks": db.rechecks(run_id, p.org_id),
                "score": score}

    def page_again(run: dict, finding: dict, steps: list[dict]) -> str | None:
        lab = dom.fixture_port((urlsplit(run["target_url"]).hostname or "").lower(), settings) is not None
        url = recheck.page_of(finding, steps, lab)
        parts = urlsplit(url or "")
        return url if url and f"{parts.scheme}://{parts.netloc}".lower() == run["origin"].lower() else None

    @app.get("/api/runs/{run_id}/rechecks")
    def list_rechecks(run_id: str, p: Principal = Depends(current)):
        run_for(run_id, p)
        return {"rechecks": db.rechecks(run_id, p.org_id)}

    @app.post("/api/runs/{run_id}/findings/{fingerprint}/recheck", status_code=201)
    def recheck_finding(run_id: str, fingerprint: str, p: Principal = Depends(verified)):
        """Look at one problem again after it was repaired: opens its page and runs the checks that found it."""
        run = run_for(run_id, p)
        finding = next((f for f in db.findings(run_id) if f["fingerprint"] == fingerprint), None)
        if not finding:
            raise HTTPException(404, "Finding not found")
        if run["status"] not in TERMINAL:
            raise HTTPException(409, {"code": "scan_running", "message": "Wait until this scan has finished."})
        url = None if run["device_id"] else page_again(run, finding, db.steps(run_id))
        if url is None:
            raise HTTPException(409, {"code": "needs_scan", "message": "Only a new scan can show whether this problem is gone."})
        last = db.rechecks(run_id, p.org_id).get(fingerprint)
        if last and last["verdict"] is None:
            return last  # it is being looked at already
        e = billing.entitlement(p.org_id)
        if not e["live"] and e["credit_runs_left"] <= 0:
            raise HTTPException(402, {"message": "Your trial or plan has ended. Choose a plan in Billing to keep testing.", "code": "plan_expired"})
        if db.rechecks_since(p.org_id, time.time() - 86400) >= settings.max_rechecks_per_day:
            raise HTTPException(429, {"code": "recheck_limit", "message": "Too many checks of single problems today. Start a new scan instead."})
        start_run(RunRequest(target_url=url, max_steps=recheck.STEPS, max_seconds=recheck.SECONDS, authorization_confirmed=True),
                  p.org_id, p.user_id, via="recheck", again=(run_id, finding))
        return db.rechecks(run_id, p.org_id)[fingerprint]

    @app.put("/api/runs/{run_id}/findings/{fingerprint}/mark")
    def mark_finding(run_id: str, fingerprint: str, req: MarkRequest, p: Principal = Depends(verified)):
        """A person says that a finding is no problem here, or takes that back. The finding, its evidence and the score stay as they were."""
        run = run_for(run_id, p)
        if fingerprint not in {f["fingerprint"] for f in db.findings(run_id)}:
            raise HTTPException(404, "Finding not found")
        if req.false_positive and not req.note.strip():
            raise HTTPException(400, {"code": "note_needed", "message": "Say why this is not a problem."})
        db.set_mark(p.org_id, run["origin"], fingerprint, req.note.strip() if req.false_positive else None, p.user_id)
        audit_mod.log_event("finding.false_positive" if req.false_positive else "finding.reopened", org_id=p.org_id, user_id=p.user_id,
                            resource_type="finding", resource_id=fingerprint)
        found = next(f for f in standing.apply(run, db.findings(run_id), db.steps(run_id), db, p.org_id) if f["fingerprint"] == fingerprint)
        return {"standing": found["standing"], "mark": found.get("mark")}

    @app.get("/api/runs/{run_id}/fix-prompt")
    def get_fix_prompt(run_id: str, lang: Literal["en", "ar"] = "en", engine: Literal["all", "functional", "security", "performance"] = "all",
                       finding: str | None = Query(None, max_length=128), p: Principal = Depends(current)):
        """A prompt for the customer's own coding assistant: one finding, or all problems of an engine."""
        run = run_for(run_id, p)
        found = db.findings(run_id)
        if finding:
            found = [f for f in found if f["fingerprint"] == finding]
            if not found:
                raise HTTPException(404, "Finding not found")
        else:
            closed = {fp for fp, r in db.rechecks(run_id, p.org_id).items() if r["verdict"] == "closed"} | set(db.marks(p.org_id, run["origin"]))
            found = [f for f in found if f["severity"] != "info" and engine in ("all", f["engine"]) and f["fingerprint"] not in closed]
        return fix_prompt.build(found, lang)

    @app.post("/api/runs/{run_id}/cancel")
    def cancel_run(run_id: str, p: Principal = Depends(current)):
        run = run_for(run_id, p)
        if run["status"] in TERMINAL:
            raise HTTPException(409, f"Run already {run['status']}.")
        runner.cancel(run_id)
        return db.get_run_for_org(run_id, p.org_id)

    @app.delete("/api/runs/{run_id}")
    def delete_run(run_id: str, p: Principal = Depends(admin)):
        """The scan with its steps, findings, pictures and recording, and its second looks. What it cost stays counted."""
        run = run_for(run_id, p)
        looks = [r[0] for r in db._exec("SELECT status FROM runs WHERE id=? OR recheck_of=?", (run_id, run_id)).fetchall()]
        if any(status not in TERMINAL for status in looks):
            raise HTTPException(409, "Stop the scan first, or wait until it ends.")
        gone = db.delete_run(run_id)
        for i in gone:
            shutil.rmtree(settings.data_dir / "artifacts" / i, ignore_errors=True)
        audit_mod.log_event(audit_mod.SCAN_DELETED, org_id=p.org_id, user_id=p.user_id, resource_type="scan", resource_id=run_id, detail=run["origin"])
        return {"deleted": len(gone)}

    def session_ok(p: Principal) -> bool:
        s = db.session(p.session_hash)
        return bool(s) and s["org_id"] == p.org_id

    devices = app.state.devices = device_api.register(app, db=db, runner=runner, settings=settings, current=current, verified_admin=verified_admin, audit=audit_mod, client_ip=_client_ip)
    devices.start()
    connectors = app.state.connectors = connector_api.register(app, db=db, settings=settings, mailer=mailer, current=current, verified_admin=verified_admin, audit=audit_mod, client_ip=_client_ip)
    connectors.start()
    live.register(app, current=current, run_for=run_for, runner=runner, data_dir=settings.data_dir, session_ok=session_ok)

    def artifact_integrity(run_id: str, steps: list[dict], findings: list[dict]) -> list[dict]:
        recorded = {s["screenshot"]: s["screenshot_sha256"] for s in steps if s.get("screenshot")}
        for f in findings:  # close-ups and phone pictures carry their own hash
            spot = f["evidence"].get("spot") or {}
            if spot.get("sha256"):
                recorded[spot["shot"]] = spot["sha256"]
        out = []
        art_dir = settings.data_dir / "artifacts" / run_id
        for name, digest in recorded.items():
            path = art_dir / name
            actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
            out.append({"name": name, "sha256_recorded": digest, "sha256_current": actual, "intact": actual == digest})
        return out

    @app.get("/api/runs/{run_id}/report.json")
    def report(run_id: str, redact: bool = False, p: Principal = Depends(current)):
        run = run_for(run_id, p)
        steps = db.steps(run_id)
        findings = standing.apply(run, db.findings(run_id), steps, db, p.org_id)
        org = db.get_org(p.org_id) or {}
        body = {
            "schema": "siteveriq.report.v1",
            "generator": None if org.get("white_label") else f"siteveriq {__version__}",
            "organization": {"name": org.get("name"), "brand_accent": org.get("brand_accent"),
                             "report_footer": org.get("report_footer", "")},
            "run": run,
            "score": {k: scored(db, run)[k] for k in ("value", "withheld", "areas", "method")},
            "areas": area_report(run, p.org_id, findings),
            "findings": findings,
            "steps": steps,
            "events": db.events(run_id),
            "checks_not_run": checks_not_run(db.events(run_id)),
            "artifacts": artifact_integrity(run_id, steps, findings),
            "notes": [
                "Findings are derived deterministically from browser observations; each carries its evidence.",
                "Speed values are one lab load from our machine, without third-party files; visitors' times differ.",
                "Accessibility checks are an automated subset (WCAG 1.1.1, 1.3.1, 1.4.3, 1.4.4, 2.4.2, 3.1.1, 4.1.2), not a full audit.",
            ],
        }
        name = f"siteveriq-{run_id}.json"
        if redact:
            body, name = redacted(body), f"report-for-others-{run_id[:8]}.json"
        return JSONResponse(body, headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/runs/{run_id}/report.html")
    def report_html(run_id: str, lang: Literal["en", "ar"] = "en", p: Principal = Depends(current)):
        run = run_for(run_id, p)
        org = db.get_org(p.org_id) or {}
        steps, findings = db.steps(run_id), db.findings(run_id)
        doc = render_report(run, findings, steps, artifact_integrity(run_id, steps, findings), org, lang,
                            checks_not_run(db.events(run_id)), scored(db, run)["value"])
        return HTMLResponse(doc, headers={
            "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; "
                                       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            "Content-Disposition": f'inline; filename="siteveriq-{run_id}.html"',
        })

    @app.get("/api/runs/{run_id}/defense")
    def defense(run_id: str, p: Principal = Depends(current)):
        run_for(run_id, p)
        from siteveriq.defense import generate_recommendations
        from siteveriq.remediation import get_snippets
        findings = db.findings(run_id)
        recs = generate_recommendations(findings)
        for rec in recs:
            rec["snippets"] = get_snippets(rec["id"])
        return {"recommendations": recs, "count": len(recs)}

    @app.get("/api/runs/{run_id}/intelligence")
    def intelligence(run_id: str, p: Principal = Depends(current)):
        run_for(run_id, p)
        from siteveriq.intelligence import correlate_findings, prioritize_findings, generate_executive_summary
        findings = db.findings(run_id)
        correlations = correlate_findings(findings)
        prioritized = prioritize_findings(findings)
        summary = generate_executive_summary(findings, correlations)
        return {
            "correlations": correlations,
            "prioritized_order": [f["fingerprint"] for f in prioritized],
            "summary": summary,
        }

    def area_report(run: dict, org_id: str, findings: list[dict] | None = None, events: list[dict] | None = None) -> dict:
        steps, events = db.steps(run["id"]), events or db.events(run["id"])
        if findings is None:
            findings = standing.apply(run, db.findings(run["id"]), steps, db, org_id)
        host = source_host(run["target_url"])
        monitor = next((m for m in db.list_monitors(org_id) if m["domain"] == host), None)
        if monitor:
            looks = db.monitor_checks(org_id, monitor["id"], 200)
            monitor = monitor | {"checks": len(looks), "up_percent": round(100 * sum((c["http_status"] or 500) < 500 for c in looks) / len(looks), 1) if looks else None,
                                 "open_alerts": len(db.open_alerts(org_id, monitor["id"]))}
        return areas.evaluate(run, findings, steps, events, checks_not_run(events), {
            "monitor": monitor, "changes": app.state.edge.changes(org_id, host),
            "connector": next((c for c in reversed(app.state.connectors.of_org(org_id)) if c["host"] == host), None)})

    def before_and_after(run: dict, org_id: str, report: dict, findings: list[dict]) -> dict | None:
        """Against the last complete scan of the same address."""
        from .assistant_api import previous_run
        if run["status"] != "completed" or not (old := previous_run(db, org_id, run)):
            return None
        events = db.events(old["id"])
        was = standing.apply(old, db.findings(old["id"]), db.steps(old["id"]), db, org_id)
        return areas.compare(area_report(old, org_id, was, events), report, was, findings, db.events(run["id"]))

    @app.get("/api/runs/{run_id}/report")
    def sixteen_areas(run_id: str, p: Principal = Depends(current)):
        """The report as data: 16 areas with their checks, coverage and scores, what to repair first, and before and after."""
        from .report_pdf import hide
        run = run_for(run_id, p)
        findings = standing.apply(run, db.findings(run_id), db.steps(run_id), db, p.org_id)
        report = area_report(run, p.org_id, findings)
        change = before_and_after(run, p.org_id, report, findings)
        small = lambda f: {k: f.get(k) for k in ("fingerprint", "kind", "severity", "standing", "title", "text", "url")}  # noqa: E731
        return hide({**report, "why": {c["why"]: dict(zip(("en", "ar"), areas.WHY[c["why"]])) for a in report["areas"] for c in a["checks"] if c["why"]},
                     "findings": {f["fingerprint"]: small(f) for f in findings},
                     "change": change and {k: [small(f) for f in v] if k in ("fixed", "still", "new", "not_checked") else v for k, v in change.items()}})

    def client_report(run: dict, org_id: str, lang: str, embed: bool) -> str:
        from .defense import generate_recommendations
        from .intelligence import correlate_findings
        from .report_pdf import generate_report_html
        findings = standing.apply(run, db.findings(run["id"]), db.steps(run["id"]), db, org_id)
        report = area_report(run, org_id, findings)
        return generate_report_html(
            run, findings, report, defense_recs=generate_recommendations(findings), correlations=correlate_findings(findings),
            lang=lang, artifact_base_url=f"/api/runs/{run['id']}/artifacts",
            artifact_dir=settings.data_dir / "artifacts" / run["id"] if embed else None,
            comparison=before_and_after(run, org_id, report, findings),
            org=db.get_org(org_id), demo=settings.fixture_only, not_run=checks_not_run(db.events(run["id"])))

    @app.get("/api/runs/{run_id}/report-pro.html")
    def report_professional(run_id: str, lang: Literal["en", "ar"] = "en", p: Principal = Depends(current)):
        doc = client_report(run_for(run_id, p), p.org_id, lang, embed=False)
        return HTMLResponse(doc, headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; font-src data:; "
                                       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            "Content-Disposition": f'inline; filename="ironeye-{run_id}.html"',
        })

    @app.get("/api/runs/{run_id}/report.pdf")
    def report_pdf(run_id: str, lang: Literal["en", "ar"] = "en", p: Principal = Depends(current)):
        from .pdf_render import PdfError, render_pdf
        run = run_for(run_id, p)
        if run["status"] not in TERMINAL:
            raise HTTPException(409, "The report is ready when the scan ends.")
        try:
            data = render_pdf(client_report(run, p.org_id, lang, embed=True))
        except PdfError as exc:
            log.warning("PDF report failed for %s: %s", run_id, exc)
            raise HTTPException(503, "The PDF could not be made now. Try again, or print the web report.") from exc
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="ironeye-{run_id[:8]}-{lang}.pdf"',
                                 "Cache-Control": "private, no-store"})

    shares.register(app, db=db, verified_admin=verified_admin, current=current, run_for=run_for, audit=audit_mod, client_ip=_client_ip,
                    report=lambda run, org_id, lang: client_report(run, org_id, lang, embed=True))

    @app.get("/api/runs/{run_id}/compare/{other_id}")
    def compare_runs_endpoint(run_id: str, other_id: str, lang: Literal["en", "ar"] = "en", p: Principal = Depends(current)):
        run_new = run_for(run_id, p)
        run_old = run_for(other_id, p)
        from siteveriq.comparison import compare_runs, generate_comparison_text
        new_findings = db.findings(run_id)
        old_findings = db.findings(other_id)
        result = compare_runs(old_findings, new_findings, change(db, run_old, run_new))
        text = generate_comparison_text(result, lang)
        return {
            "old_run": {"id": other_id, "target": run_old["target_url"], "created_at": run_old.get("created_at")},
            "new_run": {"id": run_id, "target": run_new["target_url"], "created_at": run_new.get("created_at")},
            "summary": result["summary"],
            "score_change": result["score_change"],
            "names": {a: areas.NAMES[a] for a in result["score_change"] if a in areas.NAMES},
            "text": text,
            "new_issues": len(result["new"]),
            "resolved_issues": len(result["resolved"]),
            "not_checked_issues": len(result["not_checked"]),
            "not_checked_findings": result["not_checked"][:50],
            "regressed_issues": len(result["regressed"]),
            "improved_issues": len(result["improved"]),
            "persisted_findings": result["persisted"][:50],
            "new_findings": result["new"][:50],
            "resolved_findings": result["resolved"][:50],
            "regressed_findings": result["regressed"][:20],
        }

    @app.get("/api/runs/{run_id}/history")
    def run_history(run_id: str, p: Principal = Depends(current)):
        run = run_for(run_id, p)
        all_runs = db.list_runs(p.org_id, limit=100)
        same_target = [r for r in all_runs if r["target_url"] == run["target_url"] and r["id"] != run_id and r["status"] == "completed"]
        return {"runs": same_target[:10]}

    @app.get("/api/runs/{run_id}/artifacts/{name}")
    def artifact(run_id: str, name: str, p: Principal = Depends(current)):
        run_for(run_id, p)
        if not ARTIFACT_NAME.match(name):
            raise HTTPException(404, "Artifact not found.")
        base = (settings.data_dir / "artifacts" / run_id).resolve()
        path = (base / name).resolve()
        if path.parent != base or not path.is_file():
            raise HTTPException(404, "Artifact not found.")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    # ── Dashboard stats ───────────────────────────────────────────────
    @app.get("/api/dashboard")
    def dashboard_stats(p: Principal = Depends(current)):
        """The executive view: the latest finished scan of each site, and how its score moved. Stored results only."""
        runs = db.list_runs(p.org_id, limit=200)
        by_site: dict[str, list[dict]] = {}
        for r in reversed(runs):  # oldest first
            if r["status"] == "completed":
                by_site.setdefault(r["target_url"], []).append(r)
        sites, severities, engines, fixed = [], {}, {"functional": 0, "security": 0, "performance": 0}, 0
        for target, history in by_site.items():
            history = history[-10:]
            found = [db.findings(r["id"]) for r in history]
            kept = [scored(db, r) for r in history]
            scores = [k["value"] for k in kept]
            for f in found[-1]:
                severities[f["severity"]] = severities.get(f["severity"], 0) + 1
                engines[f["engine"]] += 1
            resolved = 0
            if len(found) > 1:
                now = {f["fingerprint"] for f in found[-1]}
                gone = change(db, history[-2], history[-1])["fixed"] if any(f["fingerprint"] not in now for f in found[-2]) else []
                resolved = len(gone)
            fixed += resolved
            sites.append({
                "target": target, "run_id": history[-1]["id"], "scanned_at": history[-1]["created_at"],
                "previous_run_id": history[-2]["id"] if len(history) > 1 else None,
                "score": scores[-1], "previous_score": scores[-2] if len(scores) > 1 else None,
                "areas": [{"id": a, "name": areas.NAMES[a], "score": v} for a, v in kept[-1]["areas"].items()], "open": sum(f["severity"] != "info" for f in found[-1]), "resolved": resolved,
                "urgent": [{"title": f["title"], "text": f["text"], "severity": f["severity"], "engine": f["engine"],
                            "fingerprint": f["fingerprint"], "kind": f["kind"]}
                           for f in found[-1] if f["severity"] in ("critical", "high")][:3],
                # What to repair first, whatever its weight; notes are not problems.
                "first": [{"title": f["title"], "text": f["text"], "severity": f["severity"], "engine": f["engine"],
                           "fingerprint": f["fingerprint"], "kind": f["kind"]}
                          for f in sorted((f for f in found[-1] if f["severity"] != "info"),
                                          key=lambda f: (WEIGHT.index(f["severity"]), TELLS.index(f["engine"])))[:3]],
                "severities": {s: sum(f["severity"] == s for f in found[-1]) for s in WEIGHT},
                "history": [{"run_id": r["id"], "at": r["created_at"], "score": sc}
                            for r, sc in zip(history, scores)],
            })
        sites.sort(key=lambda x: -x["scanned_at"])
        usage = [r["usage"] for r in runs]
        return {
            "total_runs": len(runs), "completed_runs": sum(r["status"] == "completed" for r in runs),
            "sites": sites, "severity_breakdown": severities, "engine_breakdown": engines, "resolved": fixed,
            "pages_observed": sum(u.get("pages_observed") or 0 for u in usage),
            "checks": {"links": sum(u.get("links_checked") or 0 for u in usage),
                       "blocked": sum(u.get("blocked_requests") or 0 for u in usage)},
            "demo": settings.fixture_only,
        }

    # ── Dependency vulnerability check ───────────────────────────────
    @app.get("/api/runs/{run_id}/vulnerabilities")
    def dependency_vulns(run_id: str, p: Principal = Depends(current)):
        run_for(run_id, p)
        findings = db.findings(run_id)
        from siteveriq.vuln_tracker import check_dependencies
        return check_dependencies(findings)

    # ── Phase 4: Audit log ─────────────────────────────────────────
    @app.get("/api/audit")
    def audit_log(
        action: str | None = None,
        limit: int = 50,
        offset: int = 0,
        p: Principal = Depends(current),
    ):
        from siteveriq import audit
        events = audit.query(p.org_id, action=action, limit=min(limit, 200), offset=offset)
        return {"events": events, "count": len(events)}

    # ── Phase 4: Scan schedules ──────────────────────────────────
    @app.get("/api/schedules")
    def list_schedules(p: Principal = Depends(current)):
        from siteveriq import scheduler
        return {"schedules": scheduler.list_schedules(p.org_id)}

    @app.post("/api/schedules", status_code=201)
    def create_schedule(req: ScheduleRequest, p: Principal = Depends(verified_admin)):
        if not req.authorization_confirmed:
            raise HTTPException(400, "You must confirm you own or are authorized to test this website.")
        target = req.domain.strip()
        if "://" not in target:
            target = f"https://{target}/"
        host = (urlsplit(target).hostname or "").rstrip(".").lower()
        if dom.fixture_port(host, settings) is None and (
                settings.fixture_only or not dom.covers(db.verified_hostnames(p.org_id), host)):
            raise HTTPException(403, not_verified(host))
        if len(scheduler_mod.list_schedules(p.org_id)) >= 20:
            raise HTTPException(409, "Your organization already has 20 schedules.")
        s = scheduler_mod.create_schedule(p.org_id, target, req.cron_expr, {
            "created_by": p.user_id, "authorization_confirmed_at": time.time()})
        audit_mod.log_event(audit_mod.SCHEDULE_CREATED, org_id=p.org_id, user_id=p.user_id, resource_type="schedule",
                            resource_id=s["id"], detail=f"{target}; authorization confirmed")
        return s

    @app.delete("/api/schedules/{schedule_id}")
    def delete_schedule(schedule_id: str, p: Principal = Depends(admin)):
        if not scheduler_mod.delete_schedule(schedule_id, p.org_id):
            raise HTTPException(404, "schedule not found")
        audit_mod.log_event(audit_mod.SCHEDULE_DELETED, org_id=p.org_id, user_id=p.user_id, resource_type="schedule",
                            resource_id=schedule_id)
        return {"ok": True}

    def run_due_schedules() -> int:
        """Start the scans that are due. The checks of a manual scan apply again every time."""
        started = 0
        for s in scheduler_mod.get_due_schedules():
            scheduler_mod.mark_run(s["id"], s["cron_expr"])  # first, so that a failure is not retried in a loop
            user = s["scan_config"].get("created_by")
            if not user:
                scheduler_mod.record_result(s["id"], None, "This schedule predates authorization records. Create it again.")
                continue
            member = db.membership(user, s["org_id"])
            if not member or member["role"] not in ("owner", "admin"):
                scheduler_mod.record_result(s["id"], None, "The person who authorized this schedule is no longer an admin.")
                continue
            try:
                run = start_run(RunRequest(target_url=s["domain"], authorization_confirmed=True), s["org_id"], user,
                                via="scheduled")
                scheduler_mod.record_result(s["id"], run["id"], None)
                started += 1
            except HTTPException as exc:
                detail = exc.detail["message"] if isinstance(exc.detail, dict) else str(exc.detail)
                scheduler_mod.record_result(s["id"], None, detail)
            except Exception:  # one broken schedule must not stop the others
                log.exception("scheduled scan failed to start")
                scheduler_mod.record_result(s["id"], None, "Could not start.")
        return started

    app.state.run_due_schedules = run_due_schedules
    if settings.monitor_scheduler:
        scheduler_mod.start(run_due_schedules)

    # ── Demo mode: the built-in synthetic shop, with its faults or repaired ──
    def demo_shop(method: str, fixed: bool | None = None) -> bool:
        body = None if fixed is None else json.dumps({"fixed": fixed}).encode()
        req = urllib.request.Request(f"http://{settings.allowed_private_targets[0]}/__fixture/repair", data=body,
                                     headers={"Content-Type": "application/json"}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as res:
                return bool(json.load(res)["fixed"])
        except (OSError, ValueError, KeyError) as exc:
            raise HTTPException(503, "The demo shop is not running.") from exc

    @app.get("/api/demo")
    def demo_state(p: Principal = Depends(current)):
        if not settings.fixture_only or not settings.allowed_private_targets:
            return {"enabled": False}
        return {"enabled": True, "shop_url": f"http://{settings.allowed_private_targets[0]}/", "fixed": demo_shop("GET")}

    @app.post("/api/demo/shop")
    def set_demo_shop(req: DemoShopRequest, p: Principal = Depends(admin)):
        if not settings.fixture_only or not settings.allowed_private_targets:
            raise HTTPException(404, "Demo mode is off.")
        if db.count_active():
            raise HTTPException(409, "Wait until the running scan ends.")
        return {"enabled": True, "fixed": demo_shop("POST", req.fixed)}

    # ── Phase 4: Queue status ────────────────────────────────────
    @app.get("/api/queue")
    def queue_status(p: Principal = Depends(current)):
        status = runner.queue_status()
        org_active = db.count_active(p.org_id)
        return {**status, "org_active": org_active, "max_per_org": settings.max_active_runs_per_org}

    # ── Phase 4: Rate limit info ─────────────────────────────────
    @app.get("/api/rate-limit")
    def rate_limit_info(request: Request, p: Principal = Depends(current)):
        return {"allowed": True, **request.state.rate_limit}

    # For siteveriq/local, which adds its own routes to an app that runs on the customer's computer.
    app.state.local_parts = {"db": db, "settings": settings, "runner": runner, "current": current, "owner": owner, "set_session": set_session, "me_for": me_for, "area_report": area_report}
    return app


REPORT_TEXT = {
    "en": {"title": "Quality report", "target": "Target", "status": "Status", "started": "Created",
           "findings": "Findings", "none": "No findings recorded.", "steps": "Steps", "evidence": "Evidence",
           "why": "Why it matters", "fix": "How to fix it", "score": "Score", "where": "Where it is",
           "not_run": "Checks that did not run",
           "score_note": "The mean of the areas that were measured. The client report shows each area, what was checked and the rules. "
                         "It sums up this run only and is not a certification.",
           "intact": "intact", "altered": "ALTERED", "missing": "missing", "generated": f"Generated by {BRAND}",
           "severity": {"high": "High", "medium": "Medium", "low": "Low", "info": "Info"},
           "note": "Findings are derived deterministically from browser observations; each carries its evidence."},
    "ar": {"title": "تقرير الجودة", "target": "الهدف", "status": "الحالة", "started": "أُنشئ",
           "findings": "النتائج", "none": "لم تُسجَّل أي نتائج.", "steps": "الخطوات", "evidence": "الدليل",
           "why": "لماذا يهم", "fix": "طريقة الإصلاح", "score": "الدرجة", "where": "مكان المشكلة",
           "not_run": "فحوص لم تُجرَ",
           "score_note": "متوسط الأقسام التي قيست. يعرض تقرير العميل كل قسم وما فُحص فيه وقواعد الحساب. "
                         "تلخّص هذا الفحص فقط وليست شهادة اعتماد.",
           "intact": "سليم", "altered": "مُعدَّل", "missing": "مفقود", "generated": f"أُنشئ بواسطة {BRAND}",
           "severity": {"high": "عالية", "medium": "متوسطة", "low": "منخفضة", "info": "معلومة"},
           "note": "النتائج مستمدة بشكل حتمي من ملاحظات المتصفح؛ وكل نتيجة مرفقة بدليلها."},
}


def _advice_html(txt: dict, t: dict, e) -> str:
    if not txt.get("fix"):
        return ""
    return f'<p><b>{e(t["why"])}:</b> {e(txt["why"])}</p><p class="fix"><b>{e(t["fix"])}:</b> {e(txt["fix"])}</p>'


def _spot_html(f: dict, t: dict, e) -> str:
    """The recorded screenshot with a frame around the element. Only numbers reach the style attribute."""
    s = f["evidence"].get("spot") or {}
    if not ARTIFACT_NAME.match(str(s.get("shot", ""))):
        return ""
    x, y, w, h = (min(1.0, max(0.0, float(s.get(k, 0)))) * 100 for k in ("x", "y", "w", "h"))
    phone = " phone" if s.get("device") in ("phone", "tablet") else ""
    return (f'<div class="spot{phone}" dir="ltr"><img src="artifacts/{e(s["shot"])}" alt="{e(t["where"])}">'
            f'<i style="left:{x:.2f}%;top:{y:.2f}%;width:{w:.2f}%;height:{h:.2f}%"></i></div>')


def render_report(run: dict, findings: list[dict], steps: list[dict], artifacts: list[dict], org: dict,
                  lang: str, not_run: list[dict] = (), value: int | None = None) -> str:
    """Self-contained, printable HTML report. Every dynamic value is escaped; no scripts are emitted."""
    t = REPORT_TEXT[lang]
    e = lambda v: html.escape("" if v is None else str(v), quote=True)  # noqa: E731
    accent = org.get("brand_accent") or ""
    accent = accent if re.fullmatch(r"#[0-9a-f]{6}", accent) else "#1f5c45"  # only validated hex reaches CSS
    when = datetime.fromtimestamp(run["created_at"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    integrity = {a["name"]: a for a in artifacts}
    rows = []
    for f in findings:
        txt = (f.get("text") or {}).get(lang) or {"title": f["title"], "detail": f["detail"]}
        rows.append(
            f'<li class="f"><span class="sev sev-{e(f["severity"])}">{e(t["severity"].get(f["severity"], f["severity"]))}'
            f'</span> <strong>{e(txt["title"])}</strong><p>{e(txt["detail"])}</p>'
            f'{_advice_html(txt, t, e)}<p class="m" dir="ltr">{e(f.get("url"))}</p>{_spot_html(f, t, e)}</li>'
        )
    step_rows = []
    for s in steps:
        shot = ""
        if s.get("screenshot"):
            a = integrity.get(s["screenshot"], {})
            state = t["intact"] if a.get("intact") else (t["missing"] if a.get("sha256_current") is None else t["altered"])
            shot = (f'<a href="artifacts/{e(s["screenshot"])}"><img src="artifacts/{e(s["screenshot"])}" alt="" '
                    f'width="160"></a><br><span class="m">sha256 {e((s.get("screenshot_sha256") or "")[:16])}… '
                    f'{e(state)}</span>')
        step_rows.append(
            f'<tr><td>{s["idx"]}</td><td dir="ltr" class="m">{e(s.get("url"))}</td>'
            f'<td>{e(s.get("status_code"))}</td><td>{e(s.get("rationale"))}</td><td>{shot}</td></tr>'
        )
    brand = e(org.get("name") or "")
    footer = e(org.get("report_footer") or "")
    sha = org.get("logo_sha256") or ""
    logo = (f'<img src="/api/org/logo?v={sha[:16]}" alt="{e(org.get("name") or "")}" '
            'style="max-height:48px;max-width:200px;display:block;margin-bottom:8px">') if re.fullmatch(r"[0-9a-f]{64}", sha) else ""
    generated = "" if org.get("white_label") else f'<p class="m">{e(t["generated"])} {e(__version__)}</p>'
    score_row = "" if value is None else (
        f'<dt>{e(t["score"])}</dt><dd><strong class="score">{value}/100</strong><br><span class="m">{e(t["score_note"])}</span></dd>')
    dir_ = "rtl" if lang == "ar" else "ltr"
    font = '"IBM Plex Sans Arabic", Tahoma, sans-serif' if lang == "ar" else "Inter, system-ui, sans-serif"
    return f"""<!doctype html>
<html lang="{lang}" dir="{dir_}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(t["title"])} — {brand}</title>
<style>
body{{font-family:{font};color:#15291f;background:#fff;margin:0 auto;max-width:960px;padding:32px 20px;line-height:1.5}}
header{{border-bottom:4px solid {accent};padding-bottom:12px;margin-bottom:20px}}
h1{{margin:0;font-size:1.6rem}} h2{{font-size:1.15rem;margin:28px 0 10px;color:{accent}}}
.m{{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.85rem;overflow-wrap:anywhere;color:#4a5e53}}
ul{{list-style:none;padding:0}} .f{{border:1px solid #d6dfd5;border-radius:10px;padding:10px 14px;margin:8px 0}}
.f{{break-inside:avoid}} .f p{{margin:4px 0}} .score{{font-size:1.6rem}} .f .fix{{background:#f3f6f3;border-radius:8px;padding:8px 10px}}
.spot{{position:relative;display:inline-block;margin:6px 0;border:1px solid #d6dfd5;line-height:0}} .spot img{{width:420px;max-width:100%;height:auto}}
.spot.phone img{{width:190px}} .spot i{{position:absolute;border:3px solid #d23a28;border-radius:6px;box-shadow:0 0 0 2px #fff}} .sev{{display:inline-block;border:1px solid currentColor;border-radius:99px;padding:0 8px;font-size:.8rem;font-weight:700}}
.sev-high{{color:#a8261b}} .sev-medium{{color:#7f4a00}} .sev-low{{color:#1d5a8f}} .sev-info{{color:#4a5e53}}
table{{width:100%;border-collapse:collapse;font-size:.9rem}} td,th{{border-bottom:1px solid #d6dfd5;padding:6px;text-align:start;vertical-align:top}}
dl{{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px}} dt{{color:#4a5e53}} dd{{margin:0}}
footer{{margin-top:32px;border-top:1px solid #d6dfd5;padding-top:12px}}
@media print{{a{{color:inherit;text-decoration:none}}}}
</style></head><body>
<header>{logo}<p class="m">{brand}</p><h1>{e(t["title"])}</h1></header>
<dl><dt>{e(t["target"])}</dt><dd dir="ltr" class="m">{e(run["target_url"])}</dd>
{score_row}<dt>{e(t["status"])}</dt><dd>{e(run["status"])}</dd><dt>{e(t["started"])}</dt><dd dir="ltr">{e(when)}</dd></dl>
<h2>{e(t["findings"])} ({len(findings)})</h2>
{"<ul>" + "".join(rows) + "</ul>" if rows else f"<p>{e(t['none'])}</p>"}
{f'<h2>{e(t["not_run"])}</h2>{not_run_list(not_run, lang)}' if not_run else ""}
<h2>{e(t["steps"])} ({len(steps)})</h2>
<table><thead><tr><th>#</th><th>URL</th><th>HTTP</th><th></th><th>{e(t["evidence"])}</th></tr></thead>
<tbody>{"".join(step_rows)}</tbody></table>
<footer><p>{e(t["note"])}</p>{f"<p>{footer}</p>" if footer else ""}{generated}</footer>
</body></html>"""


def app_factory() -> FastAPI:  # uvicorn --factory siteveriq.api:app_factory
    return create_app()
