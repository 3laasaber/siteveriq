"""A limit that a site states is tried just outside of its border. Reading it needs no model; the same site without the faults stays without a finding."""

from datetime import date, timedelta

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

from siteveriq.agent import house, limits

from .test_agent_house import rules
from .test_agent_inputs import f
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)

TODAY = date(2026, 12, 29)


@pytest.mark.parametrize("said, kind, n", [
    ("Tell us at least 3 days before.", "lead", 3),
    ("Please give at least two weeks' notice.", "lead", 14),
    ("Book 5 days or more in advance.", "lead", 5),
    ("يجب الحجز قبل 3 أيام على الأقل", "lead", 3),
    ("Tables can be booked up to 3 months ahead.", "far", 93),
    ("Enter a day within the next 12 months.", "far", 372),
    ("Homes can be booked for up to 30 nights.", "stay_most", 30),
    ("The minimum stay is at least 2 nights.", "stay_least", 2),
    ("You can rent a bike for at most 14 days.", "stay_most", 14),
    ("You can bring 1 to 8 guests.", "number", "1-8"),
    ("A table can be reserved for at most ten people.", "number", "-10"),
    ("يمكن إضافة من 1 إلى 6 ضيوف", "number", "1-6"),
    ("You can choose an instalment from 80% to 150% of our suggestion.", "share", "80-150"),
    ("Choose up to 2 answers.", "picks", 2),
    ("You can select at most three topics.", "picks", 3),
    ("اختر 2 على الأكثر", "picks", 2),
    ("Pay at least 20% of the price now.", "share", "20-"),
])
def test_limits_in_the_words_of_a_site(said, kind, n):
    got, = rules(said)
    assert (got["kind"], got["n"]) == (kind, n) and got["quote"] == said


@pytest.mark.parametrize("said", [
    "Orders can be cancelled up to 48 hours before the event starts.", "Cancel 14 days or more before arrival for a full refund.", "Send anything back within 60 days, used or not.",
    "You can return an unused appliance within 30 days.", "Standard delivery takes 3 to 5 working days.", "Write a message of 5 to 1,500 characters.", "Homes with 3 to 5 rooms",
    "We have at least 16 years of experience", "If you come with more than 8 guests, call us at least 3 days before.", "We answer within two working days.", "Save up to 30% of your energy costs when you switch.",
    "The price of Standard changed on 1 Oct 2026."])
def test_sentences_without_a_limit_for_a_form(said):
    assert rules(said) == []


def tried(said, *fields, about="", button="Send", here=False):
    rule, = rules(said, headings=("House rules",))
    return [(x["field"]["name"], x["bad"], [(a["name"], v) for a, v in x.get("also") or []]) for x in house.tests(rule, list(fields), button, house.stems(about), here, TODAY)]


def test_the_value_just_outside():
    assert tried("Tell us at least 3 days before.", f("Day of the move", "date"), here=True) == [("Day of the move", "2026-12-31", [])]
    assert tried("Tell us at least 3 days before.", f("Date of birth", "date"), here=True) == [] == tried("Tell us at least 3 days before.", f("Day", "date"), about="Order flowers")
    assert tried("Tables can be booked up to 2 weeks ahead.", f("Day", "date"), about="Book a table") == [("Day", "2027-01-15", [])]
    (name, bad, also), = tried("Homes can be booked for up to 30 nights.", f("Arrival", "date"), f("Departure", "date"), about="Book this home")
    assert name == "Departure" and also[0][0] == "Arrival" and (date.fromisoformat(bad) - date.fromisoformat(also[0][1])).days == 31
    assert tried("You can bring 1 to 8 guests.", f("Number of guests", "number")) == [("Number of guests", "9", [])]
    assert tried("You can bring 1 to 8 guests.", f("Number of guests", "number", max="8")) == [] == tried("You can bring 1 to 8 guests.", f("Number of chairs", "number"))


def test_one_box_more_than_allowed():
    boxes = [f(x, "checkbox", role="checkbox", selector=f"#{x}", legend="Which fruit? Choose up to 2 answers.") for x in ("Apple", "Pear", "Plum", "Fig")]
    assert tried("Choose up to 2 answers.", *boxes, here=True) == [("Plum", "true", [("Apple", "true"), ("Pear", "true")])]
    assert tried("Choose up to 2 answers.", *boxes[:2], here=True) == [] == tried("Choose up to 2 answers.", *boxes)


def test_a_part_of_an_amount_on_the_page():
    share = {"side": "hi", "rate": 150, "of": "suggestion", "quote": "You can choose an instalment from 80% to 150% of our suggestion."}
    page = lambda *lines: {"lines": [share["quote"], *lines]}  # noqa: E731
    assert limits.part_of(share, page("Our suggestion: €114 a month", "You pay €98 now")) == "172"
    assert limits.part_of({**share, "side": "lo", "rate": 80}, page("We suggest €114 a month")) == "90"
    assert limits.part_of(share, page("Our suggestion: €114", "Our suggestion for gas: €60")) is None and limits.part_of(share, page("You pay €98 now")) is None


