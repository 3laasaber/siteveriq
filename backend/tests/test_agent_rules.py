"""What a form says beside its fields is tried out. The faulty site writes the rules and does not apply them."""

from uuid import uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from siteveriq.agent import rules

from .test_agent_inputs import f
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)


def test_rules_beside_a_field():
    say = lambda *fields: [(x["field"]["name"], x["bad"]) for x in rules.tests(list(fields))]  # noqa: E731
    pw = f("Password", "password", hint="At least 10 characters, with a letter and a digit.")
    assert say(pw) == [("Password", "Qa7kkkkkk"), ("Password", "Qakkkkkkkkkk")]
    assert say(f("Email", "email"), f("Repeat email address", "email")) == [("Repeat email address", "qa.somebody-else@example.test")]
    assert say(f("كلمة المرور", "password", hint="10 أحرف على الأقل"), f("تأكيد كلمة المرور", "password")) == [("كلمة المرور", "Qa7kkkkkk"), ("تأكيد كلمة المرور", "Other-pass-4711")]
    assert say(f("Email", "email"), f("Phone", "tel", hint="We call again if nobody answers")) == []
    assert rules.tests([pw])[0]["rule"] == "At least 10 characters, with a letter and a digit."


def test_choices_that_are_needed():
    side = lambda name, legend, checked=False: f(name, "radio", role="radio", field_name="side", legend=legend, checked=checked)  # noqa: E731
    left = lambda *fields: [x["left_out"] for x in rules.needed_choices(list(fields))]  # noqa: E731
    assert left(side("Rice", "Side dish (required)"), side("Bread", "Side dish (required)")) == ["side"]
    assert left(side("Rice", "Side dish (required)", True), side("Bread", "Side dish (required)")) == []  # one is chosen already
    assert left(side("Rice", "Side dish")) == [] == left(side("Rice", "Side dish, optional. One is required for the menu"))
    assert left(side("أرز", "الطبق الجانبي (مطلوب)")) == ["side"]


def shop(bad: bool) -> FastAPI:
    app, used = FastAPI(), {}  # used: how often each visitor entered the code

    def html(body: str, status: int = 200) -> HTMLResponse:
        return HTMLResponse(f"""<!doctype html><html lang=en><head><title>Bowls</title></head><body><nav><a href="/">Dish</a> <a href="/join">Join</a> <a href="/pay">Pay</a></nav>
          <main>{body}</main></body></html>""", status)

    def dish(said: str = "", status: int = 200):
        return html(f"""<h1>Lentil bowl</h1>{said and f'<p role=alert>{said}</p>'}<form method=post action="/"><fieldset><legend>Side dish (required)</legend>
          <label><input type=radio name=side value=rice> Rice</label> <label><input type=radio name=side value=bread> Bread</label></fieldset>
          <div><label>Note <input name=note></label></div><button>Order bowl</button></form>""", status)

    def join(said: str = "", status: int = 200):
        return html(f"""<h1>Join</h1>{said and f'<p role=alert>{said}</p>'}<form method=post action="/join">
          <div><label for=e>Email</label><input id=e name=email type=email></div><div><label for=r>Repeat email</label><input id=r name=again type=email></div>
          <div><label for=p>Password</label><input id=p name=pw type=password aria-describedby=h><small id=h>At least 10 characters with a letter and a digit.</small></div>
          <button>Join now</button></form>""", status)

    def pay(who: str, said: str = ""):
        times = used.get(who, 0)
        total = 100 * 0.9 ** times
        off = f"<p>Discount £{100 - total:.2f}</p>" if times else ""
        page = html(f"""<h1>Pay</h1><p>Use code BOWL10 for 10% off</p>{said and f'<p role=status>{said}</p>'}<p>Subtotal £100.00</p>{off}<p>Total £{total:.2f}</p>
          <form method=post action="/pay"><label>Discount code <input name=code></label><button>Use code</button></form>""")
        page.set_cookie("who", who)
        return page

    @app.get("/")
    def home():
        return dish()

    @app.post("/")
    async def order(request: Request):
        return dish("Choose a side dish.", 422) if not (await request.form()).get("side") and not bad else html("<h1>Thank you</h1><p role=status>Your bowl is ordered</p>")

    @app.get("/join")
    def join_page(request: Request):
        return RedirectResponse("/", 303) if request.cookies.get("member") else join()  # who has an account does not see this form again

    @app.post("/join")
    async def joined(request: Request):
        d = await request.form()
        pw = d.get("pw", "")
        if not bad and d.get("email") != d.get("again"):
            return join("The two email addresses are not the same.", 422)
        if not bad and (len(pw) < 10 or pw.isalpha()):
            return join("The password needs at least 10 characters with a letter and a digit.", 422)
        page = html("<h1>Welcome</h1><p role=status>Your account is ready</p>")
        page.set_cookie("member", "1")
        return page

    @app.get("/pay")
    def pay_page(request: Request):
        return pay(request.cookies.get("who") or uuid4().hex)

    @app.post("/pay")
    async def code(request: Request):
        who = request.cookies.get("who") or uuid4().hex
        if (await request.form()).get("code") != "BOWL10":
            return pay(who, "This code is not known.")
        used[who] = used.get(who, 0) + 1 if bad else 1
        return pay(who, "The code was applied.")
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_a_form_that_does_not_keep_to_its_own_words(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(), app=shop(bad), steps=120, seconds=200)
    assert run["status"] == "completed", run["error"]
    mine = [x for x in findings if x["kind"].startswith("agent_")]
    assert {x["kind"] for x in mine} == ({"agent_rule_ignored", "agent_code_repeat"} if bad else set())
    assert sorted(x["params"]["field"] for x in mine if x["kind"] == "agent_rule_ignored") == (["Password", "Repeat email", "Side dish (required)"] if bad else [])
