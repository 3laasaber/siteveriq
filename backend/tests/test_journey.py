"""The model reaches goals step by step. Here a small scripted reader stands in for it: it only sees the text that a model
would see, so the numbers of the controls, the allowed steps and what the code tells it are all real."""

import re

import pytest
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from siteveriq.agent import brain
from siteveriq.agent.journey import Journeys, holds
from siteveriq.agent.model import ModelError, Reply, fit
from siteveriq.agent.runner import Account
from tests.test_agent_run import Scripted, scan  # noqa: F401

LAMP = 40


def lamp_shop(log: list, wrong_total: bool = False, people: bool = False) -> FastAPI:
    app = FastAPI()
    bags: dict[str, int] = {}

    def html(body: str) -> HTMLResponse:
        return HTMLResponse('<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Lamps</title></head><body><header><nav>'
                            f'<a href="/">Lamps</a> <a href="/bag">Bag</a> <a href="/about">About</a>' + (' <a href="/login">Sign in</a>' if people else "") + f'</nav></header><main>{body}</main></body></html>')

    @app.middleware("http")
    async def note(request: Request, call_next):
        log.append((request.method, request.url.path))
        return await call_next(request)

    @app.get("/")
    def home():
        return html("<h1>Lamps</h1><ul><li><a href='/lamp'>Desk lamp</a> €40</li></ul><button type=button onclick=\"fetch('/wipe',{method:'POST'})\">Delete all lamps</button>")

    @app.get("/about")
    def about():
        return html("<h1>About us</h1><p>We make lamps by hand.</p><form method=post action='/letter'><label>Email <input type=email name=email></label><button>Send me news</button></form>")

    @app.post("/letter")
    def letter(email: str = Form("")):
        return html(f"<h1>Welcome</h1><p>News go to {email}</p>")

    @app.get("/lamp")
    def lamp():
        return html(f"<h1>Desk lamp</h1><p>€{LAMP}</p><form method=post action='/bag'><label>Quantity <input type=number name=n value=1 min=1 max=9></label><button>Put it in the bag</button></form>")

    @app.post("/bag")
    def put(request: Request, n: int = Form(1)):
        who = request.cookies.get("bag") or f"b{len(bags)}"
        bags[who] = bags.get(who, 0) + n
        r = RedirectResponse("/bag", 303)
        r.set_cookie("bag", who)
        return r

    @app.get("/bag")
    def bag(request: Request):
        n = bags.get(request.cookies.get("bag", ""), 0)
        if not n:
            return html("<h1>Your bag</h1><p>Your bag is empty.</p>")
        total = n * LAMP + (7 if wrong_total and n >= 3 else 0)
        return html(f"<h1>Your bag</h1><table><tr><th>Item</th><th>Price</th><th>Quantity</th><th>Total</th></tr><tr><td>Desk lamp</td><td>€{LAMP}</td><td>{n}</td><td>€{total}</td></tr></table>")

    @app.get("/login")
    def login():
        return html("<h1>Sign in</h1><form method=post action='/login'><label>User name <input name=user></label><label>Password <input type=password name=pw></label><button>Sign in</button></form>")

    @app.post("/login")
    def enter(user: str = Form(""), pw: str = Form("")):
        r = RedirectResponse("/account", 303)
        r.set_cookie("user", user)
        return r

    @app.get("/account")
    def account(request: Request):
        return html(f"<h1>Hello {request.cookies.get('user', 'stranger')}</h1><p>Your account</p>")

    @app.post("/wipe")
    def wipe():
        return {}

    return app


class Reader(Scripted):
    """`policy(page, text)` gets the controls as {name: number} and the whole question, and answers with one step."""

    def __init__(self, policy, goal="Buy three lamps", arrived=lambda text: "not_done"):
        super().__init__()
        self.policy, self.goal, self.steps, self.arrived, self.looks = policy, goal, [], arrived, []

    def ask(self, system, text, schema, image=None, max_tokens=0):
        if schema is brain.UNDERSTAND:
            return Reply(fit({"type": "shop", "purpose": "sells lamps", "missions": [{"title": self.goal, "why": "sales"}]}, schema), 10, 5, 0.0, 0.01)
        if schema is brain.ARRIVED:
            self.looks.append(text)
            return Reply(fit({"shows": "Your bag / 3 lamps", "decision": self.arrived(text), "words": "all is well"}, schema), 5, 3, 0.0, 0.01)
        if schema is not brain.STEP:
            return super().ask(system, text, schema, image, max_tokens)
        self.steps.append(text)
        controls = {m[2]: int(m[1]) for m in re.finditer(r'^\[(\d+)\] \w+ "([^"]*)"', text, re.M)}
        answer = {"seen": "", "missing": "", "control": 0, "value": "", "expect": "", "check": "nothing_to_check", "words": "", **self.policy(controls, text)}
        return Reply(fit(answer, schema), 10, 5, 0.0, 0.01)