# ---------- in the browser ----------
def house_by_the_lake(bad: bool) -> FastAPI:
    app, kept = FastAPI(), {"rate": 100}

    def html(title: str, body: str, said: str = "", status: int = 200) -> HTMLResponse:
        nav = "".join(f'<li><a href="{u}">{n}</a></li>' for u, n in (("/", "Home"), ("/rules", "Rules"), ("/book", "Book the house"), ("/boat", "Boat trip"), ("/rate", "Monthly rate")))
        return HTMLResponse(f'<!doctype html><html lang=en><head><title>{title}</title><meta name=viewport content="width=device-width"></head><body><nav><ul>{nav}</ul></nav><main><h1>{title}</h1>'
                            f'{said and f"<p role=alert>{said}</p>"}{body}</main></body></html>', status)

    @app.get("/")
    def home():
        return html("House by the lake", "<p>A wooden house with a jetty and a small boat.</p>")

    @app.get("/rules")
    def the_rules():
        return html("Rules", "<h2>The house</h2><p>You can book the house for up to 10 nights.</p><p>You can bring 1 to 6 guests.</p><p>Cancel up to 7 days before arrival for free.</p>"
                             "<h2>Boat trip</h2><p>Ask for a boat trip at least 4 days before.</p>")

    BOOK = ("<form method=post action=/book><p><label>Your name <input name=name required></label></p><p><label>Arrival <input type=date name=from required></label></p>"
            "<p><label>Departure <input type=date name=to required></label></p><p><label>Number of guests <input type=number name=guests value=2></label></p><button>Book the house</button></form>")
    BOAT = "<form method=post action=/boat><p><label>Your name <input name=name required></label></p><p><label>Day <input type=date name=day required></label></p><button>Ask for the trip</button></form>"

    def day(d, key):
        try:
            return date.fromisoformat(d.get(key, ""))
        except ValueError:
            return None

    @app.get("/book")
    def book():
        return html("Book the house", BOOK)

    @app.post("/book")
    async def booked(r: Request):
        d = await r.form()
        start, end, guests = day(d, "from"), day(d, "to"), d.get("guests", "")
        if not d.get("name", "").strip() or not start or not end or start < date.today() or end <= start:
            return html("Book the house", BOOK, "Enter your name and two days from today on, the arrival first.", 422)
        if (end - start).days > (10 if not bad else 365):
            return html("Book the house", BOOK, "You can book the house for up to 10 nights.", 422)
        if not guests.isdigit() or not 1 <= int(guests) <= (6 if not bad else 60):
            return html("Book the house", BOOK, "You can bring 1 to 6 guests.", 422)
        return html("Thank you", f"<p role=status>The house is booked from {start} to {end} for {guests} guests.</p>")

    @app.get("/boat")
    def boat():
        return html("Boat trip", BOAT)

    @app.post("/boat")
    async def asked(r: Request):
        d = await r.form()
        when = day(d, "day")
        if not d.get("name", "").strip() or not when or when < date.today() + timedelta(0 if bad else 4):
            return html("Boat trip", BOAT, "Enter your name and a day at least 4 days from now.", 422)
        return html("Thank you", f"<p role=status>We have your wish for {when}.</p>")

    def rate_page(said="", status=200):
        return html("Monthly rate", f"<p>Our suggestion is €200 a month.</p><p>You can choose a rate from 50% to 120% of our suggestion.</p><p>Your rate now: €{kept['rate']}</p>"
                                    "<form method=post action=/rate><p><label>New rate in euros <input name=amount inputmode=numeric required></label></p><button>Save</button></form>", said, status)

    @app.get("/rate")
    def rate():
        return rate_page()

    @app.post("/rate")
    async def rated(r: Request):
        x = (await r.form()).get("amount", "").strip()
        if not x.isdigit() or not (100 <= int(x) <= 240 if not bad else 0 < int(x) < 10_000):
            return rate_page("Enter whole euros from 100 to 240.", 422)
        kept["rate"] = int(x)
        return html("Saved", f"<p role=status>Your new rate is €{x} a month.</p>")
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_a_site_that_does_not_keep_its_limits(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(), app=house_by_the_lake(bad), steps=300, seconds=400)
    assert run["status"] == "completed", run["error"]
    mine = [x for x in findings if x["kind"].startswith("agent_")]
    assert sorted({x["params"].get("rule") for x in mine if x["kind"] == "agent_rule_ignored"}) == (
        ["Ask for a boat trip at least 4 days before.", "You can book the house for up to 10 nights.", "You can bring 1 to 6 guests.", "You can choose a rate from 50% to 120% of our suggestion."] if bad else [])
    assert {x["kind"] for x in mine} == ({"agent_rule_ignored"} if bad else set()), [(x["kind"], x["params"]) for x in mine]
