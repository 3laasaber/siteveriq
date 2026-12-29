"""Lists of records: days that limit them, the total below them, states without words, exports, and payments above what is owed."""

from datetime import date

import pytest
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse

from siteveriq.agent import brain
from siteveriq.agent import oracles as o
from siteveriq.agent import outcomes as c
from siteveriq.agent.actions import options
from siteveriq.agent.model import Reply, fit
from siteveriq.agent.runner import Account, AgentRun
from siteveriq.scope import Target

from .test_agent_inputs import f
from .test_agent_oracles import kinds, page
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)

TARGET = Target("http://x/a", "http", "x", 80, (), True)


def table(rows, foot=(), heads=("No", "Issued", "Amount"), **more):
    return {"kind": "table", "headers": list(heads), "cells": rows, "items": [" | ".join(r) for r in rows], "titles": [" ".join(r[:2]) for r in rows], "links": [None] * len(rows),
            "count": len(rows), "selector": "table", "foot": [list(foot)] if foot else [], "wordless": [], **more}


ROWS = [["A-1", "3 May 2026", "£10.00"], ["A-2", "9 May 2026", "£20.50"], ["A-3", "31 May 2026", "£5.00"]]


def test_the_total_below_a_table():
    foot = lambda label, amount: [{"col": 0, "text": label}, {"col": 2, "text": amount}]  # noqa: E731
    show = lambda *a, rows=ROWS: kinds(o.check_foot(page(collections=[table(rows, foot(*a))])))  # noqa: E731
    assert show("Total", "£35.50") == [] and show("Total", "£99.00") == ["agent_sum_wrong"] and show("3 invoices", "£99.00") == ["agent_sum_wrong"]
    assert show("Average", "£11.83") == [] and show("Total", "3") == [] and show("Note", "£99.00") == []
    assert show("Total", "£1.00", rows=[["A-1", "3 May 2026", "-£10.00"], *ROWS[1:]]) == []  # credit notes: not judged


def test_what_a_total_below_a_table_does_not_say():
    one = lambda label, col=2: [{"col": 0, "text": label}, {"col": col, "text": "£99.00"}]  # noqa: E731
    assert o.check_foot(page(collections=[table(ROWS, one("Total of the 24 selected invoices"))])) == []  # 3 of 24 are on this page
    assert o.check_foot(page(collections=[table(ROWS)])) == []
    bill = table(ROWS)
    bill["foot"] = [one("Subtotal"), one("VAT"), one("Total")]
    assert o.check_foot(page(collections=[bill])) == []


def test_page_numbers_as_a_screen_reader_hears_them():
    link = lambda name: {"role": "link", "name": name, "group": None}  # noqa: E731
    paged = page(elements=[link("Page 1"), link("Page 2")])
    assert o.has_more_pages(paged) and o.next_control(paged)["name"] == "Page 2"
    assert not o.has_more_pages(page(elements=[link("Invoice 1"), link("Page about us")]))


def test_what_is_overdue_is_still_open():
    names = ["All", "Waiting for payment", "Overdue", "Paid"]
    rows = lambda *states: table([[f"A-{i}", s, "£5.00"] for i, s in enumerate(states)])  # noqa: E731
    before = page(collections=[rows("Waiting for payment", "Overdue", "Paid")])
    look = lambda chosen, *states: kinds(o.check_filter(chosen, names, before, page(collections=[rows(*states)]))[0])  # noqa: E731
    assert look("Waiting for payment", "Waiting for payment", "Overdue") == []
    assert look("Waiting for payment", "Waiting for payment", "Paid") == ["agent_filter_wrong"] and "agent_filter_wrong" in look("Overdue", "Waiting for payment")


def test_a_figure_is_not_an_entry():
    assert o.check_detail("£6,362.20 | open", "£6,362.20", page(text="Total £11,325.34")) == []


def test_less_than_nothing_as_a_price_needs_no_opinion():
    wrong = lambda field: AgentRun.plainly_wrong({"field": field, "entered": "-3"})  # noqa: E731
    assert wrong("Amount, VAT included (£)") and wrong("الكمية") and not wrong("Longitude") and not wrong("Credit amount")


def test_a_tax_after_a_discount():
    bill = lambda vat, total: kinds(o.check_money(page(text=f"Subtotal £740.00\nDiscount, 10% -£74.00\nVAT, 20% of the amount after discount £{vat}\nTotal £{total}")))  # noqa: E731
    assert bill("133.20", "799.20") == [] and bill("148.00", "814.00") == ["agent_sum_wrong"]


