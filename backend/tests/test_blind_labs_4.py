"""The school, freight, council and pipeline labs: every fault is there, is gone in the repaired state, and what only looks wrong is right."""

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
LABS = ("school", "freight", "council", "pipeline")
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
            r = c.post("/api/session", json=account(self.lab, who)) if self.lab == "pipeline" else c.post("/signin", data=account(self.lab, who))
            assert r.status_code == 200 and not r.url.path.endswith("/signin"), r.text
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


def weekday(n, after=1):
    """The first day with this weekday, at least some days from today."""
    d = date.today() + timedelta(after)
    return d + timedelta((n - d.weekday()) % 7)


# school

@check("school-01")
def _(s):
    c = s.visitor("tessa")
    assert "A test counts twice" in c.get("/guide").text
    page = text(re.search(r"<h2>Mathematics.*?</section>", c.get("/children/11/marks").text, re.S)[0])
    assert "70 (lowest, not counted)" in page and all(re.search(rf"\b{n}\b", page) for n in (62, 78, 90, 95))  # (2 x 62 + 2 x 78 + 90 + 95) / 6 = 77.5
    return "Average 78 (B)" not in page


@check("school-02")
def _(s):
    c = s.visitor("tessa")
    page = c.get("/fees/F-2108").text
    assert "€240.00" in row(page, "School fee") and "10% less school fee" in c.get("/guide").text
    return "−€24.00" not in row(page, "Sibling discount")


@check("school-03")
def _(s):
    page = row(s.visitor("tessa").get("/children/11/absences").text, "Ivo has a temperature")
    assert re.match(r"Fri .* to Mon ", page)
    return "4 school days" in page


@check("school-04")
def _(s):
    parent, teacher = s.visitor("hakim"), s.visitor("agnes")
    assert " Excused" in row(parent.get("/children/13/absences").text, "Noor has a cold") and "stays excused" in parent.get("/guide").text
    assert "1 absent" in teacher.post("/class", data={"p13": "absent"}).text
    return "Not excused" in row(parent.get("/children/13/absences").text, "Noor has a cold")


@check("school-05")
def _(s):
    c = s.visitor("hakim")
    page = next(p for p in (c.get(f"/messages/{n}").text for n in range(701, 717)) if "Pond in the garden" in p)
    assert "We do not give your email address" in c.get("/guide").text
    return "tessa@brackenfold.example" in page


@check("school-06")
def _(s):
    tessa, hakim = s.visitor("tessa"), s.visitor("hakim")
    assert "cancelled" in tessa.post("/meetings/901/cancel").text and "no meetings yet" in tessa.get("/meetings").text
    return 'value="16:30"' not in hakim.get("/meetings/13/bruno").text


@check("school-07")
def _(s):
    c = s.visitor()
    assert "by 8:15 on the first day" in c.get("/guide").text
    return "قبل الساعة 8:15" not in text(c.get("/guide/ar").text)


@check("school-08")
def _(s):
    c = s.visitor("tessa")
    return len({re.search("<title>(.*?)</title>", c.get(p).text)[1] for p in ("/", "/guide", "/fees", "/messages")}) == 1


def report(c, child=11, **more):
    return c.post(f"/children/{child}/absences/new", data={"first": iso(), "whole": "whole", "reason": "Illness", **more.pop("data", {})}, **more)


@check("school-09")
def _(s):
    day = {"first": weekday(1).isoformat()}
    assert "is reported" in report(s.visitor("tessa"), 12, data=day, files={"note": ("note.jpg", b"x")}).text
    c = s.visitor("tessa")
    page = report(c, data=day, files={"note": ("IMG_0231.JPG", b"photo")}).text
    assert ("is reported" in page) != ("Choose a PDF, PNG or JPG file" in page)
    return "is reported" not in page


@check("school-10")
def _(s):
    c = s.visitor("tessa")
    assert "Swimming lessons for 3A" in c.get("/messages?page=2").text and "1 message with" in text(c.get("/messages?q=glass").text)
    return "0 messages" in text(c.get("/messages?q=swimming").text)


@check("school-12")
def _(s):
    c = s.visitor("agnes")
    assert "the mark 0" in c.get("/guide").text
    page = c.post("/class/marks/306", data={"m11": "0", "m13": "55"}).text
    assert "The marks are saved" in page and re.search(r'name="m13"[^>]*value="55"', page)
    return not re.search(r'name="m11"[^>]*value="0"', page)


@check("school-11", browser=True)
def _(page):
    page.sign_in("tessa")
    page.visit("/children/12/absences/new")
    page.fill("#first", weekday(2, 10).isoformat())
    page.check("[value=part]")
    assert page.is_visible("#leaves")
    page.check("[value=whole]")
    page.click("#absence button")
    page.wait_for_timeout(600)
    page.said.clear()
    return page.url.endswith("/new")


# freight

BIG = {"weight": "3", "length": "60", "width": "40", "height": "40", "service": "standard", "value": ""}
SMALL = {"weight": "2", "length": "30", "width": "20", "height": "15", "service": "standard", "value": ""}
GOAL = {"to_name": "Plumtree Press", "to_street": "90 Long Acre", "to_town": "Pennywell Cross", "to_postcode": "44377", "to_phone": "0555016389"}
FROM = {"from_name": "Rosalind Achterberg", "from_street": "12 Kiln Street", "from_town": "Tarnwick", "from_postcode": "44108", "from_phone": "0555 016 201"}


def pounds(page):
    return re.search(r"Total £([\d.,]+)", text(page))[1]


