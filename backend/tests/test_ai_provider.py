"""The assistant's model back ends, against a local fake Ollama server and a fake Claude client. No network."""

import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from siteveriq.ai_provider import AssistantSettings, Claude, Ollama, Unavailable, make_provider
from siteveriq.db import Database

MESSAGES = [{"role": "user", "content": "hi"}]


@pytest.fixture
def ollama():
    seen = {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self._send(json.dumps({"models": [{"name": "gemma3:4b"}]}).encode())

        def do_POST(self):
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            parts = [{"message": {"content": "Hel"}}, {"message": {"content": "lo"}}, {"done": True}]
            self._send(b"".join(json.dumps(p).encode() + b"\n" for p in parts))

        def _send(self, body):
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}", seen
    srv.shutdown()


def test_ollama_streams_and_limits_the_answer(ollama):
    url, seen = ollama
    p = Ollama(AssistantSettings(provider="ollama", ollama_url=url, max_tokens=123, threads=3))
    assert p.problem() is None
    assert "".join(p.stream("rules", MESSAGES)) == "Hello"
    assert seen["body"]["options"]["num_predict"] == 123 and seen["body"]["options"]["num_thread"] == 3
    assert seen["body"]["messages"][0] == {"role": "system", "content": "rules"}


def test_ollama_reports_a_missing_model_and_a_stopped_server(ollama):
    url, _ = ollama
    assert Ollama(AssistantSettings(ollama_url=url, ollama_model="other:1b")).problem() == "model_missing"
    down = Ollama(AssistantSettings(ollama_url="http://127.0.0.1:9"))
    assert down.problem() == "not_running"
    with pytest.raises(Unavailable):
        list(down.stream("s", MESSAGES))


def test_ollama_answers_one_question_at_a_time(ollama):
    url, _ = ollama
    p = Ollama(AssistantSettings(ollama_url=url, wait_s=0.05))
    first = p.stream("s", MESSAGES)
    next(first)
    with pytest.raises(Unavailable, match="busy"):
        list(p.stream("s", MESSAGES))
    first.close()  # the reader left: the next person gets the model
    assert "".join(p.stream("s", MESSAGES)) == "Hello"


class FakeClaude:
    def __init__(self, fail=None):
        self.fail, self.calls = fail, 0
        self.messages = self

    def stream(self, **kw):
        self.calls += 1
        if self.fail:
            raise self.fail
        usage = SimpleNamespace(input_tokens=1000, output_tokens=100)
        st = SimpleNamespace(text_stream=iter(["a", "b"]),
                             get_final_message=lambda: SimpleNamespace(usage=usage))

        class Ctx:
            __enter__ = lambda _s: st
            __exit__ = lambda *_a: False
        return Ctx()


@pytest.fixture
def claude(settings, tmp_path):
    ai = replace(settings.ai, provider="anthropic", api_key_present=True, price_in_per_mtok=4.0, price_out_per_mtok=20.0)

    def make(client, cap=0.25):
        return Claude(AssistantSettings(provider="anthropic", daily_usd=cap), ai, Database(tmp_path / "x.sqlite3"),
                      client_factory=lambda: client)
    return make


def test_claude_is_charged_for_what_it_used(claude):
    p = claude(FakeClaude())
    assert "".join(p.stream("s", MESSAGES)) == "ab"
    assert p.spent_today() == pytest.approx(0.006)


def test_claude_stops_at_the_daily_cap_before_calling(claude):
    client = FakeClaude()
    p = claude(client, cap=0.001)
    with pytest.raises(Unavailable, match="daily_cap"):
        list(p.stream("s", MESSAGES))
    assert client.calls == 0


def test_claude_errors_do_not_leak_details(claude):
    with pytest.raises(Unavailable) as e:
        list(claude(FakeClaude(RuntimeError("sk-secret"))).stream("s", MESSAGES))
    assert "sk-secret" not in str(e.value)


def test_no_provider_by_default(settings, tmp_path, monkeypatch):
    monkeypatch.delenv("SITEVERIQ_ASSISTANT_PROVIDER", raising=False)
    assert make_provider(AssistantSettings.from_env(), settings.ai, None) is None
