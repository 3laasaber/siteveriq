"""A change has to reach every page, a choice has to survive to the last step, and public pages name no customer.
The faulty site and the right one have the same pages."""

from decimal import Decimal

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from siteveriq.agent import flows, oracles
from siteveriq.agent.runner import Account

from .test_agent_oracles import page
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)

CLOCKS = ["24-hour", "12-hour"]


def test_the_same_time_in_two_ways_of_writing():
    a = page(text="07:00 to 07:45\n12:15 to 13:15\n17:30 to 18:15\n00:00")
    right = page(text="7:00 AM to 7:45 AM\n12:15 PM to 1:15 PM\n5:30 PM to 6:15 PM\n12:00 AM")
    wrong = page(text="7:00 AM to 7:45 AM\n12:15 AM to 1:15 PM\n5:30 PM to 6:15 PM\n12:00 AM")
    assert flows.check_clock(CLOCKS, a, right) == flows.check_clock(CLOCKS, right, a) == []
    assert flows.check_clock(CLOCKS, a, wrong)[0]["params"] == {"one": "12:15", "other": "12:15 am", "count": 1}
    assert flows.check_clock(["Yoga", "Boxing"], a, wrong) == []  # a filter, and no clock
    assert flows.check_clock(CLOCKS, a, page(text="9:00 AM to 9:45 AM\n11:00 AM to 1:00 PM\n3:00 PM to 4:00 PM\n6:00 PM")) == []  # other entries
    ar = page(text="7:00 ص إلى 7:45 ص\n12:15 م إلى 1:15 م\n5:30 م إلى 6:15 م\n12:00 ص")
    assert flows.check_clock(["نظام 24 ساعة", "نظام 12 ساعة"], a, ar) == []


def test_the_name_of_a_customer():
    assert flows.own_name("wren@kettle.example", page(text="Account\nHello Wren Halloran")) == "Wren Halloran"
    assert flows.own_name("w.halloran@kettle.example", page(text="Signed in as Wren Halloran")) == "Wren Halloran"
    assert flows.own_name("member7@kettle.example", page(text="Hello Wren Halloran")) == ""
    assert flows.person_shown("Wren Halloran", ["On loan to Wren Halloran, due back 4 May"])
    assert not flows.person_shown("Wren Halloran", ["A review by Wren Halloran", "Written by Wren Halloran", "Borrowed by nobody. Contact: Wren Halloran"])
    assert not flows.person_shown("", ["On loan to Wren Halloran"])


def test_an_amount_that_was_changed():
    old, new = Decimal(21500), Decimal(22000)
    assert flows.old_value_listed(old, new, "Studio above the harbour 21,500 riyals a year")
    assert not flows.old_value_listed(old, new, "Studio above the harbour 22,000 riyals a year")
    assert not flows.old_value_listed(old, new, "Studio, was 21,500, now 22,000 riyals")
    assert flows.same_record("http://x/en/homes/103", "http://x/agent/homes/103") and not flows.same_record("http://x/homes/103", "http://x/homes/104")
    assert not flows.same_record("http://x/homes/103", "http://x/viewings/103") and not flows.same_record("http://x/about", "http://x/about")


def test_one_list_of_two_was_saved():
    now = lambda a, b: {"elements": [{"selector": "#a", "value": a}, {"selector": "#b", "value": b}]}  # noqa: E731
    picks = [("#a", "Priority", "High"), ("#b", "Assigned to", "Dilys")]
    assert oracles.half_saved(picks, now("Low", "Dilys"), "Saved.")[0]["params"] == {"field": "Priority", "entered": "High", "found": "Low", "message": "Saved."}
    assert oracles.half_saved(picks, now("High", "Dilys"), "Saved.") == []
    assert oracles.half_saved(picks, now("Low", "Nobody"), "Saved.") == []  # a form for adding, ready for the next one


def cost(*rows):
    return {"pairs": [["Bedrooms", "3 and a study"], *map(list, rows)]}