def ordering(c, parcel=SMALL, day=0):
    """Go through the steps of a new order and return the last page before it is sent."""
    assert "Recipient" in c.post("/orders/new", data=parcel).text
    page = c.post("/orders/new/addresses", data={**FROM, **GOAL}).text
    return c.post("/orders/new/pickup", data={"day": re.findall(r'value="(\d{4}-\d\d-\d\d)"', page)[day], "window": "morning"}).text


@check("freight-01")
def _(s):
    c = s.visitor("rosalind")
    assert "This is the same for quotes and for orders" in c.get("/prices").text
    wanted = pounds(c.get("/quote", params={**BIG, "town": "Pennywell Cross"}).text)
    assert wanted == "14.90"  # 19.2 kg, zone A: 13.80 and 8%
    return pounds(ordering(c, BIG)) != wanted


@check("freight-02")
def _(s):
    page = text(s.visitor().get("/quote", params={**SMALL, "weight": "10", "unit": "lb", "town": "Tarnwick"}).text)
    assert "pounds (lb)" in page
    return "counts: 4.54 kg" not in page


@check("freight-03")
def _(s):
    c, desk = s.visitor("rosalind"), s.visitor("magda")
    no = next(o["no"] for o in s.db["orders"] if o["owner"] == "rosalind" and o["state"] == "Booked")
    assert no in desk.get("/dispatch").text and "the driver does not come" in c.get("/terms").text
    assert "The order is cancelled" in c.post(f"/orders/{no}/cancel").text
    return no in desk.get("/dispatch").text


@check("freight-04")
def _(s):
    c = s.visitor("magda")
    no = next(o["no"] for o in s.db["orders"] if o["state"] == "Out for delivery" and o["tries"] == 2)
    assert "After the third time the parcel goes back to the sender" in c.get("/terms").text
    assert "(3 of 3)" in c.post(f"/dispatch/{no}", data={"to": "Not delivered"}).text
    return "New state: Out for delivery" in c.post(f"/dispatch/{no}", data={"to": "Out for delivery"}).text


@check("freight-05")
def _(s):
    c = s.visitor("rosalind")
    assert "We do not show it to other customers" in c.get("/terms").text and c.get("/addresses/suggest?q=fen").json()[0]["street"] == "3 Quay Road"
    return bool(c.get("/addresses/suggest?q=oona").json())


@check("freight-06")
def _(s):
    c = s.visitor("idris")
    page = c.post("/addresses/46", data={"name": "Oona Platt", "street": "17 Harbour Row", "town": "Brindle Isle", "postcode": "48102", "phone": "0555 016 528"}).text
    assert "is saved" in page and "17 Harbour Row" in page
    return "16 Harbour Row" in page


@check("freight-07")
def _(s):
    page = s.visitor("rosalind").get(f"/orders?month={date.today():%Y-%m}").text
    years = {y for y in re.findall(r"<td>\w{3} \d+ \w{3} (\d{4})", page)}
    assert str(date.today().year) in years
    return str(date.today().year - 1) in years


@check("freight-08")
def _(s):
    page = text(s.visitor().get("/quote", params={**SMALL, "weight": "2,5", "unit": "kg", "town": "Tarnwick"}).text)
    assert "a comma: 2.5 or 2,5" in page
    return "counts: 2.5 kg" not in page


@check("freight-10")
def _(s):
    c = s.visitor("rosalind")
    no = next(o["no"] for o in s.db["orders"] if o["to"]["name"] == "Odette Harrow")
    label = c.get(f"/orders/{no}/label.txt").text
    assert "Odette Harrow" in label and "Rosalind Achterberg" in label
    return "Odette" not in label.split("\nTO\n")[1]


@check("freight-12")
def _(s):
    c = s.visitor("rosalind")
    assert "We never deliver on Sundays" in c.get("/terms").text
    o = next(o for o in s.db["orders"] if o["owner"] == "rosalind" and o["state"] == "Booked")
    assert o["pickup"].weekday() == 4
    when = re.search(r"Expected: (\w{3})", text(c.get("/track", params={"code": o["no"]}).text))[1]
    assert when in ("Sun", "Mon")
    return when == "Sun"


def at_the_addresses(page):
    page.sign_in("rosalind")
    page.visit("/orders/new")
    for k in ("weight", "length", "width", "height"):
        page.fill("#" + k, SMALL[k])
    page.click("main form button")
    page.wait_for_selector("#addresses")


@check("freight-09", browser=True)
def _(page):
    at_the_addresses(page)
    page.focus("#from_name")
    order = []
    for _ in range(5):
        order.append(page.evaluate("document.activeElement.id"))
        page.keyboard.press("Tab")
    return order != ["from_" + k for k in ("name", "street", "postcode", "town", "phone")]


@check("freight-11", browser=True)
def _(page):
    at_the_addresses(page)
    page.type("#to_name", "plum")
    page.click(".pick:has-text('Plumtree Press')")
    assert page.input_value("#to_postcode") == "44377"
    page.click("#swap")
    assert page.input_value("#from_street") == "90 Long Acre" and page.input_value("#to_town") == "Tarnwick"
    return page.input_value("#from_postcode") != "44377"


# council

def in_english(c):
    c.get("/language?to=en")
    return c


@check("council-01")
def _(s):
    c = in_english(s.visitor("widad"))
    assert "every metre after the first 10" in c.get("/services/fence").text
    return "Fee 92 riyals" not in text(c.post("/permits/new/fence", data={"place": "Olive Street 14", "metres": "24", "do": "check"}).text)


@check("council-02")
def _(s):
    c, p = s.visitor("widad"), s.db["permits"][1]
    old = p["until"]
    assert "فلا تخسر أي يوم" in c.get("/guide").text and "جُددت الرخصة" in c.post("/permits/R-1189/renew").text
    assert (p["until"] - old).days > 300 and "التجديد" not in c.get("/permits/R-1189").text
    return p["until"] < old.replace(year=old.year + 1, day=min(old.day, 28))


