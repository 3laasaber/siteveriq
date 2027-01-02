"""The parts of Supabase that the online list uses, on this computer: its database, its sign-in service (GoTrue) and its web interface for
tables (PostgREST), in containers, behind one door that counts bytes. No account, no key of a real project, no internet at run time."""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ONLINE = Path(__file__).resolve().parents[2] / "online"
IMAGES = {"db": "postgres:17-alpine", "auth": "supabase/gotrue:v2.180.0", "rest": "postgrest/postgrest:v13.0.5"}
SECRET = "only-for-tests-on-this-computer-0123456789"
KEY = "sb_publishable_only_for_tests"
ROLES = """
create role anon nologin; create role authenticated nologin; create role service_role nologin bypassrls;
create role authenticator login noinherit password 'x'; grant anon, authenticated, service_role to authenticator;
create role supabase_auth_admin login createrole password 'x'; create schema auth authorization supabase_auth_admin;
alter role supabase_auth_admin set search_path = auth; grant create on database postgres to supabase_auth_admin;
grant usage on schema public to anon, authenticated, service_role;
-- As on a real project: everything that is made in public is open to these roles unless a migration closes it.
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant execute on functions to anon, authenticated, service_role;
"""


def sh(*a, **k) -> str:
    r = subprocess.run(a, capture_output=True, text=True, timeout=180, **k)
    if r.returncode:
        raise RuntimeError(f"{a[:4]}: {r.stderr[-1500:]}")
    return r.stdout.strip()


def jwt(**claims) -> str:
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    body = f"{part({'alg': 'HS256', 'typ': 'JWT'})}.{part(claims)}"
    return f"{body}.{base64.urlsafe_b64encode(hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).digest()).rstrip(b'=').decode()}"


