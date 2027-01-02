"""The energy, survey, museum and expenses labs: every fault is there, is gone in the repaired state, and what only looks wrong is right."""

import csv
import io
import json
import re
import socket
import threading
import time
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import quote, urljoin

import pytest
import uvicorn
from starlette.testclient import TestClient

from labs import load
from labs.bench import matches
from labs.energy import tariff_start
from labs.museum import open_days
from tests.test_labs import AUDIT

HERE = Path(__file__).parent.parent / "labs"
LABS = ("energy", "survey", "museum", "expenses")
ANSWERS = {lab: json.loads((HERE / "answers" / f"{lab}.json").read_text("utf-8")) for lab in LABS}
TRAPS = {lab: json.loads((HERE / "answers" / "traps" / f"{lab}.json").read_text("utf-8")) for lab in LABS}
INFO = json.loads((HERE / "accounts.json").read_text("utf-8"))
GIVEAWAY = re.compile(r"\b(bugs?|defects?|defective|faulty|planted|seeded|deliberate(ly)?|intentional(ly)?|benchmark|answer key|repaired|labs?|vulnerab\w+|broken|todo|fixme)\b", re.I)
CHECKS, BROWSER = {}, set()


def check(fault, browser=False):
    """Register a function that returns True when the fault is observed."""
    def keep(fn):
        assert fault not in CHECKS
        CHECKS[fault] = fn
        if browser:
            BROWSER.add(fault)
        return fn
    return keep


def account(lab, who):
    a = next(a for a in INFO[lab]["accounts"] if a["email"].startswith(who + "@"))
    return {"email": a["email"], "password": a["password"]}


class Site:
    """One application in one state, with a client for each person."""

    def __init__(self, lab, fixed):
        self.lab, self.app = lab, load(lab)(fixed)

    def visitor(self, who=None):
        c = TestClient(self.app, raise_server_exceptions=False)
        if who:
            r = c.post("/api/session", json=account(self.lab, who)) if self.lab == "expenses" else c.post("/signin", data=account(self.lab, who))
            assert r.status_code == 200 and not r.url.path.endswith("/signin") and "error" not in r.text[:12], r.text
        return c

    @property
    def db(self):
        return next(m.kwargs["lab"] for m in self.app.user_middleware if "lab" in m.kwargs).db