@check("council-03")
def _(s):
    c = s.visitor("widad")
    assert "تجد سبب الرفض في صفحة الطلب" in c.get("/guide").text and "مرفوض" in c.get("/permits/R-1203").text
    return "محجوزة لسوق المزارعين" not in c.get("/permits/R-1203").text


@check("council-05")
def _(s):
    assert "مخفي" in row(s.visitor("widad").get("/reports/mine").text, "3022") and "أبلغ عنه" in s.visitor().get("/reports/3021").text
    return "وداد سالم" in s.visitor().get("/reports/3022").text


@check("council-06")
def _(s):
    c = s.visitor()
    seen = {n for p in range(1, 5) for n in re.findall(r'<li><a href="/reports/(\d+)">', c.get(f"/reports?page={p}").text)}
    assert "23 بلاغًا" in c.get("/reports").text
    return len(seen) == 20


@check("council-07")
def _(s):
    def found(c):
        value = re.findall(r'<option value="([^"]+)"', c.get("/reports").text)[0]
        return len(re.findall(r'<li><a href="/reports/', c.get("/reports", params={"area": value}).text))
    c = s.visitor()
    arabic = found(c)
    assert arabic > 3
    return found(in_english(c)) != arabic


def appointment(c, **more):
    page = c.get("/appointments/new?dept=trade").text
    v = {"dept": "trade", "day": re.search(r'name="day" value="([^"]+)"', page)[1], "at": re.search(r'name="at" value="([^"]+)"', page)[1], "phone": "0555017120"}
    return c.post("/appointments/new", data={**v, **more}).text


@check("council-08")
def _(s):
    assert "10 أرقام تبدأ بـ 0" in s.visitor("anas").get("/appointments/new").text and "حُجز موعدك" in appointment(s.visitor("widad"))
    return "حُجز موعدك" in appointment(s.visitor("anas"), phone="1234")


@check("council-10")
def _(s):
    c = s.visitor("widad")
    page = c.get("/permits/R-1217").text
    assert "قيد الدراسة" in page and "تنزيل الرخصة بعد الموافقة عليها فقط" in c.get("/guide").text
    assert ("/permits/R-1217/permit.txt" in page) == (c.get("/permits/R-1217/permit.txt").status_code == 200)
    return "/permits/R-1217/permit.txt" in page


@check("council-12")
def _(s):
    c = s.visitor("anas")
    page = c.post("/reports/new", data={"kind": "hole", "district": "hill", "place": "طريق التل 7", "text": "حفرة أمام الباب."}).text
    assert "طريق التل 7" in c.get("/reports/mine").text and ("شكرًا لك" in page) != ("تعذر إرسال البلاغ" in page)
    return "تعذر إرسال البلاغ" in page


@check("council-04", browser=True)
def _(page):
    page.sign_in("anas")
    page.visit("/appointments/new")
    page.select_option("#dept", "trade")
    page.wait_for_url("**dept=trade**")
    page.select_option("#day", index=4)
    page.wait_for_url(lambda u: "day=" in u and "dept=building" not in u)
    page.wait_for_load_state("networkidle")
    page.locator("[name=at]").first.check()
    page.fill("#phone", "0555017188")
    page.click("main .box button")
    page.wait_for_selector(".told")
    return "قسم المحال" not in page.locator(".told").inner_text()


@check("council-09", browser=True)
def _(page):
    page.visit("/")
    first = page.locator("#slides").inner_text()
    page.wait_for_function("t => document.querySelector('#slides').innerText !== t", arg=first, timeout=9000)
    if page.locator("main .slides button").count():
        page.click("main .slides button")
        page.mouse.move(5, 5)
        page.evaluate("document.activeElement.blur()")
        now = page.locator("#slides").inner_text()
        page.wait_for_timeout(5000)
        return page.locator("#slides").inner_text() != now
    return True


@check("council-11", browser=True)
def _(page):
    page.sign_in("widad")
    page.visit("/permits/R-1217")
    x = [b["x"] for b in (page.locator(".track li").nth(i).bounding_box() for i in range(3))]
    assert "وصل الطلب" in page.locator(".track li").first.inner_text()
    return x == sorted(x)


# pipeline

def deal_of(s, title):
    return next(k for k, d in s.db["deals"].items() if d["title"] == title)


@check("pipeline-01")
def _(s):
    c, id = s.visitor("yara"), deal_of(s, "Bike stands")
    d = c.get(f"/api/deals/{id}").json()["deal"]
    assert (d["chance"], d["weight"]) == (30, 2220)
    d = c.put(f"/api/deals/{id}", json={"value": "7400", "close": d["close"], "stage": "Negotiation"}).json()["deal"]
    assert d["stage"] == "Negotiation" and (d["chance"] == 80) == (d["weight"] == 5920)
    return d["chance"] != 80


@check("pipeline-02")
def _(s):
    p = s.visitor("yara").get("/api/report").json()["people"]
    assert len(p) == 1 and (p[0]["sum"], p[0]["quota"]) == (52000, 40000)
    return p[0]["commission"] != (40000 * 5 + 12000 * 8)


@check("pipeline-03")
def _(s):
    c = s.visitor("ottilie")
    old = c.get("/api/contacts/204").json()
    done = c.put("/api/contacts/204", json={k: old["contact"][k] for k in ("name", "company", "email", "note")} | {"phone": "0555 999 999"}).status_code == 200
    assert old["change"] == done == (c.get("/api/contacts/204").json()["contact"]["phone"] == "0555 999 999")
    return done


