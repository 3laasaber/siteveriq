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
    """Answers worker commands from a site described as {path: (status, content type, body)}; others are 404."""

    def __init__(self, origin, site=None):
        self.origin, self.site = origin, site or {}
        self.calls = []

    def answer(self, url):
        return self.site.get(url.removeprefix(self.origin + "/"), (404, "text/html", "<html>Not found</html>"))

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
