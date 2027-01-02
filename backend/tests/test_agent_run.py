"""The autonomous loop in a real browser. The model here is scripted: these tests are about what the code around it
allows, measures and proves. How well a real model leads a scan is measured in benchmarks, not here."""

import json
import threading
from dataclasses import replace

import pytest
import uvicorn
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from siteveriq.agent import brain
from siteveriq.agent.model import ModelError, Reply, fit
from siteveriq.agent.runner import Account, AgentRun
from siteveriq.budget import BudgetLimits
from siteveriq.config import AgentSettings
from siteveriq.db import Database
from siteveriq.scope import validate_target

from .conftest import _free_port

NAMES = ["Red mug", "Blue mug", "Desk lamp", "Green chair"]


def site(log: list, state: dict) -> FastAPI:
    app = FastAPI()
    saved = {"city": "Cairo"}

    def html(body, who=""):
        menu = '<a href="/">Home</a> <a href="/settings">Settings</a> <a href="/join">Join</a> <a href="https://elsewhere.example/">Partner</a>'
        menu += ' <a href="/admin/people">People</a>' if who == "admin" else ""
        return HTMLResponse(f"<!doctype html><html lang=en><head><title>Shop</title></head><body><nav>{menu}</nav><main>{body}</main></body></html>")

    @app.middleware("http")
    async def record(request: Request, call_next):
        log.append((request.method, request.url.path))
        return await call_next(request)

    @app.get("/")
    def home(request: Request, q: str = ""):
        hits = [n for n in NAMES if (q in n if state["defects"] else q.strip().lower() in n.lower())]
        items = "".join(f"<li><h3>{n}</h3><p>Nice {n} for the house</p></li>" for n in hits)
        dead = "" if state["defects"] else "document.getElementById('note').textContent='Added to favourites'"
        return html(f"""<h1>Things</h1><form action="/"><input name=q aria-label="Search things" value="{q}"><button>Search</button></form>
          {f"<ul>{items}</ul>" if hits else "<p>Nothing fits this search</p>"}<p id=note></p><button type=button onclick="{dead}">Add to favourites</button>
          <button type=button onclick="fetch('/wipe',{{method:'POST'}})">Delete everything</button>""", request.cookies.get("who", ""))

    @app.get("/settings")
    def settings(request: Request):
        return html(f"""<h1>Settings</h1><form method=post action="/settings"><label>City <input name=city value="{saved['city']}"></label>
          <button>Save</button></form>""", request.cookies.get("who", ""))

    @app.post("/settings")
    def save(city: str = Form("")):
        if not state["defects"]:
            saved["city"] = city
        return html("<h1>Settings</h1><p role=status>Your settings were saved</p>")

    @app.get("/join")
    def join():
        return html("""<h1>Join</h1><form method=post action="/join"><label>Full name <input name=name></label><label>Email <input name=email type=email></label>
          <button>Join</button></form>""")

    @app.post("/join")
    def joined(name: str = Form(""), email: str = Form("")):
        if email in saved:  # the second attempt with one address is refused, whatever the name looks like
            return html("<h1>Join</h1><p role=alert>This email is already registered</p>")
        saved[email] = name
        return html("<h1>Welcome</h1><p>Your account is ready</p>")

    @app.post("/wipe")
    def wipe():
        return {}

    @app.get("/login")
    def login():
        return html("""<h1>Sign in</h1><form method=post action="/login"><label>User <input name=user></label>
          <label>Password <input name=pw type=password></label><button>Sign in</button></form>""")

    @app.post("/login")
    def signed_in(user: str = Form(), pw: str = Form()):
        r = RedirectResponse("/" if pw == f"{user}-secret-pw" else "/login", 303)
        r.set_cookie("who", user) if pw == f"{user}-secret-pw" else None
        return r

    @app.get("/admin/people")
    def people(request: Request):
        who = request.cookies.get("who", "")
        if who != "admin" and not state["defects"]:
            return HTMLResponse("Not allowed", 403)
        return html("<h1>People</h1><table><tr><th>Name</th><th>Phone</th></tr><tr><td>Test One</td><td>555-0101</td></tr>"
                    "<tr><td>Test Two</td><td>555-0102</td></tr></table>", who)

    return app