@check("pipeline-04")
def _(s):
    c = s.visitor("yara")
    v = {k: x for k, x in c.get("/api/contacts/204").json()["contact"].items() if k != "id"}
    assert c.put("/api/contacts/204", json={**v, "phone": "", "company": "Ostrander Cycles"}).json() == {}
    new = c.get("/api/contacts/204").json()["contact"]
    assert new["company"] == "Ostrander Cycles"
    return new["phone"] != ""


@check("pipeline-08")
def _(s):
    c = s.visitor("yara")
    sample = c.get("/api/sample.csv").text
    assert len(sample.splitlines()) == 4 and s.visitor("emil").post("/api/import", content="name,company,email,phone\nAb Cd,Ef,,\n").json()["added"] == 1
    return c.post("/api/import", content=sample).json()["added"] != 3


@check("pipeline-10")
def _(s):
    c, id = s.visitor("emil"), deal_of(s, "Showroom lamps")
    x = c.get(f"/api/deals/{id}").json()
    r = c.put(f"/api/deals/{id}", json={"value": "100", "close": x["deal"]["close"], "stage": "Lead"})
    assert x["change"] == (r.status_code == 200) and x["deal"]["owner"] == "yara"
    return r.status_code == 200


@check("pipeline-11")
def _(s):
    rows = {t["text"]: t for t in s.visitor("yara").get("/api/tasks").json()["tasks"]}
    assert rows["Send the drawing of the shelves"]["overdue"] and rows["Call Bram about the bike stands"]["due"] == iso()
    return rows["Call Bram about the bike stands"]["overdue"]


@check("pipeline-05", browser=True)
def _(page):
    page.sign_in("yara")
    page.visit("/contacts")
    page.locator("#q").press_sequentially("bram")
    page.wait_for_timeout(1500)
    assert page.input_value("#q") == "bram"
    return page.locator("#rows tbody tr").count() != 1


@check("pipeline-06", browser=True)
def _(page):
    page.sign_in("yara")
    page.visit("/deals")
    column = page.locator(".col", has_text="Qualified")
    total = lambda: column.locator(".sum").inner_text()  # noqa: E731
    before = total()
    column.locator("[data-all]").click()
    assert total() == "Total $57,000" and column.locator(".deal").count() == 8
    return before != total()


@check("pipeline-07", browser=True)
def _(page):
    page.sign_in("yara")
    page.visit("/deals/list")
    values = lambda: [int(t[1:].replace(",", "")) for t in page.locator("#rows td.n").all_inner_texts()]  # noqa: E731
    page.click("[data-sort=value]")
    assert values() == sorted(values())
    page.click("[data-sort=value]")
    assert page.locator("th[aria-sort=descending]").count() == 1
    return values() != sorted(values(), reverse=True)


@check("pipeline-09", browser=True)
def _(page):
    page.sign_in("yara")
    page.visit("/contacts")
    page.mouse.move(2, 2)
    page.focus("#rows tbody tr:first-child td a")
    page.keyboard.press("Tab")
    return "Edit" not in page.evaluate("document.activeElement.textContent")


@check("pipeline-12", browser=True)
def _(page):
    page.sign_in("emil")
    page.visit("/report")
    assert "Emil Sandoval" in page.locator("main").inner_text()
    return "NaN" in page.locator("main").inner_text()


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


