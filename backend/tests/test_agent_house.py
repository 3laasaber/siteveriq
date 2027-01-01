"""Rules that a site writes on one page are tried out on another, and other mistakes that need more than one step to see.
The faulty site and the right one have the same pages, the same words and the same data."""

from datetime import date, timedelta
from decimal import Decimal
from html import escape

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from siteveriq.agent import flows, house, oracles
from siteveriq.agent.runner import Account

from .test_agent_inputs import f
from .test_agent_oracles import kinds, page
from .test_agent_records import table
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)

TODAY = date(2026, 12, 29)


def rules(*lines, roles=("agent", "manager", "seeker"), headings=("House rules",), **more):
    return house.read(page(text="\n".join(lines), headings=list(headings), url="http://x/rules") | more, list(roles))


# ---------- reading ----------
@pytest.mark.parametrize("said, kind, want", [
    ("Members are at least 16 years old.", "age", {"n": 16}),
    ("لا يقل عمر العضو عن 16 سنة", "age", {"n": 16}),
    ("The late charge is never more than €5.00 for one item.", "most", {"n": Decimal("5.00")}),
    ("رسوم التأخير لا تزيد عن 20 ريال", "most", {"n": Decimal("20")}),
    ("You can have at most three upcoming viewings at the same time.", "count", {"n": 3}),
    ("يمكن أن تكون لديك 3 معاينات قادمة على الأكثر في الوقت نفسه.", "count", {"n": 3}),
    ("Calls take place from Monday to Friday between 9:00 and 17:00.", "hours", {"from": 540, "to": 1020, "days": {0, 1, 2, 3, 4}}),
    ("There are no viewings on Friday and Saturday.", "closed", {"days": {4, 5}}),
    ("لا معاينات يومي الجمعة والسبت.", "closed", {"days": {4, 5}}),
    ("The lowest price that the owner accepts is confidential and known to the agent only.", "secret", {"roles": ["agent"]}),
])
def test_rules_in_the_words_of_a_site(said, kind, want):
    got, = rules(said)
    assert got["kind"] == kind and {k: got[k] for k in want} == want and got["quote"] == said


@pytest.mark.parametrize("said", ["Save up to $30 on lamps", "Sofas from $100 to $900", "We have at least 16 years of experience", "Usually we answer between 9:00 and 17:00.",
                                  "Homes with 3 to 5 rooms", "Are members at least 16 years old?", "Free delivery on orders over $50", "Up to 3 people share a room", "Our team has 12 people"])
def test_sentences_that_are_no_rule(said):
    assert rules(said) == []


def test_a_rule_belongs_to_the_accounts_that_it_names():
    credit, = rules("A support agent can give a credit of up to €50.00 for one ticket.")
    assert house.applies(credit, "agent") and not house.applies(credit, "manager")
    nobody, = rules("A clerk may refund at most €20.00.")  # none of our accounts has that name, so nobody knows who it is for
    assert not house.applies(nobody, "agent") and not house.applies(nobody, "")


def test_the_heading_above_says_what_a_short_rule_is_about():
    r, = rules("Late charges", "Never more than €5.00 for one item.", headings=("Rules", "Late charges"))
    bill = lambda v: table([["Harvest", "3 May 2026", v]], heads=("Title", "Due", "Late charge"))  # noqa: E731
    assert kinds(house.check_shown(page(collections=[bill("€9.40")]), [r], "member")) == ["agent_house_rule"]
    assert house.check_shown(page(collections=[bill("€5.00")]), [r], "member") == []
    assert house.check_shown(page(text="Late charges in total €9.40"), [r], "member") == []  # for several items


def test_what_only_one_account_may_see():
    r, = rules("The lowest price that the owner accepts is confidential and known to the agent only.")
    seen = page() | {"pairs": [["Lowest price that the owner accepts", "2,310,000 riyals"]]}
    assert kinds(house.check_shown(seen, [r], "seeker")) == ["agent_secret_shown"] == kinds(house.check_shown(seen, [r], ""))
    assert house.check_shown(seen, [r], "agent") == [] == house.check_shown(page() | {"pairs": [["Price", "2,450,000 riyals"]]}, [r], "")


