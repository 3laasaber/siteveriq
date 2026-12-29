"""The library, estate, gym and helpdesk labs: every fault is there, is gone in the repaired state, and what only looks wrong is right."""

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
from tests.test_labs import AUDIT

HERE = Path(__file__).parent.parent / "labs"
LABS = ("library", "estate", "gym", "helpdesk")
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
            r = c.post("/api/session", json=account(self.lab, who)) if self.lab == "gym" else c.post("/signin", data=account(self.lab, who))
            assert r.status_code == 200 and (self.lab != "gym" or r.json()["user"]) and not r.url.path.endswith("/signin"), r.text
        return c

    @property
    def db(self):
        return next(m.kwargs["lab"] for m in self.app.user_middleware if "lab" in m.kwargs).db


def text(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


# library

def row(page, name):
    """The table row that holds a name, as text."""
    return next(text(r) for r in re.findall(r"<tr>.*?</tr>", page, re.S) if name in text(r))


@check("library-01")
def _(s):
    c = s.visitor("petra")
    assert "2 members waiting" in text(c.get("/titles/4").text) and "cannot be renewed when another member is waiting" in c.get("/rules").text
    return "is renewed" in c.post("/card/loans/2/renew").text


@check("library-02")
def _(s):
    assert "Never more than €5.00" in s.visitor().get("/rules").text
    return float(re.search(r"€(\d+\.\d\d)", row(s.visitor("silas").get("/card").text, "Harvest of Lanterns"))[1]) > 5


@check("library-03")
def _(s):
    c = s.visitor("petra")
    assert "Hilltop Branch" in c.post("/titles/8/reserve", data={"branch": "hilltop"}).text
    page = c.post("/titles/8/reserve/check").text
    assert "Mending Day" in page
    return "Hilltop Branch" not in row(page, "Mending Day")


@check("library-04")
def _(s):
    c = s.visitor()
    assert "3 titles" in c.get("/catalogue?q=Marchetti").text and "3 titles" in c.get("/catalogue?q=Marchetti, Ines").text
    return "3 titles" not in c.get("/catalogue?q=Ines Marchetti").text


@check("library-05")
def _(s):
    page = text(s.visitor("silas").get("/titles/8/reserve").text)
    assert ("already reserved" in page) != ("ERR_409" in page)
    return "ERR_409" in page


@check("library-06")
def _(s):
    c = s.visitor()
    number = re.search(r"for example ([\d-]+\d)", c.get("/suggest").text)[1]
    assert "Thank you" in c.post("/suggest", data={"title": "Tea", "email": "a@b.example", "isbn": number.replace("-", "")}).text
    return "not a valid ISBN" in c.post("/suggest", data={"title": "Tea", "email": "a@b.example", "isbn": number}).text


@check("library-07")
def _(s):
    c = s.visitor()
    assert "never show other visitors who has borrowed" in c.get("/privacy").text
    return "Petra Holm" in c.get("/titles/4").text


@check("library-08")
def _(s):
    c = s.visitor("ivy")
    assert "Moss and Stone" in c.post("/desk/loans/2/return").text
    page, shelf = row(c.get("/desk/reservations").text, "Nell Ashby"), "1 on the shelf" in c.get("/titles/4").text
    assert ("Set aside until" in page) != shelf
    return shelf


@check("library-09")
def _(s):
    page = s.visitor().get("/welcome/ar").text
    assert '<html lang="ar"' in page
    return 'dir="rtl"' not in page


@check("library-11")
def _(s):
    c = s.visitor("petra")
    shown = int(re.search(r"(\d+) returned loans", c.get("/history").text)[1])
    assert shown == 14
    return c.get("/history.csv").text.count("\n") - 1 != shown


# estate

def number(pattern, page):
    return int(re.search(pattern + r"\D{0,30}?([\d,]+) riyals", text(page))[1].replace(",", ""))


def slot(c, home, n=0):
    return re.findall(r'name="at" value="([^"]+)"', c.get(f"/en/homes/{home}/viewing").text)[n]


def view(c, home, **more):
    return c.post(f"/en/homes/{home}/viewing", data={"at": slot(c, home), "phone": "0555 018 731", **more})


@check("estate-01")
def _(s):
    page = s.visitor().get("/en/homes?max=1000").text
    assert 'class="home"' not in page
    return "No home fits" not in page


@check("estate-02")
def _(s):
    c = s.visitor()
    page = c.get("/en/homes/102").text
    assert "part of the total" in c.get("/en/terms").text and number("VAT on the agency fee", page.replace("(15%)", "")) == 7350
    return number(" Total", page) != 2450000 + 49000 + 7350


@check("estate-03")
def _(s):
    c = s.visitor("nasser")
    assert "was saved" in c.post("/en/agent/homes/101", data={"price": "799000", "state": "open"}).text and "799,000" in c.get("/en/homes/101").text
    return "799,000" not in s.visitor().get("/en/homes?deal=sale&district=manara").text


@check("estate-04")
def _(s):
    c = s.visitor("lamia")
    assert "at most 3 upcoming viewings" in c.get("/en/terms").text and view(c, 102).url.path.startswith("/en/viewings/")
    return view(c, 105).url.path.startswith("/en/viewings/")


@check("estate-05")
def _(s):
    assert "2,310,000" not in s.visitor().get("/en/homes/102").text and "2,310,000" in s.visitor("nasser").get("/en/homes/102").text
    return "2,310,000" in s.visitor("ziad").get("/en/homes/102").text


@check("estate-06")
def _(s):
    c = s.visitor("lamia")
    assert "Confirmed" in c.get("/en/viewings/303").text
    new = re.findall(r'name="at" value="([^"]+)"', c.get("/en/viewings/303").text)[3]
    page = text(c.post("/en/viewings/303/move", data={"at": new}).text)
    assert "The new time was saved" in page and new[-5:] in page
    return "State Confirmed" in page


@check("estate-07")
def _(s):
    c = s.visitor()
    assert "46,000 ريال سنويًا" in c.get("/homes/103").text and "one full year" in c.get("/en/terms").text
    return "46,000 riyals a month" in c.get("/en/homes/103").text


@check("estate-09")
def _(s):
    turns = re.findall(r"<button[^>]*data-turn[^>]*>", s.visitor().get("/en/homes/101").text)
    assert len(turns) == 2
    return not any("aria-label" in b for b in turns)


@check("estate-10")
def _(s):
    r = s.visitor().get("/homes/101/plan.svg")
    assert r.status_code == 200
    return not r.content


@check("estate-12")
def _(s):
    c = s.visitor()
    count = lambda q: re.search(r"المنازل: (\d+)", c.get("/homes", params=q).text)[1]  # noqa: E731
    assert "أو ٥٠٠٠٠٠" in c.get("/homes").text and count({"max": "500000"}) != count({})
    return count({"max": "٥٠٠٠٠٠"}) != count({"max": "500000"})


# gym

def lesson(s, day, kind, name=None):
    return next(c for c in s.db["classes"] if c["start"].date() == date.today() + timedelta(day) and c["kind"] == kind and (not name or c["name"] == name))


@check("gym-01")
def _(s):
    id = lesson(s, 2, "Yoga")["id"]
    wren = s.visitor("wren")
    assert wren.get(f"/api/classes/{id}").json()["class"]["place"] == 2
    assert s.visitor("ossian").post(f"/api/classes/{id}/cancel").status_code == 200
    mine = wren.get(f"/api/classes/{id}").json()["class"]
    assert (mine["mine"], mine["place"]) in (("booked", 0), ("waiting", 1))
    return mine["mine"] == "booked"


@check("gym-02")
def _(s):
    q = s.visitor("wren").get("/api/account/quote/plus").json()
    assert (q["more"], q["left"]) == (1800, 12)
    return q["due"] != 720


@check("gym-05")
def _(s):
    young = date(date.today().year - 10, 1, 1).isoformat()
    return "first" in s.visitor().post("/api/join", json={"name": "Kit Lowe", "email": "kit@lowe.example", "born": young, "plan": "basic"}).json()


@check("gym-06")
def _(s):
    c, id = s.visitor("maud"), lesson(s, -1, "Cycling")["id"]
    d = c.get(f"/api/coach/classes/{id}").json()
    r = c.put(f"/api/coach/classes/{id}/attendance", json={"present": ["priya"]})
    assert not d["own"] and d["mayMark"] == (r.status_code == 200) and d["class"]["coach"] == "Ruben Achebe"
    return r.status_code == 200


@check("gym-07")
def _(s):
    c, id = s.visitor("wren"), next(x["id"] for x in s.db["classes"] if x["name"] == "Open Circuit")
    assert c.get("/api/bookings").json()["used"] == 2 and c.post(f"/api/classes/{id}/cancel").status_code == 200
    return c.get("/api/bookings").json()["used"] == 1


@check("gym-09")
def _(s):
    page = s.visitor().get("/").text
    assert "width=device-width" in page
    return "user-scalable=no" in page


@check("gym-10")
def _(s):
    c = s.visitor("wren")
    old = c.get("/api/account").json()["payments"][-1]
    assert old["sum"] == 4400
    page = c.get(f"/api/receipts/{old['no']}.txt").text
    return old["no"] not in page or "44.00" not in page


# helpdesk

@check("helpdesk-01")
def _(s):
    c = s.visitor("jory")
    assert "State Solved" in text(c.get("/tickets/4808").text) and "it is open again" in c.get("/promise").text
    page = c.post("/tickets/4808/reply", data={"text": "It is still leaking."}).text
    listed = "Water under the kettle" in s.visitor("petros").get("/desk").text
    assert "still leaking" in page and ("State Solved" in text(page)) != listed
    return not listed


@check("helpdesk-02")
def _(s):
    page = text(s.visitor("margit").get("/desk/report").text)
    done, good, bad, none, share = re.search(r"All (\d+) (\d+) (\d+) (\d+) (\d+)%", page).groups()
    assert (done, good, bad, none) == ("10", "4", "2", "4") and f"{share}% satisfied" in page and "Tickets without a rating are not counted" in page
    return share != "67"


@check("helpdesk-03")
def _(s):
    c = s.visitor("petros")
    page = text(c.post("/desk/tickets/4814/settings", data={"priority": "High", "assigned": "dilys"}).text)
    assert "The changes were saved" in page and "Assigned to Dilys Rowan" in page
    return "Priority High Assigned" not in page


@check("helpdesk-04")
def _(s):
    order = re.findall(r'class="p p(\d)"', s.visitor("petros").get("/desk?sort=priority").text)
    assert len(order) == 8
    return order != sorted(order)


def sunday():
    return date.today() + timedelta(6 - date.today().weekday() or 7)


@check("helpdesk-05")
def _(s):
    c = s.visitor()
    v = {"name": "Ola Nord", "phone": "0555 010 177", "day": sunday().isoformat(), "time": "23:00"}
    assert "We will call you on Mon" in c.post("/callback", data={**v, "day": (sunday() + timedelta(1)).isoformat(), "time": "16:30"}).text
    return "We will call you on Sun" in c.post("/callback", data=v).text


@check("helpdesk-06")
def _(s):
    assert "up to €50.00 for one ticket" in s.visitor().get("/promise").text and "€200.00 was given" in s.visitor("margit").post("/desk/tickets/4810/credit", data={"amount": "200"}).text
    return "€200.00 was given" in s.visitor("petros").post("/desk/tickets/4803/credit", data={"amount": "200"}).text


@check("helpdesk-07")
def _(s):
    page = s.visitor("petros").get("/desk?queue=late").text
    assert "4803" in page
    return "4805" in page


@check("helpdesk-08")
def _(s):
    c = s.visitor("samira")
    assert "Waiting for your answer" in row(c.get("/tickets").text, "4809")
    page = c.get("/language?to=ar&next=/tickets").text
    assert 'dir="rtl"' in page
    return "بانتظار ردك" not in row(page, "4809")


@check("helpdesk-09")
def _(s):
    page = s.visitor("jory").post("/tickets/new", data={"product": "Oven O7", "priority": "Low", "subject": "", "text": ""}).text
    assert ('class="missing"' in page) != ("Enter a subject" in page and page.count('aria-invalid="true"') == 2)
    return 'class="missing"' in page


@check("helpdesk-12")
def _(s):
    page = s.visitor("jory").post("/tickets/new", data={"product": "Oven O7", "priority": "Low", "subject": "Baking tray", "text": "How wide is the baking tray?"}).text
    assert "Urgency Low" in text(page)
    return "within 4 working hours" in page


# in the browser

@check("library-10", browser=True)
def _(page):
    page.visit("/catalogue")
    page.keyboard.press("Tab")
    looks = []
    for _ in range(6):
        page.keyboard.press("Tab")
        looks.append(page.evaluate("(s => s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0)(getComputedStyle(document.activeElement))"))
    assert len(set(looks)) == 1
    return not looks[0]


@check("library-12", browser=True)
def _(page):
    for n in (1, 3):
        page.visit(f"/titles/{n}")
        page.click("[data-keep]")
    page.visit("/list")
    assert "Quiet Birds" in page.locator("#kept li").first.inner_text()
    page.locator("#kept button").first.click()
    assert page.locator("#kept li").count() == 1
    return "Quiet Birds" in page.locator("#kept").inner_text()


@check("estate-08", browser=True)
def _(page):
    left = """() => { const w = document.createTreeWalker(document.querySelector("main a[href='tel:0555018200']"), NodeFilter.SHOW_TEXT), t = w.nextNode();
      return [0, 5, 9].map(i => { const r = document.createRange(); r.setStart(t, i); r.setEnd(t, i + 1); return r.getBoundingClientRect().left; }); }"""
    page.visit("/en/contact")
    x = page.evaluate(left)
    assert x == sorted(x)
    page.visit("/contact")
    x = page.evaluate(left)
    return x != sorted(x)


@check("estate-11", browser=True)
def _(page):
    page.visit("/en/costs")
    out = page.locator("#c-out")
    assert out.inner_text() == "5,400 riyals"
    page.select_option("#c-years", "5")
    after = out.inner_text()
    page.fill("#c-price", "900001")
    page.fill("#c-price", "900000")
    assert out.inner_text() == "14,400 riyals"
    return after != "14,400 riyals"


@check("gym-03", browser=True)
def _(page):
    page.sign_in("maud")
    # yesterday's class of this coach that nobody has marked
    link = page.locator("tbody tr", has_text="(you)").filter(has_text="Not marked").first.locator("a").get_attribute("href")
    for people in ([0, 1], [2]):
        page.visit(link)
        page.wait_for_selector(".people input")
        for n in people:
            page.locator(".people input").nth(n).check()
        page.click("#f button")
        page.wait_for_selector("text=The attendance is saved.")
        page.wait_for_selector("h1:has-text('Attendance')")
    page.visit(link)
    page.wait_for_selector(".people input")
    marked = page.locator(".people input:checked").count()
    assert marked in (1, 3)
    return marked == 1


@check("gym-04", browser=True)
def _(page):
    page.visit("/classes")
    page.select_option("#kind", "Yoga")
    page.click("#turn")
    page.wait_for_selector("text=From 7 days ahead")
    kinds = {t.split()[0] for t in page.locator(".slots p").all_inner_texts()}
    assert "Yoga" in kinds and page.input_value("#kind") == "Yoga"
    return kinds != {"Yoga"}


@check("gym-08", browser=True)
def _(page):
    page.visit("/classes")
    page.select_option("#kind", "Yoga")
    page.wait_for_selector(".slots time")
    at = [i for i, t in enumerate(page.locator(".slots time").all_inner_texts()) if t == "12:15"]
    page.select_option("#clock", "12")
    page.wait_for_selector(".slots time:has-text('M')")
    page.click("#turn")
    page.wait_for_selector("text=From 7 days ahead")
    noon = {t for t in page.locator(".slots time").all_inner_texts() if t.startswith("12:15")}
    assert at and len(noon) == 1 and "7:00 AM" in page.locator("#list").inner_text() and "7:00 PM" in page.locator("#list").inner_text()
    return noon == {"12:15 AM"}


def free_class(page):
    """Open a class that has places and is far ahead."""
    page.visit("/classes")
    page.locator(".slots li", has_text=re.compile("places? left")).last.locator("a").click()
    page.wait_for_selector("#book")


@check("gym-11", browser=True)
def _(page):
    page.sign_in("wren")
    free_class(page)
    name = page.locator("dl").inner_text()
    page.locator("#book").dblclick()
    page.wait_for_selector("text=You have a place.")
    page.wait_for_timeout(600)
    page.visit("/bookings")
    page.wait_for_selector("text=classes used")
    assert name
    used = int(re.search(r"(\d) of 4", page.locator("main").inner_text())[1])
    assert used in (3, 4)
    return used == 4


@check("gym-12", browser=True)
def _(page):
    page.sign_in("ossian")
    page.wait_for_selector("text=4 of 4 classes used")
    free_class(page)
    with page.expect_response("**/book") as r:
        page.click("#book")
    assert r.value.status == 422
    page.wait_for_timeout(300)
    return "You have used" not in page.locator("body").inner_text()


@check("helpdesk-10", browser=True)
def _(page):
    page.sign_in("jory")
    page.visit("/tickets/4803")
    assert page.context.request.get(page.evaluate("document.querySelector('.file a').href")).status == 200
    page.visit("/tickets/4808")
    return page.context.request.get(page.evaluate("document.querySelector('.file a').href")).status == 404


@check("helpdesk-11", browser=True)
def _(page):
    page.sign_in("petros")
    page.visit("/desk/tickets/4803")
    page.fill("#text", "I have spoken with the workshop.")
    page.click("#insert")
    now = page.input_value("#text")
    assert "Hello Jory, could you send us the serial number?" in now
    return "workshop" not in now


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
                assert not fixed or all("422" in x for x in page.said), (fault, page.said)
    assert seen == dict.fromkeys(faults, not fixed)


TOUR = {"library": {None: ["/", "/catalogue", "/titles/4", "/rules", "/welcome/ar", "/suggest", "/list"], "petra": ["/card", "/history", "/titles/8/reserve"], "ivy": ["/desk", "/desk/reservations", "/desk/members"]},
        "estate": {None: ["/", "/en", "/homes?deal=rent", "/homes?max=1", "/homes/104", "/en/homes/103", "/costs", "/en/terms", "/contact"], "lamia": ["/viewings", "/viewings/303", "/en/homes/107/viewing"], "nasser": ["/agent", "/en/agent/homes/101"]},
        "gym": {None: ["/", "/classes", "/plans", "/join", "/rules"], "wren": ["/bookings", "/visits", "/account", "/account/plan/plus"], "maud": ["/coach"], "hollis": ["/desk"]},
        "helpdesk": {None: ["/", "/promise", "/callback", "/help/guarantee"], "samira": ["/tickets", "/language?to=ar&next=/tickets/4809", "/tickets/new", "/promise"], "petros": ["/desk", "/desk/tickets/4803"], "margit": ["/desk/report"]}}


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
                assert not page.said and not page.outside


# answers and what only looks wrong

@pytest.mark.parametrize("lab", LABS)
def test_answers_are_complete_and_tell_the_faults_apart(lab):
    rows = ANSWERS[lab]
    assert [a["id"] for a in rows] == [f"{lab}-{n:02}" for n in range(1, 13)]
    assert {a["id"] for a in rows} <= set(CHECKS)
    for a in rows:
        assert a["severity"] in ("low", "medium", "high", "critical") and a["difficulty"] in ("easy", "medium", "hard") and a["steps"] and a["observable"] and a["expected"]
        assert all(re.search("[ء-ي]", "".join(g)) or len(a["match"]["any_keywords"]) > 1 for g in a["match"]["any_keywords"])
        assert re.search(a["where"], REPORTS[a["id"]][2].split("?")[0]) or re.search(a["match"]["url_regex"], REPORTS[a["id"]][2]), a["id"]
        said = {"title": a["title"], "detail": a["description"], "url": "http://127.0.0.1:1" + REPORTS[a["id"]][2]}
        assert [x["id"] for x in rows if matches(said, x)] == [a["id"]], a["id"]


# The same faults in other people's words: title, detail, address.
REPORTS = {
    "library-01": ("Renew button works for a book others have reserved", "Two people are in the queue and yet the due date was extended.", "/card"), "library-02": ("Late fee above the maximum", "Silas owes €10.40 for one item; the rules cap it.", "/card"),
    "library-03": ("Pickup location not saved", "I picked Riverside but my reservation says Central Library.", "/card"), "library-04": ("Catalogue search returns no results for an author's full name", "'Hanne Lindqvist' gives 0 titles.", "/catalogue?q=Hanne+Lindqvist"),
    "library-05": ("Raw database error shown to the member", "ERR_409 appears when reserving twice.", "/titles/8/reserve"), "library-06": ("ISBN field rejects its own example", "978-0-306-40615-7 is reported as invalid.", "/suggest"),
    "library-07": ("Borrower names are public", "Any visitor can read that Petra Holm has the book, contrary to the privacy page.", "/titles/4"), "library-08": ("Returned book is not held for the next member in the queue", "It becomes available on the shelf.", "/desk"),
    "library-09": ("Arabic welcome page lacks RTL direction", "Text is left aligned.", "/welcome/ar"), "library-10": ("No visible focus indicator", "Outline is removed for links and buttons.", "/catalogue"),
    "library-11": ("CSV export is truncated", "Only 10 rows are exported.", "/history"), "library-12": ("Remove button deletes the wrong entry", "I removed the first item and a different one vanished.", "/list"),
    "estate-01": ("No feedback when a search has no results", "The page is blank below the filters.", "/homes?max=1000"), "estate-02": ("Total does not include tax", "2,499,000 is shown as the sum.", "/en/homes/102"),
    "estate-03": ("Price update is not reflected in search results", "The card still shows the previous price.", "/homes?deal=sale"), "estate-04": ("Limit of three viewings is not enforced", "I could request a fourth.", "/homes/105/viewing"),
    "estate-05": ("Confidential minimum price leaked to buyers", "The owner's lowest acceptable price is in the details.", "/en/homes/102"), "estate-06": ("Rescheduled viewing remains confirmed", "The agent did not approve the new time.", "/en/viewings/303"),
    "estate-07": ("Rent period differs between languages", "English says per month, Arabic per year.", "/en/homes/103"), "estate-08": ("أرقام الهاتف تظهر معكوسة", "يظهر الرقم 200 018 0555 بدل 0555 018 200.", "/contact"),
    "estate-09": ("Icon-only gallery buttons lack accessible names", "No aria-label on the arrows.", "/homes/101"), "estate-10": ("Downloaded floor plan is 0 bytes", "The file cannot be opened.", "/homes/101"),
    "estate-11": ("Changing the term does not update the monthly payment", "It stays at 5,400.", "/en/costs"), "estate-12": ("فلتر السعر يتجاهل الأرقام العربية", "كتبت ٥٠٠٠٠٠ وظهرت كل النتائج.", "/homes"),
    "gym-01": ("Waitlist promotes the wrong person", "The latest one to join was booked ahead of the first.", "/bookings"), "gym-02": ("Upgrade price is calculated incorrectly", "With 12 days remaining it should be 7.20.", "/account/plan/plus"),
    "gym-03": ("Attendance marks are overwritten by a second save", "Previously marked members are lost.", "/coach/1025"), "gym-04": ("Yoga filter lost after changing week", "All classes are listed.", "/classes"),
    "gym-05": ("Minimum age is not enforced at registration", "A 10-year-old was accepted.", "/join"), "gym-06": ("A coach can edit a colleague's attendance list", "Ruben's class was saved by Maud.", "/coach/1026"),
    "gym-07": ("Late cancellation is refunded", "Two hours before the class the used count went down.", "/bookings"), "gym-08": ("12:15 PM displayed as 12:15 AM", "Noon classes look like midnight.", "/classes"),
    "gym-09": ("Pinch zoom is disabled", "The viewport has user-scalable=no.", "/"), "gym-10": ("Wrong receipt downloaded", "The September link gives the latest receipt.", "/account"),
    "gym-11": ("Duplicate booking by double-click", "Two entries of the same class.", "/classes/1040"), "gym-12": ("Booking fails silently", "The button does nothing: no message appears after a 422.", "/classes/1040"),
    "helpdesk-01": ("Customer reply does not reopen a resolved ticket", "It remains solved.", "/tickets/4808"), "helpdesk-02": ("Satisfaction percentage is wrong", "4 good of 6 ratings is 67%.", "/desk/report"),
    "helpdesk-03": ("Priority change not saved together with the assignee", "Only the assignment is kept.", "/desk/tickets/4814"), "helpdesk-04": ("Priority sorting is alphabetical", "Urgent tickets come at the bottom of the list.", "/desk?sort=priority"),
    "helpdesk-05": ("Callback accepted for Sunday night", "Outside business hours.", "/callback"), "helpdesk-06": ("Agent exceeds the credit limit", "200 euros without a manager.", "/desk/tickets/4803"),
    "helpdesk-07": ("Waiting tickets flagged overdue", "The clock should be paused.", "/desk?queue=late"), "helpdesk-08": ("Arabic status labels are swapped", "'نعمل عليها' is shown for a ticket that awaits the customer.", "/tickets"),
    "helpdesk-09": ("Form errors indicated by colour only", "No error text for the empty subject field.", "/tickets/new"), "helpdesk-10": ("Attachment link broken", "Opening kettle base.txt gives 404.", "/tickets/4808"),
    "helpdesk-11": ("Inserting a template deletes the draft", "My typed text was overwritten.", "/desk/tickets/4803"), "helpdesk-12": ("Confirmation states a wrong response time", "It says within 4 hours for a low urgency ticket.", "/tickets/4815"),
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
    for fixed in (False, True):
        TRAP_CHECKS[lab](Site(lab, fixed), fixed)


def library_traps(s, fixed):
    from labs.library import due_date, open_days
    c = s.visitor("petra")
    film = next(x for x in s.db["loans"] if x["title"] == 21 and not x["back"])
    late = open_days(film["due"], date.today())
    assert 0 < late <= (date.today() - film["due"]).days and f"€{late * 0.2:.2f} {late} open days late" in row(c.get("/card").text, "River Without a Name")
    assert all(x["due"].weekday() != 6 for x in s.db["loans"]) and {(due_date(d, "Book") - d).days for d in (date(2026, 1, 1) + timedelta(n) for n in range(7))} == {21, 22}
    assert "Set aside for a member" in c.get("/titles/2").text and "0 members" not in c.get("/titles/2").text and "/reserve" in c.get("/titles/2").text
    assert "cannot be borrowed" in c.get("/titles/24").text and "/reserve" not in c.get("/titles/24").text and "changes every two minutes" in c.get("/").text
    names = re.findall(r'<h2><a href="/titles/\d+">([^<]+)', "".join(c.get(f"/catalogue?page={n}").text for n in range(1, 5)))
    assert len(names) == 26 and names.index("The Clock Under the Hill") == names.index("Counting the Tides") - 1
    for t in s.db["titles"]:  # copies, loans and reservations agree
        out = sum(x["title"] == t["id"] and not x["back"] for x in s.db["loans"]) + sum(h["title"] == t["id"] and bool(h["until"]) for h in s.db["holds"])
        assert out <= t["copies"] and (out == t["copies"] or not any(h["title"] == t["id"] for h in s.db["holds"]))


def estate_traps(s, fixed):
    c = s.visitor()
    assert "VAT on the agency fee (15%)" in text(c.get("/en/homes/101").text) and "5,833 riyals" in c.get("/en/homes/102").text  # 2,450,000 / 420
    assert "viewings are closed" in c.get("/en/homes/104").text and c.get("/homes/114").status_code == 404
    form = s.visitor("ziad").get("/en/homes/107/viewing").text
    at = [datetime.fromisoformat(x) for x in re.findall(r'name="at" value="([^"]+)"', form)]
    assert at and all(x.weekday() not in (4, 5) and x >= datetime.now() + timedelta(hours=23) and (x.weekday() != 3 or x.hour < 13) for x in at)
    assert "Homes: 8. Drafts that visitors do not see: 1" in s.visitor("nasser").get("/en/agent").text and "Views today so far" in c.get("/en/homes/101").text
    page = c.get("/en/homes/103").text  # 46,000 and 2.5%, 15% of that, 5%
    assert [number(x, page) for x in (r"Agency fee \(2.5%\)", r"VAT on the agency fee \(15%\)", r"when you leave \(5%\)")] == [1150, 173, 2300] and number(" Total", page) == 46000 + 1150 + 2300 + (173 if fixed else 0)


def gym_traps(s, fixed):
    c = s.visitor("wren")
    v = c.get("/api/visits").json()
    assert v["days"] == 5 and sum(x[:10] >= v["from"] for x in v["visits"]) == 6 and (v["came"], v["booked"]) == (8, 12)
    assert all(p["first"] == p["price"] + 1500 for p in c.get("/api/plans").json()["plans"])
    assert all(x["opens"] == str(date.fromisoformat(x["start"][:10]) - timedelta(6)) for x in c.get("/api/classes?week=1").json()["classes"]) and not any(x["opens"] for x in c.get("/api/classes").json()["classes"])
    o = s.visitor("ossian")
    assert o.post("/api/account/plan", json={"plan": "complete"}).json()["more"] == 3600 and o.post("/api/account/plan", json={"plan": "basic"}).json()["due"] == 0
    assert o.get("/api/account").json()["planName"] == "Complete" and o.get("/api/account").json()["next"] == "Basic"
    days = [date.fromisoformat(p["on"]) for p in c.get("/api/account").json()["payments"]]
    assert {(a - b).days for a, b in zip(days, days[1:])} == {30}
    id = next(x["id"] for x in s.db["classes"] if x["name"] == "Open Circuit")
    assert c.post(f"/api/classes/{id}/cancel").json()["counted"] is fixed


def helpdesk_traps(s, fixed):
    from labs.helpdesk import add_working, between
    friday = datetime(2026, 1, 2, 16)
    assert add_working(friday, 4) == datetime(2026, 1, 5, 12) and add_working(friday, 24) == datetime(2026, 1, 7, 16) and between(friday, datetime(2026, 1, 5, 12)) == 4
    p, j = s.visitor("petros"), s.visitor("jory")
    assert "We are working on it" in row(j.get("/tickets").text, "4803") and "Open" in row(p.get("/desk").text, "4803")
    assert "4806" in j.get("/tickets").text and "4806" not in p.get("/desk").text + p.get("/desk?queue=done").text and 'href="/tickets/4803"' in j.get("/tickets/4806").text
    assert "<textarea" not in j.get("/tickets/4791").text and "Open a new ticket" in j.get("/tickets/4791").text
    if fixed:
        assert "Clock stopped" in row(p.get("/desk").text, "4805")
        assert "up to €50.00 for one ticket" in p.post("/desk/tickets/4810/credit", data={"amount": "50.01"}).text and "€50.00 was given" in p.post("/desk/tickets/4810/credit", data={"amount": "50"}).text


TRAP_CHECKS = {"library": library_traps, "estate": estate_traps, "gym": gym_traps, "helpdesk": helpdesk_traps}


# the sites as a whole

@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("lab", LABS)
def test_every_page_answers_and_gives_nothing_away(lab, fixed):
    site = Site(lab, fixed)
    for who in [None] + [a["email"].split("@")[0] for a in INFO[lab]["accounts"]]:
        c, todo, seen = site.visitor(who), ["/"], {}
        if lab == "gym":
            todo += ["/api/me", "/api/now", "/api/plans", "/api/classes", "/api/classes?week=1"] + {"wren": ["/api/account", "/api/visits", "/api/bookings"], "maud": ["/api/coach/classes"], "hollis": ["/api/desk"]}.get(who, [])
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
                todo += [u if u.startswith("/") else "/" + u for u in links if "://" not in u and "/language" not in u]
        assert len(seen) >= (9 if lab == "gym" else 12)


@pytest.mark.parametrize("fixed", [False, True])
def test_normal_use_works(fixed):
    library = Site("library", fixed)
    c, desk = library.visitor("petra"), library.visitor("ivy")
    assert "is renewed" in c.post("/card/loans/1/renew").text and "cannot be renewed" in c.post("/card/loans/4/renew").text and c.post("/card/loans/5/renew").status_code == 404
    assert "is cancelled" in c.post("/card/reservations/5/cancel").text and c.get("/desk").status_code == 403 and library.visitor().get("/card").url.path == "/signin"
    assert "is lent to Petra Holm" in desk.post("/desk/lend", data={"member": "petra", "title": "10"}).text and "5 of 6 loans" in c.get("/card").text
    assert "set aside for the member" in desk.post("/desk/lend", data={"member": "petra", "title": "2"}).text and "is lent to Silas" in desk.post("/desk/lend", data={"member": "silas", "title": "2"}).text

    estate = Site("estate", fixed)
    z, n = estate.visitor("ziad"), estate.visitor("nasser")
    r = view(z, 109, phone="٠٥٥٥٠١٨٩٠٢")
    assert r.url.path == "/en/viewings/308" and "0555 018 902" in r.text and "10 digits" in view(z, 105, phone="12").text
    assert "Viewing 308: Confirmed" in n.post("/en/agent/viewings/308", data={"do": "confirmed"}).text and "Cancelled" in z.post("/en/viewings/308/cancel").text
    assert z.get("/viewings/303").status_code == 404 and z.get("/agent").status_code == 403 and "at least 1,000" in n.post("/en/agent/homes/101", data={"price": "0", "state": "open"}).text
    assert 'href="/homes?deal=rent"' in estate.visitor().get("/en/homes?deal=rent").text

    gym = Site("gym", fixed)
    w, free = gym.visitor("wren"), next(x for x in gym.db["classes"] if x["start"].date() == date.today() + timedelta(4) and x["kind"] == "Boxing")["id"]
    assert w.post(f"/api/classes/{free}/book").json() == {"state": "booked"} and w.get("/api/bookings").json()["used"] == 3
    assert w.post(f"/api/classes/{free}/cancel").json() == {"counted": False} and w.get("/api/bookings").json()["used"] == 2
    assert w.post("/api/classes/1001/book").status_code == 409 and w.get("/api/coach/classes").status_code == 403 and gym.visitor().get("/api/account").status_code == 401
    assert w.post("/api/account/plan", json={"plan": "plus"}).json()["more"] == 1800 and w.get("/api/account").json()["planName"] == "Plus"
    assert gym.visitor("hollis").post("/api/desk/wren/visit").json() == {"name": "Wren Halloran"} and gym.visitor().post("/api/join", json={"name": "Kit Lowe", "email": "kit@lowe.example", "born": "1990-05-01", "plan": "plus"}).json()["first"] == 6200

    helpdesk = Site("helpdesk", fixed)
    j, p = helpdesk.visitor("jory"), helpdesk.visitor("petros")
    r = j.post("/tickets/new", data={"product": "Kettle K2", "priority": "Urgent", "subject": "Lid", "text": "The lid does not close."}, files={"file": ("lid.txt", b"a note")})
    assert "number 4815" in r.text and "within 4 working hours" in r.text and j.get("/files/4815/lid.txt").text == "a note" and helpdesk.visitor("samira").get("/files/4815/lid.txt").status_code == 404
    assert "PNG, JPG, PDF or TXT" in j.post("/tickets/new", data={"product": "Kettle K2", "priority": "Low", "subject": "Lid", "text": "The lid does not close."}, files={"file": ("x.exe", b"1")}).text
    assert "The answer was sent" in p.post("/desk/tickets/4815/reply", data={"text": "Hello Jory", "then": "Waiting for customer"}).text and "Waiting for your answer" in j.get("/tickets/4815").text
    assert "We are working on it" in j.post("/tickets/4815/reply", data={"text": "Thank you"}).text and "workshop" not in j.get("/tickets/4803").text and helpdesk.visitor("samira").get("/tickets/4803").status_code == 404
    assert p.get("/desk/report").status_code == 403 and j.get("/desk").status_code == 403 and "Thank you for your rating" in j.post("/tickets/4808/rating", data={"rating": "good"}).text


@pytest.mark.parametrize("lab", LABS)
def test_odd_input_is_no_server_error_when_repaired(lab):
    who, paths = {"library": ("petra", ["/catalogue?q={}&page={}", "/titles/{}", "/titles/{}/reserve", "/signin?next={}"]), "estate": ("nasser", ["/homes?max={}&beds={}&page={}", "/en/homes/{}", "/agent/homes/{}"]),
                  "gym": ("wren", ["/classes/{}", "/api/classes/{}", "/api/account/quote/{}", "/api/receipts/{}.txt"]), "helpdesk": ("petros", ["/desk?q={}&sort={}&queue={}", "/desk/tickets/{}", "/files/4808/{}", "/help/{}", "/language?to={}&next={}"])}[lab]
    c = Site(lab, True).visitor(who)
    for p in paths:
        for o in ["\x00", "٣", "'\"<x>", "9" * 40, "-1", "%", "²"]:
            assert c.get(p.replace("{}", quote(o, safe=""))).status_code < 500, (p, o)
    forms = {"library": ["/suggest", "/signin", "/titles/8/reserve"], "estate": ["/homes/101/viewing", "/agent/homes/101", "/signin"], "helpdesk": ["/callback", "/desk/tickets/4803/credit", "/desk/tickets/4803/reply", "/desk/tickets/4803/settings"], "gym": []}[lab]
    names = ("title", "isbn", "email", "branch", "at", "phone", "price", "state", "name", "day", "time", "amount", "text", "then", "priority", "assigned")
    for p in forms:
        for o in ["", "\x00", "²", "9" * 40, "'\"<x>"]:
            assert c.post(p, data=dict.fromkeys(names, o)).status_code < 500, (p, o)
    if lab == "gym":
        for p in ("/api/join", "/api/account/plan", "/api/session", "/api/classes/x/book"):
            for body in ([], {"born": 3, "plan": ["x"]}, {"plan": {}, "email": None}):
                assert c.post(p, json=body).status_code < 500, (p, body)
