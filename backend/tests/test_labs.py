"""Proves that every fault in the lab answer keys exists in the faulty state and is gone in the repaired one."""

import csv
import io
import json
import re
import socket
import threading
import time
from collections import Counter
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest
import uvicorn
from fastapi.testclient import TestClient

from labs import LABS as ALL, load

LABS = ALL[:5]  # the other labs: test_blind_labs.py

HERE = Path(__file__).parent.parent / "labs"
ACCOUNTS = json.loads((HERE / "accounts.json").read_text("utf-8"))
ANSWERS = {lab: json.loads((HERE / "answers" / f"{lab}.json").read_text("utf-8")) for lab in LABS}
SIGN_IN = {lab: a["sign_in"] for lab, a in ACCOUNTS.items()}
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


def account(lab, role, n=0):
    return [a for a in ACCOUNTS[lab]["accounts"] if a["role"] == role][n]


def client(lab, fixed, role=None, n=0, host="127.0.0.1"):
    c = TestClient(load(lab)(fixed=fixed), client=(host, 50000), base_url="http://127.0.0.1", raise_server_exceptions=False)
    if role:
        a = account(lab, role, n)
        r = c.post(SIGN_IN[lab], data={"email": a["email"], "password": a["password"]})
        assert r.status_code == 200 and SIGN_IN[lab] not in str(r.url)
    return c


def plain(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)))


# --- store ---------------------------------------------------------------------------------------------------------

def add(c, slug, option="M", colour="Slate", qty=1):
    r = c.post("/bag/add", data={"slug": slug, "option": option, "colour": colour, "qty": qty})
    assert "is in your bag" in r.text
    return plain(r.text)


@check("store-01")
def _(fixed):
    c = client("store", fixed)
    link = re.search(r'<p><a href="([^"]+)">Size guide', c.get("/product/alder-rain-jacket").text)[1]
    return c.get(link).status_code == 404


@check("store-02")
def _(fixed):
    c = client("store", fixed)
    assert "Fjord Parka" not in c.get("/shop?max=100").text
    return "Fjord Parka" in c.get("/shop?category=jackets&max=100").text


@check("store-03")
def _(fixed):
    images = re.findall(r'<img src="/media[^>]+>', client("store", fixed).get("/shop").text)
    assert images
    return all("alt=" not in i for i in images)


@check("store-04")
def _(fixed):
    c = client("store", fixed)
    assert "Alder Rain Jacket" in c.get("/shop?q=Jacket").text
    return "Alder Rain Jacket" not in c.get("/shop?q=jacket").text


@check("store-05")
def _(fixed):
    c = client("store", fixed)
    add(c, "cinder-fleece-jacket", qty=2)
    text = plain(c.post("/bag/code", data={"code": "trail10"}).text)
    assert "Subtotal $178.00" in text
    seen = re.search(r"Discount \(TRAIL10\) -\$([\d.]+)", text)[1]
    assert seen in ("8.90", "17.80")
    return seen == "8.90"


@check("store-06")
def _(fixed):
    return "Standard delivery $7.95" in add(client("store", fixed), "harrier-trail-shoe", "42", "Rust")


@check("store-07")
def _(fixed):
    return "Moss, size XS" in add(client("store", fixed), "alder-rain-jacket", "L", "Moss")


@check("store-08")
def _(fixed):
    c = client("store", fixed, "customer")
    assert "Placed on March 4, 2026" in plain(c.get("/account/orders/NL-10482").text)
    return "NL-10482 April 3, 2026" in plain(c.get("/account/orders").text)


@check("store-09")
def _(fixed):
    return "Colin Hurst" in client("store", fixed, "customer").get("/account/orders/NL-10497").text


@check("store-10")
def _(fixed):
    return "<img src=x onerror=alert(1)>" in client("store", fixed).get("/shop", params={"q": "<img src=x onerror=alert(1)>"}).text


@check("store-11")
def _(fixed):
    return client("store", fixed).get("/shop?min=49.50").status_code == 500