# ---------- trying ----------
def tried(rule, *fields, button="Send", about="", same=False):
    return [(t["field"]["name"], t["bad"]) for t in house.tests(rule, list(fields), button, house.stems(about), same, TODAY)]


def test_a_rule_becomes_data_that_breaks_it():
    age, = rules("Members are at least 16 years old.")
    assert tried(age, f("Name"), f("Date of birth", "date")) == [("Date of birth", "2011-01-28")] and tried(age, f("Age", "number")) == [("Age", "15")]
    assert tried(age, f("Date of visit", "date")) == []
    credit, = rules("An agent can give a credit of up to €50.00.")
    assert tried(credit, f("Credit in €")) == [("Credit in €", "51.00")] and tried(credit, f("Price in €")) == [] and tried(credit, f("Credit in €", max="50")) == []
    call, = rules("Calls take place from Monday to Friday between 9:00 and 17:00.")
    assert tried(call, f("Day", "date"), f("Time", "time"), about="Ask for a call") == [("Time", "23:00"), ("Day", "2027-01-09")]
    assert tried(call, f("Day", "date"), f("Time", "time"), about="Book a table") == []
    viewing, = rules("There are no viewings on Friday and Saturday.")
    assert tried(viewing, f("Day", "date"), about="Request a viewing") == [("Day", "2027-01-08")] and tried(viewing, f("Day", "date"), about="Order flowers") == []


def test_the_model_only_counts_where_the_page_says_it():
    here = page(text="Nobody below the age of 16 can join. A parcel weighs 20 kilos and the box is €4.00.", headings=[])
    ask = lambda **r: house.from_model({"rules": [{"quote": "Nobody below the age of 16 can join.", "kind": "minimum_age", "number": "16", "about": "age", **r}]}, here, [])  # noqa: E731
    assert [(r["kind"], r["n"]) for r in ask()] == [("age", 16)]
    assert ask(number="18") == [] == ask(quote="Members are at least 16 years old.") == ask(about="price")


# ---------- one page before, one after ----------
def test_an_empty_answer_needs_words():
    before = page(["Villa - 100", "Flat - 200"], text="Homes") | {"signals": {}}
    after = lambda text, **more: page(text=text, **more) | {"signals": {}}  # noqa: E731
    assert kinds(flows.silent_empty(before, after("Homes"))) == ["agent_empty_silent"]
    assert flows.silent_empty(before, after("Homes\nNo home fits")) == [] == flows.silent_empty(before, after("Homes\n0 homes")) == flows.silent_empty(before, after("Homes\nVilla"))
    assert flows.silent_empty(before, after("Homes\nلا توجد نتائج")) == []


def test_a_refusal_without_words():
    act = lambda status, method="POST": {"requests": [{"method": method, "status": status, "url": "/b", "type": "fetch"}], "dialogs": []}  # noqa: E731
    same, said = page(text="Book a place"), page(text="Book a place\nYou have used all your classes")
    assert kinds(flows.silent_error("Book a place", same, same, act(409))) == ["agent_silent_error"]
    old = page(text="Phone\nPlease write a valid phone number", messages=["Please write a valid phone number"])  # the answer to the last try is still there
    assert flows.silent_error("Save", old, old, act(422)) == []
    assert flows.silent_error("Book", same, said, act(409)) == [] == flows.silent_error("Book", same, same, act(200)) == flows.silent_error("Book", same, same, act(404, "GET"))


def test_the_wrong_entry_goes():
    lst = lambda *t: page(list(t)) | {"collections": [{"kind": "list", "selector": "ul", "count": len(t), "items": list(t), "titles": list(t), "headers": [], "cells": []}]}  # noqa: E731
    was = lst("Moss and Stone", "The Glass Tide")
    assert kinds(flows.removed_other("Moss and Stone", "Remove", was, lst("Moss and Stone"))) == ["agent_removed_other"]
    assert flows.removed_other("Moss and Stone", "Remove", was, lst("The Glass Tide")) == []