def test_a_total_that_leaves_out_the_tax():
    price, fee, vat = ("Sale price", "2,450,000 riyals"), ("Agency fee (2%)", "49,000 riyals"), ("VAT on the agency fee (15%)", "7,350 riyals")
    wrong = oracles.check_left_out(cost(price, fee, vat, ("Total", "2,499,000 riyals")))
    assert wrong[0]["params"]["expected"] == "2,506,350" and wrong[0]["params"]["shown"] == "2,499,000"
    assert oracles.check_left_out(cost(price, fee, vat, ("Total", "2,506,350 riyals"))) == []
    # Tax that is inside the prices: 120 with 20% in it holds 20
    assert oracles.check_left_out(cost(("Goods", "€100.00"), ("Shipping", "€20.00"), ("VAT (20%)", "€20.00"), ("Total", "€120.00"))) == []
    assert oracles.check_left_out(cost(("Goods", "€100.00"), ("Shipping", "€20.00"), ("VAT 20%, included", "€24.00"), ("Total", "€120.00"))) == []
    assert oracles.check_left_out(cost(("Goods", "€100.00"), ("Shipping", "€20.00"), ("VAT 20%", "€24.00"), ("Total", "€120.00")))
    assert oracles.check_left_out(cost(("Rent", "€900"), ("Cleaning", "€50"), ("Deposit, returned later", "€300"), ("Total", "€950"))) == []  # no tax
    assert oracles.check_left_out(cost(("الإيجار", "٩٠٠ ريال"), ("الرسوم", "١٠٠ ريال"), ("ضريبة القيمة المضافة ١٥٪", "١٥٠ ريال"), ("المجموع", "١٬٠٠٠ ريال")))


def test_states_that_changed_places_in_the_translation():
    def table(lang, **states):
        return {"lang": lang, "collections": [{"kind": "table", "cells": [[k, "Kettle", v] for k, v in states.items()], "links": [f"http://x/tickets/{k[1:]}" for k in states]}]}
    en = table("en", t9="Waiting for your answer", t13="We are working on it", t15="Solved")
    seen = {"en": flows.states_of(en)}
    assert flows.check_states(table("ar", t9="بانتظار ردك", t13="نعمل عليها", t15="تم الحل"), seen) == []
    wrong = flows.check_states(table("ar", t9="نعمل عليها", t13="بانتظار ردك", t15="تم الحل"), seen)
    assert wrong[0]["params"] == {"record": "9", "here": "نعمل عليها", "there": "Waiting for your answer", "other": "13"}
    assert flows.check_states(table("ar", t9="نعمل عليها", t13="نعمل عليها"), seen) == []  # one record moved on, nothing is mixed up
    assert flows.check_states(table("en", t9="We are working on it", t13="Waiting for your answer"), seen) == []  # the same language, later