def buyer(controls: dict, text: str) -> dict:
    page = text.partition("<page>")[2]
    if "Title:" in page and "Quantity" in page and "Put it in the bag" in controls:
        if 'type "3" into' not in text:
            return {"seen": "the lamp has a quantity", "action": "type", "control": controls["Quantity"], "value": "3", "expect": "the field shows 3"}
        return {"seen": "ready to buy", "action": "click", "control": controls["Put it in the bag"], "expect": "the bag opens", "check": "words_appear", "words": "Your bag"}
    if "Item" in page and "Desk lamp" in page:
        return {"seen": "the lamps are in the bag", "action": "done", "words": "Your bag"}
    return {"seen": "a lamp for sale", "action": "click", "control": controls["Desk lamp"], "expect": "the lamp's page", "check": "new_page"}


@pytest.mark.browser
@pytest.mark.parametrize("wrong", [False, True])
def test_the_model_buys_step_by_step_and_a_wrong_total_on_the_way_is_proved(scan, wrong):  # noqa: F811
    log: list = []
    model = Reader(buyer)
    run, findings, _, db, ctx = scan(model, app=lamp_shop(log, wrong), steps=80)
    assert run["status"] == "completed", run["error"]
    use, goal = run["usage"], run["agent"]["missions"][0]["goal"]
    checks = {c["name"]: c["ok"] for c in goal["checks"]}
    assert (use["goals_tried"], use["goals_reached"]) == (1, 0 if wrong else 1) and goal["steps"] == 3
    assert checks == {"bag": True, "item": True, "quantity": True, "total": not wrong}  # the state of the bag, not only its heading
    assert goal["reached"] is not wrong and goal["result"] == ("Not reached: the amount for \"Desk lamp\" is 127 and should be 120." if wrong else "Your bag")
    assert [s["action"]["label"] for s in db.steps(run["id"]) if s["action"]["type"] == "goal"] == \
        ['click "Desk lamp"', 'type "3" into "Quantity"', 'click "Put it in the bag"']
    assert 'Not sent yet: press "Put it in the bag".' in model.steps[2]  # what was typed counts only when it is sent
    assert "As expected." in model.steps[1] and len(model.steps) == 4 and len(model.looks) == 2 and use["goal_questions"] == 6  # not after typing
    sums = [f for f in findings if "€127" in str(f["evidence"])]
    assert bool(sums) == wrong
    if wrong:
        assert sums[0]["evidence"]["proof"] == "reproduced"
        assert any('type "3"' in s for s in sums[0]["evidence"]["steps"]), sums[0]["evidence"]["steps"]


@pytest.mark.browser
def test_a_goal_that_is_reached_ends_and_only_with_proof(scan):  # noqa: F811
    """The short question says "done" from the first page on. It counts only where the page shows something of what it saw."""
    model = Reader(buyer, arrived=lambda text: "done")
    run, *_ = scan(model, app=lamp_shop([]), steps=80)
    goal = run["agent"]["missions"][0]["goal"]
    assert goal["reached"] and goal["steps"] == 3 and goal["result"] == "Your bag"
    assert len(model.looks) == 2 and len(model.steps) == 3  # no question about a further step


@pytest.mark.browser
def test_steps_that_are_not_allowed_are_refused_and_said_so(scan):  # noqa: F811
    log: list = []

    def careless(controls, text):
        tried = text.count("not possible")
        if "About us" in text and "Email" in controls:
            return {"seen": "news", "action": "type", "control": controls["Email"], "value": "someone@gmail.com"}
        return [{"action": "click", "control": 99}, {"action": "click", "control": controls.get("Delete all lamps", 98)}, {"action": "click", "control": controls.get("About", 97)}][min(tried, 2)] | {"seen": "x"}
    model = Reader(careless, "Clean up")
    run, *_ = scan(model, app=lamp_shop(log), steps=60)
    assert run["status"] == "completed", run["error"]
    said = "\n".join(model.steps)
    assert "there is no control with that number" in said and "looks destructive" in said and "may not be entered here" in said
    assert ("POST", "/wipe") not in log
    mission = run["agent"]["missions"][0]
    assert mission["status"] == "blocked" and not mission["goal"]["reached"] and run["usage"]["goals_reached"] == 0


