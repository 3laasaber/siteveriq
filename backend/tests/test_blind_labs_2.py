"""The events, jobs, kitchen and depot labs: every fault is there, is gone in the repaired state, and normal use works in both."""

import json
import re
import socket
import threading
import time
from collections import Counter
from datetime import date, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

import pytest
import uvicorn
from starlette.testclient import TestClient

from labs import load
from labs.bench import matches

HERE = Path(__file__).parent.parent / "labs"
LABS = ("events", "jobs", "kitchen", "depot")
ANSWERS = {lab: json.loads((HERE / "answers" / f"{lab}.json").read_text("utf-8")) for lab in LABS}
INFO = json.loads((HERE / "accounts.json").read_text("utf-8"))
GIVEAWAY = re.compile(r"\b(bugs?|defects?|defective|faulty|planted|seeded|deliberate|intentional(ly)?|benchmark|answer key|repaired|__lab|todo|fixme)\b", re.I)
CHECKS, BROWSER = {}, set()
CARD = {"card": "4242 4242 4242 4242", "expiry": "04/39", "cvc": "123", "name": "x"}


def check(fault, browser=False):
    """Register a function that returns True when the fault is observed."""
    def keep(fn):
        assert fault not in CHECKS
        CHECKS[fault] = fn
        if browser:
            BROWSER.add(fault)
        return fn
    return keep


class Site:
    """One application in one state, with a client for each person."""

    def __init__(self, lab, fixed):
        self.lab, self.app = lab, load(lab)(fixed)

    def visitor(self, who=None):
        c = TestClient(self.app, raise_server_exceptions=False)
        if who:
            a = next(a for a in INFO[self.lab]["accounts"] if a["email"].startswith(who + "@"))
            v = {"email": a["email"], "password": a["password"]}
            r = c.post("/api/session", json=v) if self.lab == "depot" else c.post(INFO[self.lab]["sign_in"], data=v)
            assert r.status_code == 200 and (self.lab != "depot" or r.json()["user"]), r.text
        return c


def text(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)))


def amount(pattern, page):
    return float(re.search(pattern + r"\D{0,40}?(-?[\d,]+\.\d\d)", text(page))[1].replace(",", ""))


# events

def details(c, slug="tides-and-timber", qty=1, code="std", **more):
    assert c.post(f"/events/{slug}/tickets", data={f"q_{code}": qty}).status_code in (200, 400)
    return c.post("/checkout/details", data={"name": "Ola Nord", "email": "ola@nord.example", "email2": "ola@nord.example", "phone": "", **more})


def on_sale(site, slug):
    return next(v for v in _db(site)["events"] if v["slug"] == slug)


def _db(site):
    """The in-memory data, reached through the middleware's arguments."""
    return next(m.kwargs["lab"] for m in site.app.user_middleware if "lab" in m.kwargs).db


@check("events-01")
def _(s):
    page = s.visitor().get("/events/tides-and-timber/tickets").text
    assert '<select id="q_std"' in page
    return 'for="q_std"' not in page


@check("events-02")
def _(s):
    day = on_sale(s, "tides-and-timber")["start"].date().isoformat()
    return "Tides and Timber" not in s.visitor().get("/events", params={"from": day, "to": day}).text


@check("events-03")
def _(s):
    c = s.visitor()
    details(c, qty=3)
    before, after = c.get("/checkout/details").text, c.get("/checkout/payment").text
    assert amount("Total", after) == 31.5
    return amount("Total", before) != 31.5


@check("events-04")
def _(s):
    c = s.visitor()
    details(c, qty=2)
    pay = [amount("Total", (c.post("/checkout/promo", data={"code": "lantern10"}), c.get("/checkout/payment"))[1].text) for _ in range(2)]
    assert pay[0] == 19.2
    return pay[1] < pay[0]


@check("events-05")
def _(s):
    c = s.visitor()
    details(c, "the-lighthouse-keepers", 6, "bal")
    return "Thank you" in c.post("/checkout/payment", data=CARD).text


@check("events-06")
def _(s):
    assert "Tilda Varga" in s.visitor("tilda").get("/orders/LF-10412").text
    seen = ["tilda@lanternfield.example" in s.visitor(who).get("/orders/LF-10412").text for who in (None, "bram")]
    assert len(set(seen)) == 1
    return seen[0]