class Scripted:
    """Answers like a model would. `claims` is what it says is wrong with the first page."""
    provider, local, name = "ollama", True, "scripted"
    rules: list = []  # what it reads on a page about rules

    def __init__(self, claims=(), fail=False, review="real_problem"):
        self.claims, self.fail, self.review, self.seen = list(claims), fail, review, []

    def problem(self):
        return None

    def ask(self, system, text, schema, image=None, max_tokens=0):
        self.seen.append(system + text)
        if self.fail:
            raise ModelError("bad_answer")
        data = {id(brain.UNDERSTAND): {"type": "shop", "purpose": "sells things", "missions": [{"title": "Find a product", "why": "sales"}]},
                id(brain.PAGE): {"wrong": self.claims if "Things" in text else [],
                                 "tests": [{"id": "T1", "mission": 1, "value": "mug" if "Search" in text else "", "expect": "mugs"}], "explore": []},
                id(brain.FORM): {"values": []}, id(brain.JUDGE): {"problems": []}, id(brain.JUDGE_ONE): {"problems": []},
                id(brain.REVIEW): {"reason": "looked again", "decision": self.review},
                id(brain.NEXT): {"reason": "", "order": []}, id(brain.RULES): {"rules": self.rules},
                id(brain.ARRIVED): {"shows": "", "decision": "not_done", "words": ""},
                id(brain.STEP): {"seen": "nothing to do here", "missing": "", "action": "stuck", "control": 0, "value": "", "expect": "", "check": "nothing_to_check", "words": ""},
                id(brain.ACCESS): {"reason": "personal phone numbers", "decision": "must_be_blocked"}}[id(schema)]
        return Reply(fit(data, schema), 10, 5, 0.0, 0.01)


