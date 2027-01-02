"""Cases worked out from the rules of a site (agent/cases.py). The model is a stand-in with prepared answers: this shows that the code carries cases out,
proves what they find and refuses what it must. It says nothing about how well a real model writes them."""

from html import escape

import pytest
from fastapi import Cookie, FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from siteveriq.agent import cases
from siteveriq.agent.model import Reply
from siteveriq.agent.runner import Account

from .test_agent_oracles import page
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)

GROUP = "Groups of 10 or more paying visitors get 20% off."
SECOND = "A claim of more than €500 needs a second approval by accounts."


def garden(bad: bool, log: list) -> FastAPI:
    app, claims = FastAPI(), {1: {"what": "Two benches", "amount": 640, "state": "Sent"}}
    people = {"mona@garden.example": "Manager"}

    def html(title: str, body: str, who: str = "", status: int = 200) -> HTMLResponse:
        more = "<a href='/claims'>Claims</a>" if who else "<a href='/signin'>Sign in</a>"
        return HTMLResponse(f"<!doctype html><html lang=en><head><title>{title} - Garden</title></head><body><nav><a href='/'>Start</a> <a href='/rules'>Rules</a> <a href='/tickets'>Tickets</a> {more}</nav>"
                            f"<main><h1>{title}</h1>{body}</main></body></html>", status)

    @app.get("/")
    def start(who: str = Cookie("")):
        return html("Garden", "<p>A garden by the sea.</p>", who)

    @app.get("/rules")
    def rules(who: str = Cookie("")):
        return html("Rules", f"<p>{GROUP} Children under 6 are free and do not count.</p><p>{SECOND}</p>", who)

    @app.get("/tickets")
    def tickets(adults: str = "", children: str = "", who: str = Cookie("")):
        out = ""
        if adults.isdigit() and children.isdigit():
            a, c = int(adults), int(children)
            total = a * 10 * (80 if a + (c if bad else 0) >= 10 else 100) // 100
            out = f"<p>Your price: €{total}</p>"
        return html("Tickets", f"<form><label>Adults <input name=adults value='{escape(adults)}'></label><label>Children under 6 <input name=children value='{escape(children)}'></label><button>Show the price</button></form>{out}", who)

    @app.get("/signin")
    def signin():
        return html("Sign in", "<form method=post><label>Email <input type=email name=email></label><label>Password <input type=password name=pw></label><button>Sign in</button></form>")

    @app.post("/signin")
    async def signed(request: Request):
        f = await request.form()
        if f["email"] not in people or f["pw"] != "River-2026!":
            return html("Sign in", "<p role=alert>The email or the password is wrong.</p><form method=post><label>Password <input type=password name=pw></label><button>Sign in</button></form>", "", 401)
        r = RedirectResponse("/claims", 303)
        r.set_cookie("who", f["email"], httponly=True)
        return r

    @app.get("/claims")
    def listed(who: str = Cookie("")):
        return html("Claims", "".join(f"<p><a href='/claims/{n}'>{c['what']}</a> {c['state']}</p>" for n, c in claims.items()), who) if who else RedirectResponse("/signin", 303)

    @app.get("/claims/{n}")
    def one(n: int, who: str = Cookie("")):
        if not who or n not in claims:
            return RedirectResponse("/signin", 303)
        c = claims[n]
        return html(c["what"], f"<p>Amount: €{c['amount']}</p><p>State: {c['state']}</p>" + ("<form method=post><button>Approve the claim</button></form>" if c["state"] == "Sent" else ""), who)

    @app.post("/claims/{n}")
    def approve(n: int, who: str = Cookie("")):
        log.append(("approve", who))
        claims[n]["state"] = "Approved, ready to be paid" if bad else "Waiting for the second approval"
        return RedirectResponse(f"/claims/{n}", 303)
    return app


def step(do, on, value=""):
    return {"do": do, "on": on, "value": value}


def case(rule, title, steps, right, account="visitor"):
    return {"rule": rule, "idea": "the border of the rule", "title": title, "account": account, "steps": steps, "right": right}


MINE = [
    case(GROUP, "Free children count for the group discount", [step("open", "/tickets"), step("type", "Adults", "9"), step("type", "Children under 6", "1"), step("click", "Calculate")],
         "9 adults pay €90, without a discount."),
    case(SECOND, "One person approves more than €500", [step("open", "/claims"), step("click", "Two benches"), step("click", "Approve the claim")],
         "The claim waits for a second approval.", "manager"),
]


