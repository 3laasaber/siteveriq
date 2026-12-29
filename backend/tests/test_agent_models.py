"""Which AI leads a scan: local, cloud, both or none. The services here are small stand-ins; nothing is paid for."""
import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from siteveriq.agent import brain
from siteveriq.agent.model import BudgetSpent, CompatibleModel, Hybrid, ModelError, NoModel, make_model, try_out
from siteveriq.api import create_app
from siteveriq.budget import BudgetLimits, BudgetMeter
from siteveriq.config import AgentSettings, AISettings, OpenAISettings, load_settings
from tests.conftest import tenant_client

AI = AISettings("none", "m", False, None, None, 100, "low")
WORDS = {"type": "object", "properties": {"zeal": {"type": "string", "maxLength": 10}, "apt": {"type": "integer"}}}
KEY = "sk-stand-in-key"


@pytest.fixture
def service():
    """Speaks the same protocol as OpenAI, LM Studio and llama.cpp."""
    state = {"asked": [], "heads": [], "answer": lambda body: {"a_zeal": "yes", "b_apt": 2}, "status": 200, "finish": "stop", "usage": {"prompt_tokens": 100, "completion_tokens": 10}, "to": None}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.reply(200, json.dumps({"data": [{"id": "small"}]}).encode())

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["asked"].append(body)
            state["heads"].append(dict(self.headers))
            if state["status"] != 200:
                return self.reply(state["status"], b"secret details")
            text = json.dumps(state["answer"](body))
            lines = [{"choices": [{"delta": {"content": c}}]} for c in (text[:5], text[5:])] + [{"choices": [{"delta": {}, "finish_reason": state["finish"]}]}]
            if state["usage"]:
                lines.append({"choices": [], "usage": state["usage"]})
            self.reply(200, b"".join(b"data: " + json.dumps(x).encode() + b"\n\n" for x in lines) + b"data: [DONE]\n\n")

        def reply(self, status, data):
            self.send_response(status)
            if state["to"]:
                self.send_header("Location", state["to"])
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{server.server_port}/v1"
    yield state
    server.shutdown()


def agent(service, **kw) -> AgentSettings:
    return AgentSettings(provider="openai", timeout_s=5, openai=OpenAISettings(service["url"], "small", **kw))


