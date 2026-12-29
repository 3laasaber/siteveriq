"""What must stay true from one page to the next. One small shop, once with every fault and once repaired."""

import re
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from siteveriq.agent import flows

from .test_agent_inputs import f
from .test_agent_oracles import kinds, page
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)


def button(name, **more):
    return f(name, "submit", role="button", nav=False, submit=True, **{"group": 1, **more})


def test_how_many_are_left():
    n = lambda name, row="", text="", **more: flows.left(f(name, more.pop("type", "number"), row=row, **more), page(text=text))  # noqa: E731
    assert n("Number of tickets", "Standing | £12.00 | 7 left") == 7 and n("Quantity", text="Oak chair\nOnly 3 left") == 3
    assert n("الكمية", text="المتاح: 5") == 5 and n("Quantity", "Bolts | In stock: 40") == 40
    assert n("Quantity", "Bolts | £3") is None and n("Phone", text="Only 3 left") is None and n("Quantity", text="3 left\n9 left") is None
    assert n("Quantity", text="Available in 3 colours\n12 months remaining to pay") is None or n("Quantity", text="Available in 3 colours") is None


def test_ends_of_a_range():
    pair = lambda a, b, t="number": flows.ends([f(a, t), f(b, t)])  # noqa: E731
    assert pair("Lowest salary (€)", "Highest salary (€)") and pair("Opens at", "Closes at", "time") and pair("الحد الأدنى", "الحد الأقصى")
    assert not pair("Street", "Town", "text") and not pair("From", "To", "text") and not pair("Minimum order", "Maximum weight")
    lo, hi = flows.ends([f("Minimum age", "number"), f("Maximum age", "number")])
    assert flows.reversed_ends(lo, hi) == ("80", "20")


def test_a_total_that_moves():
    bill = lambda total, *more: page(text="\n".join([*more, f"Total £{total}"]))  # noqa: E731
    name = [f("Full name"), f("Email", "email")]
    moved = lambda a, b, sent=name: kinds(flows.total_moved(a, b, sent))  # noqa: E731
    assert moved(bill("41.00"), bill("43.00")) == ["agent_total_moved"] and moved(bill("41.00"), bill("41.00")) == []
    assert moved(bill("41.00"), bill("46.00", "Delivery £5.00")) == []  # the reason is on the page
    assert moved(bill("41.00"), bill("30.00"), [f("Discount code")]) == [] and moved(bill("41.00"), bill("82.00"), [f("Quantity", "number")]) == []
    pay = lambda label: kinds(flows.check_pay_button({**bill("41.00"), "elements": [button(label)]}))  # noqa: E731
    assert pay("Pay £43.00") == ["agent_total_moved"] and pay("Pay £41.00") == [] == pay("Pay deposit £10.00") and pay("Pay now") == []
    assert flows.one_total(bill("41.00"))[0] == Decimal("41.00")


def test_one_entry_is_taken_out():
    look = lambda *names: page(elements=[button(f"Remove: {x}") for x in names])  # noqa: E731
    out = lambda *left: kinds(flows.removed_more("Remove: Tea", look("Tea", "Tea with milk", "Cake"), look(*left)))  # noqa: E731
    assert out("Cake") == ["agent_removed_more"] and out("Tea with milk", "Cake") == [] and flows.TAKE_OUT.match("remove all") is None


def test_a_change_that_is_only_said():
    was = page(text="Application 7\nIn review", elements=[button("Withdraw application")])
    after = page(text="Your application was withdrawn.\nApplication 7\nIn review", messages=["Your application was withdrawn."])
    said = flows.said_done("Withdraw application", was, after)
    assert said and kinds(flows.no_effect("Withdraw application", said, was, was)) == ["agent_no_effect"]
    assert flows.no_effect("Withdraw application", said, was, page(text="Application 7\nWithdrawn")) == []
    assert flows.said_done("Send reminder", was, page(text="Sent", messages=["Reminder sent, done"])) == ""  # nothing on the page has to change