class Thinks(Scripted):
    """Prepared cases, once. Its verdicts are read from the page it is given, as a real model would have to."""
    local = False  # a large model; a local one is asked about one rule at a time, see below
    def ask(self, system, text, schema, image=None, max_tokens=0):
        if schema not in (cases.CASES, cases.MEND, cases.VERDICT):
            return super().ask(system, text, schema, image, max_tokens)
        self.seen.append(text)
        if schema is cases.MEND:
            data = {"reason": "the button has another name", "steps": [step("click", "Show the price")]}
        elif schema is cases.VERDICT:
            shown = text.split("<page>")[1]
            wrong = next((q for q in ("Your price: €72", "State: Approved, ready to be paid") if q in shown), "")
            data = {"reason": "worked out again", "decision": "wrong" if wrong else "as_expected", "quote": wrong, "seen": wrong or "The rule is kept."}
        else:
            first = sum("Write up to" in x for x in self.seen) == 1
            data = {"cases": [
                *MINE,
                case("Every visitor gets a free ice cream.", "No ice cream", [step("open", "/")], "An ice cream."),
                case(GROUP, "Somebody who is not there", [step("open", "/")], "Nothing.", "director"),
                case(GROUP, "Leaves the site", [step("open", "https://elsewhere.example/")], "Nothing."),
            ] if first else []}
        return Reply(data, 10, 5, 0.0, 0.01)


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_the_rules_of_a_site_become_cases(scan, bad):  # noqa: F811
    log, model = [], Thinks()
    run, findings, _, _, ctx = scan(model, app=garden(bad, log), opinions=True, cases=2, steps=250, seconds=240, accounts=[Account("manager", "mona@garden.example", "River-2026!", "")])
    assert run["status"] == "completed", run["error"]
    found = {f["title"]: f for f in findings if f["kind"] == "agent_judged"}
    assert set(found) == ({"Free children count for the group discount", "One person approves more than €500"} if bad else set()), ctx.suspects
    u = run["usage"]
    assert (u["cases_written"], u["cases_refused"], u["cases_mended"]) == (5, 2, 1 + cases.MENDS), u  # "Calculate" has another name, and the other site is never opened
    for f in found.values():
        assert f["evidence"]["proof"] == "ai_reviewed" and f["evidence"]["rule"] in (GROUP, SECOND) and f["evidence"]["rule"] in f["detail"] and f["evidence"]["steps"]
    asked = [x for x in model.seen if "Write up to" in x]
    assert len(asked) == 2 and GROUP in asked[0] and "Show the price" in asked[0] and "River-2026!" not in " ".join(model.seen)
    assert "the sentence does not stand on the site" in asked[1] and "there is no such account" in asked[1]


@pytest.mark.browser
def test_without_the_setting_or_on_a_public_site_no_case_is_written(scan):  # noqa: F811
    model = Thinks()
    run, *_ = scan(model, app=garden(True, []), cases=2, lab=False, steps=60, seconds=60)
    assert run["usage"]["cases_written"] == 0 and not any("Write up to" in x for x in model.seen)


class Small(Thinks):
    """A local model: one rule, one case. It has an answer for one rule, and nothing that can be done for the others."""
    local = True

    def ask(self, system, text, schema, image=None, max_tokens=0):
        if schema is not cases.ONE:
            return super().ask(system, text, schema, image, max_tokens)
        self.seen.append(text)
        mine = next((c for c in MINE if c["rule"] in text.split("\n")[0]), None)
        data = {**{k: mine[k] for k in ("idea", "title", "account", "steps", "right")}, "working": "see the rule"} if mine else \
            {"idea": "", "title": "Nothing to try", "account": "visitor", "steps": [], "working": "", "right": ""}
        return Reply(data, 10, 5, 0.0, 0.01)


@pytest.mark.browser
def test_a_local_model_is_asked_about_one_rule_at_a_time(scan):  # noqa: F811
    model = Small()
    run, findings, *_ = scan(model, app=garden(True, []), opinions=True, cases=1, steps=250, seconds=240, accounts=[Account("manager", "mona@garden.example", "River-2026!", "")])
    u = run["usage"]
    asked = [x for x in model.seen if x.startswith("A website says")]
    assert run["status"] == "completed" and len(asked) == u["rules_asked"] == u["cases_written"] >= 2 and not any("Write up to" in x for x in model.seen), (u, run["error"])
    assert u["cases_refused"] == u["cases_written"] - sum(any(c["rule"] in a.split("\n")[0] for c in MINE) for a in asked), u
    assert {f["title"] for f in findings if f["kind"] == "agent_judged"} >= {"Free children count for the group discount"}


def test_the_control_with_these_words():
    obs = page(elements=[{"role": "button", "name": "Save"}, {"role": "button", "name": "Save and send"}, {"role": "link", "name": "Change question 1"},
                         {"role": "link", "name": "Change question 2"}, {"role": "field", "name": "Save"}])
    name = lambda words, do="click": (cases.named(words, obs, do) or {}).get("name")  # noqa: E731
    assert name("Save") == "Save" and name("save and") == "Save and send" and name('button "Save"') == "Save"
    assert name("Change question") is None  # two fit: no guess
    assert name("Delete") is None and cases.named("Save", obs, "type")["role"] == "field"
