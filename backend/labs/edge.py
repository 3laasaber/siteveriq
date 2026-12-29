"""A stand-in for Cloudflare, to test auto defense without an account: it serves the few API calls siteveriq.edge uses,
as Cloudflare's published OpenAPI description defines them, and really passes visitors on to a site with the rules applied.

It is NOT Cloudflare. What works here still has to be tried once with a real zone and token.

    python -m labs.edge --origin http://127.0.0.1:8100 --port 8300
    SITEVERIQ_CLOUDFLARE_API=http://127.0.0.1:8300/client/v4
"""

from __future__ import annotations

import argparse
import re
import uuid
from typing import Literal

import httpx
import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

TOKEN = "stand-in-token-for-local-tests-0001"
PHASE = "http_response_headers_transform"
HOP = {"content-length", "transfer-encoding", "connection", "content-encoding", "keep-alive"}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SetHeader(Strict):
    operation: Literal["set", "add"]
    value: str = Field(min_length=1)


class Headers(Strict):
    headers: dict[str, SetHeader] = Field(min_length=1)


class Rule(Strict):
    action: Literal["rewrite"]
    action_parameters: Headers
    expression: str = Field(min_length=1)
    description: str = ""
    enabled: bool = True
    ref: str = Field(min_length=1)


class Ruleset(Strict):
    name: str = Field(min_length=1)
    kind: Literal["zone"]
    phase: Literal["http_response_headers_transform"]
    rules: list[Rule] = []


class Setting(Strict):
    value: str


def create_app(origin: str, zone_name: str = "127.0.0.1") -> FastAPI:
    app = FastAPI()
    zone = uuid.uuid4().hex
    s = app.state
    s.zone, s.ruleset, s.settings, s.log = zone, None, {"security_level": "medium", "always_use_https": "off"}, []
    s.ignore_rules = False  # as when the hostname does not go through the proxy
    s.break_site = False  # as when a rule breaks the site

    def ok(result) -> JSONResponse:
        return JSONResponse({"success": True, "errors": [], "messages": [], "result": result})

    def no(status: int, code: int, message: str) -> JSONResponse:
        return JSONResponse({"success": False, "errors": [{"code": code, "message": message}], "messages": [], "result": None}, status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError):
        return no(400, 10001, str(exc.errors()[0]["msg"]))

    @app.middleware("http")
    async def auth(request: Request, call_next):
        if request.url.path.startswith("/client/v4"):
            s.log.append((request.method, request.url.path, str(request.url.query)))
            if request.headers.get("authorization") != f"Bearer {TOKEN}":
                return no(403, 9109, "Invalid access token")
        return await call_next(request)

    def rule_of(r: Rule) -> dict:
        return r.model_dump() | {"id": uuid.uuid4().hex, "version": "1"}

    @app.get("/client/v4/zones")
    def zones(name: str = ""):
        return ok([{"id": zone, "name": zone_name, "status": "active"}] if name in ("", zone_name) else [])

    @app.get("/client/v4/zones/{z}/rulesets/phases/{phase}/entrypoint")
    def entry(z: str, phase: str):
        return ok(s.ruleset) if z == zone and phase == PHASE and s.ruleset else no(404, 10003, "could not find entrypoint ruleset")

    @app.post("/client/v4/zones/{z}/rulesets")
    def make(z: str, body: Ruleset):
        if s.ruleset:
            return no(409, 20217, "a ruleset for this phase already exists")
        s.ruleset = {"id": uuid.uuid4().hex, "version": "1", "name": body.name, "kind": "zone", "phase": PHASE, "rules": [rule_of(r) for r in body.rules]}
        return ok(s.ruleset)

    @app.post("/client/v4/zones/{z}/rulesets/{rs}/rules")
    def add(z: str, rs: str, body: Rule, dry_run: bool = False):
        if not s.ruleset or s.ruleset["id"] != rs:
            return no(404, 10003, "could not find ruleset")
        if dry_run:
            return ok(None)
        s.ruleset["rules"].append(rule_of(body))
        return ok(s.ruleset)

    @app.delete("/client/v4/zones/{z}/rulesets/{rs}/rules/{rid}")
    def drop(z: str, rs: str, rid: str):
        left = [r for r in (s.ruleset or {}).get("rules", []) if r["id"] != rid]
        if not s.ruleset or s.ruleset["id"] != rs or len(left) == len(s.ruleset["rules"]):
            return no(404, 10003, "could not find rule")
        s.ruleset["rules"] = left
        return ok(s.ruleset)

    @app.get("/client/v4/zones/{z}/settings/{name}")
    def read(z: str, name: str):
        return ok({"id": name, "value": s.settings[name]}) if name in s.settings else no(400, 1007, "Invalid zone setting")

    @app.patch("/client/v4/zones/{z}/settings/{name}")
    def write(z: str, name: str, body: Setting):
        if name not in s.settings:
            return no(400, 1007, "Invalid zone setting")
        s.settings[name] = body.value
        return ok({"id": name, "value": body.value})

    @app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"])
    async def visitor(path: str, request: Request):
        if s.settings["security_level"] == "under_attack" and "clearance" not in request.cookies:
            return Response("<h1>Checking your browser</h1>", 403, media_type="text/html")
        async with httpx.AsyncClient(follow_redirects=False) as http:
            r = await http.request(request.method, f"{origin}/{path}", params=request.query_params, content=await request.body(),
                                   headers={k: v for k, v in request.headers.items() if k not in ("content-length", "accept-encoding")})
        rules = [] if s.ignore_rules or not s.ruleset else [x for x in s.ruleset["rules"] if x["enabled"]]
        if rules and s.break_site:
            return Response("broken", 520)
        out = Response(r.content, r.status_code)
        out.raw_headers = [(k.lower(), v) for k, v in r.headers.raw if k.lower().decode() not in HOP] + [(b"content-length", str(len(r.content)).encode())]
        for rule in rules:
            m = re.fullmatch(r'\(http\.host eq "([^"]+)"\)', rule["expression"])
            if m and m.group(1) == request.url.hostname:
                for name, h in rule["action_parameters"]["headers"].items():
                    out.headers[name] = h["value"]
        return out

    return app


if __name__ == "__main__":
    p = argparse.ArgumentParser(prog="labs.edge", description="A local stand-in for Cloudflare")
    p.add_argument("--origin", required=True)
    p.add_argument("--port", type=int, default=8300)
    p.add_argument("--zone", default="127.0.0.1")
    a = p.parse_args()
    print(f"stand-in for Cloudflare on http://127.0.0.1:{a.port} before {a.origin}; token: {TOKEN}", flush=True)
    uvicorn.run(create_app(a.origin, a.zone), host="127.0.0.1", port=a.port, log_level="warning")
