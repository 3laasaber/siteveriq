"""Faults that only show in the outcome of an action, on a site where people book rooms: each is found when it is there,
and the same site without them gives no finding. No model adds anything here."""

import re
from datetime import date, timedelta
from urllib.parse import quote

import pytest
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from siteveriq.agent import oracles as o
from siteveriq.agent.actions import _another, wrong_input
from siteveriq.agent.runner import asks_for_a_page

from .test_agent_oracles import kinds, page
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)

START = date.today() + timedelta(days=7 - date.today().weekday())  # next Monday
DAYS = [START + timedelta(days=i) for i in range(7)]
ROOMS = [("Garden room", "Small"), ("River room", "Large"), ("Attic room", "Small"), ("Hall room", "Medium")]


def rooms_site(bad: bool) -> FastAPI:
    app = FastAPI()
    bookings: dict[int, dict] = {}
    profile = {f"n{i}": f"Value {i}" for i in range(1, 6)} | {"n6": "+15550100"}

    def html(body: str, status: int = 200) -> HTMLResponse:
        menu = '<a href="/">Rooms</a> <a href="/times">Times</a> <a href="/profile">Profile</a> <a href="/bookings/900">My last stay</a>'
        return HTMLResponse(f"<!doctype html><html lang=en><head><meta charset=utf-8><title>Rooms</title></head><body><nav>{menu}</nav><main>{body}</main></body></html>", status)

    def written(d: date) -> str:
        shown = d + timedelta(days=1) if bad else d
        return f"{shown:%A} {d.day} {d:%B} {d.year}"

    def free() -> list[tuple[date, str]]:
        taken = {b["slot"] for b in bookings.values() if b["state"] == "Confirmed"}
        return [(d, h) for d in DAYS if bad or d.weekday() != 6 for h in ("09:00", "11:00") if bad or f"{d} {h}" not in taken]

    @app.get("/")
    def home(size: str = "", q: str = ""):
        wanted = "Mid" if bad and size == "Medium" else size
        rows = [r for r in ROOMS if (not wanted or r[1] == wanted) and q.strip().lower() in r[0].lower()]
        if bad and "+" in q:
            raise RuntimeError("bad pattern")
        options = "".join(f"<option {'selected' if s == size else ''} value='{'' if s == 'All sizes' else s}'>{s}</option>" for s in ("All sizes", "Small", "Large", "Medium"))
        items = "".join(f"<li><h3>{n}</h3><p>{s} room with a view</p></li>" for n, s in rows)
        return html(f"""<h1>Rooms</h1><form action="/"><input name=q aria-label="Search rooms" value=""><button>Search</button></form>
          <form action="/"><label>Size <select name=size onchange="this.form.submit()">{options}</select></label></form>
          {f'<ul>{items}</ul>' if rows else '<p>Nothing found</p>'}""")

    @app.get("/times")
    def times():
        links = "".join(f'<li><a href="/book?slot={quote(f"{d} {h}")}">{d:%d %b} {h}</a></li>' for d, h in free())
        return html(f"<h1>Free times</h1><p>We are closed on Sunday.</p><ul>{links}</ul>")

    @app.get("/book")
    def book(slot: str):
        return html(f"""<h1>Book</h1><p>{written(date.fromisoformat(slot[:10]))} at {slot[11:]}</p><form method=post action="/book"><input type=hidden name=slot value="{slot}">
          <label>Full name * <input name=name></label><label>Date of birth <input name=birth type=date></label><button>Book this time</button></form>""")

    @app.post("/book")
    def booked(slot: str = Form(), name: str = Form(""), birth: str = Form("")):
        if not name or (not bad and birth > str(date.today())):
            return html("<h1>Book</h1><p role=alert>" + ("يرجى كتابة الاسم وتاريخ ميلاد صحيح" if bad else "Please write your name and a valid date of birth") + "</p>")
        if any(b["slot"] == slot and b["state"] == "Confirmed" for b in bookings.values()):  # the same person cannot do it twice
            return html("<h1>Book</h1><p role=alert>You already have a booking at this time</p>")
        n = len(bookings) + 1
        bookings[n] = {"slot": slot, "state": "Confirmed"}
        return RedirectResponse(f"/bookings/{n}", 303)

    @app.get("/bookings/{n}")
    def booking(n: int):
        b = {"slot": f"{START - timedelta(days=21)} 09:00", "state": "Completed"} if n == 900 and n not in bookings else bookings.get(n)
        if not b:
            return html("<h1>Not found</h1>", 404)
        cancel = '<details><summary>Cancel booking</summary><p>Do you want to cancel it?</p><button>Yes, cancel it</button></details>' if b["state"] == "Confirmed" or (bad and b["state"] == "Completed") else ""
        move = f'<a href="/bookings/{n}/change">Change the time</a>' if b["state"] == "Confirmed" else ""
        return html(f'<h1>Booking {n}</h1><p>{b["state"]}</p><p>{written(date.fromisoformat(b["slot"][:10]))}</p>{move}<form method=post action="/bookings/{n}/cancel">{cancel}</form>')

    @app.get("/bookings/{n}/change")
    def change(n: int):
        if n not in bookings:
            return html("<h1>Not found</h1>", 404)
        options = "".join(f"<option>{d} {h}</option>" for d, h in free()[2:])
        return html(f'<h1>Change booking {n}</h1><form method=post action="/bookings/{n}/change"><label>New time <select name=slot>{options}</select></label><button>Change booking</button></form>')

    @app.post("/bookings/{n}/change")
    def changed(n: int, slot: str = Form()):
        if any(b["slot"] == slot and b["state"] == "Confirmed" for b in bookings.values()):
            return html("<h1>Change</h1><p role=alert>You already have a booking at this time</p>")
        new = len(bookings) + 1
        bookings[new] = {"slot": slot, "state": "Confirmed"}
        if not bad:
            bookings[n]["state"] = f"Moved to booking {new}"
        return RedirectResponse(f"/bookings/{new}", 303)

    @app.post("/bookings/{n}/cancel")
    def cancel(n: int):
        old = bookings.get(n) or {"slot": f"{START - timedelta(days=21)} 09:00", "state": "Completed"}
        if old["state"] == "Confirmed" or bad:
            bookings[n] = {**old, "state": "Cancelled"}
        return RedirectResponse(f"/bookings/{n}", 303)

    @app.get("/profile")
    def show():
        fields = "".join(f'<label>{"Phone" if k == "n6" else f"Detail {k[1:]}"} <input name={k} value="{v}"></label>' for k, v in profile.items())
        return html(f'<h1>Profile</h1><form method=post action="/profile">{fields}<button>Save</button></form>')

    @app.post("/profile")
    async def save(request: Request):
        sent = await request.form()
        if not re.fullmatch(r"\+?\d{6,15}", str(sent["n6"])):
            return html("<h1>Profile</h1><p role=alert>Please write a valid phone number</p>", 422)
        profile.update({k: v for k, v in sent.items() if k in profile and not (bad and k == "n6")})  # the last field is forgotten
        return RedirectResponse("/profile", 303)

    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_the_outcome_of_an_action_is_checked(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(review="not_a_problem"), app=rooms_site(bad), steps=200, seconds=200)
    assert run["status"] == "completed", run["error"]
    found = {f["kind"] for f in findings if f["kind"].startswith(("agent_", "http_5"))}
    assert found == ({"agent_weekday", "agent_closed_day", "agent_untranslated", "agent_finished_changed", "agent_search_crash", "agent_still_offered", "agent_old_left",
                      "agent_not_saved", "agent_filter_drops", "agent_invalid_accepted"} if bad else set())