def test_the_page_of_a_customer_lists_other_amounts():
    detail = page(text="Stagwell\nA-1 £10.00\nA-2 £20.50", collections=[table(ROWS[:2])])
    assert o.check_detail("Stagwell | £30.50", "Stagwell", detail) == []


def test_days_that_limit_a_list():
    before = page(collections=[table(ROWS)])
    only = lambda *rows: page(text="\n".join(" ".join(r) for r in rows), collections=[table(list(rows))] if rows else [])  # noqa: E731
    look = lambda after: kinds(o.check_days("2026-05-09", "2026-05-09", 1, before, after))  # noqa: E731
    assert o.day_column(before["collections"][0], "Issued up to and including") == 1
    assert look(only(ROWS[1])) == [] and look(only()) == ["agent_filter_drops"] and look(only(*ROWS)) == ["agent_filter_wrong"]


def test_what_can_still_be_paid():
    bill = page(text="Total £110.00\nPaid £10.00\nBalance £100.00")
    assert str(c.owed(f("Amount received (£)"), "Record payment", bill)) == "100.00"
    assert c.owed(f("Amount received (£)"), "Record payment", page(text="Balance £-1.00")) is None and c.overdrawn(page(text="Balance £-1.00"))
    assert c.owed(f("Amount (£)"), "Add cost", bill) is None and c.owed(f("Note"), "Record payment", bill) is None


def test_days_above_a_list_are_a_filter_and_not_a_form():
    def el(name, role="field", type_="date", **more):
        return f(name, type_, role=role, group=1, nav=False, disabled=False, checked=None, href=None, submit=role == "button", asks=False, current=None, **more)
    found = options(page(elements=[el("Issued from"), el("Issued to"), el("Apply", "button", "submit")], collections=[table(ROWS)]), TARGET, True)
    assert [x["type"] for x in found] == ["days", "days"]
    found = options(page(elements=[el("Issued from"), el("Issued to"), el("Your message", type_="textarea", tag="textarea"), el("Apply", "button", "submit")], collections=[table(ROWS)]), TARGET, True)
    assert "form" in [x["type"] for x in found]


DATA = [("INV-1", "2026-03-04", "open", 1200), ("INV-2", "2026-03-31", "paid", 340), ("INV-3", "2026-04-09", "open", 95), ("INV-4", "2026-04-30", "paid", 410), ("INV-5", "2026-05-02", "open", 77)]