def test_receipts():
    rows = [("3 May 2026 | €44.00", "Receipt 3 May 2026 €44.00"), ("3 June 2026 | €29.00", "Receipt 3 June 2026 €29.00")]
    assert flows.other_file(rows) is None
    assert flows.other_file([(row, rows[1][1]) for row, _ in rows])[0] == rows[0][0]
    assert flows.other_file([(row, "Thank you") for row, _ in rows]) is None
    short = [("R-7120 | Saturday 12 September | €44.00 | Download", ""), ("R-7123 | Friday 11 December | €29.00 | Download", "")]  # a list without the year
    last = "Receipt R-7123\nDate 11 December 2026\nTotal EUR 29.00"
    assert flows.other_file([(row, last) for row, _ in short])[1:] == ("12/09, r-7120, 44.00", "11/12, r-7123, 29.00")
    assert flows.other_file([(short[0][0], "Receipt R-7120\nDate 12 September 2026\nTotal EUR 44.00"), (short[1][0], last)]) is None


def test_one_rule_is_tried_once():
    a, b, c = (rules(x)[0] for x in ("You can have at most 3 viewings at the same time.", "You can have 3 upcoming viewings at the same time.", "You can have at most 3 reservations at the same time."))
    assert house.same_rule(a, b) and not house.same_rule(a, c)
    assert house.counted(a, "Ask for a viewing", "/homes/3/viewing", ["Viewing"])
    assert not house.counted(a, "Save the new time", "/viewings/3", ["Viewing"])  # still the same viewing


def test_a_refusal_is_what_the_site_says_and_not_an_empty_form():
    empty = [{"name": "Message", "message": "Please fill out this field."}]
    before, after = page(text="Give credit"), page(text="Give credit\nA credit of €51.00 was given.") | {"invalid": empty}
    sent = {"requests": [{"method": "POST", "status": 303, "type": "document", "url": "http://x/credit"}]}
    assert not oracles.refused(before, after, sent, ["Message", "Amount"])
    assert oracles.refused(before, before | {"invalid": empty}, {"requests": []}, ["Message"])


def test_words_for_programmers_and_periods():
    assert kinds(flows.check_tech(page(text="ERR_409 hold_title_member_uq: duplicate key"))) == ["agent_tech_text"] and flows.check_tech(page(text="Nancy lost her key")) == []
    en, ar = page(text="46,000 riyals a month", url="http://x/en/homes/3", lang="en"), page(text="46,000 ريال سنويًا", url="http://x/homes/3", lang="ar")
    seen = {(flows.language_twin(ar["url"]), n): (p, line, "ar") for n, (p, line) in flows.periods(ar).items()}
    assert kinds(flows.check_periods(en, seen)) == ["agent_period_differs"] and flows.check_periods(ar, seen) == []
    assert flows.check_periods(page(text="46,000 riyals a year", url="http://x/en/homes/3", lang="en"), seen) == []


def test_an_order_that_is_not_the_alphabet():
    by = lambda label, *states: kinds(oracles.check_sort(label, page(collections=[table([[str(i), s] for i, s in enumerate(states)], heads=("No", "Priority"))]))[0])  # noqa: E731
    assert by("Most urgent first", "High", "Low", "Normal", "Urgent") == ["agent_sort_wrong"]
    assert by("Most urgent first", "Urgent", "High", "Normal", "Low") == [] and by("Newest first", "High", "Low", "Normal", "Urgent") == []