def test_the_name_of_a_day_is_calculated():
    assert kinds(o.check_weekday(page(text="Your visit: Monday 5 January 2027"))) == ["agent_weekday"]  # a Tuesday
    assert o.check_weekday(page(text="Tuesday 5 January 2027, Tue, Jan 5, 2027")) == []
    wrong = o.check_weekday(page(text="الاثنين 5 يناير 2027"))
    assert wrong[0]["params"]["right"] == "الثلاثاء"
    assert o.check_weekday(page(text="الثلاثاء، 5 يناير 2027")) == []
    assert o.check_weekday(page(text="Open Monday. 5 January 2027 is a holiday")) == []


def test_closed_days_are_read_from_notices():
    assert o.closed_days(page(text="Closed on Friday")) == {4}
    assert o.closed_days(page(text="Saturday and Sunday: closed")) == {5, 6}
    assert o.closed_days(page(text="الجمعة: مغلق")) == {4} and o.closed_days(page(text="العيادة مغلقة يوم الجمعة")) == {4}
    assert o.closed_days(page(text="Friday 9:00 to 12:00. Saturday closed")) == {5}


def test_messages_in_another_language_but_not_names():
    ar, blank = {"lang": "ar"}, page(text="حجز")
    assert kinds(o.check_language(blank, page(text="Please enter a valid phone number", **ar))) == ["agent_untranslated"]
    assert o.check_language(blank, page(text="يرجى كتابة رقم صحيح\nDr Lina Bakhit Al Saadi", **ar)) == []
    assert o.check_language(page(), page(text="Your visit was booked", lang="en")) == []


def test_opening_a_page_with_choices_saves_nothing():
    get = {"method": "GET", "status": 200, "type": "document", "url": "http://x/?d=1"}
    assert asks_for_a_page({"requests": [get]})
    assert not asks_for_a_page({"requests": [{**get, "method": "POST"}, get]}) and not asks_for_a_page({"requests": []})


def test_a_birth_date_to_come_is_wrong_data():
    f = {"name": "Date of birth", "field_name": "birth", "type": "date", "role": "field", "required": False, "autocomplete": ""}
    why, value = wrong_input(f)
    assert value > str(date.today()) and "come" in why


def test_a_field_that_holds_the_first_value_gets_another_valid_one():
    f = {"name": "Phone", "field_name": "p", "type": "tel", "placeholder": ""}
    assert _another(f, "+15550100") == "+15550101"
    assert _another({**f, "name": "Starts", "type": "date"}, "2027-01-15") == "2027-01-16"
    assert _another({**f, "name": "City", "type": "text"}, "Cairo") == "Cairo 2"


def test_only_what_ends_an_entry_counts_as_cancelling():
    done, gone = page(text="Booking 9\nCompleted"), page(text="Booking 9\nCancelled")
    assert kinds(o.check_finished(["Yes, cancel it", "Cancel booking"], done, gone)) == ["agent_finished_changed"]
    assert o.check_finished(["Cancel"], done, gone) == [] and o.check_finished(["Cancel booking"], page(text="Confirmed"), gone) == []
    assert kinds(o.check_finished(["نعم، ألغِ الموعد"], page(text="مكتمل"), page(text="ملغى"))) == ["agent_finished_changed"]