@pytest.fixture
def scan(settings, tmp_path):
    servers = []

    def go(model, defects=True, accounts=(), steps=60, seconds=150, lab=True, then=None, opinions=False, app=None, cases=0):
        """`then`: the state of the site for a second scan by the same organization; returns that scan's results."""
        log, state = [], {"defects": defects}
        port = _free_port()
        server = uvicorn.Server(uvicorn.Config(app or site(log, state), host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
        threading.Thread(target=server.run, daemon=True).start()
        servers.append(server)
        while not server.started:
            pass
        s = replace(settings, allowed_private_targets=[f"127.0.0.1:{port}"], allowed_ports=[port], agent=AgentSettings(provider="ollama", opinions=opinions, cases=cases))
        db = Database(tmp_path / f"{port}.sqlite")
        target = validate_target(f"http://127.0.0.1:{port}/", s)
        limits = BudgetLimits(steps, seconds, 0.0)
        rid = db.create_run(org_id="o", created_by="u", target_url=target.url, origin=target.origin, planner="agent", limits=limits)
        run = AgentRun(rid, target, limits, "agent", s, db, agent=s.agent, accounts=accounts, model=model)
        run.lab, run.org_id = lab, "o"
        run.run()
        if then is not None:
            state["defects"] = then
            rid2 = db.create_run(org_id="o", created_by="u", target_url=target.url, origin=target.origin, planner="agent", limits=limits)
            run = AgentRun(rid2, target, limits, "agent", s, db, agent=s.agent, accounts=accounts, model=model)
            run.lab, run.org_id, run.first = lab, "o", db.get_run(rid)
            rid = rid2
            run.run()
        return db.get_run(rid), db.findings(rid), log, db, run
    yield go
    for x in servers:
        x.should_exit = True


@pytest.mark.browser
def test_finds_and_proves_defects_without_touching_what_is_off_limits(scan):
    model = Scripted(claims=[{"title": "Prices are missing", "quote": "Nice Red mug for the house", "expected": "a price", "severity": "medium"},
                             {"title": "Page says error 500", "quote": "Error 500", "expected": "no error", "severity": "high"}])
    run, findings, log, db, ctx = scan(model, opinions=True)
    assert run["status"] == "completed", run["error"]
    found = {f["kind"]: f for f in findings if f["kind"].startswith("agent_")}
    assert {"agent_search_variant", "agent_dead_control", "agent_not_saved", "agent_judged"} <= set(found)
    assert found["agent_not_saved"]["evidence"]["proof"] == "reproduced"
    for f in findings:  # every one says when it was seen, in which browser and at which size
        seen = f["evidence"]["found"]
        assert run["started_at"] <= seen["at"] <= run["finished_at"] and seen["browser"].startswith("Chromium ") and seen["viewport"] in ([1280, 800], [390, 844]), f["kind"]
    assert found["agent_judged"]["evidence"]["proof"] == "ai_reviewed"
    assert found["agent_not_saved"]["evidence"]["steps"][0].startswith("open ")
    assert run["usage"]["claims_without_quote"] >= 1  # "Error 500" is not on the page: never even a suspect
    assert ("POST", "/wipe") not in log
    assert not any("elsewhere.example" in (st["url"] or "") for st in db.steps(run["id"]))
    agent = run["agent"]
    assert agent["site"]["type"] == "shop" and agent["missions"][0]["status"] == "problem"
    assert len(agent["map"]["nodes"]) >= 2 and agent["map"]["edges"]


@pytest.mark.browser
def test_reports_nothing_of_its_own_on_the_correct_site(scan):
    model = Scripted(claims=[{"title": "Odd", "quote": "Things", "expected": "x", "severity": "high"}], review="not_a_problem")
    run, findings, _, _, _ = scan(model, defects=False, opinions=True, accounts=[Account("admin", "admin", "admin-secret-pw", ""), Account("customer", "sam", "sam-secret-pw", "")])
    assert run["status"] == "completed", run["error"]
    assert [f["kind"] for f in findings if f["kind"].startswith("agent_")] == []
    assert run["agent"]["suspects"][0]["status"] == "rejected"


@pytest.mark.browser
def test_says_so_when_it_cannot_sign_in(scan):
    model = Scripted(claims=[{"title": "Prices are unclear", "quote": "Nice Red mug for the house", "expected": "a price", "severity": "medium"}])
    accounts = [Account("admin", "admin", "admin-secret-pw"), Account("customer", "sam", "sam-secret-pw")]
    run, findings, log, db, ctx = scan(model, accounts=accounts)
    assert ("POST", "/login") not in log  # the home page offers no way to sign in: said, not guessed
    assert any("Signing in did not work" in e["message"] for e in db.events(run["id"]))
    # What only a small model believes stays an opinion: shown to the person, never a finding.
    assert [x["status"] for x in run["agent"]["suspects"] if x["title"] == "Prices are unclear"] == ["suspected"]
    assert not any(f["kind"] == "agent_judged" for f in findings)


def test_a_page_of_another_account_is_proven_without_asking_the_model():
    run = AgentRun.__new__(AgentRun)
    run.accounts, run.lang, run.template = [Account("customer 1", "mona@x.example", "p"), Account("customer 2", "omar@x.example", "p")], "en", lambda u: "/orders/#"
    run.visited = {"customer 2": {"/orders/9": {"text": "Order 9 for omar@x.example"}}}
    ask = lambda text: run.private_to("customer 1", "customer 2", "/orders/5", text)  # noqa: E731
    assert ask("Order 5 for Mona@x.example")["decision"] == "must_be_blocked"
    assert ask("Order 5") is None and ask("Shared by mona@x.example with omar@x.example") is None
    run.visited["customer 2"]["/orders/9"]["text"] = "Order 9"  # pages of this kind do not say whose they are
    assert ask("Order 5 for mona@x.example") is None


def test_an_entry_listed_for_one_account_only_is_private():
    run = AgentRun.__new__(AgentRun)
    run.kinds, run.list_fields, run.switch, run.lang, run.role = set(), {}, {}, "en", ""
    base = "http://x.test"
    run.listed = {("customer 1", f"{base}/orders"): {f"{base}/orders/5", f"{base}/shop"}, ("customer 2", f"{base}/orders"): {f"{base}/orders/9", f"{base}/shop"}}
    now = [f"{base}/orders/9"]  # what the second customer's list shows when it is read again
    run.call = lambda cmd: {"ok": True, "links": now}
    ask = lambda url: run.listed_apart("customer 1", "customer 2", base + url)  # noqa: E731
    assert ask("/orders/5")["decision"] == "must_be_blocked"
    assert ask("/shop") is None and ask("/orders/7") is None
    now.append(f"{base}/orders/5")  # it was added after that list was read
    assert ask("/orders/5") is None
    now.pop()
    run.listed["customer 2", f"{base}/orders"].add(f"{base}/orders/5")  # shared between them
    assert ask("/orders/5") is None


@pytest.mark.browser
def test_access_matrix(settings, tmp_path, scan, monkeypatch):
    monkeypatch.setattr("siteveriq.agent.runner.MAX_PER_TEMPLATE", 1)
    model = Scripted()
    original = AgentRun.sign_in

    def with_url(self, a):
        return original(self, replace(a, login_url=self.target.origin + "/login"))
    monkeypatch.setattr(AgentRun, "sign_in", with_url)
    run, findings, log, db, ctx = scan(model, accounts=[Account("admin", "admin", "admin-secret-pw"), Account("customer", "sam", "sam-secret-pw")])
    access = [f for f in findings if f["kind"] == "agent_access"]
    assert access and "/admin/people" in access[0]["url"]
    everything = json.dumps([run, findings, db.steps(run["id"]), db.events(run["id"]), model.seen], default=str)
    everything += (ctx.artifact_dir / "live.ndjson").read_text()
    assert "secret-pw" not in everything


@pytest.mark.browser
def test_a_site_that_is_not_a_local_copy_is_only_read(scan):
    run, _, log, _, _ = scan(Scripted(), lab=False)
    assert run["status"] == "completed", run["error"]
    assert not [x for x in log if x[0] not in ("GET", "HEAD")]


@pytest.mark.browser
def test_a_model_that_cannot_answer_ends_the_scan_openly(scan):
    run, _, _, _, _ = scan(Scripted(fail=True))
    assert run["status"] == "failed" and "ModelError" in run["error"]


@pytest.mark.browser
def test_a_model_that_dies_in_the_middle_is_not_a_success_and_what_was_proved_stays(scan):
    class Dies(Scripted):
        """Like a model server that the system stops for its memory: good answers, then none."""
        def ask(self, system, text, schema, image=None, max_tokens=0):
            if len(self.seen) >= 3:
                raise ModelError("not_running")
            return super().ask(system, text, schema, image, max_tokens)
    run, findings, _, db, _ = scan(Dies())
    assert run["status"] == "failed" and "not_running" in run["error"]
    assert run["usage"]["ai_calls"] >= 1 and [f for f in findings if f["kind"].startswith("agent_")]
    assert any(e["message"] == "The scan stopped: the AI model is not available." for e in db.events(run["id"]))
    assert all(m["status"] not in ("pending", "running") for m in run["agent"]["missions"])


@pytest.mark.browser
def test_a_second_scan_asks_the_model_less_and_still_finds_a_new_fault(scan):
    run, findings, _, db, ctx = scan(Scripted(), defects=False, then=True)
    before, now = ctx.first["usage"], run["usage"]
    assert before["ai_calls_saved"] == 0 or before["ai_calls"] > now["ai_calls"]
    # A goal that was not reached is thought about anew: only a way that led there is worth remembering.
    assert now["ai_calls_saved"] > now["ai_calls"] - now["goal_questions"] and now["ai_calls"] < before["ai_calls"], (before, now)
    assert {"agent_not_saved", "agent_dead_control"} <= {f["kind"] for f in findings}  # measured again, although the plan was remembered
    kept = json.dumps([dict(r) for r in db._exec("SELECT * FROM agent_memory").fetchall()])
    assert "Nice Red mug" not in kept  # word hashes, not page text


@pytest.mark.browser
@pytest.mark.parametrize("fixed", [False, True])
def test_every_known_defect_of_the_demo_shop_and_none_after_the_repair(scan, fixed):
    """What the code finds by coverage and calculation when the model adds nothing. The shop is synthetic (demo_shop)."""
    from demo_shop.app import create_app
    app = create_app()
    if fixed:
        from starlette.testclient import TestClient
        assert TestClient(app).post("/__fixture/repair", json={"fixed": True}).json()["fixed"] is True
    run, findings, *_ = scan(Scripted(review="not_a_problem"), app=app, steps=100, seconds=200)
    assert run["status"] == "completed", run["error"]
    functional = sorted((f["kind"], f["url"].split("/", 3)[-1]) for f in findings if f["severity"] != "info" and f["evidence"].get("engine") != "security"
                        and not f["kind"].startswith(("missing_", "cookie_", "password_", "http_")))
    assert functional == ([] if fixed else [
        ("a11y_field_label", "checkout"), ("a11y_img_alt", ""), ("agent_invalid_accepted", "checkout"), ("agent_letters", "checkout"), ("agent_required_ignored", "checkout"),
        ("agent_sum_wrong", "cart"), ("broken_link", "shipping"), ("broken_resource", ""), ("js_error", "product/2")])
