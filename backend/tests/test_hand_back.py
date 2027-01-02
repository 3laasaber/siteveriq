"""A person takes the browser over, opens another page and gives it back: what the scan was about to do is still done,
on the page it was meant for, and nothing seen meanwhile is taken for a result."""

import threading
from dataclasses import replace

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

import siteveriq.agent.runner as runner
from siteveriq.budget import BudgetLimits
from siteveriq.db import Database
from siteveriq.orchestrator import RunContext
from siteveriq.scope import validate_target

from .conftest import _free_port
from .test_agent_run import Scripted, scan  # noqa: F401  (fixture)

AWAY = '<a href="/about" style="position:fixed;inset:50% 0 0 0;background:#fff">About us</a>'


def leaves(live) -> None:
    """Somebody takes control, presses the link that fills the lower half of the window, and gives control back."""
    live.request("takeover", "u")
    threading.Timer(0.6, lambda: live.send_input("u", {"kind": "click", "x": 0.5, "y": 0.75, "dy": 0, "text": "", "key": ""})).start()
    threading.Timer(1.8, lambda: live.request("release", "u")).start()


@pytest.mark.browser
@pytest.mark.parametrize("moment", ["after_the_page", "after_the_choice"])
def test_a_form_is_still_tested_when_a_person_left_its_page(settings, tmp_path, monkeypatch, moment):
    app, sent, held = FastAPI(), [], []

    @app.get("/{path:path}")
    def page(path: str):
        form = '<form method="post" action="/send"><label>Message <input name="message"></label><button>Send</button></form>' if path == "contact" else '<a href="/contact">Contact</a>'
        return HTMLResponse(f'<!doctype html><html lang="en"><title>{path or "Home"}</title><h1>{path or "Home"}</h1>{form}{AWAY}')

    @app.post("/send")
    async def send(request: Request):
        sent.append((await request.form())["message"])
        return HTMLResponse('<!doctype html><html lang="en"><title>Sent</title><h1>Thank you</h1><a href="/">Home</a>')

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        pass
    s = replace(settings, allowed_private_targets=[f"127.0.0.1:{port}"], allowed_ports=[port])
    db, target, limits = Database(tmp_path / "h.sqlite"), validate_target(f"http://127.0.0.1:{port}/", s), BudgetLimits(20, 90, 0.0)
    rid = db.create_run(org_id="o", created_by="u", target_url=target.url, origin=target.origin, planner="heuristic", limits=limits)
    run = RunContext(rid, target, limits, "heuristic", s, db)
    execute, prepare = run.execute_step, run.prepare

    def step(action, meta):
        execute(action, meta)
        if moment == "after_the_page" and action.get("url", "").endswith("/contact") and not held:
            held.append(1)
            leaves(run.live)

    def ready():
        prepare()
        choose = run.planner.choose

        def chosen(cands, context):
            d = choose(cands, context)
            if moment == "after_the_choice" and d.candidate and d.candidate.action["type"] == "fill_submit" and not held:
                held.append(1)
                leaves(run.live)
            return d
        run.planner.choose = chosen
    monkeypatch.setattr(run, "execute_step", step)
    monkeypatch.setattr(run, "prepare", ready)
    run.run()
    server.should_exit = True
    r = db.get_run(rid)
    assert r["status"] == "completed" and held, r["error"]
    assert any(sent), "the form was never sent"
    forms = [x for x in db.steps(rid) if x["action"]["type"] == "fill_submit"]
    assert forms and not any(x["outcome"]["error"] or x["outcome"]["fill_errors"] for x in forms)  # none was tried on the wrong page


@pytest.mark.browser
def test_an_interrupted_test_starts_again_and_only_its_own_result_counts(scan, monkeypatch):  # noqa: F811
    app, held = FastAPI(), []

    @app.get("/{path:path}")
    def page(path: str):
        body = "<p>We have been here since 1990.</p>" if path == "about" else \
            "<p id='out'>Nothing chosen</p><button onclick=\"document.getElementById('out').textContent='It costs 12 euros'\">Show the price</button>"
        return HTMLResponse(f'<!doctype html><html lang="en"><title>{path or "Home"}</title><h1>{path or "Home"}</h1>{body}{AWAY}')
    do = runner.AgentRun.do

    def acting(self, op, el=None, *a, **k):
        if op == "click" and el and el["name"] == "Show the price" and len(held) < 1:
            held.append(1)
            leaves(self.live)
        return do(self, op, el, *a, **k)
    monkeypatch.setattr(runner.AgentRun, "do", acting)
    run, findings, _, db, made = scan(Scripted(), app=app, steps=30, seconds=90)
    assert run["status"] == "completed", run["error"]
    assert held and [t["label"] for t in made.disturbed if isinstance(t, dict)], "the test was not interrupted"
    told = [e for e in made.live.kept if e["type"] == "action" and e.get("observed") == "A person used the browser. The test starts again."]
    assert len(told) == 1
    mine = [x for x in db.steps(run["id"]) if x["action"].get("label") == told[0]["label"]]
    assert len(mine) == 1 and not mine[0]["url"].endswith("/about")
    assert not [f for f in findings if f["kind"].startswith("agent_")]


@pytest.mark.browser
def test_nobody_is_handed_a_browser_without_a_page(scan, monkeypatch):  # noqa: F811
    """Control is asked for while a problem is about to be repeated in a new session: its page opens first."""
    from demo_shop.app import create_app

    from siteveriq.live import LiveRun
    made, call, hold, opened = [], runner.AgentRun.call, LiveRun.hold, []

    def asks(self, msg, *a, **k):
        res = call(self, msg, *a, **k)
        if msg["cmd"] == "new_session" and not made:
            made.append(self)
            self.live.request("takeover", "u")
        return res

    def held(live, *a, **k):
        spots = made[0].call({"cmd": "locate", "targets": [{"selector": "h1"}], "shot": None, "best": True}).get("spots")
        opened.append(bool(spots and spots[0]))
        live.request("release", "u")
        return hold(live, *a, **k)
    monkeypatch.setattr(runner.AgentRun, "call", asks)
    monkeypatch.setattr(LiveRun, "hold", held)
    run, *_ = scan(Scripted(), app=create_app(), steps=14, seconds=90)
    assert run["status"] == "completed", run["error"]
    assert opened == [True]