@check("store-12", browser=True)
def _(tab):
    tab.goto("/product/alder-rain-jacket")
    tab.click(".thumb >> nth=1")
    unchanged = tab.get_attribute(".gallery__stage img", "src").endswith("-1.svg")
    assert unchanged == bool(tab.errors)
    return unchanged


# --- lms -----------------------------------------------------------------------------------------------------------

def right_answers(lab_client, cid, wrong=()):
    quiz = lab_client.app.state.lab.db.courses[cid].quiz
    return {f"a{i}": (q[2] + 1) % 3 if i in wrong else q[2] for i, q in enumerate(quiz)}


@check("lms-01")
def _(fixed):
    text = plain(client("lms", fixed, "student").get("/courses/python-basics").text)
    assert "3 من 8" in text
    return "43%" in text and "38%" not in text


@check("lms-02")
def _(fixed):
    c = client("lms", fixed, "student")
    r = c.post("/learn/python-basics/quiz", data=right_answers(c, "python-basics"))
    assert r.text.count('class="good"') == 5
    return "4 من 5" in r.text


@check("lms-03")
def _(fixed):
    c = client("lms", fixed, "student")
    r = c.post("/learn/python-basics/quiz", data=right_answers(c, "python-basics", wrong=(3, 4)))
    assert "3 من 5" in r.text and "60%" in r.text
    return "لم تجتز" in r.text


@check("lms-04")
def _(fixed):
    return "شهادة إتمام" in client("lms", fixed, "student").get("/certificate/python-basics").text


@check("lms-05")
def _(fixed):
    c = client("lms", fixed, "student")
    assert '<html lang="en" dir="ltr">' in c.get("/lang/en?next=/courses").text
    return '<html lang="en" dir="rtl">' in c.get("/learn/python-basics/2").text


@check("lms-06")
def _(fixed):
    return ">quiz.submit_answers<" in client("lms", fixed, "student").get("/learn/python-basics/quiz").text


@check("lms-07")
def _(fixed):
    html = client("lms", fixed).get("/courses?level=advanced").text
    assert html.count('class="tile"') == 2
    return "عدد الدورات: 9" in plain(html)


@check("lms-08", browser=True)
def _(tab):
    tab.goto("/courses/python-basics")
    tab.click("#t-who")
    assert tab.is_visible("#p-who")
    tab.click("#t-say")
    hidden = not tab.is_visible("#p-say")
    assert hidden == bool(tab.errors)
    return hidden


@check("lms-09")
def _(fixed):
    c = client("lms", fixed, "student")
    r = c.post("/me/settings", data={"name": "سارة المنصوري", "city": "الرياض", "bio": "جديد"})
    assert "تم حفظ التغييرات" in r.text and "جديد" in r.text
    return "الرياض" not in c.get("/me/settings").text


@check("lms-10")
def _(fixed):
    c = client("lms", fixed)
    assert "python-basics" in c.get("/courses", params={"q": "أساسيات"}).text
    return "python-basics" not in c.get("/courses", params={"q": "اساسيات"}).text


@check("lms-11", browser=True)
def _(tab):
    tab.login()
    tab.goto("/learn/python-basics/quiz")
    tab.click(".opt span >> nth=0")
    return not tab.is_checked("input[name=a0] >> nth=0")


@check("lms-12")
def _(fixed):
    c = client("lms", fixed, "student")
    codes = [c.get(re.search(r'href="(/files/[^"]+)"', c.get(f"/learn/python-basics/{n}").text)[1]).status_code for n in range(1, 9)]
    assert codes.count(200) >= 7
    return codes[3] == 404


# --- admin ---------------------------------------------------------------------------------------------------------

@check("admin-01")
def _(fixed):
    c = client("admin", fixed, "administrator")
    seen = [i for n in range(1, 6) for i in re.findall(r'class="mono">(\d+)', c.get(f"/people?page={n}").text)]
    assert "of 46" in c.get("/people").text and len(seen) == len(set(seen))
    return len(seen) < 46 and "1011" not in seen


@check("admin-02")
def _(fixed):
    rows = re.findall(r'class="n">\$([\d,.]+)', client("admin", fixed, "administrator").get("/orders?sort=amount&dir=asc").text)
    values = [float(x.replace(",", "")) for x in rows]
    assert len(values) == 10
    return values != sorted(values)