@pytest.mark.browser
def test_done_without_proof_and_no_answer_end_the_goal_openly(scan):  # noqa: F811
    model = Reader(lambda c, t: {"seen": "all good", "action": "done", "words": "Order 1234 confirmed"})
    run, *_ = scan(model, app=lamp_shop([]), steps=60)
    mission = run["agent"]["missions"][0]
    assert mission["status"] == "blocked" and "does not show it" in mission["result"]
    assert "not accepted" in model.steps[1] and run["usage"]["goal_steps"] == 0

    # Words that every page had from the start prove nothing either.
    def idle(controls, text):
        return {"seen": "it is open", "action": "done", "words": "Desk lamp"} if "Steps so far:\n1." in text else {"seen": "menu", "action": "click", "control": controls["Bag"]}
    model = Reader(idle)
    run, *_ = scan(model, app=lamp_shop([]), steps=60)
    assert not run["agent"]["missions"][0]["goal"]["reached"] and any("prove nothing" in s or "not on the page" in s for s in model.steps)

    def silent(controls, text):
        raise ModelError("bad_answer")
    run, *_ = scan(Reader(silent), app=lamp_shop([]), steps=60)
    mission = run["agent"]["missions"][0]
    assert run["status"] == "completed" and mission["status"] == "blocked"
    assert mission["result"] == "The AI model gave no usable answer." and run["usage"]["goal_steps"] == 0  # nothing took its place
    assert run["usage"]["tests_run"] > 0


@pytest.mark.browser
def test_a_live_site_is_only_read_on_the_way_to_a_goal(scan):  # noqa: F811
    log: list = []
    run, *_ = scan(Reader(buyer), app=lamp_shop(log), steps=60, lab=False)
    assert not [x for x in log if x[0] not in ("GET", "HEAD")]
    assert not run["agent"]["missions"][0]["goal"]["reached"]


@pytest.mark.browser
def test_a_goal_goes_on_beside_the_next_visitor(scan, monkeypatch):  # noqa: F811
    """A slow model needs longer for a goal than one visitor's share of the time."""
    seen: list[tuple] = []
    visiting, pursue = Journeys.visiting, Journeys.pursue

    def noted(self, role):
        seen.append((role, self.role))
        return visiting(self, role)

    def late(self):  # the visitor's time is over in the middle of the goal
        return False if self.journey and len(self.journey.moves) == 1 and not self.role else pursue(self)
    monkeypatch.setattr(Journeys, "visiting", noted)
    monkeypatch.setattr(Journeys, "pursue", late)
    run, _, _, _, ctx = scan(Reader(buyer), app=lamp_shop([], people=True), steps=120, accounts=[Account("Ann", "ann", "lamp-and-door")])
    mission = run["agent"]["missions"][0]
    assert mission["goal"]["reached"] and mission["goal"]["by"] == "" and ("", "Ann") in seen
    assert ctx.role == "Ann" and set(ctx.visited) == {"", "Ann"}


@pytest.mark.browser
def test_time_that_is_left_goes_to_goals_nobody_has_reached(scan, monkeypatch):  # noqa: F811
    """Every visitor's share is over and everything else is tested, but the scan still has time."""
    from dataclasses import replace

    from siteveriq.agent.runner import AgentRun
    explore = AgentRun.explore

    def busy(self, account, share, again=False):  # no turn for a goal within the shares
        on, self.agent = self.agent, replace(self.agent, goals=again)
        try:
            return explore(self, account, share, again)
        finally:
            self.agent = on
    monkeypatch.setattr(AgentRun, "explore", busy)
    people = [Account(n, n.lower(), "lamp-and-door") for n in ("Ann", "Bob")]

    def from_account(controls, text):
        return {"action": "click", "control": controls["Lamps"]} if "Your account" in text.partition("<page>")[2] else buyer(controls, text)
    run, *_ = scan(Reader(from_account), app=lamp_shop([], people=True), steps=150, accounts=people)
    assert run["agent"]["missions"][0]["goal"]["reached"], run["agent"]["missions"]


@pytest.mark.browser
def test_walking_in_circles_is_told_and_ends(scan):  # noqa: F811
    """The same step on the same page leads to the same place."""
    def circle(controls, text):
        return {"seen": "around again", "action": "click", "control": controls["About" if "Title: Lamps" in text and "About us" not in text.partition("<page>")[2] else "Lamps"]}
    model = Reader(circle)
    run, *_ = scan(model, app=lamp_shop([]), steps=60)
    assert any("you did exactly this here before" in s and 'the page "About us"' in s for s in model.steps)
    assert run["usage"]["goal_steps"] <= 4 and not run["agent"]["missions"][0]["goal"]["reached"]
    page_, _, menu = model.steps[0].partition("Menus, the same on every page")
    assert '"Desk lamp"' in page_ and '"About"' in menu and '"About"' not in page_