@check("events-07")
def _(s):
    r = details(s.visitor(), email2="ola@noord.example")
    return r.url.path == "/checkout/payment"


@check("events-08")
def _(s):
    c = s.visitor()
    assert "This event has been cancelled" in text(c.get("/events/the-paper-orchestra").text)
    details(c, "the-paper-orchestra")
    return "Thank you" in c.post("/checkout/payment", data=CARD).text


@check("events-09")
def _(s):
    begin = re.search(r"DTSTART:\d{8}T(\d\d)(\d\d)", s.visitor().get("/events/harbour-jazz-night/calendar.ics").text)
    return begin.groups() != ("20", "30")


@check("events-10")
def _(s):
    c = s.visitor("noor")
    return amount("Net income", c.get("/organiser").text) != amount("Paid orders", c.get("/organiser/orders").text)


@check("events-11")
def _(s):
    c = s.visitor("noor")
    assert c.get("/organiser/events/2/attendees.csv").text.count("\n") == 12
    r = c.get("/organiser/events/13/attendees.csv")
    assert r.status_code == 500 or r.text.startswith("Ticket code,Name")
    return r.status_code == 500


@check("events-12")
def _(s):
    c = s.visitor("tilda")
    assert "refunded" in c.post("/orders/LF-10417/cancel").text
    return "was refunded" in c.post("/orders/LF-10412/cancel").text


# jobs

LETTER = "I have worked in this field for five years and would like to bring that experience to your team."


def contact(c, job, **more):
    return c.post(f"/jobs/{job}/apply", data={"name": "Lena Brandt", "email": "lena@fernhill.example", "phone": "0555 014 220", "town": "Thornley", **more})


def apply(c, job, letter=LETTER):
    contact(c, job)
    c.post(f"/jobs/{job}/apply/experience", data={"years": 5, "start": "Within a month", "letter": letter})
    return c.post(f"/jobs/{job}/apply/check", data={"agree": "yes"})


@check("jobs-01")
def _(s):
    c = s.visitor()
    links = re.findall(r'href="(/advice/[^"]+)"', c.get("/advice").text)
    assert len(links) == 3
    return any(c.get(u).status_code == 404 for u in links)


@check("jobs-02")
def _(s):
    c = s.visitor()
    shown = {k: int(n) for k, n in re.findall(r"<b>(\w+)</b>(\d+) open", c.get("/").text)}
    real = {k: int(re.search(r"(\d+) vacanc\w+ found", c.get("/jobs", params={"category": k}).text)[1]) for k in shown}
    assert len(shown) == 6
    return shown != real


@check("jobs-03")
def _(s):
    c = s.visitor()
    page = c.get("/jobs?town=Overton+Quay").text
    following = c.get(unescape(re.search(r'href="([^"]+)">Next', page)[1])).text
    return re.search(r"\d+ vacanc", page)[0] != re.search(r"\d+ vacanc", following)[0]


@check("jobs-04")
def _(s):
    page = s.visitor("lena").get("/jobs").text
    assert page.count("data-save=") == 5
    return not re.search(r'<button [^>]*data-save="\d+" aria-pressed="false" aria-label="Save ', page)


@check("jobs-05")
def _(s):
    return s.visitor().post("/register", data={"name": "Ivo Karst", "email": "ivo@karst.example", "password": "abc"}).url.path == "/profile"


@check("jobs-06")
def _(s):
    c = s.visitor("lena")
    assert contact(c, 110).url.path.endswith("/experience")
    return 'value="Thornley"' not in c.get("/jobs/110/apply").text


@check("jobs-07")
def _(s):
    c = s.visitor("tariq")
    before = c.get("/applications").text.count("Night baker")
    apply(c, 101)
    return c.get("/applications").text.count("Night baker") > before


@check("jobs-08")
def _(s):
    page = text(s.visitor("lena").post("/applications/502/withdraw").text)
    assert "Your application was withdrawn." in page
    return "Received" in page and "Withdrawn" not in page


@check("jobs-09")
def _(s):
    page = s.visitor("lena").get("/applications/501").text
    assert "Moved to Interview" in page
    return "second choice" in page