@check("admin-03")
def _(fixed):
    c = client("admin", fixed, "administrator")
    link = unescape(re.search(r'href="([^"]+)" rel="next"', c.get("/orders?status=on_hold").text)[1])
    return set(re.findall(r'class="pill s-(\w+)', c.get(link).text)) != {"on_hold"}


@check("admin-04")
def _(fixed):
    c = client("admin", fixed, "administrator")
    tile = re.search(r"Pending orders (\d+)", plain(c.get("/").text))[1]
    listed = re.search(r"of (\d+)", plain(c.get("/orders?status=pending").text))[1]
    return tile != listed


@check("admin-05")
def _(fixed):
    text = plain(client("admin", fixed, "administrator").get("/").text)

    def amount(pattern):
        return float(re.search(pattern + r" \$([\d,.]+)", text)[1].replace(",", ""))
    net, paid, shipped, refunded = amount("June 2026"), amount(r"Paid \d+"), amount(r"Shipped \d+"), amount(r"Refunded \d+")
    assert round(net - paid - shipped, 2) in (0, refunded) and refunded > 0
    return round(net - paid - shipped, 2) == refunded


def save_person(c, **change):
    return c.post("/people/1003", data={"name": "Chloe Kaya", "email": "chloe.kaya@harborline.example", "phone": "", "department": "Sales", **change})


@check("admin-06")
def _(fixed):
    c = client("admin", fixed, "administrator")
    now = re.search(r"<option selected>(\w+)", c.get("/people/1003").text)[1]
    other = "Finance" if now != "Finance" else "Support"
    assert "Changes saved." in save_person(c, department=other).text
    return f"<option selected>{now}" in c.get("/people/1003").text


@check("admin-07")
def _(fixed):
    c = client("admin", fixed, "administrator")
    saved = "Changes saved." in save_person(c, email="abc").text
    assert saved == ('value="abc"' in c.get("/people/1003").text)
    return saved


@check("admin-08")
def _(fixed):
    rows = list(csv.reader(io.StringIO(client("admin", fixed, "administrator").get("/orders/export").text)))
    assert len(rows) == 69 and len(rows[0]) == 6
    return any(len(r) != 6 for r in rows)


@check("admin-09")
def _(fixed):
    r = client("admin", fixed, "administrator").get("/orders/99999")
    assert r.status_code == (404 if fixed else 500)
    return "Traceback" in r.text and "DATABASE_URL" in r.text


@check("admin-10")
def _(fixed):
    return client("admin", fixed).get("/orders/export").text.startswith("order,customer")


@check("admin-11", browser=True)
def _(tab):
    tab.login()
    tab.goto("/people/1003")
    tab.click("text=Deactivate account")
    assert not tab.errors
    if tab.is_visible("#deactivate"):
        tab.click("#deactivate button.danger")
        assert "is now inactive" in tab.text_content(".toast")
        return False
    return True


CONTRAST = """el => {
  const lum = c => { const v = c.match(/[\\d.]+/g).slice(0, 3).map(x => x / 255).map(x => x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const s = getComputedStyle(el), a = lum(s.color), b = lum(s.backgroundColor);
  return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
}"""


@check("admin-12", browser=True)
def _(tab):
    tab.login()
    tab.goto("/orders")
    names = ["pending", "on_hold", "paid", "shipped", "refunded", "cancelled"]
    ratios = {}
    for name in names:
        tab.goto(f"/orders?status={name}")
        ratios[name] = tab.eval_on_selector(f".s-{name}", CONTRAST)
    assert all(v >= 4.5 for k, v in ratios.items() if k != "on_hold")
    return ratios["on_hold"] < 3


# --- saas ----------------------------------------------------------------------------------------------------------

BOARD = "/w/studio-north/board/website"


@check("saas-01", browser=True)
def _(tab):
    tab.login()
    tab.goto(BOARD)
    return int(tab.text_content(".col-done .count")) != tab.locator(".col-done .card").count()