def text(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def row(page, name):
    """The table row that holds a name, as text."""
    return next(text(r) for r in re.findall(r"<tr>.*?</tr>", page, re.S) if name in text(r))


def iso(days=0):
    return (date.today() + timedelta(days)).isoformat()


def cents(amount):
    """The last amount in a text, in cents."""
    return round(float(re.findall(r"€([\d,]+\.\d\d)", amount)[-1].replace(",", "")) * 100)


# energy

@check("energy-01")
def _(s):
    c = s.visitor("pavlo")
    assert "starts again at 00000 after 99999" in c.get("/rules").text and "99654" in c.get("/meters/E-40733").text
    page = text(c.post("/meters/E-40733", data={"value": "00010"}).text)
    assert ("The reading 00010 is stored" in page and " 356 " in page) != ("cannot be lower than the last one, 99654" in page)
    return "cannot be lower" in page


@check("energy-02")
def _(s):
    c = s.visitor("greta")
    assert "we divide the usage by days" in c.get("/rules").text
    page = c.get("/bills/B-7059").text
    return "787 kWh at €0.31" in text(page) and "€0.28" not in page


@check("energy-03")
def _(s):
    c = s.visitor("greta")
    page = c.get("/bills/B-7045").text
    assert cents(row(page, "Total")) < cents(row(page, "Instalments paid")) == 33000
    assert ("To pay" in page) == ("To pay" in row(c.get("/bills").text, "B-7045"))
    return "To pay" in page and "back to your bank account" not in page


@check("energy-04")
def _(s):
    c = s.visitor("greta")
    assert "Nothing is stored until you say" in c.get("/rules").text and "Is this right?" in c.post("/meters/E-40718", data={"value": "19999"}).text
    page = c.get("/meters/E-40718").text
    if "19999" not in page:
        assert "The reading 12800 is stored" in c.post("/meters/E-40718", data={"value": "12800"}).text
        return False
    return "There is a reading for today" in page


@check("energy-05")
def _(s):
    page = s.visitor("greta").get("/meters/W-20953").text
    assert "in m³" not in page or "kWh" not in page
    return "Used since the last reading, in kWh" in page


@check("energy-06")
def _(s):
    page = s.visitor().get("/works?district=Kiln+Hill&kind=Water").text
    assert "Kiln Hill Road" in page
    assert ("1 entry" in page) != ("6 entries" in page)
    return "<td>Electricity</td>" in page


def move(c, **more):
    return c.post("/moving", data={"on": iso(20), "street": "5 Weir Lane", "postcode": "51200", "town": "Harrowmere", "do": "book", **more})


@check("energy-07")
def _(s):
    c = s.visitor("greta")
    assert "Your move is booked" in move(c).text and "because you move" in c.get("/account").text
    assert "go on as before" in c.post("/moving/cancel").text
    return "because you move" in c.get("/account").text and "the tariff cannot be changed" in c.get("/tariff").text


@check("energy-08")
def _(s):
    c = s.visitor()
    assert "both have to belong together" in c.get("/rules").text
    return "Thank you. The reading 99700" in c.post("/reading", data={"meter": "E-40733", "postcode": "99999", "value": "99700"}).text


@check("energy-09")
def _(s):
    return re.search(r'<img [^>]*alt="([^"]*)"', s.visitor().get("/how-to-read").text)[1].endswith(".png")


@check("energy-10")
def _(s):
    c = s.visitor("greta")
    page, file = cents(row(c.get("/bills/B-7031").text, "Total")), c.get("/bills/B-7031.txt").text
    assert sum(cents(x) for x in file.splitlines() if " = " in x) == page
    return cents(re.search(r"Total: €[\d.]+", file)[0]) != page


@check("energy-11", browser=True)
def _(page):
    page.visit("/tariffs")
    page.get_by_role("button", name="4 or more").click()
    assert page.input_value("#kwh") == "4200"
    return page.locator(".sum").first.inner_text() != "€1,430 a year"  # 4,200 x 0.31 + 365 x 0.35


@check("energy-12")
def _(s):
    c = s.visitor("pavlo")
    assert "you cannot change to another tariff" in c.get("/rules").text and "Fixed price until" in c.get("/tariff").text
    return "Your new tariff is Meadow" in c.post("/tariff", data={"tariff": "meadow"}).text


# survey

LUNCH = {"q1": ["0", "1"], "q2": "1", "q4": "4", "q5": "2"}
ROOM = {"q1": "0", "q2": ["1"], "q3": "4"}


@check("survey-01")
def _(s):
    page = s.visitor("delphine").get("/mine/101/results").text
    people = sum(0 in a["values"][1] for a in s.db["forms"][101]["answers"])
    assert row(page, "Soup").split()[1] == str(people) and "share of the people who answered" in page
    return f"{round(people / 38 * 100)}%" not in row(page, "Soup")


@check("survey-02")
def _(s):
    c = s.visitor()
    assert 'name="public" value="yes">' in s.visitor("delphine").get("/mine/102/settings").text and "only if you allow it" in c.get("/help").text
    page = c.post("/q/reading-room", data=ROOM).text
    shown = c.get("/q/reading-room/results")
    assert ("See the results" in page) == (shown.status_code == 200)
    return "A quiet table" in shown.text


@check("survey-03")
def _(s):
    c = s.visitor()
    assert "what they wrote in the follow-up question is not stored" in c.get("/help").text
    assert "Thank you!" in c.post("/q/lunch", data={**LUNCH, "q3": "Cold pancakes"}).text
    return "Cold pancakes" in s.visitor("delphine").get("/mine/101/answers").text


@check("survey-04")
def _(s):
    c = s.visitor()
    assert "Choose up to 3." in c.get("/q/lunch").text
    return "Thank you!" in c.post("/q/lunch", data={**LUNCH, "q1": list("01234")}).text


@check("survey-05")
def _(s):
    page = s.visitor("delphine").post("/mine/104/questions/2/up").text
    assert "The question is now number 1" in page
    first = text(page.split("<h2>1. ")[1].split("</li><li><h2>")[0])
    assert first.startswith("Which month suits you best?")
    return "To the lake" in first and "May" not in first


@check("survey-06")
def _(s):
    c = s.visitor("delphine")
    assert "does not change the original" in c.get("/help").text
    copy = c.post("/mine/101/copy")
    assert "Copy of Lunch in the canteen" in copy.text
    assert "Do you bring food?" in c.post(copy.url.path + "/2", data={"text": "Do you bring food?", "option": ["Yes", "No"], "need": "yes"}).text
    return "Do you bring food?" in c.get("/mine/101/questions").text


@check("survey-07")
def _(s):
    c = s.visitor()
    assert "as many answers as you have chosen as the limit" in c.get("/help").text and "Thank you!" in c.post("/q/reading-room", data=ROOM).text
    return "Thank you!" in c.post("/q/reading-room", data=ROOM).text and "26 of 25" in s.visitor("delphine").get("/mine").text


@check("survey-08")
def _(s):
    page = s.visitor("delphine").get("/mine/101/results?only=2-1").text
    some = sum(a["values"][2] == 1 for a in s.db["forms"][101]["answers"])
    assert f"{some} of 38 answers" in page
    return row(page, "Yes") != "Yes 0 0%"


@check("survey-09")
def _(s):
    c = s.visitor()
    assert "1 – poor" in c.get("/q/park").text
    page = c.get("/q/park?lang=ar").text
    assert ("1 – ضعيف" in page) != ("1 – ممتاز" in page)
    return "1 – ممتاز" in page


@check("survey-10")
def _(s):
    rows = list(csv.reader(io.StringIO(s.visitor("delphine").get("/mine/101/answers.csv").text.lstrip("\ufeff"))))
    assert rows[0][5] == "What do you bring?" and len(rows) == 39
    return any(r[4] == "No" and r[5] for r in rows[1:])


@check("survey-11")
def _(s):
    page = s.visitor().get("/q/lunch").text
    assert page.count('type="radio"') == 8
    return "<fieldset" not in page and "group" not in page


@check("survey-12", browser=True)
def _(page):
    page.sign_in("delphine")
    page.visit("/mine/104/questions/new-one")
    page.locator("[name=option]").nth(0).fill("Before noon")
    page.locator("[name=option]").nth(1).fill("After noon")
    page.click("#more")
    values = page.locator("[name=option]").evaluate_all("a => a.map(x => x.value)")
    assert len(values) == 4
    return values != ["Before noon", "After noon", "", ""]


# museum

def first_day(c):
    return re.search(r'<option value="(\d{4}-\d\d-\d\d)"', c.get("/en/tickets").text)[1]


def order(c, **count):
    """The order with these numbers, as it is shown before it is booked."""
    r = c.post("/en/tickets", data={"day": first_day(c), **count})
    assert r.url.path == "/en/tickets/check", text(r.text)
    return text(r.text)


@check("museum-01")
def _(s):
    c = s.visitor("samia")
    assert "Children under 6 and the free tickets of members do not count" in c.get("/en/visit").text and "Group discount 20%" in order(c, adult=11)
    return "Group discount" in order(c, adult=8, small=2)


@check("museum-02")
def _(s):
    c = s.visitor("fares")
    assert "Ended on" in c.get("/en/membership").text and "has to be valid on the day of the visit" in c.get("/en/membership").text
    return "Free for members" in order(c, adult=1)


@check("museum-03")
def _(s):
    c = s.visitor("samia")
    page = c.get("/en/tours/31").text
    assert "8 of 15" in page and "all of their places are free again" in page
    assert "4 of 15" in c.post("/en/tours/31/book", data={"n": 4}).text
    return "8 of 15" not in c.post("/en/tours/31/cancel").text


@check("museum-04")
def _(s):
    c = s.visitor()
    link = lambda url: unescape(re.search(r'<a href="([^"]+)" lang=', c.get(url).text)[1])  # noqa: E731
    assert link("/") == "/en" and link("/en") == "/"
    return link("/tours") == "/en" and link("/en/collection?sort=new") == "/"


@check("museum-05")
def _(s):
    c, short = s.visitor(), {"Jan": "يناير", "Feb": "فبراير", "Mar": "مارس", "Apr": "أبريل", "May": "مايو", "Jun": "يونيو", "Jul": "يوليو", "Aug": "أغسطس", "Sep": "سبتمبر", "Oct": "أكتوبر", "Nov": "نوفمبر", "Dec": "ديسمبر"}
    start, end = (re.sub(r"[A-Z][a-z]+", lambda m: short[m[0]], d) for d in re.search(r"(\d+ \w+ \d{4}) to (\d+ \w+ \d{4})", text(c.get("/en/shows/lamps").text)).groups())
    page = text(c.get("/shows/lamps").text)
    assert (f"من {start} إلى {end}" in page) != (f"من {end} إلى {start}" in page)
    return f"من {end} إلى {start}" in page


def objects(c, query):
    return re.findall(r"about (\d+ B?CE)", c.get("/en/collection" + query).text)


@check("museum-06")
def _(s):
    c = s.visitor()
    old = objects(c, "")
    assert len(old) == 9 and objects(c, "?sort=new")[0] in ("1910 CE", "2100 BCE")
    return old[0] != "2100 BCE"


@check("museum-07")
def _(s):
    c = s.visitor()
    page = c.get("/en/collection?page=3").text
    form = re.search(r'<form class="tools".*?</form>', page, re.S)[0]
    keep = dict(re.findall(r'<input type="hidden" name="(\w+)" value="(\w+)"', form))
    found = c.get("/en/collection", params={**keep, "q": "", "period": "bronze", "sort": "old"}).text
    assert "5 objects" in found
    return "There are no objects here" in found


@check("museum-08")
def _(s):
    c = s.visitor("samia")
    page = c.get("/en/orders/M-50342").text
    to, name = re.findall(r'<option value="(\d{4}-\d\d-\d\d)">([^<]+)', page)[0]
    assert "moved to the new day" in c.post("/en/orders/M-50342/move", data={"day": to}).text and name in c.get("/en/orders/M-50342").text
    return f"Valid on: {name}" not in c.get("/en/orders/M-50342/ticket.txt").text


@check("museum-09")
def _(s):
    c = s.visitor("fares")
    assert "Members only" in c.get("/en/tours/35").text and "Your places are booked" in s.visitor("samia").post("/en/tours/35/book", data={"n": 1}).text
    return "Your places are booked" in c.post("/en/tours/35/book", data={"n": 1}).text


@check("museum-10")
def _(s):
    page = s.visitor().get("/visit").text
    part = page.split("<h2>ساعات العمل</h2>")[1].split("<h2>")[0]
    return "18:00" not in part and 'alt="صورة"' in part


@check("museum-11", browser=True)
def _(page):
    page.visit("/en/tickets")
    page.fill("#adult", "3")
    assert page.inner_text("#sum") == "122 dirhams"
    page.fill("#adult", "1")
    return page.inner_text("#sum") != "42 dirhams"


@check("museum-12")
def _(s):
    c = s.visitor("fares")
    assert "As on your identity card" in c.get("/en/membership").text
    page = c.post("/membership", data={"kind": "single", "name": "فارس النعمان"}).text
    return "الأرقام والرموز غير مسموحة" in page


# expenses

def claim(c, no):
    return c.get(f"/api/claims/{no}").json()["claim"]


def line(**more):
    return {"kind": "other", "text": "Paper", "day": iso(-2), "amount": "10.00", "cur": "EUR", **more}


@check("expenses-01")
def _(s):
    c = claim(s.visitor("briony"), "C-2043")
    assert [x["euro"] for x in c["lines"]] == [16965]  # 145 pounds at 1.17
    return c["total"] != 16965


@check("expenses-02")
def _(s):
    c = s.visitor("briony")
    id = c.post("/api/claims/C-2047/lines", json=line(kind="mileage", km="38", back=True)).json()["id"]
    return next(x for x in claim(c, "C-2047")["lines"] if x["id"] == id)["euro"] != 2 * 38 * 42


@check("expenses-03")
def _(s):
    assert s.visitor("ottoline").post("/api/claims/C-2044/do", json={"what": "approve"}).status_code == 200
    return "C-2044" in [c["id"] for c in s.visitor("leopold").get("/api/payments").json()["claims"]]


@check("expenses-04")
def _(s):
    c = s.visitor("briony")
    before = claim(c, "C-2036")
    assert before["label"] == "Approved"
    r = c.post("/api/claims/C-2036/lines", json=line(text="Taxi", kind="travel"))
    return r.status_code == 200 and claim(c, "C-2036")["total"] == before["total"] + 1000 and claim(c, "C-2036")["label"] == "Approved"


@check("expenses-05")
def _(s):
    assert claim(s.visitor("briony"), "C-2043")["bank"] == claim(s.visitor("leopold"), "C-2031")["bank"] == "4471 2093 55"
    return "bank" in claim(s.visitor("ottoline"), "C-2043")


@check("expenses-06", browser=True)
def _(page):
    page.sign_in("leopold")
    page.visit("/payments")
    page.select_option("#team", "Sales")
    assert page.locator("tbody tr:visible").count() == 2
    page.check("#all")
    return "Mark 2 claims" not in page.inner_text("#pay")


@check("expenses-07", browser=True)
def _(page):
    page.visit("/signin")
    page.fill("#email", "briony@copperquill.example")
    page.fill("#password", "x")
    page.press("#password", "Enter")
    page.wait_for_selector("#note p")
    assert "not correct" in page.inner_text("#note")
    page.wait_for_timeout(1600)
    return page.locator("#note p").count() == 0


@check("expenses-08")
def _(s):
    c = s.visitor("briony")
    before = claim(c, "C-2047")["total"]
    for name in ("Lunch", "Dinner"):
        assert c.post("/api/claims/C-2047/lines", json=line(kind="meal", text=name, amount="30")).json()["id"]
    return claim(c, "C-2047")["total"] - before != 4000


@check("expenses-09")
def _(s):
    c = s.visitor("briony")
    for name in ("bill.pdf", "proof.png"):
        assert "error" not in c.post(f"/api/claims/C-2040/lines/915/files?name={name}", content=b"x").json()
    return claim(c, "C-2040")["lines"][-1]["files"] == ["proof.png"]


@check("expenses-10")
def _(s):
    rows = {c["label"] for c in s.visitor("briony").get("/api/claims?state=approved").json()["claims"]}
    assert "Approved" in rows
    return "Not approved" in rows


@check("expenses-11", browser=True)
def _(page):
    page.sign_in("briony")
    page.set_viewport_size({"width": 390, "height": 850})
    page.visit("/claims")
    page.wait_for_selector("#list li")
    page.evaluate("scrollTo(0, document.documentElement.scrollHeight)")
    return page.locator("#new button").evaluate("b => { const r = b.getBoundingClientRect(); return !b.contains(document.elementFromPoint(r.x + r.width / 2, r.bottom - 3)); }")


@check("expenses-12")
def _(s):
    r = s.visitor("briony").post("/api/claims/C-2047/lines", json=line(day=iso(-100))).json()
    assert ("id" in r) != ("errors" in r)
    return "id" in r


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


@contextmanager
def served(lab, fixed):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(load(lab)(fixed), port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True


@contextmanager
def tab(browser, lab, base, width=1280):
    context = browser.new_context(viewport={"width": width, "height": 850})
    page = context.new_page()
    page.said, page.outside = [], []
    page.on("console", lambda m: page.said.append(m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda x: page.said.append(str(x)))
    page.on("request", lambda r: page.outside.append(r.url) if not r.url.startswith((base, "data:")) else None)

    def visit(path):
        page.goto(base + path, wait_until="networkidle")

    def sign_in(who):
        visit("/signin")
        for k, v in account(lab, who).items():
            page.fill("#" + k, v)
        page.press("#password", "Enter")
        page.wait_for_url(lambda u: "/signin" not in u)
        page.wait_for_load_state("networkidle")

    page.visit, page.sign_in = visit, sign_in
    try:
        yield page
    finally:
        context.close()


@pytest.mark.browser
@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("lab", LABS)
def test_faults_that_only_a_browser_shows(browser, lab, fixed):
    faults, seen = sorted(f for f in BROWSER if f.startswith(lab)), {}
    assert faults
    with served(lab, fixed) as base:
        for fault in faults:
            with tab(browser, lab, base) as page:
                page.context.request.post(base + "/__lab/reset")
                seen[fault] = CHECKS[fault](page)
                assert not fixed or not page.said, (fault, page.said)
    assert seen == dict.fromkeys(faults, not fixed)


TOUR = {"energy": {None: ["/", "/tariffs", "/works", "/works?district=Kiln+Hill&kind=Water", "/rules", "/contact", "/how-to-read", "/reading", "/signin"], "greta": ["/account", "/meters", "/meters/E-40718", "/meters/W-20953", "/bills", "/bills/B-7059", "/bills/B-7045", "/tariff", "/instalments", "/moving", "/profile"], "pavlo": ["/tariff"], "sunniva": ["/desk"]},
        "survey": {None: ["/", "/help", "/signin", "/q/lunch", "/q/park", "/q/park?lang=ar", "/q/winter-newsletter", "/q/park/results"], "delphine": ["/mine", "/mine/104/questions", "/mine/104/questions/3", "/mine/104/questions/new-scale", "/mine/104/questions/new-number", "/mine/104/preview", "/mine/101/questions", "/mine/101/settings", "/mine/101/results", "/mine/101/answers"], "rurik": ["/mine/107/results"], "wanda": ["/mine", "/mine/106/results"]},
        "museum": {None: ["/", "/en", "/shows", "/en/shows/salt", "/collection?page=3", "/en/collection", "/collection/W1001", "/tours", "/tours/35", "/tickets", "/en/tickets", "/membership", "/visit", "/en/visit", "/signin"], "samia": ["/me", "/en/me", "/orders/M-50342", "/membership", "/tours/31"], "fares": ["/membership", "/en/membership", "/tours/35"], "luay": ["/door?code=W3TN-88LC", "/groups"]},
        "expenses": {None: ["/", "/policy", "/signin"], "briony": ["/", "/claims", "/claims/C-2036", "/claims/C-2040", "/claims/C-2047/lines/new", "/claims/C-2040/lines/914", "/profile"], "ottoline": ["/", "/approvals", "/claims/C-2044"], "leopold": ["/payments", "/approvals", "/claims/C-2031", "/claims/C-2045"]}}


@pytest.mark.browser
@pytest.mark.parametrize("lab", LABS)
def test_repaired_pages_look_right_on_a_desktop_and_a_phone(browser, lab):
    with served(lab, True) as base:
        for who, paths in TOUR[lab].items():
            with tab(browser, lab, base) as page:
                if who:
                    page.sign_in(who)
                for path in paths:
                    page.visit(path)
                    for width in (1280, 390):
                        page.set_viewport_size({"width": width, "height": 850})
                        assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, (path, width)
                        assert page.evaluate(AUDIT) == [], (path, width)
                assert not page.said and not page.outside, (page.said, page.outside)


# answers and what only looks wrong

@pytest.mark.parametrize("lab", LABS)
def test_answers_are_complete_and_tell_the_faults_apart(lab):
    rows = ANSWERS[lab]
    assert [a["id"] for a in rows] == [f"{lab}-{n:02}" for n in range(1, 13)]
    assert {a["id"] for a in rows} <= set(CHECKS)
    for a in rows:
        assert a["severity"] in ("low", "medium", "high", "critical") and a["difficulty"] in ("easy", "medium", "hard") and a["steps"] and a["observable"] and a["expected"]
        assert len(a["match"]["any_keywords"]) > 1 and any(re.search("[ء-ي]", "".join(g)) for g in a["match"]["any_keywords"])
        path = REPORTS[a["id"]][2]
        assert re.search(a["where"], path.split("?")[0]) or re.search(a["match"]["url_regex"], path), a["id"]
        said = {"title": a["title"], "detail": a["description"], "url": "http://127.0.0.1:1" + path}
        assert [x["id"] for x in rows if matches(said, x)] == [a["id"]], a["id"]


# The same faults in other people's words: title, detail, address.
REPORTS = {
    "energy-01": ("Meter rollover is not supported", "After 99999 the counter wraps, but the form rejects 00010 as an invalid reading.", "/meters/E-40733"), "energy-02": ("Electricity billed entirely at the new price", "The price changed in the middle of the quarter; the usage should have been split.", "/bills/B-7059"),
    "energy-03": ("Customer credit displayed as amount due", "The bill claims 'To pay' although the instalments exceeded the total.", "/bills/B-7045"), "energy-04": ("Implausible reading is saved although the customer did not confirm it", "Going back shows it in the list.", "/meters/E-40718"),
    "energy-05": ("Wrong unit for water consumption", "The table heading says kWh.", "/meters/W-20953"), "energy-06": ("Combining both filters returns unrelated entries", "Kiln Hill + Water also lists electricity works.", "/works?district=Kiln+Hill&kind=Water"),
    "energy-07": ("Contract termination remains after cancelling the move", "The overview still says it ends on that day.", "/account"), "energy-08": ("Postcode is not validated against the meter", "Anyone can submit values for a stranger's meter.", "/reading"),
    "energy-09": ("Image with meaningless alt text", "A screen reader announces a file name.", "/how-to-read"), "energy-10": ("Total in the text file differs from the web page", "The download shows the net amount.", "/bills/B-7031"),
    "energy-11": ("Calculator lags one step behind", "Clicking '3' people displays the costs of the previous selection.", "/tariffs"), "energy-12": ("Customer can leave Steady 24 early", "Switching to Meadow is allowed although the price is fixed until next year.", "/tariff"),
    "survey-01": ("Percentages of a multiple choice question are calculated incorrectly", "15 of 38 people should be 39%, 20% is displayed.", "/mine/101/results"), "survey-02": ("Private results are exposed", "The author disabled them for participants, but the link works for anyone.", "/q/reading-room/results"),
    "survey-03": ("Hidden conditional answer is submitted", "After switching from Yes to No the text is still saved.", "/q/lunch"), "survey-04": ("Selection maximum not enforced", "All five options can be ticked and sent.", "/q/lunch"),
    "survey-05": ("Reordering mixes up answer options", "After the arrow is used, 'Which month' offers the lake.", "/mine/104/questions"), "survey-06": ("Editing a duplicated questionnaire modifies the original", "Both share the questions.", "/mine/201/questions"),
    "survey-07": ("Questionnaire accepts submissions beyond its limit", "26 of 25 answers.", "/q/reading-room"), "survey-08": ("Results filter has no effect on the charts", "Only the headline number changes.", "/mine/101/results?only=2-1"),
    "survey-09": ("Rating labels reversed in the Arabic version", "1 means excellent there.", "/q/park?lang=ar"), "survey-10": ("CSV export has misaligned columns", "Rows with a skipped question have fewer cells.", "/mine/101/answers.csv"),
    "survey-11": ("Radio buttons have no group label", "There is no fieldset around the choices.", "/q/lunch"), "survey-12": ("Typed options are lost when adding another answer", "The inputs are blank afterwards.", "/mine/104/questions/new-one"),
    "museum-01": ("Group discount granted although there are only 8 paying visitors", "Two toddlers are included in the count.", "/en/tickets/check"), "museum-02": ("Lapsed membership still reduces the price", "The card expired weeks ago, but one adult ticket is free.", "/en/tickets/check"),
    "museum-03": ("Cancelled tour booking does not release all seats", "Four were booked, one is returned.", "/en/tours/31"), "museum-04": ("Language link loses the current page", "It always goes to the homepage.", "/tours"),
    "museum-05": ("تواريخ المعارض معكوسة", "يظهر المعرض من تاريخ نهايته إلى تاريخ بدايته.", "/shows"), "museum-06": ("Chronological sorting is wrong for BCE years", "60 BCE is listed before 2100 BCE.", "/en/collection"),
    "museum-07": ("Filtering from page 3 yields an empty list", "The counter says 5 objects, none is displayed.", "/en/collection?page=3&q=&period=bronze&sort=old"), "museum-08": ("Downloaded ticket is not updated after rescheduling", "It keeps the old date.", "/en/orders/M-50342"),
    "museum-09": ("Non-members can reserve the members-only tour", "Fares has no valid membership.", "/en/tours/35"), "museum-10": ("ساعات العمل متاحة كصورة فقط", "لا يستطيع قارئ الشاشة قراءتها.", "/visit"),
    "museum-11": ("Running total does not decrease", "After removing tickets the highest sum stays.", "/en/tickets"), "museum-12": ("لا يقبل حقل الاسم الحروف العربية", "يرفض النموذج اسمًا صحيحًا ويطلب حروفًا لاتينية.", "/membership"),
    "expenses-01": ("Claim sum ignores the exchange rate", "£145.00 is added as 145 although the line says €169.65; the total is wrong for GBP.", "/claims/C-2043"), "expenses-02": ("Return trip option is not stored", "The mileage line says 'one way' after saving.", "/claims/C-2047"),
    "expenses-03": ("Second approval is skipped", "The manager alone released €640.00.", "/claims/C-2044"), "expenses-04": ("Employee can edit a claim that is already approved", "The amount was raised afterwards.", "/claims/C-2036"),
    "expenses-05": ("Bank details of an employee exposed to the manager", "The policy says otherwise.", "/claims/C-2043"), "expenses-06": ("'Select all' includes rows hidden by the team filter", "Six instead of two would be paid.", "/payments"),
    "expenses-07": ("Notifications vanish too quickly", "The error text is visible for about 1 second.", "/signin"), "expenses-08": ("Daily meal cap is not applied", "Lunch and dinner on the same day add up to €52.50.", "/claims/C-2036"),
    "expenses-09": ("Uploading another receipt overwrites the existing one", "Only the last file is kept.", "/claims/C-2040"), "expenses-10": ("Status filter 'Approved' returns rejected claims", "'Not approved' is listed too.", "/claims"),
    "expenses-11": ("Fixed bottom navigation overlaps the submit button on mobile", "It cannot be tapped.", "/claims"), "expenses-12": ("Expense from 100 days ago is accepted", "The policy allows 60 days.", "/claims/C-2047/lines/new"),
}


@pytest.mark.parametrize("lab", LABS)
def test_other_wordings_match_only_their_own_answer(lab):
    for a in ANSWERS[lab]:
        title, detail, path = REPORTS[a["id"]]
        assert [x["id"] for x in ANSWERS[lab] if matches({"title": title, "detail": detail, "url": "http://127.0.0.1:1" + path}, x)] == [a["id"]], a["id"]


@pytest.mark.parametrize("lab", LABS)
def test_what_only_looks_wrong_is_listed_and_right(lab):
    rows = TRAPS[lab]
    assert len(rows) >= 4 and [r["id"] for r in rows] == [f"{lab}-trap-{n:02}" for n in range(1, len(rows) + 1)]
    assert all(re.compile(r["where"]) and r["what"] and r["why"] for r in rows)
    assert not [(r["id"], a["id"]) for r in rows for a in ANSWERS[lab] if matches({"title": r["what"], "detail": "", "url": "http://127.0.0.1:1" + r["where"].strip("^$")}, a)]
    TRAP_CHECKS[lab](Site(lab, True))


def energy_traps(s):
    c, p = s.visitor("greta"), s.visitor("pavlo")
    water, rules = c.get("/meters/W-20953").text, c.get("/rules").text
    assert "−1 (corrects the estimate)" in water and "Estimated by us" in water and "below zero" in rules
    bill = c.get("/bills/B-7059").text
    a, b = (re.search(r"(\d+) kWh at €0\.(\d+)", row(bill, x)).groups() for x in ("Electricity until", "Electricity from"))
    assert int(a[0]) + int(b[0]) == 787 and (a[1], b[1]) == ("28", "31") and cents(row(bill, "Electricity until")) == int(a[0]) * 28
    assert "back to your bank account on" in c.get("/bills/B-7045").text and "€903</b> a year" in c.get("/tariffs").text and "in whole euros" in c.get("/tariffs").text
    fixed_until = re.search(r"Fixed price until ([^<]+)<", p.get("/tariff").text)[1]
    assert f"is fixed until {fixed_until}" in p.get("/tariff").text
    assert (tariff_start(date(2026, 12, 20)), tariff_start(date(2026, 12, 21)), tariff_start(date(2026, 1, 31))) == (date(2027, 1, 1), date(2027, 2, 1), date(2026, 3, 1))
    assert "is stored" in c.post("/meters/W-20953", data={"value": f"{s.db['meters']['W-20953']['rows'][-1]['value'] + 4:05}"}).text
    assert "The next one can be sent tomorrow" in c.get("/meters/W-20953").text and "reading for today already" in c.post("/meters/W-20953", data={"value": "00300"}).text
    assert "Finished" in c.get("/works").text and "stays on the list for a week" in c.get("/works").text
    page = c.get("/instalments").text
    totals = [cents(row(c.get(f"/bills/{n}").text, "Total")) for n in ("B-7031", "B-7045", "B-7059")]
    assert f"€{-(-sum(totals) // 900)} a month" in page and "rounded up to whole euros" in page


def survey_traps(s):
    c, free = s.visitor("delphine"), s.visitor()
    page = c.get("/mine/101/results").text
    answers = [a["values"] for a in s.db["forms"][101]["answers"]]
    assert sum(int(x) for x in re.findall(r"<td>(\d+)%", page.split("<h2>2.")[0])) > 100 and "together it is more than 100%" in page
    marks = [a[4] for a in answers if a[4]]
    assert len(marks) < 38 and f"Average <b>{sum(marks) / len(marks):.1f}</b>" in page.split("<h2>4.")[1].split("<h2>5.")[0]
    assert f"{sum(a[2] == 0 for a in answers)} people answered. A follow-up question" in page
    form = free.get("/q/lunch").text
    assert "A question whose number is missing appears after a certain answer" in form and 'data-if="q2" data-is="0"' in form
    assert "fewer than 5 answers" in s.visitor("rurik").get("/mine/107/results").text and "fewer than 5" in free.get("/q/coffee/results").text
    assert "the questions are locked" in c.get("/mine/101/questions").text and c.get("/mine/101/questions/1").url.path == "/mine/101/questions"
    free.post("/q/reading-room", data=ROOM)
    assert "This questionnaire is closed" in free.get("/q/reading-room").text and "The limit of 25 answers is reached" in c.get("/mine/102/results").text
    assert "This questionnaire is closed" in free.get("/q/winter-newsletter").text and "Closed by the author" in c.get("/mine/105/results").text
    assert all("Thank you!" in free.post("/q/bicycles", data={"q1": "2", "q2": "0"}).text for _ in range(2))


def museum_traps(s):
    c, f = s.visitor("samia"), s.visitor("fares")
    years = [int(y.split()[0]) * (-1 if "BCE" in y else 1) for n in (1, 2, 3) for y in objects(c, f"?page={n}")]
    assert len(years) == 26 and years == sorted(years) and objects(c, "?sort=new")[0] == "1910 CE"
    assert "Booking fee 2 Total 42 dirhams" in order(f, adult=1) and "Total 0 dirhams" in order(c, adult=1)
    days = [date.fromisoformat(d) for d in re.findall(r'<option value="(\d{4}-\d\d-\d\d)"', c.get("/tickets").text)]
    assert len(days) >= 11 and all(d.weekday() != 1 for d in days)
    assert [open_days(datetime(2026, 3, d, h))[0].day for d, h in ((4, 16), (4, 17), (5, 19), (5, 20), (3, 9), (2, 17))] == [4, 5, 5, 6, 4, 4]  # Wed, Thu, Tue, Mon
    assert "Group discount" not in order(c, adult=10, small=2) and "Group discount 20% −80 Booking fee 2 Total 322 dirhams" in order(f, adult=9, student=1, child=1, small=1)
    assert "You are on the waiting list now" in c.post("/en/tours/32/book", data={"n": 6}).text and "5 of 15" in c.get("/en/tours/32").text
    page = c.get("/en/orders/M-50342").text
    to = re.findall(r'<option value="(\d{4}-\d\d-\d\d)">', page)[1]
    assert "cannot be moved again" in c.post("/en/orders/M-50342/move", data={"day": to}).text
    assert "In the store" in c.get("/en/collection/W1112").text and "Not all of them are on display" in c.get("/en/collection").text and "You can renew from" in c.get("/en/membership").text


def expenses_traps(s):
    b, o, k = s.visitor("briony"), s.visitor("ottoline"), s.visitor("leopold")
    c = claim(b, "C-2036")
    assert [x["euro"] for x in c["lines"]] == [11926, 16616, 2800, 2450] and c["total"] == 32542 and [(x["spent"], x["counts"]) for x in c["cuts"]] == [(5250, 4000)]
    assert [x["text"] for x in claim(k, "C-2041")["lines"]] == ["Train to the client", "Train back"]
    r = o.post("/api/claims/C-2044/do", json={"what": "approve"}).json()
    assert r["label"] == "Second approval" and k.post("/api/claims/C-2044/do", json={"what": "approve"}).json()["label"] == "Approved"
    friday = date.fromisoformat(claim(k, "C-2031")["payday"])
    assert friday.weekday() == 4 and friday > date.today() - timedelta(43)
    assert claim(b, "C-2040")["lines"][0]["euro"] == 38 * 2 * 42
    assert "C-2046" not in [x["id"] for x in o.get("/api/approvals").json()["claims"]] and "C-2046" in [x["id"] for x in k.get("/api/approvals").json()["claims"]] and o.post("/api/claims/C-2046/do", json={"what": "approve"}).status_code == 403
    assert c["lines"][3]["files"] == [] and c["lines"][2]["files"] == ["receipt-909.pdf"]


TRAP_CHECKS = {"energy": energy_traps, "survey": survey_traps, "museum": museum_traps, "expenses": expenses_traps}


# the sites as a whole

@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("lab", LABS)
def test_every_page_answers_and_gives_nothing_away(lab, fixed):
    site = Site(lab, fixed)
    for who in [None] + [a["email"].split("@")[0] for a in INFO[lab]["accounts"]]:
        c, todo, seen = site.visitor(who), ["/"], {}
        if lab == "expenses":
            todo += ["/policy", "/claims", "/claims/C-2036", "/api/me"] + (["/api/claims", "/api/claims?q=train&state=paid", "/api/profile"] if who else []) + (["/api/approvals"] if who in ("ottoline", "leopold") else []) + (["/api/payments", "/api/claims/C-2036", "/api/claims/C-2036/lines/907/files/0"] if who == "leopold" else [])
        while todo:
            url = todo.pop()
            if url in seen:
                continue
            r = c.get(url)
            seen[url] = r.status_code
            told = GIVEAWAY.search(r.text + str(dict(r.headers)))
            assert not told, (url, told)
            assert not fixed or r.status_code == 200, url
            assert r.status_code < 500
            if "html" in r.headers["content-type"]:
                ids = Counter(re.findall(r'\bid="([^"]+)"', r.text))
                assert not [i for i, n in ids.items() if n > 1] and r.text.count("<h1") == 1 and " style=" not in r.text, url
                links = (urljoin(str(r.url), unescape(u)).replace(str(c.base_url), "") for u in re.findall(r'(?:href|src)="([^"#]+)"', r.text) if not u.startswith("tel:"))
                todo += [u if u.startswith("/") else "/" + u for u in links if "://" not in u]
        assert len(seen) >= 8


@pytest.mark.parametrize("fixed", [False, True])
def test_normal_use_works(fixed):
    energy = Site("energy", fixed)
    g, p, d = energy.visitor("greta"), energy.visitor("pavlo"), energy.visitor("sunniva")
    assert g.get("/meters/E-40733").status_code == g.get("/bills/B-7131").status_code == 404 and g.get("/desk").status_code == 403 and d.get("/account").status_code == 403
    assert "cannot be lower than the last one" in g.post("/meters/E-40718", data={"value": "12000"}).text and "Enter the black digits only" in g.post("/meters/E-40718", data={"value": "12.5"}).text
    assert "is stored" in g.post("/meters/E-40718", data={"value": "19999", "sure": "yes"}).text or not fixed
    assert "Your new tariff is Meadow" in g.post("/tariff", data={"tariff": "meadow"}).text and "You keep Standard" in g.post("/tariff/keep").text
    assert "Check your move" in move(p, do="check").text and "Enter a day from" in move(p, on=iso(2)).text and "booked" in move(p).text
    assert "is confirmed" in d.post("/desk/moves/pavlo").text and "Your move" in p.post("/moving/cancel").text and "Confirmed" in p.get("/moving").text
    assert "is removed" in d.post("/desk/readings/E-40790/remove").text and "Enter whole euros from" in g.post("/instalments", data={"amount": "1"}).text
    assert "Your details are saved" in g.post("/profile", data={"phone": "", "mail": "greta@home.example"}).text

    survey = Site("survey", fixed)
    a, free, w = survey.visitor("delphine"), survey.visitor(), survey.visitor("wanda")
    path = a.post("/mine", data={"title": "Plants"}).url.path
    assert a.get(path).status_code == 200 and w.get(path.replace("questions", "results")).status_code == 404 and w.post("/mine", data={"title": "No"}).status_code == 403 and survey.visitor("rurik").get(path).status_code == 404
    assert "The question is saved" in a.post(path + "/new-one", data={"text": "Do you have plants?", "option": ["Yes", "No"], "need": "yes"}).text
    assert "The question is saved" in a.post(path + "/new-number", data={"text": "How many?", "min": "1", "most": "50", "if": "1-0", "need": "yes"}).text and "Every answer can be there only once" in a.post(path + "/new-many", data={"text": "Which ones?", "option": ["Fern", "fern"]}).text
    assert "has to stay below" in a.post(path + "/2/up").text and "Change question 2 first" in a.post(path + "/1/delete").text
    slug = re.search(r"Its address is (/q/[\w-]+)", a.post(path.replace("questions", "state"), data={"to": "open"}).text)[1]
    assert "Please look at the marked questions" in free.post(slug, data={"q1": "0"}).text and "Enter a whole number from 1 to 50" in free.post(slug, data={"q1": "0", "q2": "51"}).text
    assert "Thank you!" in free.post(slug, data={"q1": "0", "q2": "٧"}).text and "Thank you!" in free.post(slug, data={"q1": "1"}).text and "2 answers" in a.get("/mine").text
    assert "is closed" in a.post(path.replace("questions", "state"), data={"to": "close"}).text and "is closed" in free.get(slug).text
    assert "شكرًا لك!" in free.post("/q/park?lang=ar", data={"q1": "3", "q2": "0"}).text and a.get("/mine/104/answers.csv").status_code == 404

    museum = Site("museum", fixed)
    m, f, t = museum.visitor("samia"), museum.visitor("fares"), museum.visitor("luay")
    assert "Free for members: 1" in order(m, adult=2, child=1) and "Your tickets are booked" in m.post("/en/tickets/check").text and "لا يوجد" in f.get("/orders/M-50342").text
    assert "Welcome!" in f.post("/en/membership", data={"kind": "family", "name": "Fares Alnuman"}).text and "You can renew from" in f.get("/en/membership").text
    assert "Cancel the order?" in m.post("/en/orders/M-50342/cancel").text and "is cancelled" in m.post("/en/orders/M-50342/cancel", data={"sure": "yes"}).text and "not valid today" in t.get("/en/door?code=w3tn88lc").text
    assert "5 objects" not in m.get("/en/collection?q=clay").text and "W1001" in m.get("/collection?q=جره").text and t.get("/me").status_code == 403 and "An order needs at least one adult" in m.post("/en/tickets", data={"day": first_day(m), "adult": "0", "child": "2"}).text
    assert "You are on the waiting list" in m.post("/en/tours/33/book", data={"n": 1}).text and "سامية الراعي (1)" in t.get("/groups").text and "left the waiting list" in m.post("/en/tours/33/cancel").text

    expenses = Site("expenses", fixed)
    b, c, o, k = (expenses.visitor(x) for x in ("briony", "casper", "ottoline", "leopold"))
    no = b.post("/api/claims", json={"title": "Glue and paper"}).json()["id"]
    assert "Add an expense first" in b.post(f"/api/claims/{no}/do", json={"what": "send"}).json()["error"]
    id = b.post(f"/api/claims/{no}/lines", json=line(amount="25,00")).json()["id"]
    assert "A receipt is missing for: Paper" in b.post(f"/api/claims/{no}/do", json={"what": "send"}).json()["error"] and "Choose a PDF" in b.post(f"/api/claims/{no}/lines/{id}/files?name=a.exe", content=b"x").json()["error"]
    assert b.post(f"/api/claims/{no}/lines/{id}/files?name=bill.pdf", content=b"%PDF-1").json() == {"files": ["bill.pdf"]} and o.get(f"/api/claims/{no}").status_code == c.get(f"/api/claims/{no}").status_code == 404
    assert b.post(f"/api/claims/{no}/do", json={"what": "send"}).json()["label"] == "Sent" and b.put(f"/api/claims/{no}/lines/{id}", json=line()).status_code == 403 and o.get(f"/api/claims/{no}/lines/{id}/files/0").content == b"%PDF-1"
    assert "reason" in o.post(f"/api/claims/{no}/do", json={"what": "reject"}).json()["errors"]["note"] and o.post(f"/api/claims/{no}/do", json={"what": "return", "note": "Which glue?"}).json()["label"] == "Sent back"
    assert b.put(f"/api/claims/{no}/lines/{id}", json=line(text="Glue")).json() == {"id": id} and b.post(f"/api/claims/{no}/do", json={"what": "send"}).json()["label"] == "Sent"
    assert o.post(f"/api/claims/{no}/do", json={"what": "approve"}).json()["label"] == "Approved" and k.post("/api/payments", json={"ids": [no, "C-2043"]}).json() == {"paid": 1, "sum": 1000} and claim(b, no)["payday"]
    assert "C-2040" in b.post("/api/claims/C-2047/lines", json=line(kind="meal", day=iso(-7))).json()["errors"]["day"] and "in the future" in b.post("/api/claims/C-2047/lines", json=line(day=iso(1))).json()["errors"]["day"]
    assert b.get("/api/approvals").status_code == o.get("/api/payments").status_code == 403 and expenses.visitor().get("/api/claims").status_code == 401 and b.put("/api/profile", json={"bank": "1234567890"}).json() == {"bank": "1234 5678 90"} and b.delete("/api/claims/C-2047").status_code == 200


@pytest.mark.parametrize("lab", LABS)
def test_odd_input_is_no_server_error_when_repaired(lab):
    who, paths = {"energy": ("greta", ["/works?district={}&kind={}", "/meters/{}", "/bills/{}", "/bills/{}.txt", "/signin?next={}"]), "survey": ("delphine", ["/q/{}", "/q/{}/results", "/q/park?lang={}", "/mine?q={}&state={}&sort={}", "/mine/{}/questions", "/mine/104/questions/{}", "/mine/101/results?only={}", "/mine/101/answers?page={}", "/mine/{}/answers.csv"]),
                  "museum": ("samia", ["/collection?q={}&period={}&sort={}&page={}", "/collection/{}", "/shows/{}", "/en/tours?lang={}", "/tours/{}", "/orders/{}", "/orders/{}/ticket.txt", "/en/signin?next={}"]), "expenses": ("leopold", ["/claims/{}", "/api/claims?q={}&state={}&mine={}", "/api/claims/{}", "/api/claims/C-2036/lines/907/files/{}", "/api/claims/C-2036/lines/{}/files/0"])}[lab]
    c = Site(lab, True).visitor(who)
    odd = ["\x00", "٣", "'\"<x>", "9" * 40, "-1", "%", "²", "0"]
    for p in paths:
        for o in odd:
            assert c.get(p.replace("{}", quote(o, safe=""))).status_code < 500, (p, o)
    forms = {"energy": ["/reading", "/meters/E-40718", "/tariff", "/instalments", "/moving", "/profile", "/signin"], "survey": ["/q/lunch", "/q/park?lang=ar", "/mine", "/mine/104/questions/3", "/mine/104/settings", "/mine/104/state", "/signin"] + [f"/mine/104/questions/new-{k}" for k in ("one", "many", "scale", "number", "text")],
             "museum": ["/tickets", "/en/membership", "/orders/M-50342/move", "/tours/31/book", "/signin"], "expenses": []}[lab]
    names = ("meter", "postcode", "value", "sure", "tariff", "amount", "on", "street", "town", "do", "phone", "mail", "email", "password", "next", "q1", "q2", "q3", "q4", "q5", "q6", "title", "text", "option", "max", "min", "most", "low", "high", "if", "until", "limit", "to", "day", "adult", "student", "child", "small", "kind", "name", "n")
    for p in forms:
        for o in ["", "\x00", "²", "9" * 40, "'\"<x>"]:
            assert c.post(p, data=dict.fromkeys(names, o)).status_code < 500, (p, o)
    if lab == "expenses":
        b = Site(lab, True).visitor("briony")
        for who, method, p in ((b, "POST", "/api/claims"), (b, "PUT", "/api/claims/C-2047"), (b, "POST", "/api/claims/C-2047/lines"), (b, "PUT", "/api/claims/C-2047/lines/924"), (b, "POST", "/api/claims/C-2047/do"), (b, "POST", "/api/claims/C-2047/lines/924/files?name=%00"), (b, "PUT", "/api/profile"), (c, "POST", "/api/payments"), (c, "POST", "/api/session"), (c, "POST", "/api/claims/C-2045/do")):
            for body in ([], {"title": 3, "kind": ["x"], "day": {}, "ids": [{}], "bank": None}, {"kind": "mileage", "km": "²", "day": "0000", "text": "x" * 500, "amount": "²", "ids": "C-2036", "what": "approve"}, {"kind": "meal", "text": "Soup", "day": "0001-01-01", "amount": "٣"}):
                assert who.request(method, p, json=body).status_code < 500, (p, body)
