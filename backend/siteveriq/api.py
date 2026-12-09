"""HTTP API for SiteVeriq: accounts, tenant-scoped runs, evidence and reports."""

from __future__ import annotations

import hashlib
import html
import ipaddress
import re
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from . import __version__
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
from .orchestrator import RunContext
from .prefs import DEFAULT_PREFS, PrefsError, validate_brand_accent, validate_prefs
from .scope import ScopeError, validate_target

ARTIFACT_NAME = re.compile(r"^step-\d{3}\.jpg$")
RUN_ID = re.compile(r"^[0-9a-f]{32}$")
SESSION_COOKIE = "sv_session"
CSRF_HEADER, CSRF_VALUE = "x-requested-with", "siteveriq"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class RunRequest(BaseModel):
    target_url: str = Field(max_length=2048)
    planner: Literal["heuristic", "ai"] = "heuristic"
    max_steps: int = 20
    max_seconds: int = 180
    max_ai_cost_usd: float = 0.0
    authorization_confirmed: bool = Field(
        description="Caller confirms they own or are authorized to test the target."
    )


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


@dataclass(frozen=True)
class Principal:
    user_id: str
    org_id: str
    role: str
    email: str
    display_name: str
    org_name: str

    @property
    def is_admin(self) -> bool:
        return self.role in ("owner", "admin")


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
    throttle = LoginThrottle(max_failures=10)  # per email
    ip_throttle = LoginThrottle(max_failures=50)  # per client address (shared NATs need headroom)
    app = FastAPI(title="SiteVeriq API", version=__version__)
    app.state.settings, app.state.db, app.state.runner, app.state.throttle = settings, db, runner, (throttle, ip_throttle)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", "X-Requested-With"],
    )

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # CSRF defence in depth (cookie is also SameSite=Lax): state-changing requests must carry a custom
        # header (cross-site pages cannot add it without a CORS preflight we refuse) and, when the browser
        # states an origin, it must be one we serve.
        if request.method in UNSAFE and request.url.path.startswith("/api/"):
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

    def current(request: Request) -> Principal:
        token = request.cookies.get(SESSION_COOKIE)
        s = db.session(token_hash(token)) if token and len(token) <= 128 else None
        if not s:
            raise HTTPException(401, "Sign in required.")
        return Principal(s["user_id"], s["org_id"], s["role"], s["email"], s["display_name"], s["org_name"])

    def admin(p: Principal = Depends(current)) -> Principal:
        if not p.is_admin:
            raise HTTPException(403, "Only organization owners and admins can change this.")
        return p

    def run_for(run_id: str, p: Principal) -> dict:
        """The only way handlers reach a run: unknown and other-tenant runs are indistinguishable (404)."""
        run = db.get_run_for_org(run_id, p.org_id) if RUN_ID.match(run_id) else None
        if not run:
            raise HTTPException(404, "Run not found.")
        return run

    def set_session(resp: Response, user_id: str, org_id: str) -> None:
        token, digest = new_session_token()
        db.create_session(digest, user_id, org_id, settings.session_ttl_s)
        resp.set_cookie(SESSION_COOKIE, token, max_age=int(settings.session_ttl_s), httponly=True,
                        secure=settings.cookie_secure, samesite="lax", path="/")

    def me_payload(p: Principal) -> dict:
        org = db.get_org(p.org_id) or {}
        return {
            "user": {"email": p.email, "display_name": p.display_name},
            "org": {"id": p.org_id, "name": org.get("name", p.org_name), "role": p.role,
                    "brand_accent": org.get("brand_accent"), "report_footer": org.get("report_footer", ""),
                    "white_label": org.get("white_label", False)},
            "prefs": db.get_prefs(p.user_id),
        }

    # ---------- public ----------
    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__}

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
        return me_payload(Principal(ids["user_id"], ids["org_id"], "owner", email, display, org_name))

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
            raise HTTPException(401, "Email or password is incorrect.")
        throttle.success(keys[0])
        set_session(response, user["id"], membership["org_id"])
        return me_payload(Principal(user["id"], membership["org_id"], membership["role"], user["email"],
                                    user["display_name"], ""))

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

    # ---------- runs (always scoped to the caller's organization) ----------
    @app.get("/api/config")
    def config(p: Principal = Depends(current)):
        ai = settings.ai
        return {
            "ai": {"provider": ai.provider, "model": ai.model, "configured": ai.configured, "missing": ai.missing,
                   "price_in_per_mtok": ai.price_in_per_mtok, "price_out_per_mtok": ai.price_out_per_mtok},
            "limits": {"max_steps": settings.max_steps_cap, "max_seconds": settings.max_seconds_cap,
                       "max_ai_cost_usd": settings.max_ai_cost_cap_usd,
                       "max_concurrent_runs": settings.max_concurrent_runs,
                       "max_active_runs_per_org": settings.max_active_runs_per_org},
            "allowed_private_targets": settings.allowed_private_targets,
        }

    @app.post("/api/runs", status_code=201)
    def create_run(req: RunRequest, p: Principal = Depends(current)):
        if not req.authorization_confirmed:
            raise HTTPException(400, "You must confirm you own or are authorized to test this website.")
        if req.planner == "ai" and not settings.ai.configured:
            raise HTTPException(409, {"message": "AI planner is not configured.", "missing": settings.ai.missing})
        # Capacity first: cheap, and it avoids resolving targets for requests that cannot run.
        if db.count_active(p.org_id) >= settings.max_active_runs_per_org:
            raise HTTPException(429, "Your organization already has the maximum number of active runs.")
        if db.count_active() >= settings.max_concurrent_runs + settings.max_queued_runs:
            raise HTTPException(429, "Too many active runs. Try again later.")
        try:
            limits = BudgetLimits.validated(req.max_steps, req.max_seconds, req.max_ai_cost_usd, settings)
            target = validate_target(req.target_url, settings)
        except (BudgetError, ScopeError) as exc:
            raise HTTPException(400, str(exc)) from exc
        if req.planner == "ai" and limits.max_ai_cost_usd <= 0:
            raise HTTPException(400, "AI planner needs max_ai_cost_usd > 0.")
        run_id = db.create_run(org_id=p.org_id, created_by=p.user_id, target_url=target.url, origin=target.origin,
                               planner=req.planner, limits=limits)
        db.add_event(run_id, "info", "Run accepted", {
            "origin": target.origin, "resolved": list(target.addresses), "approved_local_fixture": target.private_allowed,
        })
        runner.submit(RunContext(run_id, target, limits, req.planner, settings, db, ai_client=runner.ai_client))
        return db.get_run_for_org(run_id, p.org_id)

    @app.get("/api/overview")
    def overview(p: Principal = Depends(current)):
        return db.overview(p.org_id)

    @app.get("/api/runs")
    def list_runs(p: Principal = Depends(current)):
        return {"runs": db.list_runs(p.org_id)}

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str, p: Principal = Depends(current)):
        run = run_for(run_id, p)
        return {**run, "steps": db.steps(run_id), "findings": db.findings(run_id), "events": db.events(run_id)}

    @app.post("/api/runs/{run_id}/cancel")
    def cancel_run(run_id: str, p: Principal = Depends(current)):
        run = run_for(run_id, p)
        if run["status"] in TERMINAL:
            raise HTTPException(409, f"Run already {run['status']}.")
        runner.cancel(run_id)
        return db.get_run_for_org(run_id, p.org_id)

    def artifact_integrity(run_id: str, steps: list[dict]) -> list[dict]:
        out = []
        art_dir = settings.data_dir / "artifacts" / run_id
        for s in steps:
            if s.get("screenshot"):
                path = art_dir / s["screenshot"]
                actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
                out.append({"name": s["screenshot"], "sha256_recorded": s["screenshot_sha256"],
                            "sha256_current": actual, "intact": actual == s["screenshot_sha256"]})
        return out

    @app.get("/api/runs/{run_id}/report.json")
    def report(run_id: str, p: Principal = Depends(current)):
        run = run_for(run_id, p)
        steps = db.steps(run_id)
        org = db.get_org(p.org_id) or {}
        body = {
            "schema": "siteveriq.report.v1",
            "generator": None if org.get("white_label") else f"siteveriq {__version__}",
            "organization": {"name": org.get("name"), "brand_accent": org.get("brand_accent"),
                             "report_footer": org.get("report_footer", "")},
            "run": run,
            "findings": db.findings(run_id),
            "steps": steps,
            "events": db.events(run_id),
            "artifacts": artifact_integrity(run_id, steps),
            "notes": [
                "Findings are derived deterministically from browser observations; each carries its evidence.",
                "Accessibility checks are an automated subset (WCAG 1.1.1, 1.3.1, 2.4.2, 3.1.1, 4.1.2), not a full audit.",
            ],
        }
        return JSONResponse(body, headers={"Content-Disposition": f'attachment; filename="siteveriq-{run_id}.json"'})

    @app.get("/api/runs/{run_id}/report.html")
    def report_html(run_id: str, lang: Literal["en", "ar"] = "en", p: Principal = Depends(current)):
        run = run_for(run_id, p)
        org = db.get_org(p.org_id) or {}
        steps = db.steps(run_id)
        doc = render_report(run, db.findings(run_id), steps, artifact_integrity(run_id, steps), org, lang)
        return HTMLResponse(doc, headers={
            "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; "
                                       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            "Content-Disposition": f'inline; filename="siteveriq-{run_id}.html"',
        })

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

    return app