@check("saas-02", browser=True)
def _(tab):
    tab.login()
    tab.goto("/w/studio-north/board/hiring")
    tab.click("text=New task")
    tab.fill("#tk-title", "Book the meeting room")
    tab.fill("#tk-due", "2026-09-15")
    tab.click("text=Create task")
    seen = tab.locator(".card", has_text="Book the meeting room").locator(".due").text_content()
    assert seen in ("14 Sep 2026", "15 Sep 2026")
    return seen == "14 Sep 2026"


@check("saas-03")
def _(fixed):
    c = client("saas", fixed, "owner")
    codes = [c.post("/api/w/studio-north/invites", json={"email": f"{x}@guest.example"}).status_code for x in "ab"]
    assert codes[0] == 201
    return codes[1] == 201


@check("saas-04", browser=True)
def _(tab):
    tab.login()
    tab.goto("/w/studio-north/members")
    tab.fill("#inv", "abc")
    tab.click("text=Send invitation")
    tab.wait_for_selector(".toast, .warn:not(:empty)")
    assert tab.locator("text=Invitation pending").count() == 0
    return tab.locator(".toast", has_text="Invitation sent").count() == 1


@check("saas-05", browser=True)
def _(tab):
    tab.login()
    tab.goto("/w/client-work/billing")
    tab.click("text=Yearly, save 20%")
    tab.wait_for_selector(".sum .big dd:has-text('per year')")
    seen = tab.text_content(".sum .big dd")
    assert seen in ("$691.20 per year", "$835.20 per year")
    return seen.startswith("$835")


@check("saas-06")
def _(fixed):
    c = client("saas", fixed, "owner")
    assert len(c.get("/api/w/client-work/search?q=budget").json()["results"]) == 2
    return len(c.get("/api/w/studio-north/search?q=budget").json()["results"]) > 0


@check("saas-07", browser=True)
def _(tab):
    tab.login()
    tab.goto(BOARD)
    tab.click("[aria-label='Actions for Collect customer quotes']")
    tab.click("text=Move to Done")
    tab.wait_for_selector(".col-done >> text=Collect customer quotes")
    tab.goto(BOARD)
    return tab.locator(".col-todo", has_text="Collect customer quotes").count() == 1


@check("saas-08", browser=True)
def _(tab):
    tab.login()
    tab.goto(BOARD)
    tab.click("text=Rewrite the home page headline")
    tab.wait_for_selector(".drawer")
    tab.goto(BOARD)
    tab.click("text=Choose a new icon set")
    tab.wait_for_timeout(500)
    closed = tab.locator(".drawer").count() == 0
    assert closed == bool(tab.errors)
    return closed


@check("saas-09", browser=True)
def _(tab):
    tab.login()
    tab.goto(BOARD)
    tab.click(".side >> text=Members")
    tab.wait_for_selector("h1:has-text('Members')")
    tab.go_back()
    tab.wait_for_timeout(500)
    assert urlsplit(tab.url).path == BOARD
    return tab.text_content("h1") == "Members"


@check("saas-10")
def _(fixed):
    c = client("saas", fixed, "owner")
    assert c.post("/api/w/studio-north/tasks", json={"project": "website", "title": "Café menu"}).status_code == 201
    codes = {c.post("/api/w/studio-north/tasks", json={"project": "website", "title": t}).status_code for t in ("مراجعة العقد", "Launch 🚀")}
    assert codes in ({201}, {500})
    return codes == {500}


@check("saas-11", browser=True)
def _(tab):
    tab.login()
    tab.goto(BOARD)
    tab.focus("[aria-label='Filter by assignee']")
    tab.keyboard.press("Tab")
    if tab.evaluate("document.activeElement.textContent") != "New task":
        return True
    tab.keyboard.press("Enter")
    assert tab.is_visible(".modal")
    return False


@check("saas-12", browser=True)
def _(tab):
    tab.login()
    tab.goto(BOARD)
    before = tab.locator(".card").count()
    tab.click("[aria-label='Actions for Contact form copy']")
    tab.click("text=Duplicate")
    tab.wait_for_timeout(600)
    assert not tab.errors
    return tab.locator(".card").count() == before


# --- roles ---------------------------------------------------------------------------------------------------------

