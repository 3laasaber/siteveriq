"""Authorized security assessment: does the site let harmless test input do something it should not?

It asks, it never breaks in. Limits a customer cannot change: only a hostname whose control is proven, and only an
approved local copy of a site (no live site: that needs the owner's decision first), one assessment per site and per
organization at a time, GET and TRACE requests only, no redirects followed, pinned addresses, a fixed pace, a fixed
number of requests and a fixed time. It stops by itself when the site is in trouble or the proof of ownership is gone,
and when anyone in the organization presses stop.

Every finding is made twice, the second time with a new marker, and compared with what the page does normally.
"""

from __future__ import annotations

import http.client
import json
import logging
import re
import socket
import ssl
import threading
import time
import uuid
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Callable
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import audit
from . import monitoring as mon
from .config import Settings
from .domains import canonical_host, covers, fixture_port
from .scope import ScopeError, Target, looks_destructive, normalize_url, same_origin, validate_target
from .security_checks import SQL_ERROR_PATTERNS, STACK_TRACE_PATTERNS

log = logging.getLogger("siteveriq.assessment")
MAX_REQUESTS = 300
MAX_SECONDS = 180
PER_SECOND = 10
MAX_PAGES = 25
PER_FOLDER = 3  # /product/a, /product/b, /product/c are enough of one kind
MAX_POINTS = 40
TIMEOUT_S = 10.0
MAX_BODY = 500_000
AGENT = "IronEye-Assessment/1 (authorized by the site owner)"
TESTS = ("markup", "sql_error", "open_redirect", "cors", "host_header", "listing", "trace", "error_details")
SEVERITY = {"markup": "high", "sql_error": "high", "open_redirect": "medium", "cors": "high", "host_header": "medium",
            "listing": "medium", "trace": "low", "error_details": "medium"}
REDIRECT_NAME = re.compile(r"^(next|url|uri|to|goto|dest(ination)?|continue|back|return(_?(to|url))?|redirect(_?(to|uri|url))?|target)$", re.I)
SQL_ERRORS = [*SQL_ERROR_PATTERNS, re.compile(r"unterminated quoted string", re.I), re.compile(r'near ".{0,40}?": syntax error', re.I),
              re.compile(r'unrecognized token: "', re.I)]
LISTING = re.compile(r"<title>\s*(Index of /|Directory listing for /)", re.I)


class Halted(Exception):
    pass


@dataclass
class Reply:
    path: str
    status: int
    headers: dict[str, str]
    body: str

    @property
    def is_html(self) -> bool:
        return "html" in self.headers.get("content-type", "text/html")

    @property
    def location(self) -> str:
        return self.headers.get("location", "") if 300 <= self.status < 400 else ""