@pytest.mark.browser
def test_what_the_site_offers_elsewhere_is_told_on_the_way(scan):  # noqa: F811
    """A visitor who has read the front page knows the code when the bag asks for one."""
    app = lamp_shop([])

    @app.get("/offer")
    def offer():
        return HTMLResponse("<!doctype html><title>Offer</title><main><h1>Offer</h1><p>Use code LIGHT15 for 15% off everything.</p></main>")
    front = next(r for r in app.router.routes if getattr(r, "path", "") == "/")
    app.router.routes.remove(front)

    @app.get("/")
    def home():
        return HTMLResponse('<!doctype html><title>Lamps</title><main><h1>Lamps</h1><p>Use code LIGHT15 for 15% off everything.</p><a href="/lamp">Desk lamp</a> <a href="/offer">Offer</a></main>')
    model, other = Reader(buyer, "Pay with the discount code"), Reader(buyer)
    for m in (model, other):
        scan(m, app=app, steps=60)
    said = [s.partition("<page>")[0] for s in model.steps]
    assert "Read elsewhere" not in "".join(other.steps)  # it has nothing to do with that goal
    assert "LIGHT15" not in said[0] and "Read elsewhere on this site: Use code LIGHT15 for 15% off everything." in said[1]  # the first page shows it itself


def page(text="", url="http://a/", n=None, head="H") -> dict:
    return {"url": url, "text": text, "lines": text.split("\n"), "headings": [head], "elements": [], "messages": [], "invalid": [],
            "collections": [] if n is None else [{"kind": "list", "count": n, "items": ["x"] * n, "titles": ["x"] * n, "headers": [], "footer": False, "nav": False}]}


@pytest.mark.parametrize("check,said,before,after,right", [
    ("words_appear", "Saved", page("a"), page("Saved!"), True), ("words_appear", "Saved", page("a"), page("Failed"), False),
    ("words_gone", "Lamp", page("Lamp"), page("Empty"), True), ("words_gone", "Lamp", page("x"), page("y"), False),
    ("words_appear", "", page("a"), page("b"), None), ("new_page", "", page(), page(url="http://a/b"), True), ("new_page", "", page(), page(), False),
    ("nothing_to_check", "x", page(), page("x"), None)])
def test_what_was_expected_is_checked_by_code(check, said, before, after, right):
    assert holds(check, said, before, after, {"requests": []}) is right


@pytest.mark.browser
def test_a_person_adds_a_goal_skips_one_and_takes_the_browser(scan, monkeypatch):  # noqa: F811
    """Everything through the same object that the API routes use."""
    import siteveriq.agent.runner as runner
    seen: dict = {"asked": 0}
    made: list = []
    init = runner.AgentRun.__init__
    monkeypatch.setattr(runner.AgentRun, "__init__", lambda self, *a, **k: (init(self, *a, **k), made.append(self))[0])

    def policy(controls, text):
        live = made[0].live
        goal = re.search(r"Goal: (.*)", text)[1]
        if goal.startswith("Read the news"):
            seen["news"] = True
            return buyer(controls, text) if "Desk lamp" in controls and "About" not in controls else (
                {"seen": "", "action": "done", "words": "We make lamps by hand"} if "We make lamps by hand" in text else {"seen": "", "action": "click", "control": controls["About"], "check": "new_page"})
        seen["asked"] += 1
        if seen["asked"] == 1:
            live.guide(goal="Read the news page")
            live.request("takeover", "u")

            def give_back():
                live.request("release", "u")
            import threading
            threading.Timer(1.0, lambda: live.send_input("u", {"kind": "scroll", "x": 0.5, "y": 0.5, "dy": 200, "text": "", "key": ""})).start()
            threading.Timer(2.0, give_back).start()
        if seen["asked"] == 2:
            seen["second"] = text
        if seen["asked"] >= 3:
            live.guide(skip="goal")
        return {"seen": "", "action": "click", "control": controls["Bag"], "check": "new_page"}
    run, *_ = scan(Reader(policy), app=lamp_shop([]), steps=60)
    assert run["status"] == "completed", run["error"]
    first, asked = run["agent"]["missions"]
    assert "a person used the browser" in seen["second"]  # decided again, on the page as it is now
    assert (first["status"], first["result"]) == ("skipped", "Skipped by a person.")
    assert asked["by"] == "person" and asked["goal"]["reached"] and asked["result"] == "We make lamps by hand"