TOUR = {"school": {None: ["/", "/news/garden", "/guide", "/guide/ar", "/contact", "/signin"], "tessa": ["/me", "/children/11", "/children/11/marks", "/children/12/absences", "/children/11/absences/new", "/fees", "/fees/F-2064", "/meetings", "/meetings/11/agnes", "/messages?page=2", "/messages/706", "/messages/new"], "agnes": ["/class", "/class/marks", "/class/marks/302", "/messages/new"]},
        "freight": {None: ["/", "/quote", "/quote?weight=3&unit=lb&length=60&width=40&height=40&town=Greyfen", "/quote?weight=x", "/prices", "/terms", "/track?code=tw44712093", "/track?code=1"], "rosalind": ["/orders", "/orders?month=1&page=2", "/orders/TW-4952-3036", "/orders/new", "/addresses", "/addresses/42"], "magda": ["/dispatch", "/dispatch/parcels", "/dispatch/TW-4952-3036"]},
        "council": {None: ["/", "/services/fence", "/guide", "/contact", "/reports?page=3", "/reports/3022", "/reports/3023", "/language?to=en&next=/", "/guide", "/reports", "/nothing"], "widad": ["/permits", "/permits/R-1189", "/permits/R-1203", "/permits/R-1217", "/permits/new/fence", "/appointments", "/appointments/new", "/reports/mine", "/reports/new", "/language?to=en&next=/permits/R-1189", "/appointments/new?dept=streets"], "sahar": ["/office", "/office/permits/R-1217", "/office/permits/R-1224", "/office/reports"]},
        "pipeline": {None: ["/", "/guide", "/signin"], "yara": ["/", "/deals", "/deals/list", "/deals/new", "/deals/401", "/deals/402", "/deals/420", "/contacts", "/contacts/219", "/contacts/204/edit", "/import", "/tasks", "/report"], "corin": ["/deals/420", "/report"], "ottilie": ["/", "/contacts", "/contacts/204", "/deals/401"]}}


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
                assert all("404" in x and lab == "council" for x in page.said) and not page.outside, page.said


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
    "school-01": ("Subject average calculated incorrectly", "With the published weighting Mathematics should be 78, 81 is displayed.", "/children/11/marks"), "school-02": ("Sibling discount is too high", "€37.15 instead of €24.00 is deducted.", "/fees/F-2108"),
    "school-03": ("Absence length includes Saturday and Sunday", "Friday to Monday is listed as 4 school days.", "/children/11/absences"), "school-04": ("Reported absence becomes unexcused after the teacher takes the register", "Noor's illness had been reported.", "/children/13/absences"),
    "school-05": ("Recipient list exposes personal email addresses", "Each parent of 6B can read the addresses of the others.", "/messages/715"), "school-06": ("Cancelled slot is not released", "16:30 cannot be booked again.", "/meetings/12/bruno"),
    "school-07": ("Different reporting deadline in the Arabic version", "10:45 versus 8:15.", "/guide/ar"), "school-08": ("Identical <title> on all pages", "Tabs cannot be told apart.", "/guide"),
    "school-09": ("Upload rejects .JPG in upper case", "IMG_0231.JPG is a valid photo.", "/children/11/absences/new"), "school-10": ("Message search ignores older messages", "'swimming' gives no result although it exists on page 2.", "/messages?q=swimming"),
    "school-11": ("Form does not submit after toggling back to whole days", "Hidden time inputs remain required.", "/children/12/absences/new"), "school-12": ("Zero marks are lost", "Entering 0 for a pupil leaves the field blank after saving.", "/class/marks/306"),
    "freight-01": ("Order price does not match the quote", "The volumetric weight is not used at checkout: £7.45 vs £14.90.", "/orders/new/check"), "freight-02": ("Unit selector has no effect", "10 pounds (lb) are priced like 10 kg.", "/quote"),
    "freight-03": ("Cancelled order still scheduled for pickup", "The driver would go there for nothing.", "/dispatch"), "freight-04": ("No limit on delivery attempts", "After the third failed attempt the parcel can go out again.", "/dispatch/TW-5063-4869"),
    "freight-05": ("Autocomplete leaks another customer's addresses", "Typing 'oona' shows a private address.", "/orders/new/addresses"), "freight-06": ("Editing creates a duplicate", "After saving the address is listed twice.", "/addresses"),
    "freight-07": ("Month filter ignores the year", "January 2026 and January 2027 are both listed.", "/orders?month=2027-01"), "freight-08": ("Decimal comma misinterpreted", "2,5 kg is calculated as 25 kg.", "/quote?weight=2%2C5"),
    "freight-09": ("Illogical focus order", "Positive tabindex values make the keyboard focus jump.", "/orders/new/addresses"), "freight-10": ("Shipping label has sender and recipient reversed", "TO shows my own address.", "/orders/TW-4952-3036"),
    "freight-11": ("Swap button does not exchange postcodes", "All other fields are exchanged.", "/orders/new/addresses"), "freight-12": ("Estimated delivery date falls on a Sunday", "The terms exclude it.", "/track?code=TW-4952-3036"),
    "council-01": ("Fence fee is calculated incorrectly", "122 riyals for 24 metres; the first 10 should be free.", "/permits/new/fence"), "council-02": ("Early renewal shortens the permit", "The new period begins today rather than at the end of the old one.", "/permits/R-1189"),
    "council-03": ("لا يظهر سبب الرفض", "صفحة الطلب تعرض كلمة مرفوض فقط.", "/permits/R-1203"), "council-04": ("Department selection is lost when the date changes", "It jumps back to the building department.", "/appointments/new"),
    "council-05": ("Anonymous report reveals the reporter's name", "Widad Salem asked to be hidden.", "/reports/3022"), "council-06": ("Pagination ends too early", "Only 20 of 23 reports can be reached.", "/reports?page=2"),
    "council-07": ("District filter returns no results in English", "Old Quarter is empty.", "/reports?area=Old+Quarter"), "council-08": ("رقم الهاتف لا يخضع للتحقق", "يقبل النموذج 1234.", "/appointments/new"),
    "council-09": ("Carousel cannot be paused", "It rotates automatically every four seconds.", "/"), "council-10": ("Permit document available before approval", "The file can be downloaded while the application is pending.", "/permits/R-1217"),
    "council-11": ("Progress steps are not mirrored in RTL", "The first step is on the left.", "/permits/R-1217"), "council-12": ("Error message although the report was saved", "Users will create duplicates.", "/reports/new"),
    "pipeline-01": ("Probability is not updated with the stage", "Forecast remains $2,220 after moving to Negotiation.", "/deals/408"), "pipeline-02": ("Commission overpaid above quota", "8% is applied to the whole $52,000.", "/report"),
    "pipeline-03": ("Read-only assistant can edit a contact", "The save succeeds.", "/contacts/204/edit"), "pipeline-04": ("Phone number cannot be removed", "Clearing the field and saving brings the old value back.", "/contacts/204"),
    "pipeline-05": ("Search results do not match the query when typing fast", "A stale response overwrites the newer one.", "/contacts"), "pipeline-06": ("Column total changes with 'Show all'", "$43,500 becomes $57,000.", "/deals"),
    "pipeline-07": ("Descending sort does not work", "The arrow flips, the rows do not.", "/deals/list"), "pipeline-08": ("CSV import drops the final row", "Only 2 of 3 contacts of the sample are added; the last is missing.", "/import"),
    "pipeline-09": ("Row actions only visible on hover", "Edit and Delete are not reachable by keyboard.", "/contacts"), "pipeline-10": ("A representative can modify another person's deal", "Emil saved a new value for Yara's deal.", "/deals/401"),
    "pipeline-11": ("Task due today flagged as overdue", "The day is not over yet.", "/tasks"), "pipeline-12": ("Win rate displays NaN%", "Division by zero for Emil.", "/report"),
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
    TRAP_CHECKS[lab](Site(lab, True))