@check("roles-01")
def _(fixed):
    c = client("roles", fixed, "member")
    assert "/admin/people" not in c.get("/home").text and c.get("/admin/activity").status_code == 403
    r = c.get("/admin/people")
    assert r.status_code == (403 if fixed else 200)
    return "janet@oakfield.example" in r.text


@check("roles-02")
def _(fixed):
    c = client("roles", fixed, "customer")
    assert "Oakfield" in c.get("/statements/4101").text and c.get("/documents").status_code == 403
    return "yousef@nakheel-trading.example" in c.get("/statements/4102").text


@check("roles-03")
def _(fixed):
    c = client("roles", fixed, "manager")
    offered = 'value="approved"' in c.get("/documents/707").text
    r = c.post("/documents/707/decide", data={"verdict": "approved"})
    assert offered == ("The document was approved." in r.text)
    return offered


@check("roles-04")
def _(fixed):
    r = client("roles", fixed, "manager").post("/documents/705/decide", data={"verdict": "returned", "reason": ""})
    return "The document was returned." in r.text


@check("roles-05")
def _(fixed):
    text = plain(client("roles", fixed, "manager").post("/documents/705/decide", data={"verdict": "approved"}).text)
    who = re.search(r"Approved by (\w+)", text)[1]
    assert who in ("Felix", "Tomas")
    return who == "Felix"


@check("roles-06")
def _(fixed):
    c = client("roles", fixed, "member")
    assert "Audit plan" in c.get("/documents?to=2026-06-01").text
    return "Audit plan" not in c.get("/documents?to=2026-05-31").text


@check("roles-07")
def _(fixed):
    return "<img src=x onerror=alert(1)>" in client("roles", fixed, "member").post("/documents/706/comments", data={"comment": "<img src=x onerror=alert(1)>"}).text


@check("roles-08")
def _(fixed):
    c = client("roles", fixed, "member")
    assert "Your session on this device has ended" in c.post("/sign-out").text
    return "Welcome, Aisha Karim" in c.get("/home").text


@check("roles-09")
def _(fixed):
    r = client("roles", fixed, "member").post("/profile", data={"name": "Aisha Karim", "phone": "+971 4 555 0103", "title": "Junior accountant"})
    assert ("Profile saved." in r.text) == fixed
    return "Enter your full name." in r.text


@check("roles-10")
def _(fixed):
    c = client("roles", fixed, "member")
    return c.get(re.search(r'href="([^"]+)">naming rules', c.get("/documents/new").text)[1]).status_code == 404


@check("roles-11")
def _(fixed):
    text = plain(client("roles", fixed, "customer", 1).get("/statements/4102").text)
    assert "-AED 2,000.00" in text
    due = re.search(r"Balance due AED ([\d,.]+)", text)[1]
    assert due in ("4,252.50", "2,252.50")
    return due == "4,252.50"


@check("roles-12")
def _(fixed):
    c = client("roles", fixed, "customer", 1)
    assert "شركة النخيل للتجارة" in c.get("/statements/4102").text
    return "شركة النخيل للتجارة" not in c.get("/statements/4102/print").text