def books(bad: bool) -> FastAPI:
    app, paid = FastAPI(), {n: 0.0 for n, *_ in DATA}

    def html(request: Request, body: str, status: int = 200) -> HTMLResponse:
        who = request.cookies.get("who", "")
        menu = {"boss": '<a href="/invoices">Invoices</a>', "helper": '<a href="/notes">Notes</a>'}.get(who, "")
        return HTMLResponse(f'<!doctype html><html lang=en><head><title>Books</title></head><body><nav><a href="/">Home</a> {menu}</nav><main>{body}</main></body></html>', status)

    def closed(request: Request):
        return None if request.cookies.get("who") == "boss" else html(request, "<h1>Not for you</h1>", 403) if request.cookies.get("who") else RedirectResponse("/login", 303)

    @app.get("/")
    def home(request: Request):
        return html(request, '<h1>Books</h1><p>Welcome</p><a href="/login">Sign in</a>')

    @app.get("/login")
    def login(request: Request):
        return html(request, '<h1>Sign in</h1><form method=post action="/login"><label>User name <input name=user></label><label>Password <input type=password name=pw></label><button>Sign in</button></form>')

    @app.post("/login")
    def enter(request: Request, user: str = Form(""), pw: str = Form("")):
        if pw != "right-1234":
            return html(request, "<h1>Sign in</h1><p role=alert>Wrong password</p>", 401)
        r = RedirectResponse("/", 303)
        r.set_cookie("who", user)
        return r

    @app.get("/notes")
    def notes(request: Request):
        return html(request, "<h1>Notes</h1><p>Nothing new today</p>")

    @app.get("/invoices")
    def invoices(request: Request):
        if no := closed(request):
            return no
        q = request.query_params
        a, b = q.get("from", ""), q.get("to", "")
        rows = [r for r in DATA if (not a or r[1] >= a) and (not b or (r[1] < b if bad else r[1] <= b))]
        total = sum(r[3] for r in (DATA if bad else rows))
        dot = lambda s: f'<span style="display:inline-block;width:9px;height:9px;background:{"#0a0" if s == "paid" else "#c60"}"></span>' + ("" if bad else f" {s}")  # noqa: E731
        body = "".join(f'<tr><td><a href="/invoices/{n}">{n}</a></td><td>{date.fromisoformat(d):%d %B %Y}</td><td>{dot(s)}</td><td>£{v}.00</td></tr>' for n, d, s, v in rows)
        listed = f"<table><thead><tr><th>No</th><th>Issued</th><th>State</th><th>Amount</th></tr></thead><tbody>{body}</tbody><tfoot><tr><td colspan=3>{len(rows)} invoices</td><td>£{total}.00</td></tr></tfoot></table>" if rows else "<p>No invoices match.</p>"
        return html(request, f'<h1>Invoices</h1><a href="/invoices.csv">Download as CSV</a><form><label>Issued from <input type=date name=from value="{a}"></label><label>Issued to <input type=date name=to value="{b}"></label><button>Apply</button></form>{listed}')

    @app.get("/invoices.csv")
    def export(request: Request):
        if not (bad and request.cookies.get("who")) and (no := closed(request)):
            return no
        return PlainTextResponse("no,issued,state,amount\n" + "".join(f"{n},{d},{s},{v}\n" for n, d, s, v in DATA), media_type="text/csv")

    def bill(request: Request, n: str, said: str = "", status: int = 200):
        total = next(v for m, _, _, v in DATA if m == n)
        return html(request, f"""<h1>{n}</h1><p>Total £{total}.00</p><p>Balance £{total - paid[n]:.2f}</p>{said and f'<p role=alert>{said}</p>'}
          <form method=post action="/invoices/{n}"><label>Amount received (£) <input name=amount></label><button>Record payment</button></form>""", status)

    @app.get("/invoices/{n}")
    def one(request: Request, n: str):
        return closed(request) or (bill(request, n) if n in paid else html(request, "<h1>Not found</h1>", 404))

    @app.post("/invoices/{n}")
    def pay(request: Request, n: str, amount: str = Form("")):
        if no := closed(request):
            return no
        total = next(v for m, _, _, v in DATA if m == n)
        if not amount.replace(".", "", 1).isdigit() and not bad:
            return bill(request, n, "Enter an amount, for example 25.00.", 422)
        if amount.startswith("-"):
            return bill(request, n, "The amount is above zero.", 422)
        v = float(amount)  # the faulty site fails here on 1,200.50
        if v > total - paid[n] and not bad:
            return bill(request, n, "The amount is higher than the balance.", 422)
        paid[n] += v
        return RedirectResponse(f"/invoices/{n}", 303)
    return app


class Knows(Scripted):
    """The notes of the helper are not private: the boss may read them."""
    def ask(self, system, text, schema, image=None, max_tokens=0):
        if schema is brain.ACCESS:
            return Reply(fit({"reason": "", "decision": "may_be_allowed"}, schema), 10, 5, 0.0, 0.01)
        return super().ask(system, text, schema, image, max_tokens)


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_records(scan, bad):  # noqa: F811
    people = [Account("boss", "boss", "right-1234"), Account("helper", "helper", "right-1234")]
    run, findings, *_ = scan(Knows(), app=books(bad), accounts=people, steps=150, seconds=200)
    assert run["status"] == "completed", run["error"]
    found = {x["kind"] for x in findings if x["kind"].startswith("agent_") or x["kind"] == "http_5xx"}
    assert found == ({"agent_sum_wrong", "agent_filter_drops", "agent_colour_only", "agent_file_role", "agent_limit_ignored", "http_5xx"} if bad else set())


@pytest.mark.browser
def test_time_that_one_account_did_not_use_goes_to_the_other(scan):  # noqa: F811
    """The helper sees two short pages. The boss has not finished when it is the helper's turn, and goes on afterwards."""
    people = [Account("boss", "boss", "right-1234"), Account("helper", "helper", "right-1234")]
    run, *_ = scan(Knows(), app=books(True), accounts=people, steps=70, seconds=200)
    assert run["status"] == "completed", run["error"]
    assert (run["stop_reason"], run["usage"]["tests_left"], run["usage"]["pages_left"]) == ("tested_what_was_planned", 0, 0)