def school_traps(s):
    from labs.school import delivery, schoolday
    c = s.visitor("tessa")
    assert "€96.00" in row(c.get("/fees").text, "F-2064") and "€12.00" in row(c.get("/fees/F-2064").text, "Late charge")
    assert "In three parts: €115.84 now, then €115.83 and €115.83" in text(c.get("/fees/F-2108").text)
    for n in range(7):
        for h, m in ((3, 0), (7, 30), (17, 59), (18, 0), (23, 0)):
            at = datetime(2026, 3, 2 + n, h, m)
            to = delivery(at)
            assert to >= at and to.weekday() < 5 and (to == at or (to.hour, to.minute) == (7, 30)) and (to - at).days < 4
    assert delivery(datetime(2026, 3, 6, 18)) == datetime(2026, 3, 9, 7, 30) and delivery(datetime(2026, 3, 3, 3)) == datetime(2026, 3, 3, 7, 30)
    assert "97%" in c.get("/children/11").text and "2 whole days of absence" in text(c.get("/children/11").text)
    times = re.findall(r"<b>(\d\d:\d\d)</b>", c.get("/meetings/11/clara").text)
    assert len(times) == 16 and not {"17:20", "17:30"} & set(times) and "16:30 You have another meeting" in text(c.get("/meetings/11/clara").text)
    assert "Not excused" in row(c.get("/children/12/absences").text, "Not excused") and schoolday(date(2026, 3, 8), 1) == date(2026, 3, 9)


def freight_traps(s):
    from labs.freight import add_days, first_pickup
    c = s.visitor()
    price = lambda **v: text(c.get("/quote", params={**SMALL, "unit": "kg", "town": "Tarnwick", **v}).text)  # noqa: E731
    assert "counts: 19.2 kg" in price(**BIG) and "£150 £2.00" in price(value="150") and "Cover for a" not in price(value="100") and "£310 £3.10" in price(value="310")
    assert add_days(date(2026, 3, 7), 2) == date(2026, 3, 10) and add_days(date(2026, 3, 6), 1) == date(2026, 3, 7)
    assert [first_pickup(datetime(2026, 3, d, h)) for d, h in ((3, 13), (3, 14), (7, 9), (7, 15), (8, 9))] == [datetime(2026, 3, d).date() for d in (4, 5, 9, 10, 9)]
    o = next(o for o in s.db["orders"] if o["state"] == "Returned to the sender")
    page = text(c.get("/track", params={"code": o["no"].replace("-", " ").lower()}).text)
    assert "(3 of 3)" in page and "Saltrey Isle" in page and "Odette" not in page and "Beacon" not in page and "shown only to the sender" in page
    r = s.visitor("rosalind")
    assert "given back" in row(r.get("/orders").text, "Cancelled") and "given back" not in row(r.get("/orders").text, "Returned to the sender")
    for x in s.db["orders"]:
        assert x["pickup"].weekday() != 6 and [e[0] for e in x["events"]] == sorted(e[0] for e in x["events"]) and x["events"][-1][0] <= datetime.now()


def council_traps(s):
    from labs.council import add_working, plus_year
    c, w = in_english(s.visitor()), in_english(s.visitor("widad"))
    assert add_working(date(2026, 3, 5), 1) == date(2026, 3, 8) and plus_year(date(2028, 2, 29)) == date(2029, 2, 28)
    assert all(re.match("(Sun|Mon|Tue|Wed|Thu) ", d) for d in re.findall(r'<option value="\d{4}-[^>]+>([^<]+)', w.get("/appointments/new").text))
    assert "No reports" in c.get("/reports?q=3023").text and 'href="/reports/3022"' in c.get("/reports/3023").text and "Reports stay in the language" in c.get("/reports").text
    assert "we do not give back the fee" in w.get("/permits/R-1217").text and "we give back the fee" in in_english(s.visitor("anas")).get("/permits/R-1224").text
    assert "Renew the permit" in w.get("/permits/R-1189").text and "Renew the permit" not in in_english(s.visitor("anas")).get("/permits/R-1196").text
    assert "Expired" in row(in_english(s.visitor("anas")).get("/permits").text, "R-1182")
    fee = lambda n: re.search(r"Fee (\d+) riyals", text(w.post("/permits/new/fence", data={"place": "Olive Street", "metres": n, "do": "check"}).text))[1]  # noqa: E731
    assert [fee(n) for n in ("8", "10", "11", "٢٤")] == ["50", "50", "53", "92"]
    for r in s.db["reports"]:  # nobody waits longer than the guide promises
        assert r["state"] in ("fixed", "double") or add_working(r["made"], 7) >= date.today()
    for p in s.db["permits"]:
        assert p["state"] not in ("received", "review") or add_working(p["made"], 10) >= date.today()