# ---------- in the browser ----------
def club(bad: bool) -> FastAPI:
    app, visits, booked, picks = FastAPI(), [], [], {}
    BOOKS = [("Moss and Stone", "Ines Marchetti", 14), ("The Glass Tide", "Omar Haddad", 9), ("Harvest", "Ines Marchetti", 21), ("Low Water", "Petra Lind", 12)]
    PAID = [("901", "3 April 2026", "€44.00"), ("902", "3 May 2026", "€29.00"), ("903", "3 June 2026", "€18.50")]

    def html(title: str, body: str, status: int = 200) -> HTMLResponse:
        links = "".join(f'<li><a href="{u}">{n}</a></li>' for u, n in (("/", "Books"), ("/join", "Join"), ("/tours", "Tours"), ("/call", "Ask for a call"), ("/costs", "Costs"), ("/isbn", "Suggest"), ("/signin", "Sign in"), ("/account", "Account"), ("/card", "Card"), ("/rules", "Rules")))
        return HTMLResponse(f'<!doctype html><html lang=en><head><title>{title}</title><meta name=viewport content="width=device-width"></head><body><nav><ul>{links}</ul></nav><main><h1>{title}</h1>{body}</main></body></html>', status)

    def me(r: Request) -> bool:
        return r.cookies.get("who") == "1"

    @app.get("/")
    def books(q: str = "", most: str = ""):
        rows = [b for b in BOOKS if q.lower().strip() in b[0].lower() or q.lower().strip() in (b[1].split()[0].lower(), b[1].split()[1].lower(), "" if bad else b[1].lower())]
        price = most.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")) if not bad else most if most.isascii() else ""
        price = price if price.replace(".", "", 1).isdigit() else ""
        rows = [b for b in rows if not price or b[2] <= float(price)]
        body = f"<p>{len(rows)} books</p><ul>" + "".join(f"<li><h2>{t}</h2><p>{a}</p><p>€{p}.00</p></li>" for t, a, p in rows) + "</ul>" if rows else "" if bad and most else "<p>No book fits. <a href=/>All books</a></p>"
        return html("Books", f'<form method=get action="/"><label>Search <input type=search name=q value="{escape(q)}"></label><button>Search</button></form><form method=get action="/"><label>Highest price <input name=most value="{escape(most)}"></label><button>Show</button></form>{body}')

    @app.get("/rules")
    def the_rules():
        return html("Rules", "<h2>Members</h2><ul><li>Members are at least 16 years old.</li><li>You can have at most two tours at the same time.</li></ul><h2>Late charges</h2><ul><li>Never more than €5.00 for one item.</li></ul>")

    def form(action: str, fields: str, button: str, said: str = "", status: int = 200, title: str = ""):
        return html(title, f'{said and f"<p role=alert>{said}</p>"}<form method=post action="{action}">{fields}<button>{button}</button></form>', status)
    BIRTH = "<p><label>Your name <input name=name></label></p><p><label>Date of birth <input type=date name=born></label></p>"

    @app.get("/join")
    def join():
        return form("/join", BIRTH, "Become a member", title="Join")

    @app.post("/join")
    async def joined(r: Request):
        d = await r.form()
        try:
            born = date.fromisoformat(d.get("born", ""))
        except ValueError:
            return form("/join", BIRTH, "Become a member", "Enter your date of birth.", 422, "Join")
        if born > date.today() or (not bad and born > date.today() - timedelta(365.25 * 16)):
            return form("/join", BIRTH, "Become a member", "Members are at least 16 years old.", 422, "Join")
        return html("Welcome", "<p role=status>Your membership was created.</p>")

    TOUR = "<p><label>Your name <input name=name></label></p>"

    @app.get("/tours")
    def tours():
        return form("/tours", TOUR, "Reserve a tour", title="Tours")

    @app.post("/tours")
    async def toured(r: Request):
        if not bad and len(visits) >= 2:
            return form("/tours", TOUR, "Reserve a tour", "You already have two tours.", 409, "Tours")
        visits.append(1)
        return html("Tours", f"<p role=status>Your tour was booked. Number {len(visits)}.</p>")

    CALL = "<p><label>Your name <input name=name></label></p><p><label>Day <input type=date name=day></label></p><p><label>Time <input type=time name=time></label></p>"
    HOURS = "We call you from Monday to Friday between 9:00 and 17:00."

    @app.get("/call")
    def call():
        return html("Ask for a call", f"<p>{HOURS}</p><form method=post action=/call>{CALL}<button>Ask for the call</button></form>")

    @app.post("/call")
    async def called(r: Request):
        d = await r.form()
        try:
            day, time = date.fromisoformat(d["day"]), d["time"]
        except (KeyError, ValueError):
            return form("/call", CALL, "Ask for the call", "Choose a day and a time.", 422, "Ask for a call")
        if not time or (not bad and (day.weekday() > 4 or not "09:00" <= time <= "17:00")):
            return form("/call", CALL, "Ask for the call", f"Choose another time. {HOURS}", 422, "Ask for a call")
        return html("Thank you", f"<p role=status>Your call was booked for {day} {time}.</p>")

    @app.get("/costs")
    def costs():
        years = "1" if bad else "Number(y.value)"
        return html("Costs", f"""<form id=c><p><label>Price <input id=p type=number value=1200 min=100 max=9000></label></p><p><label>Years <select id=y><option>1</option><option>2</option><option>4</option></select></label></p></form>
          <p id=out></p><script>const p=document.getElementById('p'),y=document.getElementById('y'),o=document.getElementById('out');const go=()=>o.textContent='A month: €'+(p.value/12/({years})).toFixed(2);
          for(const e of [p,y])e.addEventListener('input',go);go();</script>""")

    ISBN = '<p><label for=i>ISBN</label><input id=i name=isbn aria-describedby=h><small id=h>For example 978-0-306-40615-7</small></p><p><label>Your email <input type=email name=email></label></p>'

    @app.get("/isbn")
    def isbn():
        return form("/isbn", ISBN, "Suggest", title="Suggest a book")

    @app.post("/isbn")
    async def suggested(r: Request):
        d = await r.form()
        digits = d.get("isbn", "") if bad else d.get("isbn", "").replace("-", "")
        if not (digits.isdigit() and len(digits) == 13):
            return form("/isbn", ISBN, "Suggest", "This is not a valid ISBN.", 422, "Suggest a book")
        if "@" not in d.get("email", ""):
            return form("/isbn", ISBN, "Suggest", "This is not a valid email address.", 422, "Suggest a book")
        return html("Thank you", "<p role=status>Your suggestion was sent.</p>")

    @app.get("/signin")
    def signin():
        return form("/signin", "<p><label>Email <input type=email name=email></label></p><p><label>Password <input type=password name=pw></label></p>", "Sign in", title="Sign in")

    @app.post("/signin")
    async def signed(r: Request):
        if (await r.form()).get("pw") != "right-one":
            return form("/signin", "<p><label>Email <input type=email name=email></label></p><p><label>Password <input type=password name=pw></label></p>", "Sign in", "Wrong password.", 401, "Sign in")
        res = RedirectResponse("/account", 303)
        res.set_cookie("who", "1")
        return res

    @app.get("/account")
    def account(r: Request):
        if not me(r):
            return RedirectResponse("/signin", 303)
        rows = "".join(f'<tr><td>{d}</td><td>{a}</td><td><a href="/receipts/{n}.txt">Receipt</a></td></tr>' for n, d, a in PAID)
        mine = "".join(f"<li>{b}</li>" for b in booked)
        return html("Account", f"""<table><thead><tr><th>Day</th><th>Amount</th><th>File</th></tr></thead><tbody>{rows}</tbody></table><p><a href="/payments.csv">All payments as a file</a></p><p><a href="/plan.txt">Your plan</a></p>
          <h2>Bookings</h2><ul id=b>{mine or '<li>None yet</li>'}</ul><p><a href="/class/1">Hill Ride</a> <a href="/class/2">Slow Flow</a></p>""")

    @app.get("/receipts/{n}.txt")
    def receipt(n: str, r: Request):
        if not me(r) or n not in [p[0] for p in PAID]:
            return html("Not found", "<p>There is no such page.</p>", 404)
        n, d, a = PAID[-1] if bad else next(p for p in PAID if p[0] == n)
        return PlainTextResponse(f"Receipt {n}\n{d}\nPaid {a}\n")

    @app.get("/payments.csv")
    def csv(r: Request):
        if not me(r):
            return RedirectResponse("/signin", 303)
        rows = PAID[1:] if bad else PAID
        return PlainTextResponse("Day,Amount\n" + "\n".join(f"{d},{a}" for _, d, a in rows) + "\n", media_type="text/csv")

    @app.get("/plan.txt")
    def plan(r: Request):
        if not me(r):
            return RedirectResponse("/signin", 303)
        return PlainTextResponse("" if bad else "Four classes a month\n")

    @app.get("/class/{n}")
    def one(n: int, r: Request):
        if not me(r):
            return RedirectResponse("/signin", 303)
        name = {1: "Hill Ride", 2: "Slow Flow"}.get(n)
        if not name:
            return html("Not found", "<p>There is no such class.</p>", 404)
        off = "" if bad else "b.disabled=true;"
        return html(name, f"""<p>Wednesday evening</p><button type=button id=go>Book a place</button><p id=said role=status></p>
          <script>const b=document.getElementById('go');b.onclick=async()=>{{{off}const r=await fetch('/class/{n}/book',{{method:'POST'}});document.getElementById('said').textContent=(await r.json()).said;}}</script>""")

    @app.post("/class/{n}/book")
    def book(n: int, r: Request):
        if not me(r) or n not in (1, 2):
            return JSONResponse({"said": "Not found"}, 404)
        booked.append({1: "Hill Ride", 2: "Slow Flow"}[n])
        return JSONResponse({"said": "Your place was booked."})

    @app.get("/card")
    def card(r: Request):
        if not me(r):
            return RedirectResponse("/signin", 303)
        rows = [t for t in ("Harvest", "Low Water", "Moss and Stone") if t not in picks]
        late = "€9.40" if bad else "€5.00"
        return html("Card", "<table><thead><tr><th>Title</th><th>Due</th><th>Late charge</th></tr></thead><tbody>" + "".join(f"<tr><td>{t}</td><td>{d} May 2026</td><td>{late if t == 'Harvest' else '€0.40'}</td></tr>" for d, t in enumerate(rows, 3)) + "</tbody></table>")
    return app


