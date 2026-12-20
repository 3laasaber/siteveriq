"""Each organization picks its assistant's model in Settings, from what the server really has."""

import json
import threading
import time
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from siteveriq.api import create_app
from siteveriq.assistant_api import pick_findings

from .conftest import tenant_client

TAGS = {"models": [{"name": n, "size": size, "details": {"parameter_size": p, "quantization_level": "Q4_K_M"}}
                   for n, size, p in (("gemma3:4b", 3338801804, "4.3B"), ("small:1b", 815319791, "1B"))]}


@pytest.fixture
def server(settings, monkeypatch):
    state = {"asked": [], "ps": []}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send(TAGS if self.path == "/api/tags" else {"models": state["ps"]})

        def do_POST(self):
            state["asked"].append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"])
            self.send({"message": {"content": "Hi"}, "done": True})

        def send(self, body):
            raw = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("SITEVERIQ_ASSISTANT_PROVIDER", "ollama")
    monkeypatch.setenv("SITEVERIQ_OLLAMA_URL", f"http://127.0.0.1:{srv.server_port}")
    yield create_app(replace(settings, dev_outbox=True)), state
    srv.shutdown()


def ask(client):
    return client.post("/api/assistant/chat", json={"question": "What is CSP?"}).json()


def test_a_choice_changes_the_answers_of_one_organization_only(server):
    app, state = server
    a, b = tenant_client(app, "a@example.com"), tenant_client(app, "b@example.com")
    got = a.get("/api/assistant/models").json()
    assert [o["id"] for o in got["options"]] == ["ollama:gemma3:4b", "ollama:small:1b", "none"]
    assert got["choice"] is None and got["default"] == "gemma3:4b"
    got = a.put("/api/assistant/models", json={"choice": "ollama:small:1b"}).json()
    assert got["choice"] == "ollama:small:1b" and got["status"]["model"] == "small:1b" and got["status"]["ready"]
    assert ask(a)["model"] == "small:1b" and ask(b)["model"] == "gemma3:4b"
    assert state["asked"] == ["small:1b", "gemma3:4b"]
    assert a.put("/api/assistant/models", json={"choice": "none"}).json()["status"]["ready"] is False
    assert ask(a)["source"] == "builtin" and len(state["asked"]) == 2
    assert a.put("/api/assistant/models", json={"choice": None}).json()["choice"] is None
    assert ask(a)["model"] == "gemma3:4b"


@pytest.mark.parametrize("choice", ["ollama:evil:latest", "anthropic", "http://10.0.0.1", "ollama:"])
def test_only_what_the_server_has_can_be_chosen(server, choice):
    a = tenant_client(server[0], "a@example.com")
    assert a.put("/api/assistant/models", json={"choice": choice}).status_code == 400
    assert a.get("/api/assistant/models").json()["choice"] is None


def test_members_cannot_see_or_change_the_model(server):
    app, _ = server
    a = tenant_client(app, "a@example.com")
    db = app.state.db
    me = a.get("/api/auth/me").json()
    db._exec("UPDATE memberships SET role='member' WHERE org_id=? AND user_id=?",
             (me["org"]["id"], db.user_by_email("a@example.com")["id"]))
    assert a.get("/api/assistant/models").status_code == 403
    assert a.put("/api/assistant/models", json={"choice": "none"}).status_code == 403


@pytest.mark.parametrize("vram, percent", [(0, 0), (2_000, 50), (4_000, 100)])
def test_it_says_where_the_model_runs(server, vram, percent):
    app, state = server
    state["ps"] = [{"name": "gemma3:4b", "size": 4_000, "size_vram": vram}]
    got = tenant_client(app, "a@example.com").get("/api/assistant/models").json()
    assert got["processor"] == {"model": "gemma3:4b", "gpu_percent": percent}


def test_opening_the_assistant_loads_the_model_once(server):
    app, state = server
    a = tenant_client(app, "a@example.com")
    assert a.get("/api/assistant/status").json()["ready"]
    for _ in range(100):
        if state["asked"]:
            break
        time.sleep(0.02)
    a.get("/api/assistant/status")
    time.sleep(0.1)
    assert state["asked"] == ["gemma3:4b"]


def test_common_words_do_not_change_the_order_of_importance():
    def f(severity, title):
        return {"kind": title, "title": title, "severity": severity}
    found = [f("medium", "Missing policy for what the site loads"), f("high", "Cart total is wrong"), f("low", "Cookie without flag")]
    assert [x["severity"] for x in pick_findings(found, "What should I fix first, and why?")] == ["high", "medium", "low"]
    assert pick_findings(found, "Tell me about the cookie")[0]["severity"] == "low"