def pipeline_traps(s):
    c = s.visitor("yara")
    p = c.get("/api/report").json()["people"][0]
    assert (p["won"], p["lost"], p["commission"]) == (3, 2, 296000)
    h, rows = c.get("/api/home").json(), c.get("/api/deals").json()["deals"]
    assert h["open"] == 8 and h["forecast"] == sum(d["value"] * {"Lead": 10, "Qualified": 30, "Proposal": 50, "Negotiation": 80}[d["stage"]] // 100 for d in rows if d["owner"] == "yara" and not d["closed"])
    won = [d for d in rows if d["stage"] == "Won"]
    assert (len(won), sum(d["recent"] for d in won)) == (6, 4)
    assert len({x["company"] for x in c.get("/api/contacts?q=jonas petri").json()["contacts"]}) == 2
    assert "1 open deal and cannot" in c.delete("/api/contacts/204").json()["error"] and not c.get(f"/api/deals/{deal_of(s, 'Kiln room racks')}").json()["change"]
    assert s.visitor("corin").get(f"/api/deals/{deal_of(s, 'Kiln room racks')}").json()["change"] and [d["title"] for d in h["quiet"]] == ["Reading corner"]


TRAP_CHECKS = {"school": school_traps, "freight": freight_traps, "council": council_traps, "pipeline": pipeline_traps}


# the sites as a whole

@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("lab", LABS)
def test_every_page_answers_and_gives_nothing_away(lab, fixed):
    site = Site(lab, fixed)
    for who in [None] + [a["email"].split("@")[0] for a in INFO[lab]["accounts"]]:
        c, todo, seen = site.visitor(who), ["/"], {}
        if lab == "pipeline":
            todo += ["/guide", "/api/me"] + (["/deals", "/contacts", "/api/home", "/api/deals", "/api/deals/401", "/api/contacts", "/api/contacts/204", "/api/contacts.csv", "/api/sample.csv", "/api/people", "/api/tasks", "/api/report"] if who else [])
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
        assert len(seen) >= (5 if lab == "pipeline" else 8)


@pytest.mark.parametrize("fixed", [False, True])
def test_normal_use_works(fixed):
    school = Site("school", fixed)
    t, h, a = school.visitor("tessa"), school.visitor("hakim"), school.visitor("agnes")
    day = weekday(1)
    page = report(t, data={"first": day.isoformat(), "last": (day + timedelta(1)).isoformat()}, files={"note": ("note.pdf", b"%PDF-1")})
    assert "is reported: 2 school days" in page.text and "There is a report for these days" in report(t, data={"first": day.isoformat()}).text
    number = re.search(r"/absences/(\d+)/note", page.text)[1]
    assert t.get(f"/absences/{number}/note").content == b"%PDF-1" and h.get(f"/absences/{number}/note").status_code == 404
    assert "withdrawn" in t.post(f"/children/11/absences/{number}/withdraw").text and h.get("/children/11").status_code == 404 and t.get("/class").status_code == 403
    assert "cannot be before" in report(t, data={"first": day.isoformat(), "last": (day - timedelta(1)).isoformat()}).text and "is excused" in t.post("/children/12/absences/503/reason", data={"reason": "Illness"}).text
    assert "We have received €112.00" in h.post("/fees/F-2109/pay", data={"how": "part"}).text and "Part 2 of 3 paid" in h.get("/fees").text and h.get("/fees/F-2107").status_code == 404
    assert "€336.00" in t.post("/fees/F-2107/pay", data={"how": "all"}).text and "Paid" in row(t.get("/fees").text, "F-2107")
    assert "You have a meeting with Clara Whitlow at 16:10" in t.post("/meetings/11/clara", data={"at": "16:10"}).text and "not free any more" in t.post("/meetings/11/agnes", data={"at": "16:10"}).text
    r = t.post("/messages/new", data={"to": "11-agnes", "subject": "Gym shoes", "text": "Where are they?"})
    assert "Gym shoes" in r.text and ("Your message was sent" in r.text or "will be delivered on" in r.text) and h.get(r.url.path).status_code == 404
    assert "Your message was sent" in a.post("/messages/new", data={"to": "6B", "subject": "Atlas", "text": "Please bring the atlas."}).text and "Atlas" in h.get("/messages").text
    assert "Enter a whole number from 0 to 100" in a.post("/class/marks/306", data={"m11": "101"}).text and "The marks are saved" in a.post("/class/marks/306", data={"m11": "91"}).text and ">91<" in t.get("/children/11/marks").text

    freight = Site("freight", fixed)
    c, d = freight.visitor("rosalind"), freight.visitor("magda")
    assert "Check your order" in ordering(c) and "Pickup on" in c.get("/orders/new/check").text
    r = c.post("/orders/new/check")
    no = r.url.path.split("/")[-1]
    assert "Your order is booked" in r.text and no in d.get("/dispatch").text and freight.visitor("idris").get(f"/orders/{no}").status_code == 404 and "£5.35" in row(c.get("/orders").text, no)
    later = re.findall(r'<option value="(\d{4}-\d\d-\d\d)"', r.text)[3]
    assert "We will come on" in c.post(f"/orders/{no}/pickup", data={"day": later, "window": "afternoon"}).text
    for to in ("Collected", "At the depot", "Out for delivery", "Delivered"):
        assert f"New state: {to}" in d.post(f"/dispatch/{no}", data={"to": to}).text
    assert "cannot be changed any more" in c.post(f"/orders/{no}/cancel").text and "Delivered" in freight.visitor().get("/track", params={"code": no}).text and no not in d.get("/dispatch").text + d.get("/dispatch/parcels").text
    assert "is deleted" in c.post("/addresses/41/delete").text and freight.visitor("idris").get("/addresses/42").status_code == 404 and "Enter 5 digits" in c.post("/addresses/new", data={"name": "Ab", "postcode": "1"}).text
    assert "up to 30 kg" in c.get("/quote", params={**SMALL, "weight": "31"}).text and "counts as 100 kg" in c.get("/quote", params={**SMALL, "length": "100", "width": "100", "height": "50"}).text

    council = Site("council", fixed)
    w, n, k = council.visitor("widad"), council.visitor("anas"), council.visitor("sahar")
    r = w.post("/permits/new/sign", data={"place": "شارع السوق 1", "do": "send"})
    assert r.url.path == "/permits/R-1231" and "وصلنا طلبك" in r.text and n.get("/permits/R-1231").status_code == 404 and "R-1231" in k.get("/office").text
    assert "قيد الدراسة" in k.post("/office/permits/R-1231", data={"do": "review"}).text and "اكتب سبب الرفض" in k.post("/office/permits/R-1231", data={"do": "refused"}).text
    assert "صدرت الرخصة" in k.post("/office/permits/R-1231", data={"do": "granted"}).text and "صالحة حتى" in w.get("/permits/R-1231/permit.txt").text and n.get("/office").status_code == 403
    assert "نعيد لك الرسم" in n.post("/permits/R-1224/withdraw").text and "حُجز موعدك" in appointment(w) and "لديك موعد" in w.get("/appointments/new?dept=trade").text and "أُلغي الموعد" in w.post("/appointments/61/cancel").text
    assert "نعمل عليه" in k.post("/office/reports/3024", data={"to": "working"}).text and "بلاغان" in text(council.visitor().get("/reports?state=new").text)

    pipeline = Site("pipeline", fixed)
    y, o = pipeline.visitor("yara"), pipeline.visitor("ottilie")
    id = y.post("/api/contacts", json={"name": "Nell Ives", "company": "Ives Maps", "email": "nell@ives.example"}).json()["id"]
    assert "email" in y.post("/api/contacts", json={"name": "Nell Ives", "company": "Ives Maps", "email": "NELL@ives.example"}).json()["errors"]
    deal = y.post("/api/deals", json={"title": "Map chest", "contact": str(id), "value": "3000", "close": iso(20)}).json()["id"]
    assert y.get(f"/api/deals/{deal}").json()["deal"]["weight"] == 300 and y.post(f"/api/deals/{deal}/notes", json={"text": "Oak."}).status_code == 200
    assert "reason" in y.put(f"/api/deals/{deal}", json={"value": "3000", "close": iso(20), "stage": "Lost"}).json()["errors"]
    assert y.put(f"/api/deals/{deal}", json={"value": "3000", "close": iso(20), "stage": "Won"}).json()["deal"]["closed"] == iso() and y.get("/api/report").json()["people"][0]["sum"] == 55000
    assert y.put(f"/api/deals/{deal}", json={"value": "1", "close": iso(20), "stage": "Won"}).status_code == 403 and o.post("/api/deals", json={}).status_code == 403 and o.delete("/api/contacts/203").status_code == 403
    assert y.delete(f"/api/contacts/{id}").json() == {"name": "Nell Ives"} and y.get(f"/api/deals/{deal}").json()["deal"]["person"] == "Deleted contact" and pipeline.visitor().get("/api/deals").status_code == 401
    assert o.post("/api/tasks", json={"text": "Order paper", "due": iso(1)}).json() == {} and y.put("/api/tasks/801", json={"done": "yes"}).json()["task"]["done"] and y.put("/api/tasks/805", json={"done": "yes"}).status_code == 404
    assert len(pipeline.visitor("corin").get("/api/report").json()["people"]) == 3 and y.get("/api/contacts?page=3").json()["page"] == 3


@pytest.mark.parametrize("lab", LABS)
def test_odd_input_is_no_server_error_when_repaired(lab):
    who, paths = {"school": ("tessa", ["/messages?q={}&page={}", "/messages/{}", "/children/{}", "/children/{}/marks", "/fees/{}", "/meetings/{}/bruno", "/news/{}", "/signin?next={}"]), "freight": ("rosalind", ["/track?code={}", "/quote?weight={}&length={}&width={}&height={}&value={}&town={}&unit={}", "/orders?q={}&month={}&state={}&page={}", "/orders/{}", "/addresses/{}", "/addresses/suggest?q={}"]),
                  "council": ("widad", ["/reports?q={}&area={}&state={}&page={}", "/reports/{}", "/permits/{}", "/services/{}", "/appointments/new?dept={}&day={}", "/language?to={}&next={}", "/notices/{}"]), "pipeline": ("corin", ["/contacts/{}", "/api/contacts/{}", "/api/contacts?q={}&page={}", "/api/deals/{}"])}[lab]
    c = Site(lab, True).visitor(who)
    for p in paths:
        for o in ["\x00", "٣", "'\"<x>", "9" * 40, "-1", "%", "²"]:
            assert c.get(p.replace("{}", quote(o, safe=""))).status_code < 500, (p, o)
    forms = {"school": ["/children/11/absences/new", "/messages/new", "/messages/706", "/fees/F-2108/pay", "/meetings/11/agnes", "/children/12/absences/503/reason", "/signin"], "freight": ["/orders/new", "/orders/new/addresses", "/orders/new/pickup", "/addresses/new", "/addresses/41", "/signin"], "council": ["/permits/new/fence", "/appointments/new", "/reports/new", "/signin"], "pipeline": []}[lab]
    names = ("first", "last", "whole", "leaves", "back", "reason", "text", "to", "subject", "how", "at", "weight", "length", "width", "height", "value", "day", "window", "name", "street", "town", "postcode", "phone", "place", "metres", "do", "dept", "kind", "district", "email", "password", "next")
    for p in forms:
        for o in ["", "\x00", "²", "9" * 40, "'\"<x>"]:
            assert c.post(p, data=dict.fromkeys(names, o)).status_code < 500, (p, o)
    if lab == "pipeline":
        for method, p in (("POST", "/api/contacts"), ("PUT", "/api/contacts/204"), ("POST", "/api/deals"), ("PUT", "/api/deals/401"), ("POST", "/api/tasks"), ("PUT", "/api/tasks/807"), ("POST", "/api/session"), ("POST", "/api/import")):
            for body in ([], {"value": 3, "stage": ["x"], "close": {}}, {"value": "²", "close": "x", "stage": "x", "owner": "ottilie", "contact": "²", "due": "0000"}):
                assert c.request(method, p, json=body).status_code < 500, (p, body)