class Stack:
    def __init__(self, name: str, site: Path | None = None):
        self.name, self.site, self.fail = name, site, None
        self.calls: list[tuple[str, int, int]] = []  # path, bytes in, bytes out
        self.boxes: dict[str, str] = {}
        sh("docker", "network", "create", name)
        try:
            self._run("db", 5432, "-e", "POSTGRES_PASSWORD=x")
            self._until(lambda: self.sql("select 1") == "1" and "init process complete" in subprocess.run(["docker", "logs", self.boxes["db"]], capture_output=True, text=True).stdout)
            self.sql(ROLES)
            auth = self._run("auth", 9999, *(x for e in (
                "GOTRUE_DB_DRIVER=postgres", "GOTRUE_DB_DATABASE_URL=postgres://supabase_auth_admin:x@db:5432/postgres", "API_EXTERNAL_URL=http://localhost", "GOTRUE_SITE_URL=http://localhost",
                "GOTRUE_API_HOST=0.0.0.0", "PORT=9999", f"GOTRUE_JWT_SECRET={SECRET}", "GOTRUE_JWT_AUD=authenticated", "GOTRUE_JWT_DEFAULT_GROUP_NAME=authenticated",
                "GOTRUE_MAILER_AUTOCONFIRM=true", "GOTRUE_EXTERNAL_EMAIL_ENABLED=true", "GOTRUE_RATE_LIMIT_TOKEN_REFRESH=100000", "GOTRUE_PASSWORD_MIN_LENGTH=10") for x in ("-e", e)))
            self._until(lambda: self._ask(auth, "GET", "/health")[0] == 200)
            for file in sorted((ONLINE / "supabase" / "migrations").glob("*.sql")):
                self.sql(file.read_text())
            rest = self._run("rest", 3000, *(x for e in (
                "PGRST_DB_URI=postgres://authenticator:x@db:5432/postgres", "PGRST_DB_SCHEMAS=public", "PGRST_DB_ANON_ROLE=anon", f"PGRST_JWT_SECRET={SECRET}") for x in ("-e", e)))
            self._until(lambda: self._ask(rest, "GET", "/")[0] == 200)
            self.ports = {"/auth/v1": auth, "/rest/v1": rest}
            self._open_door()
        except BaseException:
            self.close()
            raise

    def _run(self, what: str, port: int, *more) -> int:
        self.boxes[what] = f"{self.name}-{what}"
        sh("docker", "run", "-d", "--name", self.boxes[what], "--network", self.name, "--network-alias", what, "-p", f"127.0.0.1::{port}", *more, IMAGES[what])
        return int(sh("docker", "port", self.boxes[what], str(port)).split(":")[-1])

    @staticmethod
    def _until(what, seconds=60):
        end = time.time() + seconds
        while True:
            try:
                if what():
                    return
            except (RuntimeError, OSError, http.client.HTTPException):
                pass
            if time.time() > end:
                raise AssertionError("a container did not start")
            time.sleep(0.3)

    def sql(self, text: str, user: str = "postgres") -> str:
        """As the owner of the project, for looking behind the curtain."""
        return sh("docker", "exec", "-i", self.boxes["db"], "psql", "-U", user, "-d", "postgres", "-qtA", "-v", "ON_ERROR_STOP=1", input=text)

    @staticmethod
    def _ask(port, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        try:
            c.request(method, path, body, headers or {})
            r = c.getresponse()
            return r.status, r.read(), r.getheaders()
        finally:
            c.close()

    def _open_door(self):
        """The gateway of a project: it wants the public key, and passes on. It also serves the static pages, as a static host would."""
        stack = self

        class Door(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def answer(h):
                body = h.rfile.read(int(h.headers.get("content-length") or 0))
                came = len(h.raw_requestline) + len(str(h.headers)) + len(body)
                part = next((p for p in stack.ports if h.path.startswith(p + "/")), None)
                if not part:
                    status, out, kind = stack.page(h.path)
                    head = [("Content-Type", kind), *stack.headers_of(h.path)]
                elif h.command == "OPTIONS":
                    status, out, head = 200, b"", []
                elif stack.fail:
                    (status, out), head = stack.fail, []
                elif h.headers.get("apikey") != KEY:
                    status, out, head = 401, b'{"message":"No API key"}', []
                else:
                    pass_on = {k: v for k, v in h.headers.items() if k.lower() in ("authorization", "content-type", "prefer", "accept", "range")}
                    status, out, head = stack._ask(stack.ports[part], h.command, h.path[len(part):], body, pass_on)
                    head = [(k, v) for k, v in head if k.lower() in ("content-type", "content-range")]
                head += [("Access-Control-Allow-Origin", "*"), ("Access-Control-Allow-Headers", "*, authorization, apikey, content-type, prefer"), ("Access-Control-Allow-Methods", "*")] if part else []
                h.send_response(status)
                for k, v in [*head, ("Content-Length", str(len(out)))]:
                    h.send_header(k, v)
                h.end_headers()
                h.wfile.write(out if h.command != "HEAD" else b"")
                stack.calls.append((h.path, came, len(out) + 200))
            do_GET = do_POST = do_DELETE = do_PATCH = do_PUT = do_OPTIONS = do_HEAD = answer

            def log_message(h, *a):
                pass
        self.door = ThreadingHTTPServer(("127.0.0.1", 0), Door)
        self.door.daemon_threads = True
        threading.Thread(target=self.door.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.door.server_port}"

    def headers_of(self, path: str) -> list[tuple[str, str]]:
        """Cloudflare Pages reads them from the file _headers."""
        rules, on = [], False
        for line in (self.site / "_headers").read_text().splitlines() if self.site else []:
            if line and not line[0].isspace():
                on = line.strip() == "/*" or line.strip() == path
            elif on and ":" in line:
                k, v = line.strip().split(":", 1)
                rules.append((k, v.strip()))
        return rules

    def page(self, path: str) -> tuple[int, bytes, str]:
        path = path.split("?")[0]
        file = (self.site / path.lstrip("/")) if self.site else None
        file = file and next((f for f in (file, file / "index.html", file.with_name(file.name + ".html")) if f.is_file()), None)
        if not file or self.site not in file.resolve().parents or file.name.startswith("_"):
            return 404, b"not here", "text/plain"
        return 200, file.read_bytes(), {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".webp": "image/webp", ".woff2": "font/woff2"}.get(file.suffix, "text/plain")

    def ask(self, method: str, path: str, body=None, token: str | None = None, key: str | None = KEY):
        """Over the door, like any client. Returns the status and what it said."""
        head = {"Content-Type": "application/json"} | ({"apikey": key} if key else {}) | ({"Authorization": f"Bearer {token}"} if token else {})
        status, out, _ = self._ask(self.door.server_port, method, path, None if body is None else json.dumps(body), head)
        return status, json.loads(out) if out.strip() else None

    def rpc(self, name: str, body=None, token=None):
        return self.ask("POST", f"/rest/v1/rpc/{name}", body or {}, token)

    def sign_up(self, email: str) -> str:
        status, got = self.ask("POST", "/auth/v1/signup", {"email": email, "password": "a long password 1"})
        assert status == 200, got
        return got["access_token"]

    def close(self):
        if hasattr(self, "door"):
            self.door.shutdown()
            self.door.server_close()
        for box in self.boxes.values():
            subprocess.run(["docker", "rm", "-f", "-v", box], capture_output=True)
        subprocess.run(["docker", "network", "rm", self.name], capture_output=True)
