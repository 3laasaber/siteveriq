"""A live site is only read, whoever acts: the planner, a script on the page or a person in control.
And no scan gets past the stricter of the plan's and the operator's limits."""

import threading
import time
from dataclasses import replace

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

from siteveriq.api import create_app
from siteveriq.budget import BudgetLimits
from siteveriq.config import AgentSettings
from siteveriq.db import Database
from siteveriq.orchestrator import RunContext
from siteveriq.scope import validate_target

from .conftest import _free_port, tenant_client
from .test_agent_run import Scripted, scan  # noqa: F401  (fixture)

PAGE = """<!doctype html><html lang="en"><title>Contact</title><body style="margin:0">
<form method="post" action="/send"><button style="position:fixed;inset:0 0 50% 0;width:100%">Send</button><input name="message" aria-label="Message"></form>
<button style="position:fixed;inset:50% 0 0 0;width:100%" onclick="fetch('/api/like',{method:'POST'}).then(r=>r.json())">Like</button>
<script>fetch('/api/visit',{method:'POST'}).then(r=>r.json())</script></body></html>"""


@pytest.fixture
def live_site(settings, tmp_path):
    log = []
    site = FastAPI()

    @site.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
    def anything(path: str, request: Request):
        log.append((request.method, "/" + path))
        return HTMLResponse(PAGE)

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(site, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    s = replace(settings, allowed_private_targets=[f"127.0.0.1:{port}"], allowed_ports=[port])
    db = Database(tmp_path / "ro.sqlite")

    def make(lab: bool, steps=6, seconds=60) -> RunContext:
        target = replace(validate_target(f"http://127.0.0.1:{port}/", s), private_allowed=lab)
        limits = BudgetLimits(steps, seconds, 0.0)
        rid = db.create_run(org_id="o", created_by="u", target_url=target.url, origin=target.origin, planner="heuristic", limits=limits)
        return RunContext(rid, target, limits, "heuristic", s, db)
    yield make, log, db
    server.should_exit = True


@pytest.mark.browser
def test_the_planner_and_the_page_send_nothing_to_a_live_site(live_site):
    make, log, db = live_site
    run = make(lab=False)
    run.run()
    r = db.get_run(run.run_id)
    assert r["status"] == "completed", r["error"]
    assert log and {m for m, _ in log} == {"GET"}
    reasons = " ".join(x["reason"] for x in r["usage"]["skipped"])
    assert "forms are not sent" in reasons and "POST request not sent" in reasons
    kinds = {f["kind"] for f in db.findings(run.run_id)}
    assert not kinds & {"js_error", "egress_blocked"}  # our own block is not the site's fault

    log.clear()
    make(lab=True).run()  # the same site as an approved local copy: forms are tested
    assert ("POST", "/send") in log


def _until(test, timeout=40):
    end = time.time() + timeout
    while not test():
        assert time.time() < end, "timed out"
        time.sleep(0.02)


@pytest.mark.browser
def test_a_person_in_control_cannot_send_either_and_uses_up_the_time(live_site):
    make, log, db = live_site
    run = make(lab=False, seconds=12)
    t = threading.Thread(target=run.run)
    t.start()
    _until(lambda: db.get_run(run.run_id)["steps"] if "steps" in db.get_run(run.run_id) else log)
    run.live.request("takeover", "u")
    _until(lambda: run.live.state == "user_control")
    began = time.monotonic()
    for y in (0.25, 0.75):  # the form's button, then the button of the script
        run.live.send_input("u", {"kind": "click", "x": 0.5, "y": y})
    _until(lambda: sum(e["type"] == "note" and e["text"] == "live_read_only" for e in run.live.kept) >= 3)
    t.join(40)  # never given back: control ends with the scan's own time
    assert not t.is_alive() and time.monotonic() - began < 25
    assert {m for m, _ in log} == {"GET"}
    assert "control_limit" in [e.get("text") for e in run.live.kept]
    assert db.get_run(run.run_id)["stop_reason"] == "max_seconds"


@pytest.mark.browser
def test_a_button_stopped_by_the_browser_is_not_reported_as_broken(scan):  # noqa: F811
    app, log = FastAPI(), []

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    def page(path: str, request: Request):
        log.append(request.method)
        return HTMLResponse("""<!doctype html><html lang="en"><title>News</title><h1>News</h1><p>The library opens on Monday.</p>
            <button onclick="fetch('/api/like',{method:'POST'})">Like this</button>""")
    run, findings, _, _, _ = scan(Scripted(), lab=False, app=app, seconds=60)
    assert run["status"] == "completed", run["error"]
    assert set(log) == {"GET"}
    assert any("Like this" in x["reason"] for x in run["usage"]["skipped"]), run["usage"]["skipped"]
    assert not [f["kind"] for f in findings if f["kind"].startswith("agent_")]


def test_forms_are_refused_even_if_a_planner_asks(live_site):
    make, log, _ = live_site
    run = make(lab=False)
    with pytest.raises(PermissionError):
        run.execute_step({"type": "fill_submit", "form": "form", "values": {}}, {"kind": "form_valid"})
    assert not log


class Ready:
    name, provider, local = "test-model", "test", True

    def problem(self):
        return None


@pytest.mark.parametrize(("plan", "operator", "steps", "seconds"), [
    ("trial", (400, 3600), 120, 900),  # the plan is stricter
    ("pro", (400, 3600), 300, 1500),
    ("pro", (50, 700), 50, 700),  # the operator is stricter
])
def test_the_stricter_of_plan_and_operator_limits_an_autonomous_scan(fixture_settings, shop_url, monkeypatch, plan, operator, steps, seconds):
    monkeypatch.setattr("siteveriq.api.make_model", lambda *a, **k: Ready())
    app = create_app(replace(fixture_settings, agent=AgentSettings(provider="ollama", max_steps=operator[0], max_seconds=operator[1])))
    monkeypatch.setattr(app.state.runner, "submit", lambda ctx: None)
    c = tenant_client(app, "limits@example.com")
    if plan != "trial":
        app.state.billing.grant_plan(c.get("/api/auth/me").json()["org"]["id"], plan)
    told = c.get("/api/config").json()["agent"]
    assert (told["max_steps"], told["max_seconds"]) == (steps, seconds)
    body = {"target_url": shop_url, "planner": "agent", "authorization_confirmed": True, "max_ai_cost_usd": 0}
    for over in ({"max_steps": steps + 1, "max_seconds": seconds}, {"max_steps": steps, "max_seconds": seconds + 1}):
        r = c.post("/api/runs", json=body | over)
        assert r.status_code in (400, 402), r.text
    assert c.get("/api/runs").json()["runs"] == []
    r = c.post("/api/runs", json=body | {"max_steps": steps, "max_seconds": seconds})
    assert r.status_code == 201, r.text
