"""The security part of a scan, driven through RunContext with a scripted worker instead of a browser."""

import shutil
import socket
import ssl
import subprocess
import threading
import uuid
from dataclasses import replace

import pytest

from siteveriq.budget import BudgetLimits
from siteveriq.db import Database
from siteveriq.orchestrator import RunContext
from siteveriq.scope import validate_target


class FakeWorker:
    """Answers worker commands from a site described as {path: (status, content type, body)}; others are 404.

    A path that maps to another path is a redirect: HEAD and GET follow it, the link check sees it."""

    def __init__(self, origin, site=None):
        self.origin, self.site = origin, site or {}
        self.calls = []

    def answer(self, url):
        page = self.site.get(url.removeprefix(self.origin + "/"), (404, "text/html", "<html>Not found</html>"))
        return self.answer(f"{self.origin}/{page}") if isinstance(page, str) else page

    def call(self, msg, timeout):
        self.calls.append(msg)
        return getattr(self, msg["cmd"])(msg)

    def security_scan(self, msg):
        return {"ok": True, "security": {"cookies": [], "resources": [], "forms": []}}

    def probe_paths(self, msg):
        out = []
        for p in msg["paths"]:
            status, ctype, _ = self.answer(f"{msg['base_url']}/{p}")
            out.append({"url": f"{msg['base_url']}/{p}", "status": status, "content_type": ctype})
        return {"ok": True, "results": out}

    def check_links(self, msg):
        moved = [isinstance(self.site.get(u.removeprefix(self.origin + "/")), str) for u in msg["urls"]]
        return {"ok": True, "results": [{"url": u, "status": 0, "type": "opaqueredirect"} if m else
                                        {"url": u, "status": self.answer(u)[0], "type": "basic"}
                                        for u, m in zip(msg["urls"], moved)]}

    def fetch_text(self, msg):
        status, _, body = self.answer(msg["url"])
        return {"ok": True, "status": status, "body": body} if status < 400 else {"ok": False, "status": status}


def audit(settings, target, worker):
    db = Database(settings.data_dir / "audit.sqlite3")
    ctx = RunContext(uuid.uuid4().hex, target, BudgetLimits(5, 60, 0.0), "heuristic", settings, db)
    ctx.meter.start()
    ctx.worker = worker
    findings = ctx.audit_security({"url": target.url, "links": [], "signals": {"main_status": 200}}, 1)
    return findings, db.events(ctx.run_id)


# ---------- TLS: the port of the target, and only the address scope validation accepted ----------
@pytest.fixture
def tls_cert(tmp_path):
    """A 5-day certificate for shop.test that is its own trust anchor."""
    if not shutil.which("openssl"):
        pytest.skip("openssl not available")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "k.pem", "-out", "c.pem",
                    "-days", "5", "-subj", "/CN=shop.test", "-addext", "subjectAltName=DNS:shop.test"],
                   check=True, capture_output=True, cwd=tmp_path)
    return tmp_path / "c.pem", tmp_path / "k.pem"