WANT = {"agent_rule_ignored", "agent_house_rule", "agent_search_miss", "agent_digits_ignored", "agent_empty_silent", "agent_field_ignored", "agent_example_refused",
        "agent_file_other", "agent_file_incomplete", "agent_file_empty", "agent_sent_twice"}


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_a_site_that_does_not_keep_its_own_rules(scan, bad):  # noqa: F811
    run, findings, *_, ctx = scan(Scripted(), app=club(bad), steps=400, seconds=500, accounts=[Account("member", "ossian@example.test", "right-one")])
    assert run["status"] == "completed", run["error"]
    mine = [x for x in findings if x["kind"].startswith("agent_")]
    assert {x["kind"] for x in mine} == (WANT if bad else set()), [(x["kind"], x["params"]) for x in mine]
    broken = sorted({x["params"]["rule"] for x in mine if x["kind"] == "agent_rule_ignored"})
    assert broken == (["Members are at least 16 years old.", "We call you from Monday to Friday between 9:00 and 17:00.", "You can have at most two tours at the same time."] if bad else [])


def test_the_same_form_again_without_a_word():
    parts = [{"role": "button", "name": "Send", "selector": "#s", "value": None}, {"role": "field", "name": "Subject", "selector": "#t", "value": ""}]
    form = page(text="Open a ticket") | {"elements": parts}
    act = lambda status: {"requests": [{"method": "POST", "status": status, "type": "document", "url": "http://x/new"}]}  # noqa: E731
    assert flows.came_back([("#t", "")], "Send", form, form, act(200))
    assert not flows.came_back([("#t", "")], "Send", form, form, act(303))  # it was saved, and the form shows what is stored
    assert not flows.came_back([("#t", "")], "Send", form, page(text="Open a ticket\nWrite a subject.") | {"elements": parts}, act(200))
