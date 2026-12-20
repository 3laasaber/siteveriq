"""AI provider readiness, exercised with the real Anthropic SDK over real HTTP against a local stand-in for the
API (no key, no network and no spend in CI). The stand-in checks the credential header (current SDKs send
``Authorization: Bearer``; older ones ``x-api-key``), so these tests also prove which key the SDK actually sent."""

import http.server
import json
import os
import threading
from dataclasses import replace

import anthropic
import pytest
from fastapi.testclient import TestClient

from siteveriq.ai_status import check_connection
from siteveriq.api import create_app
from siteveriq.budget import BudgetLimits, BudgetMeter
from siteveriq.config import AISettings, KeyFileError, load_api_key, load_settings, read_key_file
from siteveriq.planner import AnthropicPlanner, PlanState, build_candidates
from siteveriq.scope import Target

from .conftest import CSRF, PASSWORD, mailed_token, tenant_client

GOOD_KEY = "sk-ant-test-local-only-0123456789"
T = Target("http://shop.test/", "http", "shop.test", 80, ("203.0.113.5",), False)


@pytest.fixture(scope="module")
def fake_api():
    """A minimal local stand-in for the Models and Messages endpoints."""
    seen: list[dict] = []

    class H(http.server.BaseHTTPRequestHandler):
        def _send(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _auth(self):
            bearer = self.headers.get("authorization", "")
            key = bearer[7:] if bearer.lower().startswith("bearer ") else self.headers.get("x-api-key")
            seen.append({"method": self.command, "path": self.path, "key": key,
                         "version": self.headers.get("anthropic-version")})
            if key != GOOD_KEY:
                self._send(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})
                return False
            return True

        def do_GET(self):
            if not self._auth():
                return
            model = self.path.rsplit("/", 1)[-1]
            if self.path.startswith("/v1/models/") and model == "claude-opus-5-5":
                self._send(200, {"type": "model", "id": model, "display_name": "Claude Opus 5.5",
                                 "created_at": "2026-11-01T00:00:00Z", "max_input_tokens": 1000000,
                                 "max_tokens": 128000, "capabilities": {}})
            else:
                self._send(404, {"type": "error", "error": {"type": "not_found_error", "message": "model not found"}})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if not self._auth():
                return
            seen[-1]["body"] = body
            prompt = body["messages"][0]["content"]
            payload = json.loads(prompt.split("<untrusted_site_data>\n", 1)[1].split("\n</untrusted_site_data>", 1)[0])
            choice = payload["candidates"][0]["id"]
            self._send(200, {
                "id": "msg_local", "type": "message", "role": "assistant", "model": body["model"],
                "content": [{"type": "text", "text": json.dumps({"candidate_id": choice, "rationale": "first"})}],
                "stop_reason": "end_turn", "stop_sequence": None,
                "usage": {"input_tokens": 1200, "output_tokens": 150, "cache_read_input_tokens": 0,
                          "cache_creation_input_tokens": 0},
            })

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", seen
    srv.shutdown()


def client_for(url, key=None):
    return anthropic.Anthropic(api_key=key or load_api_key(), base_url=url, max_retries=0, timeout=5.0)


AI = AISettings(provider="anthropic", model="claude-opus-5-5", api_key_present=True, price_in_per_mtok=4.0,
                price_out_per_mtok=20.0, max_output_tokens=2048, effort="low", key_source="environment")