REPORT_TEXT = {
    "en": {"title": "Quality report", "target": "Target", "status": "Status", "started": "Created",
           "findings": "Findings", "none": "No findings recorded.", "steps": "Steps", "evidence": "Evidence",
           "intact": "intact", "altered": "ALTERED", "missing": "missing", "generated": "Generated by SiteVeriq",
           "severity": {"high": "High", "medium": "Medium", "low": "Low", "info": "Info"},
           "note": "Findings are derived deterministically from browser observations; each carries its evidence."},
    "ar": {"title": "تقرير الجودة", "target": "الهدف", "status": "الحالة", "started": "أُنشئ",
           "findings": "النتائج", "none": "لم تُسجَّل أي نتائج.", "steps": "الخطوات", "evidence": "الدليل",
           "intact": "سليم", "altered": "مُعدَّل", "missing": "مفقود", "generated": "أُنشئ بواسطة SiteVeriq",
           "severity": {"high": "عالية", "medium": "متوسطة", "low": "منخفضة", "info": "معلومة"},
           "note": "النتائج مستمدة بشكل حتمي من ملاحظات المتصفح؛ وكل نتيجة مرفقة بدليلها."},
}


def render_report(run: dict, findings: list[dict], steps: list[dict], artifacts: list[dict], org: dict,
                  lang: str) -> str:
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
            f'<p class="m" dir="ltr">{e(f.get("url"))}</p></li>'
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
    generated = "" if org.get("white_label") else f'<p class="m">{e(t["generated"])} {e(__version__)}</p>'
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
.f p{{margin:4px 0}} .sev{{display:inline-block;border:1px solid currentColor;border-radius:99px;padding:0 8px;font-size:.8rem;font-weight:700}}
.sev-high{{color:#a8261b}} .sev-medium{{color:#7f4a00}} .sev-low{{color:#1d5a8f}} .sev-info{{color:#4a5e53}}
table{{width:100%;border-collapse:collapse;font-size:.9rem}} td,th{{border-bottom:1px solid #d6dfd5;padding:6px;text-align:start;vertical-align:top}}
dl{{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px}} dt{{color:#4a5e53}} dd{{margin:0}}
footer{{margin-top:32px;border-top:1px solid #d6dfd5;padding-top:12px}}
@media print{{a{{color:inherit;text-decoration:none}}}}
</style></head><body>
<header><p class="m">{brand}</p><h1>{e(t["title"])}</h1></header>
<dl><dt>{e(t["target"])}</dt><dd dir="ltr" class="m">{e(run["target_url"])}</dd>
<dt>{e(t["status"])}</dt><dd>{e(run["status"])}</dd><dt>{e(t["started"])}</dt><dd dir="ltr">{e(when)}</dd></dl>
<h2>{e(t["findings"])} ({len(findings)})</h2>
{"<ul>" + "".join(rows) + "</ul>" if rows else f"<p>{e(t['none'])}</p>"}
<h2>{e(t["steps"])} ({len(steps)})</h2>
<table><thead><tr><th>#</th><th>URL</th><th>HTTP</th><th></th><th>{e(t["evidence"])}</th></tr></thead>
<tbody>{"".join(step_rows)}</tbody></table>
<footer><p>{e(t["note"])}</p>{f"<p>{footer}</p>" if footer else ""}{generated}</footer>
</body></html>"""


def app_factory() -> FastAPI:  # uvicorn --factory siteveriq.api:app_factory
    return create_app()