def test_called_off_and_still_sold():
    sells = [f("Tickets", "select", role="select", nav=False, group=1), button("Buy tickets")]
    look = lambda text, els=sells: kinds(flows.check_called_off(page(text=text, elements=els)))  # noqa: E731
    assert look("Harbour Lights\nThis event has been cancelled.") == ["agent_closed_form"]
    assert look("Harbour Lights\nIf the event is cancelled you get your money back.") == [] == look("Orders can be cancelled until 48 hours before")
    assert look("This event has been cancelled.", [button("Search", group=2)]) == []


def test_one_step_back():
    there = lambda v: page(elements=[f("Phone", "tel", field_name="phone", value=v)])  # noqa: E731
    typed = [("phone", "Phone", "+20 100 000 0000")]
    assert kinds(flows.step_lost(typed, there(""))) == ["agent_step_lost"] and flows.step_lost(typed, there("+20 100")) == [] == flows.step_lost(typed, page())
    assert flows.BACK.match("back to your details") and not flows.BACK.match("back in stock")


def shop(bad: bool) -> FastAPI:
    app, state = FastAPI(), {}

    def of(request: Request) -> dict:
        return state.setdefault(request.state.who, {"en": [], "ar": [], "draft": {}, "asked": True, "said": ""})

    @app.middleware("http")
    async def visitor(request: Request, call_next):
        request.state.who = request.cookies.get("who") or uuid4().hex
        res = await call_next(request)
        res.set_cookie("who", request.state.who)
        return res

    def html(request, body: str, lang="en", status: int = 200) -> HTMLResponse:
        me = of(request)
        said, me["said"] = me["said"], ""
        other = "ar" if lang == "en" else "en"
        flip = f'<a href="/{other}/basket">{"العربية" if other == "ar" else "English"}</a>' if "basket" in request.url.path else ""
        rtl = "rtl" if lang == "ar" else "ltr"
        return HTMLResponse(f"""<!doctype html><html lang={lang} dir={rtl}><head><title>Teas</title></head><body>
          <nav><a href="/">Teas</a> <a href="/en/basket">Basket</a> <a href="/job">New vacancy</a> <a href="/request">Your request</a> <a href="/stock">Stock</a> {flip}</nav>
          <main>{said and f'<p role=status>{said}</p>'}{body}</main></body></html>""", status)

    @app.get("/")
    def tea(request: Request):
        return html(request, """<h1>Green tea</h1><p>£4.00</p><p>Only 6 left</p><form method=post action="/add"><label>Quantity <input name=n type=number value=1 min=1></label><button>Add to basket</button></form>""")

    @app.post("/add")
    async def add(request: Request):
        n, me = int((await request.form()).get("n") or 1), of(request)
        if n < 1 or (n > 6 and not bad):
            return html(request, "<h1>Green tea</h1><p role=alert>Error: only 6 are left.</p>", status=422)
        for lang in ["en"] if bad else ["en", "ar"]:
            me[lang].append(n)
        return RedirectResponse("/en/basket", 303)

    def basket(request, lang):
        rows = of(request)[lang]
        words = {"en": ("Your basket", "Your basket is empty.", "Green tea", "Total", "Remove"), "ar": ("سلة المشتريات", "سلتك فارغة.", "شاي أخضر", "الإجمالي", "إزالة")}[lang]
        lines = "".join(f'<tr><td>{words[2]}</td><td>{n}</td><td>£{4 * n:.2f}</td><td><form method=post action="/{lang}/remove/{i}"><button>{words[4]}</button></form></td></tr>' for i, n in enumerate(rows))
        go = '<p><a href="/details">Checkout</a></p>' if rows and lang == "en" else ""
        return html(request, f"<h1>{words[0]}</h1>" + (f"<table>{lines}</table><p>{words[3]} £{4 * sum(rows) + 2:.2f}</p>{go}" if rows else f"<p>{words[1]}</p>"), lang)

    @app.get("/{lang}/basket")
    def show(request: Request, lang: str):
        return basket(request, lang)

    @app.post("/{lang}/remove/{i}")
    def remove(request: Request, lang: str, i: int):
        rows = of(request)[lang]
        rows.clear() if bad else rows.pop(i)
        return RedirectResponse(f"/{lang}/basket", 303)

    @app.get("/details")
    def details(request: Request):
        me = of(request)
        d = {} if bad else me["draft"]
        return html(request, f"""<h1>Your details</h1><p>Total £{4 * sum(me['en']) + 2:.2f}</p><form method=post action="/details"><label>Full name <input name=name value="{d.get('name', '')}"></label>
          <label>Phone <input name=phone type=tel value="{d.get('phone', '')}"></label><button>Continue</button></form>""")

    @app.post("/details")
    async def detailed(request: Request):
        d = dict(await request.form())
        of(request)["draft"] = d
        if re.search("[٠-٩]", d.get("phone", "")) and bad:
            return HTMLResponse("Internal Server Error", 500)
        if not d.get("name") or not re.fullmatch(r"[+\d ٠-٩()-]{6,}", d.get("phone", "")):
            return html(request, "<h1>Your details</h1><p role=alert>Please enter your name and a phone number.</p>", status=422)
        return RedirectResponse("/review", 303)

    @app.get("/review")
    def review(request: Request):
        total = 4 * sum(of(request)["en"]) + (3.5 if bad else 2)
        return html(request, f"""<h1>Check your order</h1><p>Total £{total:.2f}</p><form method=post action="/review"><label>Message <input name=note></label><button>Send order</button></form><a href="/details">Back</a>""")

    @app.post("/review")
    def ordered(request: Request):
        of(request).update(en=[], ar=[])
        return html(request, "<h1>Thank you</h1><p role=status>Your order is on its way</p>")

    @app.get("/job")
    def job(request: Request):
        return html(request, """<h1>New vacancy</h1><form method=post action="/job"><label>Title <input name=title></label><label>Lowest salary <input name=low type=number></label>
          <label>Highest salary <input name=high type=number></label><button>Publish vacancy</button></form>""")

    @app.post("/job")
    async def posted(request: Request):
        d = await request.form()
        low, high = int(d.get("low") or 0), int(d.get("high") or 0)
        if min(low, high) < 0 or not d.get("title") or (high < low and not bad):
            return html(request, "<h1>New vacancy</h1><p role=alert>Please check the salary: the highest must not be below the lowest.</p>", status=422)
        return html(request, f"<h1>Published</h1><p role=status>The vacancy is online</p><p>£{low} to £{high}</p>")

    @app.get("/request")
    def ask(request: Request):
        open_ = of(request)["asked"]
        return html(request, "<h1>Your request</h1>" + ("<p>State: in review</p><form method=post action='/request'><button>Withdraw request</button></form>" if open_ else "<p>State: withdrawn</p>"))

    @app.post("/request")
    def withdraw(request: Request):
        me = of(request)
        me["said"], me["asked"] = "Your request was withdrawn.", bad
        return RedirectResponse("/request", 303)

    @app.get("/stock")
    def stock(request: Request):
        inner = "<h2>Correct the stock</h2><label>Pieces <input></label><button type=button onclick='shut()'>Close</button>"
        box = f"<div id=w hidden style='position:fixed;inset:20% 30%;background:#fff;border:1px solid'>{inner}</div>" if bad else f"<dialog id=w aria-label='Correct the stock'>{inner}</dialog>"
        script = "function open_(){w.hidden=false} function shut(){w.hidden=true}" if bad else "function open_(){w.showModal()} function shut(){w.close()}"
        return html(request, f"<h1>Stock</h1><p>Green tea: 6</p><button type=button onclick='open_()'>Correct the stock</button>{box}<script>const w=document.getElementById('w');{script}</script>")
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_from_one_page_to_the_next(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(), app=shop(bad), steps=250, seconds=400)
    assert run["status"] == "completed", run["error"]
    mine = {x["kind"] for x in findings if x["kind"].startswith("agent_")}
    assert mine == ({"agent_limit_ignored", "agent_ends_reversed", "agent_total_moved", "agent_step_lost", "agent_removed_more", "agent_no_effect", "agent_dialog_keyboard", "agent_bag_lost"} if bad else set())
    assert any((x["evidence"] or {}).get("status") == 500 or "500" in str(x["params"]) for x in findings) == bad  # a phone number in Arabic digits