# ---------- key sources ----------
def test_key_from_environment_or_private_file(tmp_path, monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_FILE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("SITEVERIQ_AI_PROVIDER", "anthropic")
    s = load_settings().ai
    assert s.key_source == "none" and not s.configured
    assert "ANTHROPIC_API_KEY or ANTHROPIC_API_KEY_FILE" in s.missing

    f = tmp_path / "key"
    f.write_text(GOOD_KEY + "\n")
    os.chmod(f, 0o600)
    monkeypatch.setenv("ANTHROPIC_API_KEY_FILE", str(f))
    s = load_settings().ai
    assert s.key_source == "file" and s.configured and load_api_key() == GOOD_KEY

    os.chmod(f, 0o644)
    s = load_settings().ai
    assert not s.configured and any("chmod 600" in m for m in s.missing)
    assert GOOD_KEY not in json.dumps(s.missing)
    with pytest.raises(KeyFileError):
        read_key_file(str(f))

    monkeypatch.setenv("ANTHROPIC_API_KEY_FILE", str(tmp_path / "missing"))
    assert any("cannot read" in m for m in load_settings().ai.missing)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-env")
    s = load_settings().ai
    assert s.key_source == "environment" and load_api_key() == "sk-env"  # the environment wins


def test_effort_is_validated(monkeypatch):
    monkeypatch.setenv("SITEVERIQ_AI_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-x")
    monkeypatch.setenv("SITEVERIQ_AI_EFFORT", "extreme")
    assert any("SITEVERIQ_AI_EFFORT" in m for m in load_settings().ai.missing)
    monkeypatch.setenv("SITEVERIQ_AI_EFFORT", "HIGH")
    assert load_settings().ai.configured and load_settings().ai.effort == "high"


# ---------- connection check through the real SDK ----------
def test_connection_check_outcomes(fake_api, monkeypatch):
    url, seen = fake_api
    seen.clear()
    r = check_connection(AI, lambda: client_for(url, GOOD_KEY))
    assert r["ok"] and r["model"] == "claude-opus-5-5" and r["max_input_tokens"] == 1000000
    assert seen[-1]["method"] == "GET" and seen[-1]["path"] == "/v1/models/claude-opus-5-5"  # free: no tokens
    assert seen[-1]["version"]

    r = check_connection(AI, lambda: client_for(url, "sk-wrong"))
    assert not r["ok"] and r["reason"] == "key_rejected" and "sk-wrong" not in json.dumps(r)
    r = check_connection(replace(AI, model="claude-unknown-9"), lambda: client_for(url, GOOD_KEY))
    assert not r["ok"] and r["reason"] == "model_unavailable"
    r = check_connection(AI, lambda: client_for("http://127.0.0.1:9", GOOD_KEY))
    assert not r["ok"] and r["reason"] == "network"
    assert check_connection(replace(AI, provider="none"), lambda: None)["reason"] == "not_configured"
    assert check_connection(replace(AI, api_key_present=False), lambda: None)["reason"] == "not_configured"


def test_planner_through_the_real_sdk_sends_the_expected_request_and_meters_usage(fake_api):
    url, seen = fake_api
    seen.clear()
    meter = BudgetMeter(BudgetLimits(10, 60, 0.5))
    cands = build_candidates({"url": "http://shop.test/"}, T, PlanState(), ["http://shop.test/a"])
    d = AnthropicPlanner(AI, meter, client=client_for(url, GOOD_KEY)).choose(cands, {"page": {"title": "x"}})
    assert d.planner == "ai" and d.candidate.id == cands[0].id
    assert d.usage["ai_input_tokens"] == 1200 and d.usage["ai_output_tokens"] == 150
    assert d.usage["ai_cost_usd"] == pytest.approx((1200 * 4 + 150 * 20) / 1e6)
    assert meter.ai_spent_usd == pytest.approx(d.usage["ai_cost_usd"])
    body = seen[-1]["body"]
    assert seen[-1]["path"] == "/v1/messages" and body["model"] == "claude-opus-5-5"
    assert body["output_config"]["effort"] == "low" and body["output_config"]["format"]["type"] == "json_schema"
    assert "thinking" not in body and "temperature" not in body  # Opus 5.5: effort is the only control
    assert "<untrusted_site_data>" in body["messages"][0]["content"]


# ---------- routes ----------
@pytest.fixture
def ai_app(settings, tmp_path, monkeypatch, fake_api):
    url, _ = fake_api
    f = tmp_path / "anthropic.key"
    f.write_text(GOOD_KEY)
    os.chmod(f, 0o600)
    monkeypatch.setenv("SITEVERIQ_AI_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY_FILE", str(f))
    app = create_app(replace(settings, ai=load_settings().ai))
    # Same client construction as production (key read from the file), pointed at the local stand-in.
    app.state.ai_client_factory = lambda: client_for(url)
    return app


def test_status_and_check_never_expose_the_key(ai_app, fake_api):
    _, seen = fake_api
    owner = tenant_client(ai_app, "owner@a.test", "A Org")
    st = owner.get("/api/ai/status").json()
    assert st["configured"] and st["key_source"] == "file" and st["last_check"] is None
    assert st["price_in_per_mtok"] == 4.0 and st["plan_ai_budget_usd"] == 0.0
    seen.clear()
    r = owner.post("/api/ai/check")
    assert r.status_code == 200 and r.json()["last_check"]["ok"], r.text
    assert seen[-1]["key"] == GOOD_KEY  # the key from the file is what the SDK sent
    assert owner.post("/api/ai/check").status_code == 429  # one check per 30 s
    for path in ("/api/ai/status", "/api/config", "/api/billing", "/api/auth/me"):
        assert GOOD_KEY not in owner.get(path).text, path


def test_ai_routes_are_role_gated(ai_app):
    owner = tenant_client(ai_app, "owner@a.test", "A Org")
    owner.post("/api/org/invitations", json={"email": "admin@a.test", "role": "admin"})
    admin = TestClient(ai_app, headers=CSRF)
    admin.post("/api/invitations/accept", json={"token": mailed_token(ai_app, "admin@a.test", "invite"),
                                                "display_name": "Ad", "password": PASSWORD})
    assert admin.get("/api/ai/status").status_code == 200
    assert admin.post("/api/ai/check").status_code == 403
    owner.post("/api/org/invitations", json={"email": "m@a.test", "role": "member"})
    member = TestClient(ai_app, headers=CSRF)
    member.post("/api/invitations/accept", json={"token": mailed_token(ai_app, "m@a.test", "invite"),
                                                 "display_name": "Me", "password": PASSWORD})
    assert member.get("/api/ai/status").status_code == 403
    assert TestClient(ai_app, headers=CSRF).get("/api/ai/status").status_code == 401