def rooms(bad: bool) -> FastAPI:
    """Rooms for a night: a desk changes prices, a guest reserves in two steps."""
    app = FastAPI()
    db = {n: {"name": x, "price": p, "listed": p} for n, (x, p) in enumerate([("Harbour Room", 120), ("Garden Room", 95), ("Attic Room", 80)], 1)}
    stays, step = [("Attic Room", "Two single beds")], {}
    BEDS = ["One double bed", "Two single beds", "A bunk bed"]
    who = lambda r: r.cookies.get("who", "")  # noqa: E731

    def html(r, title, body, status=200):
        mine = {"wren": "<a href=/stays>My stays</a> Wren Halloran", "desk": "<a href=/desk>Desk</a> <a href=/desk/today>Today</a> <a href=/desk/breakfast>Breakfast</a>"}.get(who(r), "<a href=/signin>Sign in</a>")
        return HTMLResponse(f"<!doctype html><html lang=en><head><title>{title}</title><meta name=viewport content='width=device-width'></head><body><nav><a href=/>Rooms</a> {mine}</nav><main><h1>{title}</h1>{body}</main></body></html>", status)

    def gate(r, name):
        return None if who(r) == name else RedirectResponse("/signin", 303) if not who(r) else html(r, "No access", "<p>This page is not part of your account.</p>", 403)

    @app.get("/")
    def home(r: Request):
        return html(r, "Rooms", "<ul>" + "".join(f"<li><a href=/rooms/{n}>{x['name']}</a> €{x['listed'] if bad else x['price']}.00 for a night</li>" for n, x in db.items()) + "</ul>")

    @app.get("/rooms/{n}")
    def room(n: int, r: Request):
        if n not in db:
            return html(r, "Not found", "<p>There is no such room.</p>", 404)
        taken = f"<p>Booked by {'Wren Halloran' if bad else 'a guest'} until Sunday</p>" if n == 3 else ""
        return html(r, db[n]["name"], f"<p>€{db[n]['price']}.00 for a night</p>{taken}<p><a href=/rooms/{n}/reserve>Reserve this room</a></p>")

    @app.get("/rooms/{n}/reserve")
    def first(n: int, r: Request):
        if stop := gate(r, "wren"):
            return stop
        beds = "".join(f"<label><input type=radio name=beds value={i} required> {b}</label> " for i, b in enumerate(BEDS))
        return html(r, f"Reserve: {db[n]['name']}", f"<form method=post><fieldset><legend>Beds</legend>{beds}</fieldset><button>Continue</button></form>")

    @app.post("/rooms/{n}/reserve")
    async def chosen(n: int, r: Request):
        if stop := gate(r, "wren"):
            return stop
        beds = (await r.form()).get("beds")
        if beds not in ("0", "1", "2"):
            return html(r, f"Reserve: {db[n]['name']}", "<p role=alert>Choose the beds first.</p>", 422)
        step[n] = int(beds)
        return RedirectResponse(f"/rooms/{n}/check", 303)

    @app.get("/rooms/{n}/check")
    def check(n: int, r: Request):
        if stop := gate(r, "wren"):
            return stop
        if n not in step:
            return RedirectResponse(f"/rooms/{n}/reserve", 303)
        return html(r, "Check your reservation", f"<dl><dt>Room</dt><dd>{db[n]['name']}</dd><dt>Beds</dt><dd>{BEDS[step[n]]}</dd></dl><form method=post><button>Reserve</button></form>")

    @app.post("/rooms/{n}/check")
    def done(n: int, r: Request):
        if stop := gate(r, "wren"):
            return stop
        stays.append((db[n]["name"], BEDS[0 if bad else step.pop(n, 0)]))
        return RedirectResponse("/stays", 303)

    @app.get("/stays")
    def mine(r: Request):
        return gate(r, "wren") or html(r, "My stays", "<table><thead><tr><th>Room</th><th>Beds</th></tr></thead><tbody>" + "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in stays) + "</tbody></table>")

    @app.get("/desk")
    def desk(r: Request):
        return gate(r, "desk") or html(r, "Desk", "<table><thead><tr><th>Room</th><th>Price</th><th>Change</th></tr></thead><tbody>"
                                       + "".join(f"<tr><td>{x['name']}</td><td>€{x['price']}.00</td><td><a href=/desk/rooms/{n}>Change {x['name']}</a></td></tr>" for n, x in db.items()) + "</tbody></table>")

    @app.get("/desk/rooms/{n}")
    def edit(n: int, r: Request):
        return gate(r, "desk") or html(r, "Change a room", f"<form method=post><p><label>Price for a night in euros <input name=price inputmode=numeric value={db[n]['price']}></label></p><button>Save</button></form>")

    @app.post("/desk/rooms/{n}")
    async def edited(n: int, r: Request):
        if stop := gate(r, "desk"):
            return stop
        price = (await r.form()).get("price", "")
        if not price.isascii() or not price.isdigit() or not 10 <= int(price) <= 900:
            return html(r, "Change a room", f"<p role=alert>Enter a price from 10 to 900 euros, without cents.</p><form method=post><p><label>Price for a night in euros <input name=price inputmode=numeric value={db[n]['price']}></label></p><button>Save</button></form>", 422)
        db[n]["price"] = int(price)
        return RedirectResponse("/desk", 303)

    FORM = "<form method=post action=/signin><p><label>Email <input type=email name=email></label></p><p><label>Password <input type=password name=pw></label></p><button>Sign in</button></form>"

    @app.get("/signin")
    def signin(r: Request):
        return html(r, "Sign in", FORM)

    @app.post("/signin")
    async def signed(r: Request):
        d = await r.form()
        name = str(d.get("email", "")).split("@")[0]
        if name not in ("wren", "desk") or d.get("pw") != "right-one":
            return html(r, "Sign in", "<p role=alert>Wrong email or password.</p>" + FORM, 401)
        res = RedirectResponse("/stays" if name == "wren" else "/desk", 303)
        res.set_cookie("who", name)
        return res

    JOBS = {"state": ["Free", "Being cleaned", "Closed"], "cleaner": ["Nobody", "Ilse", "Marek"]}
    now = {"state": "Free", "cleaner": "Nobody"}

    @app.get("/desk/today")
    def today(r: Request):
        lists = "".join(f"<p><label>{k.title()} <select name={k}>" + "".join(f"<option{' selected' if x == now[k] else ''}>{x}</option>" for x in v) + "</select></label></p>" for k, v in JOBS.items())
        said = "<p role=status>The changes were saved.</p>" if r.query_params.get("saved") else ""
        return gate(r, "desk") or html(r, "Attic Room today", f"{said}<form method=post>{lists}<button>Save</button></form>")

    @app.post("/desk/today")
    async def today_saved(r: Request):
        if stop := gate(r, "desk"):
            return stop
        d = await r.form()
        if any(d.get(k) not in v for k, v in JOBS.items()):
            return html(r, "Attic Room today", "<p role=alert>Choose from the lists.</p>", 422)
        moved = d["cleaner"] != now["cleaner"]
        now["cleaner"] = d["cleaner"]
        if not bad or not moved:
            now["state"] = d["state"]
        return RedirectResponse("/desk/today?saved=1", 303)

    GUESTS, here = ["Wren Halloran", "Otto Brandt", "Mira Solberg", "Ines Duarte"], {"Otto Brandt"}

    @app.get("/desk/breakfast")
    def breakfast(r: Request):
        ticks = "".join(f"<li><label><input type=checkbox name=at value='{x}'{' checked' if x in here else ''}> {x}</label></li>" for x in GUESTS)
        return gate(r, "desk") or html(r, "Breakfast", f"<form method=post><ul>{ticks}</ul><button>Save who was there</button></form>")

    @app.post("/desk/breakfast")
    async def breakfast_saved(r: Request):
        if stop := gate(r, "desk"):
            return stop
        sent = {x for x in (await r.form()).getlist("at") if x in GUESTS}
        new = sent - here if bad else sent  # only what was ticked since the page was opened
        here.clear()
        here.update(new)
        return RedirectResponse("/desk/breakfast", 303)
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_what_is_changed_and_chosen_is_kept_everywhere(scan, bad):  # noqa: F811
    accounts = [Account("guest", "wren@example.test", "right-one"), Account("desk", "desk@example.test", "right-one")]
    run, findings, *_ = scan(Scripted(), app=rooms(bad), steps=180, seconds=270, accounts=accounts)
    assert run["status"] == "completed", run["error"]
    mine = [(x["kind"], x["params"]) for x in findings if x["kind"].startswith("agent_")]
    assert {k for k, _ in mine} == ({"agent_list_stale", "agent_choice_lost", "agent_person_shown", "agent_not_saved", "agent_marks_lost"} if bad else set()), mine
