import socket
import threading
import time
from dataclasses import replace

import pytest
import uvicorn

from siteveriq.config import load_settings


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def shop_url():
    from demo_shop.app import create_app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="error",
                                          timeout_graceful_shutdown=1))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(timeout=5)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    for k in ("SITEVERIQ_AI_PROVIDER", "ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_FILE", "SITEVERIQ_AI_EFFORT", "SITEVERIQ_API_TOKEN", "SITEVERIQ_ALLOWED_PRIVATE_TARGETS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("SITEVERIQ_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SITEVERIQ_MONITOR_SCHEDULER", "false")
    # Tests send requests much faster than people do; test_rate_limit.py sets its own limits.
    for k in ("SITEVERIQ_API_RATE_PER_MINUTE", "SITEVERIQ_API_RATE_PER_HOUR", "SITEVERIQ_API_PROGRESS_PER_MINUTE"):
        monkeypatch.setenv(k, "100000")
    return load_settings()


@pytest.fixture
def fixture_settings(settings, shop_url):
    hostport = shop_url.split("//")[1]
    return replace(settings, allowed_private_targets=[hostport])


# ---------- signed-in API clients ----------
from fastapi.testclient import TestClient  # noqa: E402

CSRF = {"X-Requested-With": "siteveriq"}
PASSWORD = "correct horse battery"


def tenant_client(app, email: str, org: str = "Acme QA", name: str = "Test User", verify: bool = True) -> TestClient:
    """A browser-like client (own cookie jar) signed up as a new user in a new organization.

    By default the email address is confirmed through the real flow: the link is read from the outbox.
    """
    c = TestClient(app, headers=CSRF)
    r = c.post("/api/auth/register", json={"email": email, "password": PASSWORD, "display_name": name,
                                           "org_name": org})
    assert r.status_code == 201, r.text
    if verify:
        r = c.post("/api/auth/verify-email", json={"token": mailed_token(app, email, "verify")})
        assert r.status_code == 200, r.text
    return c


def mailed_token(app, email: str, kind: str) -> str:
    """The token from the newest outbox message of this kind sent to `email`."""
    import re

    msgs = [m for m in app.state.db.outbox(email) if m["kind"] == kind]
    assert msgs, f"no {kind} mail for {email}"
    return re.search(r"token=([A-Za-z0-9_\-%]+)", msgs[0]["body"]).group(1)


@pytest.fixture
def app(settings):
    from siteveriq.api import create_app

    return create_app(settings)


def looked_at(db, rid: str, origin: str, paths=("/",), groups=("page", "quality", "axe", "keyboard", "headers", "security", "performance", "layout"), **more) -> None:
    """Write what a scan writes about the pages it examined: without it the report knows nothing and gives no score."""
    search = {"title": "Lamps for your home", "parts": {"images": 1, "forms": 0}, "words": 200, "shared": True, "h1": ["Lamps"], "jsonld": {"blocks": 0, "broken": []}, "alternates": []}
    pages = [{"url": origin + p, "role": "", "step": 1, "ran": list(groups), "facts": {"fields": 0, "no_alt": 0, "lang": "en", "title": "Lamps", "forms": [], "headings": ["Lamps"], "search": search}} for p in paths]
    db.add_event(rid, "info", "Pages examined.", {"examined": {"version": 1, "read_only": True, "pages": pages, "known": len(pages), "site": ["tls", "paths", "robots", "sitemap"],
                                                               "links": {"known": 3, "answered": 3, "silent": 0}, "browser": {}, **more}})
