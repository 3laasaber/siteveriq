"""Plumbing shared by the labs: sessions, response headers, static files, error pages, state reset."""

import hashlib
import re
import secrets
from html import escape
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware

ASSETS = Path(__file__).parent / "assets"
STRICT_CSP = ("default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'self'; "
              "frame-ancestors 'none'; form-action 'self'")
# No script restriction, so injected markup can run: used only where unescaped output is one of the faults.
LOOSE_CSP = "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
LOOPBACK = {"127.0.0.1", "::1"}


def e(value) -> str:
    return escape(str(value), quote=True)


def variant(source: str, fixed: bool) -> str:
    """Resolve ``#if fixed`` / ``#else`` / ``#end`` lines so that nothing about them reaches the browser."""
    out, keep = [], True
    for line in source.splitlines():
        mark = line.strip()
        if mark == "#if fixed":
            keep = fixed
        elif mark == "#else":
            keep = not keep
        elif mark == "#end":
            keep = True
        elif keep:
            out.append(line)
    return "\n".join(out) + "\n"


def local_path(target: str | None, default: str) -> str:
    """A redirect target on this site, or the default."""
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return default
    parts = urlsplit(target)
    return default if parts.scheme or parts.netloc else target


def valid_email(value: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+", value))


def go(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


class Edge:
    """Outermost layer: session cookie, security headers, HEAD support and the 500 page."""

    def __init__(self, app, lab):
        self.app, self.lab = app, lab

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        lab = self.lab
        jar = SimpleCookie()
        for key, value in scope["headers"]:
            if key == b"cookie":
                try:
                    jar.load(value.decode("latin-1"))
                except Exception:
                    pass
        sid = jar[lab.cookie].value if lab.cookie in jar else None
        data = lab.sessions.get(sid)
        known = data is not None
        if data is None:
            data = {}
        started = False
        inner = dict(scope)
        inner["state"] = {**scope.get("state", {}), "sess": data}
        if scope["method"] == "HEAD":
            inner["method"] = "GET"

        async def out(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                message = {**message, "headers": list(message["headers"]) + self.headers(sid, data, known)}
            await send(message)

        try:
            await self.app(inner, receive, out)
        except Exception as error:
            if started:
                raise
            await lab.crash_page(Request(inner), error)(inner, receive, out)

    def headers(self, sid, data, known):
        lab = self.lab
        found = [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
                 (b"referrer-policy", b"strict-origin-when-cross-origin"),
                 (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                 (b"content-security-policy", lab.csp.encode())]
        rotate = data.pop("_rotate", False)
        if known and (rotate or not data):
            lab.sessions.pop(sid, None)
        if data and (rotate or not known):
            sid = secrets.token_urlsafe(24)
            lab.sessions[sid] = data
            found.append((b"set-cookie", f"{lab.cookie}={sid}; Path=/; HttpOnly; SameSite=Lax".encode()))
        elif known and not data:
            found.append((b"set-cookie", f"{lab.cookie}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax".encode()))
        return found


class Lab:
    """Holds one application, its sessions and its in-memory data."""

    def __init__(self, name: str, fixed: bool, cookie: str, seed, icon: str, csp: str = STRICT_CSP):
        self.name, self.fixed, self.cookie, self.seed, self.csp = name, fixed, cookie, seed, csp
        self.sessions: dict[str, dict] = {}
        self.db = seed()
        self.files: dict[str, tuple[str, str]] = {}
        self.not_found = lambda request: HTMLResponse("<h1>Page not found</h1>", 404)
        self.crash_page = lambda request, error: HTMLResponse("<h1>Something went wrong</h1>", 500)
        app = self.app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        app.add_middleware(GZipMiddleware, minimum_size=900)
        app.add_middleware(Edge, lab=self)

        @app.exception_handler(HTTPException)
        async def http_error(request: Request, error: HTTPException):
            if error.status_code in (404, 405):
                return self.not_found(request)
            return HTMLResponse(f"<h1>{e(error.detail)}</h1>", error.status_code)

        @app.post("/__lab/reset")
        async def reset(request: Request):
            if not request.client or request.client.host not in LOOPBACK:
                return self.not_found(request)
            self.db = self.seed()
            self.sessions.clear()
            return Response(status_code=204)

        @app.get("/favicon.ico")
        async def favicon():
            return Response(icon, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})

        @app.get("/robots.txt")
        async def robots():
            return Response("User-agent: *\nAllow: /\n", media_type="text/plain")

        @app.get("/static/{name}")
        async def static(name: str, request: Request):
            if name not in self.files:
                return self.not_found(request)
            text, kind = self.files[name]
            return Response(text, media_type=kind, headers={"Cache-Control": "public, max-age=3600"})

    def asset(self, file: str, served_as: str, extra: dict[str, str] | None = None) -> str:
        """Register a CSS or JS file and return its versioned URL."""
        text = variant((ASSETS / file).read_text("utf-8"), self.fixed)
        for old, new in (extra or {}).items():
            text = text.replace(old, new)
        self.files[served_as] = (text, "text/css" if file.endswith(".css") else "text/javascript")
        return f"/static/{served_as}?v={hashlib.sha256(text.encode()).hexdigest()[:8]}"


def sess(request: Request) -> dict:
    return request.state.sess


async def fields(request: Request) -> dict[str, str]:
    """Posted form fields as trimmed text; the last value wins, uploads are ignored."""
    return {k: v.strip() for k, v in (await request.form()).multi_items() if isinstance(v, str)}