@check("jobs-10")
def _(s):
    assert "Joanna Pike" in s.visitor("grant").get("/employer/jobs/104/applicants").text
    return "joanna.pike@post.example" in s.visitor("odile").get("/employer/jobs/104/applicants").text


@check("jobs-11")
def _(s):
    r = apply(s.visitor("lena"), 101, LETTER + "<b id=x1>bold</b>")
    assert "&lt;b id=x1&gt;" in r.text
    return "<b id=x1>" in s.visitor("odile").get(f"/employer/applications/{r.url.path.split('/')[-1]}").text


VACANCY = {"title": "Pastry cook", "category": "Hospitality", "town": "Fernhill", "type": "Full time", "low": "20000", "high": "24000", "closes": (date.today() + timedelta(20)).isoformat(), "text": "Make tarts, buns and one large cake each day."}


@check("jobs-12")
def _(s):
    return re.fullmatch(r"/jobs/\d+", s.visitor("odile").post("/employer/jobs/new", data={**VACANCY, "low": "45000"}).url.path) is not None


# kitchen

def put(c, slug, qty=1, lang="en", **opts):
    return c.post(f"/{lang}/dish/{slug}", data={"qty": qty, **opts})


def checkout(c, lang="en", **more):
    slot = re.findall(r'<option value="(1-\d{4})"', c.get(f"/{lang}/checkout").text)[0]
    return c.post(f"/{lang}/checkout", data={"mode": "delivery", "full_name": "Rima Aoun", "phone": "0550001777", "area": "old", "street": "4 Copper Lane, door 2", "slot": slot, "notes": "", **more})


@check("kitchen-01")
def _(s):
    page = put(s.visitor(), "shish-tawook", 3, side="greens", spice="mild", extras="garlic").text
    assert "AED 53.00" in page
    return "AED 159.00" not in page


@check("kitchen-02")
def _(s):
    return put(s.visitor(), "shish-tawook").url.path == "/en/basket"


@check("kitchen-03")
def _(s):
    c = s.visitor()
    put(c, "okra-stew", 2, "ar")
    page = c.get("/ar/checkout").text
    assert "كيف تود استلام طلبك" in page
    return "checkout.time_slot" in page


@check("kitchen-04")
def _(s):
    page = s.visitor().get("/ar/menu").text
    assert 'dir="rtl"' in page
    return '<html lang="ar"' not in page


@check("kitchen-05")
def _(s):
    c = s.visitor()
    page = put(c, "okra-stew").text
    assert "Okra stew" in page
    return "يخنة بامية" not in c.get(re.search(r'<a href="([^"]+)" lang="ar"', page)[1]).text


@check("kitchen-06")
def _(s):
    c = s.visitor()
    assert "Contains: nuts, gluten." in c.get("/en/dish/muhammara").text
    return "المكسرات" not in c.get("/ar/dish/muhammara").text


@check("kitchen-07")
def _(s):
    c = s.visitor()
    put(c, "ayran")
    return checkout(c).url.path == "/en/checkout/pay"


@check("kitchen-08")
def _(s):
    c = s.visitor()
    put(c, "hummus", bread="pita")
    assert put(c, "hummus", bread="saj").text.count("/remove") == 2
    return "Saj bread" not in c.post("/en/basket/1/remove").text


@check("kitchen-09")
def _(s):
    c = s.visitor()
    put(c, "okra-stew", 2)
    times = re.findall(r'<option value="1-(\d{4})"', c.get("/en/checkout").text)
    assert times[0] == "1230"
    return times[-1] > "2230"


@check("kitchen-10")
def _(s):
    page = s.visitor().get("/en/menu?diet=veg").text
    assert "Lentil soup" in page
    return "chicken" in page


@check("kitchen-11")
def _(s):
    assert "Salma Dawoud" in s.visitor().post("/en/track", data={"order_no": "Q-2041", "phone": "055 000 1420"}).text
    return "Salma Dawoud" in s.visitor().post("/en/track", data={"order_no": "Q-2041", "phone": "0500000000"}).text