def listen(address, port, cert, names):
    """A TLS listener that records the server name each client asks for."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(*cert)
    ctx.sni_callback = lambda sock, name, c: names.append(name)
    srv = socket.create_server((address, port))

    def serve():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            try:
                ctx.wrap_socket(conn, server_side=True).close()
            except OSError:
                pass

    threading.Thread(target=serve, daemon=True).start()
    return srv


def test_tls_check_uses_the_target_port_and_the_validated_address(settings, tls_cert, monkeypatch):
    accepted, rebound = [], []
    good = listen("127.0.0.1", 0, tls_cert, accepted)
    port = good.getsockname()[1]
    evil = listen("127.0.0.2", port, tls_cert, rebound)
    monkeypatch.setenv("SSL_CERT_FILE", str(tls_cert[0]))
    target = validate_target(f"https://shop.test:{port}/", replace(settings, allowed_private_targets=[f"shop.test:{port}"]),
                             resolver=lambda host, p: ("127.0.0.1",))
    # The name now points somewhere else, as in a DNS rebinding attack.
    real = socket.getaddrinfo
    monkeypatch.setattr(socket, "getaddrinfo",
                        lambda host, *a, **kw: real("127.0.0.2" if host == "shop.test" else host, *a, **kw))
    try:
        findings, _ = audit(settings, target, FakeWorker(target.origin))
    finally:
        good.close()
        evil.close()
    assert rebound == [] and accepted == ["shop.test"]
    (tls,) = [f for f in findings if f["category"] == "tls"]
    assert tls["kind"] == "cert_expiring_soon" and tls["url"] == target.origin


# ---------- exposed files and reachable admin pages ----------
LOGIN = (200, "text/html", '<!doctype html><html><form><input name=u><input TYPE="password" name=p></form></html>')
PAGE = (200, "text/html", "<!doctype html><html><h1>Our dashboard product</h1></html>")
SITE = {"login": LOGIN, "admin": "login", "wp-login.php": LOGIN, "dashboard": PAGE}


@pytest.fixture
def shop(settings):
    s = replace(settings, allowed_private_targets=["shop.test:80"])
    return validate_target("http://shop.test/", s, resolver=lambda host, p: ("127.0.0.1",))


def exposure(findings):
    return {f["kind"]: f for f in findings if f["category"] == "exposure" and not f["kind"].startswith("robots")}


def test_sign_in_and_ordinary_pages_are_notes(settings, shop):
    found = exposure(audit(settings, shop, FakeWorker(shop.origin, SITE))[0])
    assert set(found) == {"admin_login_reachable", "admin_page_reachable"}
    assert {f["severity"] for f in found.values()} == {"info"}
    login = found["admin_login_reachable"]["evidence"]
    assert login["paths"] == "/admin, /wp-login.php"
    assert [p["redirected"] for p in login["pages"]] == [True, False]
    assert found["admin_page_reachable"]["evidence"]["paths"] == "/dashboard"


def test_a_really_exposed_file_stays_high_and_its_content_is_not_stored(settings, shop):
    site = SITE | {".env": (200, "application/octet-stream", "# prod\nDB_PASSWORD=hunter2\n"),
                   ".git/config": (200, "text/plain", '[core]\n\trepositoryformatversion = 0\n')}
    findings, _ = audit(settings, shop, FakeWorker(shop.origin, site))
    files = [f for f in findings if f["kind"] == "sensitive_path_exposed"]
    assert [(f["evidence"]["path"], f["severity"], f["confidence"]) for f in files] == \
        [(".env", "high", "verified"), (".git/config", "high", "verified")]
    assert "hunter2" not in repr(findings)


def test_an_answer_that_is_not_the_file_is_not_an_exposed_file(settings, shop):
    site = {"": PAGE, "login": LOGIN,
            ".env": "login",  # sent to the sign-in page
            ".git/config": "",  # sent to the home page
            ".htaccess": (200, "text/plain", ""),
            "wp-config.php": (200, "text/html", ""),  # PHP ran and printed nothing
            "package.json": PAGE,  # a friendly "not found" page with status 200
            ".git/HEAD": (200, "text/plain", "Request blocked")}
    assert exposure(audit(settings, shop, FakeWorker(shop.origin, site))[0]) == {}


def test_a_debug_page_is_recognised_by_its_content(settings, shop):
    site = {"phpinfo.php": (200, "text/html", "<!DOCTYPE html><title>PHP 8.1 - phpinfo()</title>"),
            "console": (200, "text/html", "<!doctype html><h1>Interactive Console</h1> Werkzeug"),
            "server-status": PAGE}
    findings, _ = audit(settings, shop, FakeWorker(shop.origin, site))
    assert [f["evidence"]["path"] for f in findings if f["kind"] == "sensitive_path_exposed"] == ["phpinfo.php", "console"]


@pytest.mark.browser
def test_exposure_checks_with_a_real_browser_and_site(settings):
    import http.server

    from siteveriq.worker_client import WorkerProcess

    class Site(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            page = {"/": PAGE, "/login": LOGIN, "/.env": (200, "text/plain", "SECRET_KEY=abc\n")}.get(self.path)
            if self.path in ("/admin", "/.git/config"):
                self.send_response(302)
                self.send_header("Location", "/login")
                self.end_headers()
                return
            status, ctype, body = page or (404, "text/html", "no")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(body.encode())

        do_HEAD = do_GET

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    hostport = f"127.0.0.1:{srv.server_address[1]}"
    target = validate_target(f"http://{hostport}/", replace(settings, allowed_private_targets=[hostport]))
    worker = WorkerProcess()
    try:
        assert worker.call({"cmd": "init", "config": {
            "origin": target.origin, "host_resolver_rules": target.host_resolver_rules(),
            "artifact_dir": str(settings.data_dir / "shots")}}, 60)["ok"]
        assert worker.call({"cmd": "goto", "url": target.url}, 30)["ok"]
        found = exposure(audit(settings, target, worker)[0])
    finally:
        worker.kill()
        srv.shutdown()
    assert found["sensitive_path_exposed"]["evidence"]["path"] == ".env"
    assert found["admin_login_reachable"]["evidence"]["paths"] == "/admin"
    assert set(found) == {"sensitive_path_exposed", "admin_login_reachable"}