# --- running the checks --------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def chromium():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class Served:
    """One lab behind a real port."""

    def __init__(self, lab, fixed):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.server = uvicorn.Server(uvicorn.Config(load(lab)(fixed=fixed), host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        for _ in range(200):
            if self.server.started:
                return self.url
            time.sleep(.02)
        raise RuntimeError("the lab did not start")

    def __exit__(self, *_):
        self.server.should_exit = True
        self.thread.join(5)


def open_tab(browser, url, lab, width=1280):
    ctx = browser.new_context(base_url=url, viewport={"width": width, "height": 800})
    tab = ctx.new_page()
    tab.set_default_timeout(8000)
    tab.errors = []
    tab.on("pageerror", lambda x: tab.errors.append(str(x)))

    def login(role=None, n=0):
        a = account(lab, role, n) if role else ACCOUNTS[lab]["accounts"][0]
        tab.goto(SIGN_IN[lab])
        tab.fill("[name=email]", a["email"])
        tab.fill("[name=password]", a["password"])
        tab.press("[name=password]", "Enter")
        tab.wait_for_url(lambda u: SIGN_IN[lab] not in u)
    tab.login = login
    return tab


def both_states(fault, chromium):
    lab = fault.split("-")[0]
    for fixed in (False, True):
        if fault not in BROWSER:
            yield fixed, CHECKS[fault](fixed)
            continue
        with Served(lab, fixed) as url:
            tab = open_tab(chromium, url, lab)
            # Rendering is asynchronous in the browser: wait for the network to settle after each navigation.
            goto = tab.goto
            tab.goto = lambda path, goto=goto: goto(path, wait_until="networkidle")
            seen = CHECKS[fault](tab)
            tab.context.close()
        yield fixed, seen


@pytest.mark.parametrize("fault", [a["id"] for lab in LABS for a in ANSWERS[lab] if a["id"] not in BROWSER])
def test_fault_is_present_then_repaired(fault):
    assert dict(both_states(fault, None)) == {False: True, True: False}


@pytest.mark.browser
@pytest.mark.parametrize("fault", [a["id"] for lab in LABS for a in ANSWERS[lab] if a["id"] in BROWSER])
def test_fault_is_present_then_repaired_in_browser(fault, chromium):
    assert dict(both_states(fault, chromium)) == {False: True, True: False}


# --- the answer keys -----------------------------------------------------------------------------------------------

def matches(answer, text):
    return all(any(w.lower() in text.lower() for w in group) for group in answer["match"]["any_keywords"])


@pytest.mark.parametrize("lab", LABS)
def test_answer_key_is_complete(lab):
    keys = {"id", "title", "description", "category", "severity", "difficulty", "where", "needs_login", "steps", "observable", "expected", "match"}
    rows = ANSWERS[lab]
    assert 8 <= len(rows) <= 12 and len({a["id"] for a in rows}) == len(rows)
    assert {a["id"] for a in rows} == {k for k in CHECKS if k.startswith(lab)}
    assert sum(a["difficulty"] == "hard" for a in rows) >= 2
    roles = {a["role"] for a in ACCOUNTS[lab]["accounts"]} | {None}
    for a in rows:
        assert set(a) == keys and a["needs_login"] in roles
        assert a["severity"] in ("low", "medium", "high", "critical") and a["difficulty"] in ("easy", "medium", "hard")
        re.compile(a["where"])
        re.compile(a["match"]["url_regex"])


@pytest.mark.parametrize("lab", LABS)
def test_keywords_find_their_own_fault_only(lab):
    for a in ANSWERS[lab]:
        said = f"{a['title']}. {a['description']}"
        hits = [b["id"] for b in ANSWERS[lab] if matches(b, said) and b["where"].split("/")[1:2] == a["where"].split("/")[1:2]]
        assert hits == [a["id"]]


# --- the pages as a whole ------------------------------------------------------------------------------------------

class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links, self.images, self.controls, self.labels, self.ids, self.lang = [], [], [], set(), [], None
        self.depth = 0
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "label":
            self.depth += 1
            self.labels.add(a.get("for"))
        if tag in ("a", "link") and a.get("href"):
            self.links.append(a["href"])
        if tag in ("img", "script") and a.get("src"):
            self.links.append(a["src"])
        if tag == "img":
            self.images.append(a)
        if tag in ("input", "select", "textarea") and a.get("type") not in ("hidden", "submit"):
            self.controls.append((a, self.depth > 0))

    def handle_endtag(self, tag):
        if tag == "label":
            self.depth -= 1


def crawl(c, start="/"):
    """Follow every same-site link with GET, up to 25 queries per page; yields (address, response)."""
    todo, seen, times = [start], set(), Counter()
    while todo:
        path = todo.pop(0)
        page = path.split("?")[0]
        if path in seen or times[page] >= 25:
            continue
        seen.add(path)
        times[page] += 1
        r = c.get(path)
        yield path, r
        if r.headers["content-type"].startswith("text/html"):
            for link in Page(r.text).links:
                full = urlsplit(urljoin(str(r.url), link))
                if full.netloc == "127.0.0.1" and full.scheme == "http" and not full.path.startswith("/lang/"):
                    todo.append(full.path + (f"?{full.query}" if full.query else ""))


def visitors(lab):
    found = [(None, 0)]
    for a in ACCOUNTS[lab]["accounts"]:
        found.append((a["role"], sum(r == a["role"] for r, _ in found)))
    return found


@pytest.mark.parametrize("lab", LABS)
def test_repaired_state_is_clean(lab):
    for role, n in visitors(lab):
        c = client(lab, True, role, n)
        for path, r in crawl(c):
            assert r.status_code == 200, f"{role}: {path} gives {r.status_code}"
            for header in ("content-security-policy", "x-content-type-options", "referrer-policy", "x-frame-options"):
                assert header in r.headers
            assert "script-src" in r.headers["content-security-policy"] or "default-src 'self'" in r.headers["content-security-policy"]
            if not r.headers["content-type"].startswith("text/html"):
                continue
            page = Page(r.text)
            assert page.lang and "<title>" in r.text
            assert all("alt" in i for i in page.images), path
            assert len(page.ids) == len(set(page.ids)), path
            for a, wrapped in page.controls:
                assert wrapped or a.get("aria-label") or a.get("id") in page.labels, (path, a)


# Links that lead nowhere in the faulty state must all be part of the answer key.
KNOWN_DEAD = {"store": "/help/size-chart", "lms": "/files/python-basics-4-v2.txt", "roles": "/about/naming-policy"}


@pytest.mark.parametrize("lab", LABS)
def test_faulty_state_has_no_other_broken_address(lab):
    dead = set()
    for role, n in visitors(lab):
        dead |= {path for path, r in crawl(client(lab, False, role, n)) if r.status_code != 200}
    assert dead == ({KNOWN_DEAD[lab]} if lab in KNOWN_DEAD else set())


GIVEAWAY = re.compile(r"\b(defects?|bugs?|buggy|seeded|labs?|intentional(ly)?|vulnerab\w+|deliberate(ly)?|broken|faulty|fixme|todo:?\s+fix)\b", re.I)


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("lab", LABS)
def test_nothing_served_gives_the_game_away(lab, fixed):
    for role, n in visitors(lab):
        c = client(lab, fixed, role, n)
        extra = ["/nowhere", "/orders/99999", "/robots.txt", "/favicon.ico"]
        for path, r in [*crawl(c), *((p, c.get(p)) for p in extra)]:
            assert not GIVEAWAY.search(r.text), (path, GIVEAWAY.search(r.text))
            assert "<!--" not in r.text and "#if" not in r.text
            assert not any(GIVEAWAY.search(f"{k} {v}") for k, v in r.headers.items())
    for path in ("/docs", "/openapi.json", "/redoc"):
        assert c.get(path).status_code == 404


@pytest.mark.parametrize("lab", LABS)
def test_both_states_have_the_same_screens(lab):
    def screens(fixed):
        c = client(lab, fixed, ACCOUNTS[lab]["accounts"][0]["role"])
        return {re.sub(r"\d+", "N", p.split("?")[0]) for p, r in crawl(c) if r.headers["content-type"].startswith("text/html") and r.status_code == 200}
    assert screens(False) ^ screens(True) <= {"/help/sizing", "/about/naming"}


@pytest.mark.parametrize("lab", LABS)
def test_reset_restores_the_start_and_only_answers_locally(lab):
    c = client(lab, False, ACCOUNTS[lab]["accounts"][0]["role"])
    state = c.app.state.lab
    before = repr(state.seed())
    assert repr(state.db) == before
    if lab == "store":
        c.post("/newsletter", data={"email": "a@b.example"})
        assert repr(state.db) != before
    assert c.get("/__lab/reset").status_code == 404
    assert c.post("/__lab/reset").status_code == 204
    assert repr(state.db) == before and not state.sessions
    away = TestClient(c.app, client=("203.0.113.9", 40000))
    assert away.post("/__lab/reset").status_code == 404


@pytest.mark.parametrize("lab", LABS)
def test_head_requests_answer_like_get(lab):
    assert client(lab, True).head("/").status_code == 200


TOUR = {
    "store": [(None, ["/", "/shop", "/shop?q=boots", "/product/granite-hiking-boot", "/help/sizing", "/register"]), ("customer", ["/account", "/account/orders", "/account/orders/NL-10533", "/account/details"])],
    "lms": [(None, ["/", "/courses", "/signup"]), ("student", ["/me", "/courses/python-basics", "/learn/python-basics/4", "/learn/python-basics/quiz", "/certificate/ui-design", "/me/settings", "/lang/en?next=/learn/python-basics/4", "/courses"])],
    "admin": [("administrator", ["/", "/orders?status=on_hold", "/orders/50213", "/people?page=2", "/people/1003"])],
    "saas": [("owner", [BOARD, BOARD + "?task=104", "/w/client-work/members", "/w/client-work/settings", "/w/client-work/billing"])],
    "roles": [("admin", ["/home", "/documents", "/documents/705", "/approvals", "/admin/people", "/admin/activity"]), ("customer", ["/home", "/statements/4101", "/statements/4101/print", "/requests"])],
}


# Text contrast, names of controls, broken images and heading order, as computed by the browser.
AUDIT = r"""()=>{const out=[];
  const P=c=>{const m=c.match(/[\d.]+/g).map(Number);return m.length>3?m:[...m,1]};
  const lum=c=>{const v=c.slice(0,3).map(x=>x/255).map(x=>x<=.03928?x/12.92:((x+.055)/1.055)**2.4);return .2126*v[0]+.7152*v[1]+.0722*v[2]};
  const bg=el=>{for(;el;el=el.parentElement){const s=getComputedStyle(el);if(s.backgroundImage!=='none')return null;const c=P(s.backgroundColor);if(c[3]>=.99)return c}return [255,255,255,1]};
  const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  while(w.nextNode()){const t=w.currentNode,el=t.parentElement;if(!t.textContent.trim()||!el.getClientRects().length||el.closest('[inert]'))continue;const b=bg(el);if(!b)continue;const f=P(getComputedStyle(el).color);const a=lum(f),c=lum(b);const r=(Math.max(a,c)+.05)/(Math.min(a,c)+.05);if(r<4.5)out.push('contrast '+r.toFixed(2)+' '+t.textContent.trim().slice(0,30))}
  document.querySelectorAll('button,a,[role=button]').forEach(b=>{if(b.getClientRects().length&&!(b.textContent.trim()||b.getAttribute('aria-label')||b.querySelector('img[alt]:not([alt=""])')))out.push('noname '+b.outerHTML.slice(0,80))});
  document.querySelectorAll('input:not([type=hidden]),select,textarea').forEach(b=>{if(!b.labels.length&&!b.getAttribute('aria-label'))out.push('nolabel '+b.outerHTML.slice(0,80))});
  if(document.querySelectorAll('h1').length!==1)out.push('h1 count '+document.querySelectorAll('h1').length);
  document.querySelectorAll('img').forEach(i=>{if(i.complete&&!i.naturalWidth)out.push('img broken '+i.src)});
  let last=0;document.querySelectorAll('h1,h2,h3,h4').forEach(h=>{const n=+h.tagName[1];if(last&&n>last+1)out.push('heading jump '+last+'>'+n+' '+h.textContent.slice(0,20));last=n});
  return [...new Set(out)]}"""


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
@pytest.mark.parametrize("lab", LABS)
def test_repaired_pages_run_without_errors_or_overflow(lab, width, chromium):
    with Served(lab, True) as url:
        for role, paths in TOUR[lab]:
            tab = open_tab(chromium, url, lab, width)
            noise, outside = [], []
            tab.on("console", lambda m: noise.append(m.text) if m.type in ("error", "warning") else None)
            tab.on("request", lambda r: outside.append(r.url) if not r.url.startswith((url, "data:")) else None)
            if role:
                tab.login(role)
            for path in paths:
                tab.goto(path, wait_until="networkidle")
                assert tab.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, path
                assert tab.evaluate(AUDIT) == [], path
            assert not tab.errors and not noise and not outside
            tab.context.close()