@check("kitchen-12")
def _(s):
    c = s.visitor()
    put(c, "okra-stew", 2, "ar")
    r = checkout(c, "ar", phone="٠٥٥٠٠٠١٤٢٠")
    assert r.status_code == 500 or "0550001420" in r.text
    return r.status_code == 500


# depot, on the interface

@check("depot-07")
def _(s):
    r = s.visitor("dario").post("/api/orders", json={"supplier": 1, "due": date.today().isoformat(), "lines": [{"sku": "FX-101", "qty": -5}]})
    assert r.status_code in (200, 422)
    return r.status_code == 200


@check("depot-08")
def _(s):
    c = s.visitor("dario")
    c.post("/api/orders/PO-3111/approve")
    assert s.visitor("wendeline").post("/api/orders/PO-3112/approve").status_code == 403
    return c.get("/api/orders/PO-3111").json()["order"]["status"] == "Approved"


@check("depot-09")
def _(s):
    c = s.visitor("wendeline")
    assert c.post("/api/orders/PO-3110/receive", json={"lines": {"FX-104": 30}}).status_code == 200
    return c.get("/api/orders/PO-3110").json()["order"]["status"] == "Received"


@check("depot-10")
def _(s):
    c = s.visitor("dario")
    assert c.put("/api/suppliers/1", json={"contact": "Rowan Teale", "email": "new@hexley.example", "phone": "0555 999 000", "days": 5}).status_code == 200
    got = c.get("/api/suppliers/1").json()["supplier"]
    assert got["email"] == "new@hexley.example" and got["days"] == 5
    return got["phone"] != "0555 999 000"


# depot, in the browser

def shown(page, selector="#main"):
    return page.locator(selector).inner_text()


def visit(page, path):
    page.goto(page.base + path)
    page.wait_for_selector("main:not(.login) h1")


@check("depot-01", browser=True)
def _(page):
    page.sign_in("ingrid")
    visit(page, "/orders?status=Approved")
    rows = [float(x.replace("£", "").replace(",", "")) for x in page.locator("tbody td:last-child").all_inner_texts()]
    assert len(rows) == 2
    return abs(sum(rows) - float(shown(page, "tfoot td").replace("£", "").replace(",", ""))) > 0.001


@check("depot-02", browser=True)
def _(page):
    page.sign_in("ingrid")
    assert "7\nItems to reorder" in shown(page)
    visit(page, "/stock?low=1")
    return "FX-104" not in shown(page)


@check("depot-03", browser=True)
def _(page):
    page.sign_in("ingrid")
    visit(page, "/stock")
    page.get_by_role("button", name="In stock").click()
    got = [int(x) for x in page.locator("tbody td:nth-child(5)").all_inner_texts()]
    assert len(got) == 12
    return got != sorted(got)


@check("depot-04", browser=True)
def _(page):
    page.sign_in("wendeline")
    visit(page, "/stock/FX-102")
    page.locator("#adjust").press("Enter")
    inside = page.evaluate("document.querySelector('#dlg').contains(document.activeElement)")
    page.keyboard.press("Escape")
    page.wait_for_timeout(100)
    closed = page.locator("#dlg").count() == 0
    assert inside == closed
    return not inside


@check("depot-05", browser=True)
def _(page):
    page.sign_in("wendeline")
    visit(page, "/stock/FX-102")
    page.click("#adjust")
    page.fill("#change", "-50")
    page.click("#dlg button.btn >> nth=0")
    page.wait_for_selector("#toast p, #dlg-err:not(:empty)")
    return "was updated" in page.locator("#toast").inner_text()


@check("depot-06", browser=True)
def _(page):
    page.sign_in("ingrid")
    page.click("nav a[href='/stock']")
    page.wait_for_selector("#list table")
    page.click("nav a[href='/suppliers']")
    page.wait_for_selector("text=Penwick Cartons")
    page.evaluate("history.back()")
    page.wait_for_url("**/stock")
    page.wait_for_timeout(400)
    return "Penwick Cartons" in shown(page)


@check("depot-11", browser=True)
def _(page):
    page.sign_in("ingrid")
    page.goto(page.base + "/suppliers/3")
    page.wait_for_timeout(500)
    return "Lars Dunmore" not in shown(page)