def test_an_answer_keeps_its_order_and_is_checked(service):
    m = CompatibleModel(agent(service))
    assert m.local and m.problem() is None
    r = m.ask("sys", "text", WORDS, b"\xff\xd8jpeg")
    assert r.data == {"zeal": "yes", "apt": 2} and (r.input_tokens, r.output_tokens, r.cost_usd, r.by) == (100, 10, 0.0, "small")
    sent = service["asked"][0]
    assert list(sent["response_format"]["json_schema"]["schema"]["properties"]) == ["a_zeal", "b_apt"]
    assert sent["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert "Authorization" not in service["heads"][0]
    service["answer"] = lambda body: {"a_zeal": "yes", "b_apt": "two"}
    with pytest.raises(ModelError, match="bad_answer"):
        m.ask("sys", "text", WORDS)
    assert CompatibleModel(replace(m.s, openai=replace(m.o, model="other"))).problem() == "model_missing"


@pytest.mark.parametrize("change, why", [({"status": 500}, "model_http_500"), ({"finish": "length"}, "model_max_tokens"), ({"status": 302, "to": "http://127.0.0.1:9/"}, "model_http_302")])
def test_a_failure_is_named_and_shows_no_details(service, change, why):
    service.update(change)
    with pytest.raises(ModelError) as e:
        CompatibleModel(agent(service)).ask("sys", "text", WORDS)
    assert str(e.value) == why


def test_a_paid_service_needs_a_key_a_price_and_budget(service, monkeypatch, tmp_path):
    monkeypatch.setattr(OpenAISettings, "local", False)
    m = CompatibleModel(agent(service))
    assert m.problem() == "no_key"
    f = tmp_path / "key"
    f.write_text(KEY)
    f.chmod(0o600)
    monkeypatch.setenv("SITEVERIQ_OPENAI_API_KEY_FILE", str(f))
    assert m.problem() == "not_encrypted"  # the key would travel in the open
    monkeypatch.setattr(m, "o", replace(m.o, url="https://api.example.test/v1"))
    assert m.problem() == "no_price"

    meter = BudgetMeter(BudgetLimits(10, 60, 0.05))
    m = CompatibleModel(agent(service, price_in_per_mtok=1.0, price_out_per_mtok=10.0), meter)
    r = m.ask("sys", "text", WORDS)
    assert r.cost_usd == pytest.approx(0.0002) and meter.ai_spent_usd == pytest.approx(0.0002)
    assert service["heads"][0]["Authorization"] == f"Bearer {KEY}" and "temperature" not in service["asked"][0]
    service["usage"] = None  # the service does not say what it used: the most it can have cost is charged
    assert m.ask("sys", "text", WORDS).cost_usd > 0.02
    with pytest.raises(BudgetSpent):
        for _ in range(3):
            m.ask("sys", "text", WORDS)
    assert meter.ai_spent_usd <= 0.05


def test_modes(service):
    one = AgentSettings(provider="ollama", second="openai", openai=OpenAISettings("https://api.example.test/v1", "big", 1.0, 1.0))
    pick = lambda mode, s=one: make_model(s, AI, mode=mode)  # noqa: E731
    assert (pick(None).provider, pick("local").provider, pick("cloud").provider) == ("ollama", "ollama", "openai")
    both = pick("hybrid")
    assert isinstance(both, Hybrid) and not both.local and both.name == "qwen3-vl:4b-instruct + big"
    assert both.for_(brain.STEP) is both.far and both.for_(brain.UNDERSTAND) is both.far and both.for_(brain.FORM) is both.near
    assert pick("cloud", AgentSettings(provider="ollama")) is None and pick("hybrid", AgentSettings(provider="ollama")) is None
    assert isinstance(pick("none", AgentSettings()), NoModel) and pick(None, AgentSettings()) is None


def test_without_ai_nothing_is_decided():
    for schema in (brain.UNDERSTAND, brain.PAGE, brain.JUDGE, brain.JUDGE_ONE, brain.NEXT, brain.FORM, brain.STEP, brain.ARRIVED, brain.REVIEW, brain.ACCESS):
        r = NoModel().ask("", "", schema)
        assert not any(isinstance(v, list) and v for v in r.data.values()) and r.data.get("action", "stuck") == "stuck" and r.data.get("decision", "not_sure") == "not_sure"


def test_a_model_is_called_working_only_after_it_answered(service):
    seen = lambda body: isinstance(body["messages"][1]["content"], list)  # noqa: E731
    service["answer"] = lambda body: {"a_count": 3, "b_colour": "red" if seen(body) else "none"}
    out = try_out(CompatibleModel(agent(service)))
    assert out["answers"] and out["reads_pictures"] and out["reason"] is None and out["tokens_in"] == 200
    service["answer"] = lambda body: {"a_count": 3, "b_colour": "blue"}
    out = try_out(CompatibleModel(agent(service)))
    assert out["answers"] and not out["reads_pictures"]
    service["status"] = 500
    out = try_out(CompatibleModel(agent(service)))
    assert not out["answers"] and out["reason"] == "model_http_500"


def test_the_api_offers_what_the_server_has(service, settings, monkeypatch):
    monkeypatch.setenv("SITEVERIQ_AGENT_PROVIDER", "openai")
    monkeypatch.setenv("SITEVERIQ_OPENAI_URL", service["url"])
    monkeypatch.setenv("SITEVERIQ_OPENAI_MODEL", "small")
    app = create_app(load_settings())
    a = tenant_client(app, "a@example.com")
    got = a.get("/api/config").json()["agent"]
    assert got["available"] and got["model"] == "small" and got["local"]
    assert [(m["id"], m["available"], m["model"]) for m in got["modes"]] == [("local", True, "small"), ("none", True, "without AI")]
    service["answer"] = lambda body: {"a_count": 3, "b_colour": "red"}
    assert a.post("/api/agent/check", json={"mode": "local"}).json()["models"][0]["answers"] is True
    assert a.post("/api/agent/check", json={"mode": "cloud"}).status_code == 409
    r = a.post("/api/runs", json={"target_url": "https://example.com/", "planner": "agent", "mode": "hybrid", "authorization_confirmed": True})
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "no_model"


def test_only_the_operator_tests_a_model_that_costs_money(service, settings, monkeypatch):
    for k, v in {"SITEVERIQ_AGENT_PROVIDER": "openai", "SITEVERIQ_OPENAI_URL": "https://api.example.test/v1", "SITEVERIQ_OPENAI_MODEL": "big"}.items():
        monkeypatch.setenv(k, v)
    a = tenant_client(create_app(load_settings()), "a@example.com")
    assert a.post("/api/agent/check", json={"mode": "cloud"}).status_code == 403
    assert a.get("/api/config").json()["agent"]["modes"][0] == {"id": "cloud", "available": False, "model": "big", "local": False, "reason": "no_key"}
