"""The preview seed runs end to end over HTTP against a real API server, a real browser and the demo shop."""

import json
import os
import socket
import threading
import time
from dataclasses import replace

import pytest
import uvicorn

from siteveriq import demo_seed
from siteveriq.api import create_app

pytestmark = pytest.mark.browser


def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def api_server(fixture_settings):
    s = replace(fixture_settings, dev_outbox=True, monitor_scheduler=False)
    app = create_app(s)
    port = _port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", s
    server.should_exit = True
    t.join(timeout=5)


def test_seed_creates_real_demo_data_once(api_server, shop_url, monkeypatch):
    base, s = api_server
    monkeypatch.delenv("SITEVERIQ_DEMO_PASSWORD", raising=False)
    out = demo_seed.seed(base, shop_url, s.data_dir, run_steps=12, log=lambda *_: None)
    assert out["run_status"] == "completed"
    creds = s.data_dir / "demo-credentials.txt"
    assert oct(os.stat(creds).st_mode & 0o777) == "0o600"
    pw = creds.read_text().split()[1]

    # Sign in as the owner with the generated password and look at what was created.
    owner = demo_seed.Api(base)
    owner.call("POST", "/api/auth/login", {"email": "owner@demo.siteveriq.app", "password": pw})
    members = owner.call("GET", "/api/org/members")["members"]
    assert sorted(m["role"] for m in members) == ["admin", "member", "owner"]
    assert all(m["email_verified"] for m in members)
    domains = {d["hostname"]: d["status"] for d in owner.call("GET", "/api/domains")["domains"]}
    assert domains == {"127.0.0.1": "verified", "shop.example.com": "pending"}
    run = owner.call("GET", f"/api/runs/{out['run_id']}")
    assert run["status"] == "completed" and run["findings"] and run["usage"]["steps"] >= 5
    assert owner.call("GET", "/api/billing")["entitlement"]["credit_runs_left"] == 25
    mon = owner.call("GET", f"/api/monitors/{out['monitor_id']}")
    assert mon["monitor"]["status"] == "up"
    assert {r["key"]: r["status"] for r in mon["recommendations"]}["header:csp"] == "approved"

    # Idempotent: a second start does nothing.
    again = demo_seed.seed(base, shop_url, s.data_dir, log=lambda *_: None)
    assert again["run_id"] == out["run_id"]
    assert len(owner.call("GET", "/api/runs")["runs"]) == 1
    assert json.loads((s.data_dir / "demo-seeded.json").read_text())["run_id"] == out["run_id"]