@check("depot-12", browser=True)
def _(page):
    page.sign_in("wendeline")
    assert "Staff" not in shown(page, "nav")
    visit(page, "/staff")
    return "0555 018 204" in shown(page)


ALL = [a["id"] for lab in LABS for a in ANSWERS[lab]]


@pytest.mark.parametrize("fault", [f for f in ALL if f not in BROWSER])
def test_fault_is_there_and_gone_in_the_repaired_state(fault):
    lab = fault.split("-")[0]
    assert CHECKS[fault](Site(lab, False)) is True
    assert CHECKS[fault](Site(lab, True)) is False


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.mark.browser
@pytest.mark.parametrize("fixed", [False, True])
def test_faults_that_only_a_browser_shows(browser, fixed):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(load("depot")(fixed), port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    seen = {}
    try:
        for fault in sorted(BROWSER):
            context = browser.new_context()
            page = context.new_page()
            page.base, said = f"http://127.0.0.1:{port}", []
            page.on("console", lambda m, said=said: said.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda x, said=said: said.append(str(x)))

            def sign_in(who, page=page):
                a = next(a for a in INFO["depot"]["accounts"] if a["email"].startswith(who + "@"))
                page.goto(page.base)
                page.fill("#email", a["email"])
                page.fill("#password", a["password"])
                page.keyboard.press("Enter")
                page.wait_for_selector("text=Latest stock movements")
            page.sign_in = sign_in
            context.request.post(page.base + "/__lab/reset")
            seen[fault] = CHECKS[fault](page)
            assert not fixed or not said, (fault, said)
            context.close()
    finally:
        server.should_exit = True
    assert seen == dict.fromkeys(BROWSER, not fixed)


@pytest.mark.parametrize("lab", LABS)
def test_answers_are_complete_and_tell_the_faults_apart(lab):
    rows = ANSWERS[lab]
    assert [a["id"] for a in rows] == [f"{lab}-{n:02}" for n in range(1, 13)]
    assert {a["id"] for a in rows} <= set(CHECKS)
    for a in rows:
        assert a["severity"] in ("low", "medium", "high", "critical") and a["difficulty"] in ("easy", "medium", "hard") and a["steps"] and a["match"]["any_keywords"]
        path = next((m for s in a["steps"] if (m := re.search(r"(?<!\S)/[^\s,|]*", s)) and re.search(a["match"]["url_regex"], m[0])), None)
        re.compile(a["where"])
        said = {"title": a["title"], "detail": a["description"], "url": "http://127.0.0.1:1" + PLACES.get(a["id"], path and path[0])}
        assert [x["id"] for x in rows if matches(said, x)] == [a["id"]], a["id"]


PLACES = {"events-01": "/events/x/tickets", "events-02": "/events?from=1", "events-03": "/checkout/payment", "events-04": "/checkout/details", "events-05": "/events/x/tickets", "events-06": "/orders/LF-10412", "events-07": "/checkout/details",
          "events-08": "/events/the-paper-orchestra", "events-09": "/events/x", "events-10": "/organiser", "events-11": "/organiser/events/13/attendees", "events-12": "/orders/LF-10412",
          "jobs-02": "/", "jobs-03": "/jobs?page=2", "jobs-06": "/jobs/110/apply", "jobs-07": "/jobs/101", "jobs-08": "/applications/502", "jobs-09": "/applications/501", "jobs-11": "/employer/applications/503", "jobs-12": "/employer/jobs/new",
          "kitchen-01": "/en/basket", "kitchen-03": "/ar/checkout", "kitchen-05": "/ar/basket", "kitchen-07": "/en/checkout", "kitchen-08": "/en/basket", "kitchen-09": "/en/checkout", "kitchen-12": "/ar/checkout",
          "depot-01": "/orders", "depot-02": "/stock?low=1", "depot-03": "/stock?sort=qty", "depot-04": "/stock/FX-102", "depot-05": "/stock/FX-102", "depot-06": "/stock", "depot-07": "/orders/new", "depot-08": "/orders/PO-3111", "depot-09": "/orders/PO-3110",
          "depot-10": "/suppliers/1", "depot-11": "/suppliers/3"}

# The same faults in other people's words: title, detail, address.
REPORTS = {
    "events-01": ("Ticket number dropdown is missing an accessible name", "The combobox has no aria-label.", "/events/midwinter-brass/tickets"), "events-02": ("Date filter excludes the end day", "Searching 4 Jan to 4 Jan returns no events.", "/events?from=2027-01-04&to=2027-01-04"),
    "events-03": ("Price increases at payment", "Order summary total 28.50 but Pay button asks 31.50.", "/checkout/payment"), "events-04": ("LANTERN10 stacks", "Submitting the voucher twice lowers the total twice.", "/checkout/details"),
    "events-05": ("Overselling possible", "I ordered 6 balcony seats while the page said 3 left.", "/events/the-lighthouse-keepers/tickets"), "events-06": ("Order details visible to any user (IDOR)", "The receipt shows personal data.", "/orders/LF-10413"),
    "events-07": ("Mismatched email confirmation accepted", "The form continued.", "/checkout/details"), "events-08": ("Can buy tickets for a canceled event", "Choose tickets is still offered.", "/events/the-paper-orchestra"),
    "events-09": ("ICS export has incorrect start time", "18:30 instead of 19:30.", "/events/midwinter-brass"), "events-10": ("Organiser revenue does not match paid orders", "The dashboard says 900 but the orders add up to 638.60.", "/organiser"),
    "events-11": ("CSV download returns HTTP 500", "For an event with no sales.", "/organiser/events/13/attendees.csv"), "events-12": ("Refund possible less than 48 hours before the start", "The policy says otherwise.", "/orders/LF-10412"),
    "jobs-01": ("Broken link to interview tips", "Returns 404.", "/advice"), "jobs-02": ("Category count on home page is wrong", "Healthcare says 7 but the list has 5.", "/"), "jobs-03": ("Pagination drops search filters", "Page 2 lists all jobs.", "/jobs?page=2"),
    "jobs-04": ("Favourite icon not focusable", "It is a div without a role.", "/jobs"), "jobs-05": ("Weak password accepted", "Three letters were enough.", "/register"), "jobs-06": ("Data lost when going back to step 1", "Phone and town are blank.", "/jobs/110/apply"),
    "jobs-07": ("Duplicate applications allowed", "Two entries appear for Night baker.", "/jobs/101"), "jobs-08": ("Withdraw does not change the status", "It still says Received.", "/applications/502"), "jobs-09": ("Private recruiter comment exposed to candidate", "Keep as second choice.", "/applications/501"),
    "jobs-10": ("Employer can view another company's applicants", "Names and phones are listed.", "/employer/jobs/104/applicants"), "jobs-11": ("Stored XSS in cover letter", "Tags are rendered.", "/employer/applications/509"), "jobs-12": ("Minimum salary greater than maximum accepted", "The vacancy is published.", "/employer/jobs/new"),
    "kitchen-01": ("Basket line total is wrong", "53.00 x 3 should be 159.00 but shows 145.00; quantity ignored for options.", "/en/basket"), "kitchen-02": ("Mandatory spice level not enforced", "The dish was added without a selection.", "/en/dish/shish-tawook"),
    "kitchen-03": ("Untranslated label", "The text checkout.time_slot is displayed.", "/ar/checkout"), "kitchen-04": ("Wrong lang attribute on Arabic page", "lang is en.", "/ar/"), "kitchen-05": ("Cart is lost after switching to Arabic", "The basket shows (0).", "/ar/basket"),
    "kitchen-06": ("Allergen information contradicts the English version", "Walnuts are not mentioned in Arabic.", "/ar/dish/muhammara"), "kitchen-07": ("Minimum order value is ignored for delivery", "A 10 AED order went through.", "/en/checkout"),
    "kitchen-08": ("Deleting one hummus removes both variants", "The basket is empty afterwards.", "/en/basket"), "kitchen-09": ("Delivery slots offered after last orders", "23:30 can be selected.", "/en/checkout"), "kitchen-10": ("Vegetarian filter shows a chicken dish", "Freekeh soup.", "/en/menu?diet=veg"),
    "kitchen-11": ("Order tracking works with a wrong phone number", "The address of the customer is shown.", "/en/track"), "kitchen-12": ("Checkout crashes with Arabic numerals", "HTTP 500 after submitting the phone number.", "/ar/checkout"),
    "depot-01": ("Order total ignores the status filter", "The sum is unchanged after filtering.", "/orders?status=Approved"), "depot-02": ("Out-of-stock items missing from the reorder list", "Overview says 7, the list shows 5.", "/stock?low=1"), "depot-03": ("Stock column sorts alphabetically", "112 comes before 13.", "/stock?sort=qty"),
    "depot-04": ("Modal does not trap focus", "Escape does not close the adjustment popup.", "/stock/FX-102"), "depot-05": ("Success message although the adjustment failed", "The API answered 422 and the quantity is the same.", "/stock/FX-102"), "depot-06": ("Browser back button does not update the page", "Old content remains.", "/stock"),
    "depot-07": ("Negative quantity accepted in purchase order", "Total becomes -57.50.", "/orders/new"), "depot-08": ("Buyer can approve his own order", "Rules say only managers.", "/orders/PO-3111"), "depot-09": ("Order marked Received after a partial delivery", "50 pieces are outstanding.", "/orders/PO-3110"),
    "depot-10": ("Supplier phone change is lost after reload", "The old value returns.", "/suppliers/1"), "depot-11": ("Supplier page stuck on Loading", "TypeError in the console.", "/suppliers/3"), "depot-12": ("Storekeeper can open the staff page", "It lists private phone numbers.", "/staff"),
}


@pytest.mark.parametrize("lab", LABS)
def test_other_wordings_match_only_their_own_answer(lab):
    for a in ANSWERS[lab]:
        title, detail, path = REPORTS[a["id"]]
        assert [x["id"] for x in ANSWERS[lab] if matches({"title": title, "detail": detail, "url": "http://127.0.0.1:1" + path}, x)] == [a["id"]], a["id"]


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("lab", LABS)
def test_every_page_answers_and_gives_nothing_away(lab, fixed):
    site = Site(lab, fixed)
    for who in [None] + [a["email"].split("@")[0] for a in INFO[lab]["accounts"]]:
        c, todo, seen = site.visitor(who), ["/"], {}
        if lab == "depot":
            todo += ["/api/me", "/api/overview", "/api/stock", "/api/orders", "/api/suppliers", "/api/suppliers/3", "/api/stock/FX-101", "/api/orders/PO-3101"] if who else []
        while todo:
            url = todo.pop()
            if url in seen:
                continue
            r = c.get(url)
            seen[url] = r.status_code
            assert not GIVEAWAY.search(r.text + str(dict(r.headers))), (url, GIVEAWAY.search(r.text + str(dict(r.headers))))
            assert not fixed or r.status_code == 200, url
            if "html" in r.headers["content-type"]:
                ids = Counter(re.findall(r'\bid="([^"]+)"', r.text))
                assert not [i for i, n in ids.items() if n > 1] and r.text.count("<h1") == 1 and " style=" not in r.text, url
                links = (urljoin(str(r.url), unescape(u)).replace(str(c.base_url), "") for u in re.findall(r'(?:href|src)="([^"#]+)"', r.text))
                todo += [u if u.startswith("/") else "/" + u for u in links if "://" not in u]
        assert len(seen) >= (4 if lab == "depot" else 30)


@pytest.mark.parametrize("fixed", [False, True])
def test_normal_use_works(fixed):
    events = Site("events", fixed)
    c = events.visitor("bram")
    assert details(c, phone="0555 010 177").url.path == "/checkout/payment"
    assert "expired" in c.post("/checkout/payment", data={**CARD, "expiry": "01/20"}).text
    page = c.post("/checkout/payment", data=CARD)
    assert "Thank you" in page.text and "LF-10418" in c.get("/my/tickets").text and c.post("/checkout/payment", data=CARD).url.path == "/orders/LF-10418"
    assert "sold out" in text(events.visitor().get("/events/open-air-astronomy").text).lower() and events.visitor().get("/organiser").url.path == "/signin" and c.get("/organiser").status_code == 403
    n = events.visitor("noor")
    new = {"title": "Lantern Walk", "category": "Family", "venue": "quay", "date": (date.today() + timedelta(9)).isoformat(), "start": "17:00", "end": "16:00", "summary": "A slow walk along the quay with paper lanterns.", "price": "6.50", "capacity": "40"}
    assert "must be after" in n.post("/organiser/events/new", data=new).text and "was published" in n.post("/organiser/events/new", data={**new, "end": "18:30"}).text
    assert "€6.50" in c.get("/events/lantern-walk").text and "LF-10418" in n.get("/organiser/events/4/attendees").text

    jobs = Site("jobs", fixed)
    c = jobs.visitor("tariq")
    assert "Application received" in apply(c, 110).text and c.post("/jobs/110/save").json() == {"saved": True} and "Purchasing officer" in c.get("/saved").text
    assert "phone number" in contact(c, 107, phone="12").text and c.get("/jobs/119/apply").url.path == "/jobs/119" and c.get("/applications/501").status_code == 404
    o = jobs.visitor("odile")
    assert "The stage is now Offer" in o.post("/employer/applications/503/stage", data={"stage": "Offer"}).text and "Offer" in c.get("/applications/503").text
    assert o.get("/employer/applications/501").status_code == 404 and o.post("/employer/jobs/new", data=VACANCY).url.path == "/jobs/123"

    kitchen = Site("kitchen", fixed)
    c = kitchen.visitor()
    for lang in ("en", "ar"):
        put(c, "musakhan", 2, lang)
        assert checkout(c, lang).url.path == f"/{lang}/checkout/pay"
        done = c.post(f"/{lang}/checkout/pay", data={"pay": "card", "card_no": "4242424242424242"})
        assert re.fullmatch(rf"/{lang}/order/Q-20\d\d", done.url.path) and "106.00" in done.text
    staff = kitchen.visitor("mona")
    assert "Q-2048" in staff.get("/en/board").text and kitchen.visitor("faris").get("/en/order/Q-2046").status_code == 404
    staff.post("/en/board/Q-2048")
    assert "can no longer be cancelled" in c.post("/en/order/Q-2048/cancel").text and "was cancelled" in c.post("/en/order/Q-2049/cancel").text

    depot = Site("depot", fixed)
    buyer, boss, store = (depot.visitor(w) for w in ("dario", "ingrid", "wendeline"))
    no = buyer.post("/api/orders", json={"supplier": 3, "due": date.today().isoformat(), "lines": [{"sku": "PK-306", "qty": 10}]}).json()["no"]
    assert boss.post(f"/api/orders/{no}/approve").status_code == 200 and buyer.post(f"/api/orders/{no}/receive", json={"lines": {"PK-306": 1}}).status_code == 403
    assert store.post(f"/api/orders/{no}/receive", json={"lines": {"PK-306": 11}}).status_code == 422 and store.post(f"/api/orders/{no}/receive", json={"lines": {"PK-306": 10}}).status_code == 200
    assert store.get("/api/stock/PK-306").json()["item"]["qty"] == 15 and store.get(f"/api/orders/{no}").json()["order"]["status"] == "Received"
    assert store.get("/api/report").status_code == 403 and depot.visitor().get("/api/stock").status_code == 401
    for i in store.get("/api/stock").json()["items"]:
        assert store.get(f"/api/stock/{i['sku']}").json()["moves"][0]["balance"] == i["qty"]


@pytest.mark.parametrize("lab", LABS)
def test_odd_input_is_no_server_error_when_repaired(lab):
    c = Site(lab, True).visitor()
    odd = ["\x00", "٣", "'\"<x>", "9" * 40, "-1", "%", "²"]
    paths = {"events": ["/events?q={}&page={}", "/events?from={}&to={}", "/events/{}", "/orders/{}"], "jobs": ["/jobs?q={}&page={}", "/jobs?pay={}&town={}", "/jobs/{}", "/companies/{}"],
             "kitchen": ["/en/menu?q={}&section={}", "/ar/dish/{}", "/en/order/{}", "/{}/menu"], "depot": ["/stock/{}", "/orders/{}", "/api/orders/{}"]}[lab]
    from urllib.parse import quote
    for p in paths:
        for o in odd:
            assert c.get(p.replace("{}", quote(o, safe=""))).status_code < 500, (p, o)