@dataclass
class Page(HTMLParser):
    """The links, GET forms and files of a page, and the names of its elements."""
    html: str
    links: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    forms: list[tuple[str, list[tuple[str, str]]]] = field(default_factory=list)
    tags: set[str] = field(default_factory=set)
    asks_password: bool = False

    def __post_init__(self) -> None:
        HTMLParser.__init__(self)
        self.form: tuple[str, list[tuple[str, str]]] | None = None
        self.feed(self.html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        self.tags.add(tag)
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag in ("script", "img") and a.get("src") or tag == "link" and a.get("href"):
            self.files.append(a.get("src") or a["href"])
        elif tag == "form":
            self.form = (a.get("action", ""), []) if a.get("method", "get").lower() == "get" else None
            if self.form:
                self.forms.append(self.form)
        elif tag in ("input", "select", "textarea"):
            self.asks_password = self.asks_password or a.get("type") == "password"
            if self.form and a.get("name") and a.get("type") not in ("password", "file", "submit", "button", "image", "reset"):
                self.form[1].append((a["name"], a.get("value") or "1"))

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self.form = None


def path_of(url: str) -> str:
    p = urlsplit(url)
    return (p.path or "/") + (f"?{p.query}" if p.query else "")


def with_value(path: str, name: str, value: str) -> str:
    p = urlsplit(path)
    return f"{p.path}?{urlencode([(k, value if k == name else v) for k, v in parse_qsl(p.query, keep_blank_values=True)])}"


def around(text: str, needle: str, room: int = 70) -> str:
    i = text.lower().find(needle.lower())
    return " ".join(text[max(0, i - room):i + len(needle) + room].split()) if i >= 0 else ""


def matched(patterns: list[re.Pattern], text: str) -> str:
    return next((m[0][:120] for p in patterns if (m := p.search(text))), "")


class Assessment:
    def __init__(self, aid: str, target: Target, allowed: Callable[[], bool], save: Callable[[dict], None]):
        self.id, self.target, self.allowed, self.save = aid, target, allowed, save
        self.stop, self.why = threading.Event(), "finished"
        self.guard = threading.Lock()
        self.began = self.asked = self.saved = self.last = time.monotonic()
        self.requests = self.failed_in_a_row = 0
        self.max_requests, self.max_seconds = MAX_REQUESTS, MAX_SECONDS
        self.doing = "pages"
        self.pages: dict[str, Page] = {}
        self.points: dict[tuple[str, str], str] = {}  # (path without values, field) -> an address that uses it
        self.folders: set[str] = set()
        self.tests = {k: {"places": 0, "found": 0, "state": "waiting"} for k in TESTS}
        self.findings: list[dict] = []
        self.replies_with_details: dict[str, str] = {}

    # ---------- limits ----------
    def halt(self, why: str) -> None:
        with self.guard:
            if not self.stop.is_set():
                self.why = why
                self.stop.set()

    def gate(self) -> None:
        """Passed before every single request."""
        now = time.monotonic()
        if self.requests >= self.max_requests:
            self.halt("requests")
        elif now - self.began > self.max_seconds:
            self.halt("time")
        elif now - self.asked > 5 or not self.requests:
            self.asked = now
            if not self.allowed():
                self.halt("not_verified")
        if self.stop.is_set() or self.stop.wait(max(0.0, self.last + 1 / PER_SECOND - now)):
            raise Halted(self.why)
        self.last = time.monotonic()
        self.requests += 1
        if self.last - self.saved > 0.5:
            self.saved = self.last
            self.save(self.summary())

    def ask(self, path: str, headers: dict[str, str] | None = None, method: str = "GET") -> Reply | None:
        """One request to the address that was checked. A redirect is an answer and is never followed."""
        if method not in ("GET", "TRACE") or looks_destructive(path):
            raise ValueError("not a reading request")
        self.gate()
        t = self.target
        host = t.host + ("" if t.port == {"http": 80, "https": 443}[t.scheme] else f":{t.port}")
        conn = http.client.HTTPConnection(t.host, t.port, timeout=TIMEOUT_S)
        try:
            conn.sock = socket.create_connection((t.addresses[0], t.port), timeout=TIMEOUT_S)
            if t.scheme == "https":
                conn.sock = ssl.create_default_context().wrap_socket(conn.sock, server_hostname=t.host)
            conn.request(method, path, headers={"Host": host, "User-Agent": AGENT, "Accept": "text/html,*/*;q=0.5", **(headers or {})})
            r = conn.getresponse()
            reply = Reply(path, r.status, {k.lower(): v for k, v in r.getheaders()}, r.read(MAX_BODY).decode("utf-8", "replace"))
        except (OSError, http.client.HTTPException, ValueError):
            self.failed_in_a_row += 1
            if self.failed_in_a_row >= 5:
                self.halt("errors")
            return None
        finally:
            conn.close()
        self.failed_in_a_row = self.failed_in_a_row + 1 if reply.status in (429, 502, 503, 504) else 0
        if self.failed_in_a_row >= 5:
            self.halt("errors")
        if reply.status >= 500 and (text := matched(STACK_TRACE_PATTERNS, reply.body)):
            self.replies_with_details.setdefault(urlsplit(path).path, path)
        return reply

    # ---------- what the site has ----------
    def discover(self) -> None:
        queue, seen, folders = [path_of(self.target.url)], set(), {}
        while queue and len(self.pages) < MAX_PAGES:
            path = queue.pop(0)
            p = urlsplit(path)
            kind = (p.path.rsplit("/", 1)[0], tuple(sorted(k for k, _ in parse_qsl(p.query, keep_blank_values=True))))
            if path in seen or folders.get(kind, 0) >= PER_FOLDER and kind[0]:
                continue
            seen.add(path)
            r = self.ask(path)
            if r is None:
                continue
            base = self.target.origin + path
            if r.location:
                queue += self.inside(base, [r.location])
                continue
            if r.status != 200 or not r.is_html:
                continue
            folders[kind] = folders.get(kind, 0) + 1
            page = self.pages[path] = Page(r.body)
            forms = [urljoin(base, action).split("?")[0] + "?" + urlencode(fields) for action, fields in page.forms if fields]
            for address in self.inside(base, [*page.links, *forms, path]):
                q = urlsplit(address)
                for name, _ in parse_qsl(q.query, keep_blank_values=True):
                    if len(self.points) < MAX_POINTS:
                        self.points.setdefault((q.path, name), address)
            queue += self.inside(base, page.links)
            for f in self.inside(base, page.files):
                parts = urlsplit(f).path.split("/")[1:-1]
                self.folders |= {"/" + "/".join(parts[:i]) + "/" for i in range(1, len(parts) + 1)}

    def inside(self, base: str, links: list[str]) -> list[str]:
        out = []
        for link in links:
            try:
                url = normalize_url(urljoin(base, link))
            except ValueError:
                continue
            path = path_of(url)
            if same_origin(url, self.target) and path.isascii() and not looks_destructive(path) and not any(c.isspace() for c in path):
                out.append(path)
        return out

    # ---------- the tests ----------
    def report(self, kind: str, path: str, name: str, observed: str, headers: dict[str, str] | None = None, method: str = "GET", sent: str = "") -> None:
        self.findings.append({"kind": kind, "severity": SEVERITY[kind], "path": urlsplit(path).path, "field": name, "observed": observed[:300],
                              "request": {"method": method, "path": path[:500], "headers": headers or {}}, "sent": sent[:200], "times": 2})
        self.tests[kind]["found"] += 1

    def twice(self, kind: str, probe: Callable[[str], tuple[str, Reply | None, dict]], seen: Callable[[str, Reply], str], name: str = "") -> None:
        """Report only what happens again with another marker."""
        self.tests[kind]["places"] += 1
        for last in (False, True):
            mark = "iye" + uuid.uuid4().hex[:10]
            sent, reply, extra = probe(mark)
            observed = seen(mark, reply) if reply else ""
            if not observed:
                return
            if last:
                self.report(kind, reply.path, name, observed, sent=sent, **extra)

    def test_markup(self) -> None:
        for (_, name), address in self.points.items():
            def probe(mark: str, address=address, name=name):
                value = f"\"'><{mark}>"
                return value, self.ask(with_value(address, name, value)), {}
            self.twice("markup", probe, lambda mark, r: around(r.body, f"<{mark}>") if r.is_html and mark in Page(r.body).tags else "", name)

    def test_sql_error(self) -> None:
        for (_, name), address in self.points.items():
            value = dict(parse_qsl(urlsplit(address).query, keep_blank_values=True)).get(name, "") or "1"
            normal: list[Reply | None] = []

            def seen(mark: str, r: Reply, address=address, normal=normal) -> str:
                text = matched(SQL_ERRORS, r.body)
                if text and not normal:
                    normal.append(self.ask(address))
                return "" if not text or not normal[0] or matched(SQL_ERRORS, normal[0].body) else text
            self.twice("sql_error", lambda mark, address=address, name=name, value=value: (value + "'", self.ask(with_value(address, name, value + "'")), {}), seen, name)

    def test_open_redirect(self) -> None:
        for (_, name), address in self.points.items():
            if not REDIRECT_NAME.match(name):
                continue
            for start in ("https://", "//"):
                before = self.tests["open_redirect"]["found"]

                def probe(mark: str, start=start, address=address, name=name):
                    value = f"{start}{mark}.invalid/"
                    return value, self.ask(with_value(address, name, value)), {}
                self.twice("open_redirect", probe, lambda mark, r: f"HTTP {r.status}, Location: {r.location}" if urlsplit(r.location).hostname == f"{mark}.invalid" else "", name)
                if self.tests["open_redirect"]["found"] > before:
                    break

    def test_cors(self) -> None:
        for path in list(self.pages)[:8]:
            def probe(mark: str, path=path):
                h = {"Origin": f"https://{mark}.invalid"}
                return h["Origin"], self.ask(path, h), {"headers": h}

            def seen(mark: str, r: Reply) -> str:
                who, creds = r.headers.get("access-control-allow-origin", ""), r.headers.get("access-control-allow-credentials", "")
                return f"Access-Control-Allow-Origin: {who}; Access-Control-Allow-Credentials: true" if who == f"https://{mark}.invalid" and creds.lower() == "true" else ""
            before = len(self.findings)
            self.twice("cors", probe, seen)
            if len(self.findings) > before:  # one setting of the server
                return

    def test_host_header(self) -> None:
        for path in sorted(self.pages, key=lambda p: not self.pages[p].asks_password)[:5]:
            def probe(mark: str, path=path):
                h = {"X-Forwarded-Host": f"{mark}.invalid"}
                return h["X-Forwarded-Host"], self.ask(path, h), {"headers": h}

            def seen(mark: str, r: Reply) -> str:
                page = Page(r.body) if r.is_html else None
                used = [r.location, *([*page.links, *page.files, *(a for a, _ in page.forms)] if page else [])]
                return next((u for u in used if (urlsplit(u).hostname or "") == f"{mark}.invalid"), "")
            before = len(self.findings)
            self.twice("host_header", probe, seen)
            if len(self.findings) > before:
                return

    def test_listing(self) -> None:
        for folder in sorted(self.folders)[:10]:
            self.twice("listing", lambda mark, folder=folder: ("", self.ask(folder), {}), lambda mark, r: matched([LISTING], r.body) if r.status == 200 else "")

    def test_trace(self) -> None:
        def probe(mark: str):
            h = {"X-Ironeye": mark}
            return mark, self.ask("/", h, "TRACE"), {"headers": h, "method": "TRACE"}
        self.twice("trace", probe, lambda mark, r: f"HTTP 200, X-Ironeye: {mark}" if r.status == 200 and mark in r.body and "message/http" in r.headers.get("content-type", "") else "")

    def test_error_details(self) -> None:
        """Server errors met on the way that show the program's inside."""
        self.tests["error_details"]["places"] = self.requests
        for path in list(self.replies_with_details.values())[:10]:
            r = self.ask(path)
            if r and r.status >= 500 and (text := matched(STACK_TRACE_PATTERNS, r.body)):
                self.report("error_details", path, "", f"HTTP {r.status}: {text}")

    # ---------- the whole ----------
    def summary(self) -> dict:
        return {"doing": self.doing, "requests": self.requests, "pages": len(self.pages), "fields": len(self.points),
                "seconds": round(time.monotonic() - self.began, 1), "tests": self.tests, "findings": self.findings}

    def run(self) -> tuple[str, dict]:
        try:
            self.discover()
            for key in TESTS:
                self.doing, test = key, self.tests[key]
                test["state"] = "running"
                getattr(self, f"test_{key}")()
                test["state"] = "done" if test["places"] else "nothing_to_test"
            if not self.pages:
                self.halt("no_pages")
        except Halted:
            for test in self.tests.values():
                if test["state"] in ("running", "waiting"):
                    test["state"] = "not_finished"
        self.doing = ""
        return self.why, self.summary()


class Assessments:
    def __init__(self, db, settings: Settings):
        self.db, self.settings = db, settings
        self.running: dict[str, tuple[str, str, Assessment]] = {}
        self.guard = threading.Lock()
        db._exec("UPDATE assessments SET status='stopped', reason='restart', ended_at=? WHERE status='running'", (time.time(),))

    def rows(self, sql: str, args: tuple) -> list[dict]:
        found = [dict(r) for r in self.db._exec(sql, args).fetchall()]
        return [{**d, "result": json.loads(d.pop("result_json"))} for d in found]

    def hosts(self, org: str) -> list[str]:
        """Proven and an approved local copy: both, always."""
        return [h for h in self.db.verified_hostnames(org) if fixture_port(h, self.settings)]

    def may(self, org: str, host: str) -> bool:
        return covers(self.db.verified_hostnames(org), host)

    def start(self, org: str, user: str, name: str, host: str) -> dict:
        if not self.may(org, host):
            raise HTTPException(403, {"code": "domain_not_verified", "message": f"Prove that you control {host} first.", "host": host})
        try:
            target = validate_target(mon.probe_url(host, self.settings), self.settings)
        except ScopeError as exc:
            raise HTTPException(400, str(exc)) from None
        if not target.private_allowed:
            raise HTTPException(403, {"code": "local_copy_only", "message": "The security assessment only runs on an approved local copy of a site. Live sites are checked by reading only."})
        aid = uuid.uuid4().hex
        job = Assessment(aid, target, lambda: self.may(org, host), lambda result: self.save(aid, result))
        with self.guard:
            if any(o == org or h == host for o, h, _ in self.running.values()):
                raise HTTPException(409, {"code": "busy", "message": "Another assessment is running. Try again when it has ended."})
            self.running[aid] = (org, host, job)
        self.db._exec("INSERT INTO assessments (id,org_id,hostname,status,result_json,by_user,by_name,created_at) VALUES (?,?,?,?,?,?,?,?)",
                      (aid, org, host, "running", json.dumps(job.summary()), user, name, time.time()))
        threading.Thread(target=self._run, args=(job,), daemon=True, name=f"assess-{aid[:8]}").start()
        return self.get(org, aid)

    def _run(self, job: Assessment) -> None:
        status, why, result = "failed", "internal", None
        try:
            why, result = job.run()
            status = "finished" if why == "finished" else "stopped"
        except Exception:
            log.exception("assessment failed")
        finally:
            with self.guard:
                self.running.pop(job.id, None)
            self.db._exec("UPDATE assessments SET status=?, reason=?, result_json=?, ended_at=? WHERE id=?",
                          (status, why, json.dumps(result or job.summary()), time.time(), job.id))

    def save(self, aid: str, result: dict) -> None:
        self.db._exec("UPDATE assessments SET result_json=? WHERE id=? AND status='running'", (json.dumps(result), aid))

    def get(self, org: str, aid: str) -> dict:
        if rows := self.rows("SELECT * FROM assessments WHERE org_id=? AND id=?", (org, aid)):
            return rows[0]
        raise HTTPException(404, "Assessment not found.")

    def halt(self, org: str, aid: str) -> dict:
        self.get(org, aid)
        with self.guard:
            job = self.running.get(aid)
        if job:
            job[2].halt("by_person")
        return self.get(org, aid)


class AssessmentRequest(BaseModel):
    host: str = Field(max_length=300)
    authorization_confirmed: bool = False


def register_assessment_routes(app: FastAPI, db, settings: Settings, current: Callable, verified_admin: Callable) -> Assessments:
    jobs = Assessments(db, settings)

    @app.get("/api/assessments")
    def assessment_list(p=Depends(current)):
        return {"assessments": jobs.rows("SELECT * FROM assessments WHERE org_id=? ORDER BY created_at DESC LIMIT 20", (p.org_id,)),
                "hosts": jobs.hosts(p.org_id), "max_requests": MAX_REQUESTS, "max_seconds": MAX_SECONDS, "per_second": PER_SECOND}

    @app.post("/api/assessments", status_code=201)
    def assessment_start(req: AssessmentRequest, p=Depends(verified_admin)):
        if not req.authorization_confirmed:
            raise HTTPException(400, "You must confirm that you may test the security of this website.")
        a = jobs.start(p.org_id, p.user_id, p.display_name or p.email, canonical_host(req.host))
        audit.log_event("assessment.started", org_id=p.org_id, user_id=p.user_id, resource_type="domain", resource_id=a["hostname"])
        return a

    @app.get("/api/assessments/{aid}")
    def assessment_get(aid: str, p=Depends(current)):
        return jobs.get(p.org_id, aid)

    @app.post("/api/assessments/{aid}/stop")
    def assessment_stop(aid: str, p=Depends(current)):
        audit.log_event("assessment.stopped", org_id=p.org_id, user_id=p.user_id, resource_type="assessment", resource_id=aid)
        return jobs.halt(p.org_id, aid)

    return jobs
