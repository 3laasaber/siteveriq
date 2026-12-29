"""The clinic, rental, forum and finance labs: every fault is there, is gone in the repaired state, and nothing else is wrong."""

import csv
import io
import json
import re
import socket
import threading
import time
from datetime import date, timedelta
from html import unescape

import pytest
import uvicorn

from labs import LABS as ALL, load
from labs.bench import matches as bench_matches
from labs.clinic import DAYS
from tests.test_labs import ACCOUNTS, AUDIT, GIVEAWAY, HERE, SIGN_IN, Page, account, client, crawl, plain, visitors

LABS = ALL[5:9]
ANSWERS = {lab: json.loads((HERE / "answers" / f"{lab}.json").read_text("utf-8")) for lab in LABS}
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


def iso(n):
    return (date.today() + timedelta(n)).isoformat()


def ids(pattern, html):
    return re.findall(pattern, unescape(html))


# --- clinic --------------------------------------------------------------------------------------------------------

def free_slots(c, slug="lina-bakhit"):
    """Free times on the first days of a doctor, without Fridays."""
    days = [d for d in ids(rf"/doctors/{slug}\?date=([\d-]+)", c.get(f"/doctors/{slug}").text) if date.fromisoformat(d).weekday() != 4]
    return [s for d in days[:3] for s in ids(rf"/book/{slug}\?slot=([\dT:-]+)", c.get(f"/doctors/{slug}?date={d}").text)]


def reserve(c, slot, slug="lina-bakhit"):
    return c.post(f"/book/{slug}?slot={slot}", data={"reason": "Yearly check", "phone": "+966500000142"})


def upcoming(c):
    return ids(r"/appointments/(\d+)", c.get("/appointments").text.split("<h2>")[1])


@check("clinic-01")
def _(fixed):
    c = client("clinic", fixed, "patient")
    slot = free_slots(c)[0]
    assert "/appointments/" in str(reserve(c, slot).url)
    still = slot in free_slots(c)
    c.post("/logout")
    omar = account("clinic", "patient", 1)
    c.post("/login", data={"email": omar["email"], "password": omar["password"]})
    twice = "/appointments/" in str(reserve(c, slot).url)
    assert still == twice
    return twice


@check("clinic-02")
def _(fixed):
    c = client("clinic", fixed, "patient")
    before = upcoming(c)
    slot = next(s for s in free_slots(c, "amal-zaydan"))
    r = c.post(f"/appointments/{before[0]}/change", data={"slot": slot})
    assert "نقل موعدك" in r.text
    return len(upcoming(c)) == len(before) + 1


@check("clinic-03")
def _(fixed):
    c = client("clinic", fixed, "patient")
    assert "HbA1c" not in c.get("/results").text and c.get("/results/7101").status_code == 200
    return "عمر باوزير" in c.get("/results/7102").text


@check("clinic-04")
def _(fixed):
    c = client("clinic", fixed)
    c.get("/lang/en")
    assert "Enter your name." in c.post("/contact", data={}).text
    c.get("/lang/ar")
    page = c.post("/contact", data={})
    assert page.status_code == 422
    return "Enter your name." in page.text


@check("clinic-05")
def _(fixed):
    c = client("clinic", fixed, "patient")
    wrong = 0
    for vid in ids(r"/appointments/(\d+)", c.get("/appointments").text):
        day = c.app.state.lab.db["visits"][int(vid)]["day"]
        wrong += DAYS["ar"][date.fromisoformat(day).weekday()] not in plain(c.get(f"/appointments/{vid}").text.split("<h1>")[1].split("<footer>")[0])
    c.get("/lang/en")
    assert DAYS["en"][date.fromisoformat(day).weekday()] in c.get(f"/appointments/{vid}").text
    return wrong > 0


@check("clinic-06")
def _(fixed):
    c = client("clinic", fixed, "patient")
    r = c.post("/profile", data={"name": "Huda", "born": iso(900), "phone": "+966500000142", "emergency": ""})
    return r.status_code == 200 and "-3" in plain(r.text)


@check("clinic-07")
def _(fixed):
    c = client("clinic", fixed)
    assert all("/doctors/" in c.get(f"/doctors?speciality={k}").text for k in ("family", "pediatrics", "dentistry", "cardiology"))
    return "hatim-ruwaili" in c.get("/doctors").text and "hatim-ruwaili" not in c.get("/doctors?speciality=dermatology").text


@check("clinic-08")
def _(fixed):
    page = Page(client("clinic", fixed).get("/contact").text)
    assert len(page.controls) == 3
    return not any(wrapped or a.get("id") in page.labels for a, wrapped in page.controls)


@check("clinic-09")
def _(fixed):
    c = client("clinic", fixed, "receptionist")
    assert c.get("/reception/patients", params={"q": "huda"}).text.count("/reception/patients/") == 1
    r = c.get("/reception/patients", params={"q": "+966500000142"})
    assert r.status_code == 500 or "/reception/patients/1\"" in r.text
    return r.status_code == 500


@check("clinic-10")
def _(fixed):
    c = client("clinic", fixed, "patient")
    friday = next(iso(n) for n in range(1, 8) if (date.today() + timedelta(n)).weekday() == 4)
    slots = [s for slug in ("lina-bakhit", "salma-alharthy") for s in ids(rf"/book/{slug}\?slot=({friday}T[\d:]+)", c.get(f"/doctors/{slug}?date={friday}").text)]
    assert "الجمعة: مغلق" in c.get("/").text
    return bool(slots) and "/appointments/" in str(reserve(c, slots[0]).url)


@check("clinic-11")
def _(fixed):
    c = client("clinic", fixed, "patient")
    offered = "/appointments/3001/cancel" in c.get("/appointments/3001").text
    c.post("/appointments/3001/cancel")
    gone = c.app.state.lab.db["visits"][3001]["status"] == "cancelled"
    assert offered == gone
    return gone


@check("clinic-12")
def _(fixed):
    c = client("clinic", fixed, "patient")
    r = c.post("/profile", data={"name": "هدى السالمي", "born": "1988-04-12", "phone": "+966500000999", "emergency": "+966500000888"})
    assert "تم حفظ بياناتك" in r.text and "+966500000999" in r.text
    return "+966500000888" not in c.get("/profile").text


# --- rental --------------------------------------------------------------------------------------------------------

def draft(c, slug="casa-tamarindo", first=60, nights=3, guests=2, extras=()):
    r = c.post(f"/book/{slug}/1", data={"checkin": iso(first), "checkout": iso(first + nights), "guests": str(guests)})
    if str(r.url).endswith("/2"):
        c.post(f"/book/{slug}/2", data={"extra": list(extras)})
        c.post(f"/book/{slug}/3", data={"name": "Elena Prats", "phone": "+34 600 000 111"})
    return r


@check("rental-01")
def _(fixed):
    c = client("rental", fixed)
    prices = [h["price"] for h in c.get("/api/homes?sort=price").json()["homes"]]
    assert len(prices) == 10
    return prices != sorted(prices)


@check("rental-02")
def _(fixed):
    c = client("rental", fixed, "guest")
    dates = {"checkin": iso(11), "checkout": iso(14)}
    assert "not free" in c.get("/stays/casa-tamarindo", params={"checkin": iso(13), "checkout": iso(15)}).text
    assert "Reserve" in c.get("/stays/casa-tamarindo", params={"checkin": iso(8), "checkout": iso(12)}).text
    listed = "casa-tamarindo" in c.get("/api/homes", params=dates).text
    booked = str(draft(c, first=11).url).endswith("/2")
    assert listed == booked == ("Reserve" in c.get("/stays/casa-tamarindo", params=dates).text)
    return booked


@check("rental-03")
def _(fixed):
    c = client("rental", fixed)
    seen = {n: "Weekly discount" in c.get("/stays/casa-tamarindo", params={"checkin": iso(60), "checkout": iso(60 + n)}).text for n in (6, 7, 8)}
    assert not seen[6] and seen[8]
    return not seen[7]


@check("rental-04")
def _(fixed):
    c = client("rental", fixed, "guest")
    draft(c, extras=["bikes", "cot"])
    assert "Two bicycles" in c.get("/book/casa-tamarindo/4").text
    c.post("/book/casa-tamarindo/2", data={"extra": ["cot"]})
    last = c.get("/book/casa-tamarindo/4").text
    assert "Baby cot" in last
    return "Two bicycles" in last


@check("rental-05")
def _(fixed):
    r = draft(client("rental", fixed, "guest"), "patio-azul", guests=9)
    assert str(r.url).endswith("/2") or "sleeps at most 2" in r.text
    return str(r.url).endswith("/2")


@check("rental-06")
def _(fixed):
    c = client("rental", fixed, "guest")
    draft(c)
    ref = str(c.post("/book/casa-tamarindo/4").url).split("/")[-1]
    card = {"card": "4000 0000 0000 0002", "expiry": "08/39", "cvc": "123"}
    assert "Awaiting payment" in c.get(f"/trips/{ref}").text
    assert "declined" in c.post(f"/pay/{ref}", data=card).text
    page = c.get(f"/trips/{ref}").text
    if "Awaiting payment" in page:
        assert "Confirmed" in c.post(f"/pay/{ref}", data={**card, "card": "4242424242424242"}).text
    return "Confirmed" in page


@check("rental-07")
def _(fixed):
    return any({"door_code", "host_phone"} & set(h) for h in client("rental", fixed).get("/api/homes").json()["homes"])


@check("rental-08", browser=True)
def _(tab):
    tab.goto("/stays")
    tab.wait_for_selector(".heart")
    tab.locator(".heart").first.click()
    tab.wait_for_selector(".heart.on")
    return tab.get_by_role("button", name=re.compile("Save")).count() == 0


@check("rental-09", browser=True)
def _(tab):
    tab.goto("/stays")
    tab.locator(".pin").first.dispatch_event("click")
    return tab.locator("#pt").inner_text() not in tab.locator(".pin").first.get_attribute("aria-label")


@check("rental-10")
def _(fixed):
    c = client("rental", fixed, "guest")
    page = c.get("/trips/MS-1043").text
    assert "715" in page
    return "$715" in page


@check("rental-11", browser=True)
def _(tab):
    tab.set_viewport_size({"width": 390, "height": 800})
    tab.goto("/stays/casa-tamarindo")
    return tab.evaluate("document.documentElement.scrollWidth - innerWidth") > 100


@check("rental-12", browser=True)
def _(tab):
    tab.goto("/stays?max=20")
    tab.wait_for_load_state("networkidle")
    text = tab.locator("#summary").inner_text()
    assert "Loading" in text or "No homes match" in text
    return "Loading" in text


# --- forum ---------------------------------------------------------------------------------------------------------

@check("forum-01")
def _(fixed):
    c = client("forum", fixed, "member")
    scores = [c.post("/api/vote/1001", data={"way": "up"}).json()["score"] for _ in range(3)]
    return scores[2] - scores[0] == 2


@check("forum-02")
def _(fixed):
    c = client("forum", fixed, "member")
    c.post("/settings", data={"email": "fay@solderpost.example", "bio": "<img src=x onerror=alert(1)>"})
    page = c.get("/u/ferrite_fay").text
    assert "onerror" in page
    return "<img src=x" in page


@check("forum-03")
def _(fixed):
    c = client("forum", fixed)
    first = c.get("/")
    told = int(re.search(r"(\d+) threads", first.text)[1])
    seen = {t for n in range(1, 4) for t in ids(r'<h2>.*?"/t/(\d+)"', c.get(f"/?page={n}").text)}
    return len(seen) < told


@check("forum-04")
def _(fixed):
    c = client("forum", fixed, "member")
    assert c.get("/notifications").text.count("class=dot") == 2
    assert c.post("/api/notifications/read").status_code == 200
    return "class=dot" in c.get("/notifications").text


@check("forum-05")
def _(fixed):
    c = client("forum", fixed, "member")
    assert "/post/1001/edit" not in c.get("/t/101").text
    opened = c.get("/post/1001/edit").status_code == 200
    c.post("/post/1001/edit", data={"text": "Changed by somebody"})
    changed = "Changed by somebody" in c.get("/t/101").text
    assert opened == changed
    return changed


@check("forum-06")
def _(fixed):
    c = client("forum", fixed)
    assert "tilda.oke@post.example" in c.get("/u/tinwhisker").text
    return "fay@solderpost.example" in c.get("/u/ferrite_fay").text


@check("forum-07")
def _(fixed):
    c = client("forum", fixed, "member")
    page = c.get("/t/113").text
    c.post("/t/113", data={"text": "One more thing to add"})
    taken = "One more thing" in c.get("/t/113").text
    assert "This thread is locked" in page and ("Post reply" in page) == taken
    return taken


@check("forum-08")
def _(fixed):
    page = plain(client("forum", fixed).get("/?tab=unanswered").text)
    assert "0 replies" in page
    return "1 reply" in page


@check("forum-09")
def _(fixed):
    r = client("forum", fixed, "member").post("/new", data={"board": "tools", "title": "Iron", "text": "My iron takes ten minutes to heat up."})
    assert r.status_code == 422 and "at least 10 characters" in r.text
    return "takes ten minutes" not in r.text


@check("forum-10")
def _(fixed):
    page = client("forum", fixed).get("/search?q=cassette").text
    assert "a fair price for a cassette" in page
    return "What&amp;#x27;s" in page


@check("forum-11", browser=True)
def _(tab):
    tab.goto("/")
    return any(x.startswith("contrast") for x in tab.evaluate(AUDIT))


@check("forum-12")
def _(fixed):
    c = client("forum", fixed)
    links = {x for n in (1, 2, 3) for x in ids(r'"(/t/\d+\?page=\d+)#p\d+">Last reply', c.get(f"/?page={n}").text)}
    assert len(links) > 10
    return any(c.get(x).status_code == 404 for x in links)


# --- finance -------------------------------------------------------------------------------------------------------

def cents(text):
    return round(float(text.replace("£", "").replace(",", "").replace("−", "-")) * 100)


def sheet(html):
    """The rows of the first table in the page as lists of text."""
    return [[plain(x).strip() for x in re.findall(r"<t[hd].*?</t[hd]>", row, re.S)] for row in re.findall(r"<tr.*?</tr>", html, re.S)]


@check("finance-01")
def _(fixed):
    rows = sheet(client("finance", fixed, "accountant").get("/invoices?customer=5").text)
    assert len(rows) == 6
    return sum(cents(r[5]) for r in rows[1:-1]) != cents(rows[-1][1])


@check("finance-02")
def _(fixed):
    rows = {r[0]: r[-1] for r in sheet(client("finance", fixed, "accountant").get("/invoices/2033").text)}
    net, cut = cents(rows["Subtotal"]), cents(rows["Discount, 10%"])
    vat = cents(rows["VAT, 20% of the amount after discount"])
    assert net == 74000 and cents(rows["Total"]) == net + cut + vat
    return vat != round((net + cut) * 0.2)


@check("finance-03")
def _(fixed):
    c = client("finance", fixed, "accountant")
    assert "Payment of £50.00 recorded" in c.post("/invoices/2044/payment", data={"amount": "50"}).text
    r = c.post("/invoices/2044/payment", data={"amount": "99999"})
    assert r.status_code == 422 or "−£" in r.text
    return r.status_code == 200


@check("finance-04")
def _(fixed):
    c = client("finance", fixed, "accountant")
    page = c.get("/approvals").text
    c.post("/approvals/510", data={"answer": "approved"})
    done = c.app.state.lab.db["expenses"][510]["status"] == "approved"
    assert ("/approvals/510" in page) == done and "/approvals/511" in page
    return done


@check("finance-05")
def _(fixed):
    c = client("finance", fixed, "employee")
    assert c.get("/invoices").status_code == 403
    return "INV-2031" in c.get("/invoices/export.csv").text


@check("finance-06")
def _(fixed):
    rows = list(csv.reader(io.StringIO(client("finance", fixed, "accountant").get("/invoices/export.csv").text)))
    assert len(rows) == 25 and len(rows[0]) == 9
    return any(len(r) != 9 for r in rows)


@check("finance-07")
def _(fixed):
    c, year = client("finance", fixed, "employee"), date.today().year - 1
    page = c.post("/import", data={"rows": f"04/03/{year},Timberline Supplies,Materials,12.50\n25/03/{year},Edge Tool Works,Tools,8.00"}).text
    assert f"25 Mar {year}" in page
    return f"3 Apr {year}" in page and f"4 Mar {year}" not in page.replace(f"25 Mar {year}", "")


@check("finance-08")
def _(fixed):
    c = client("finance", fixed, "accountant")
    day = c.app.state.lab.db["invoices"][2034]["on"]
    assert "INV-2034" in c.get(f"/invoices?from={day}&to={iso(0)}&customer=4").text
    return "INV-2034" not in c.get(f"/invoices?from={day}&to={day}").text


def spend(c, amount):
    return c.post("/expenses/new", data={"supplier": "Paperclip & Co", "on": iso(-2), "category": "Office", "amount": amount})


@check("finance-09")
def _(fixed):
    c = client("finance", fixed, "employee")
    assert "£50.25" in spend(c, "50.25").text and spend(c, "abc").status_code == spend(c, "0").status_code == 422
    r = spend(c, "-50")
    return r.status_code == 200 and "−£50.00" in r.text


@check("finance-10")
def _(fixed):
    rows = sheet(client("finance", fixed, "employee").get("/expenses").text)
    assert rows[0][4] == "Status"
    return all(r[4] == "" for r in rows[1:-1])


@check("finance-11")
def _(fixed):
    r = spend(client("finance", fixed, "employee"), "1,200.50")
    assert r.status_code == 500 or "£1,200.50" in r.text
    return r.status_code == 500


@check("finance-12")
def _(fixed):
    page = client("finance", fixed, "accountant").get("/invoices?status=paid").text
    link = next(x for x in ids(r'href="(/invoices\?[^"]*page=2)"', page))
    return "status=paid" not in link


# --- a real browser ------------------------------------------------------------------------------------------------

class Served:
    def __init__(self, lab, fixed):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.server = uvicorn.Server(uvicorn.Config(load(lab)(fixed=fixed), host="127.0.0.1", port=self.port, log_level="error", timeout_graceful_shutdown=1))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        while not self.server.started:
            time.sleep(0.05)
        return f"http://127.0.0.1:{self.port}"

    def __exit__(self, *_):
        self.server.should_exit = True
        self.thread.join(5)


@pytest.fixture(scope="module")
def chromium():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


# --- the faults ----------------------------------------------------------------------------------------------------

def names(browser):
    return [a["id"] for lab in LABS for a in ANSWERS[lab] if (a["id"] in BROWSER) == browser]


@pytest.mark.parametrize("fault", names(False))
def test_present_then_repaired(fault):
    assert [CHECKS[fault](fixed) for fixed in (False, True)] == [True, False]


@pytest.mark.browser
@pytest.mark.parametrize("fault", names(True))
def test_present_then_repaired_in_browser(fault, chromium):
    seen = []
    for fixed in (False, True):
        with Served(fault.split("-")[0], fixed) as url:
            tab = chromium.new_page(base_url=url)
            seen.append(CHECKS[fault](tab))
            tab.close()
    assert seen == [True, False]


# --- the answer keys -----------------------------------------------------------------------------------------------

def finding(title, detail, url):
    return {"title": title, "detail": detail, "url": "http://127.0.0.1:9000" + url, "evidence": {}}


@pytest.mark.parametrize("lab", LABS)
def test_answer_key_is_complete(lab):
    keys = {"id", "title", "description", "category", "severity", "difficulty", "where", "needs_login", "steps", "observable", "expected", "match"}
    rows = ANSWERS[lab]
    assert [a["id"] for a in rows] == [f"{lab}-{n:02}" for n in range(1, 13)] and {a["id"] for a in rows} == {k for k in CHECKS if k.startswith(lab)}
    assert {a["difficulty"] for a in rows} == {"easy", "medium", "hard"}
    for a in rows:
        assert set(a) == keys and a["needs_login"] in {x["role"] for x in ACCOUNTS[lab]["accounts"]} | {None}
        assert a["severity"] in ("low", "medium", "high", "critical")
        re.compile(a["where"])
        assert re.compile(a["match"]["url_regex"])


# Other words for the same faults, as a tester could write them.
REWORDED = {
    "clinic-01": ("Double booking is possible", "Two patients were able to reserve the same slot", "/book/lina-bakhit?slot=2027-01-04T09:30"),
    "clinic-02": ("Rescheduling creates a duplicate", "After rescheduling, both visits are listed", "/appointments"),
    "clinic-03": ("IDOR on lab results", "Another patient's medical data is returned", "/results/7102"),
    "clinic-04": ("Mixed languages in the form", "Validation text is English in the Arabic interface", "/register"),
    "clinic-05": ("Date mismatch", "The page says الثلاثاء but the date is a Monday, so it does not match", "/appointments/3003"),
    "clinic-06": ("Future birth date saved", "The profile shows a negative age", "/profile"),
    "clinic-07": ("Skin filter returns nothing", "The list is empty although two doctors exist", "/doctors?speciality=dermatology"),
    "clinic-08": ("Inputs without accessible name", "Only a placeholder is present on the form", "/contact"),
    "clinic-09": ("HTTP 500 on patient search", "A query beginning with + fails", "/reception/patients?q=%2B966"),
    "clinic-10": ("Friday booking accepted", "The clinic is closed that day", "/doctors/salma-alharthy?date=2027-01-01"),
    "clinic-11": ("Completed appointment can be cancelled", "The status of the past visit changes", "/appointments/3001"),
    "clinic-12": ("Emergency contact not persisted", "The success message is shown but the value reverts", "/profile"),
    "rental-01": ("Price sort is lexicographic", "€95 is listed after €540 when ordering low to high", "/stays?sort=price"),
    "rental-02": ("Overlapping dates can be reserved", "The stay runs into an existing booking", "/book/casa-tamarindo/1"),
    "rental-03": ("Weekly discount not applied", "A stay of 7 nights is charged in full, without the 10% reduction", "/stays/patio-azul?checkin=2027-03-01&checkout=2027-03-08"),
    "rental-04": ("Unticked extra remains in the total", "The bicycles are still charged after I uncheck them", "/book/casa-tamarindo/2"),
    "rental-05": ("Capacity is not enforced", "9 guests can book a home that sleeps 2", "/book/patio-azul/1"),
    "rental-06": ("Declined card, confirmed trip", "The booking is confirmed although the payment failed", "/trips/MS-1044"),
    "rental-07": ("Sensitive data in the API", "The JSON response includes door_code for each home", "/api/homes"),
    "rental-08": ("Favourite icon is not keyboard accessible", "It is a div without a role", "/stays"),
    "rental-09": ("Wrong home opens from the map", "The marker for Pinar Alto shows a different home", "/stays"),
    "rental-10": ("Inconsistent currency", "The trip is shown in $ but was paid in euros", "/trips/MS-1043"),
    "rental-11": ("Horizontal scrolling on mobile", "The content overflows at 390 px", "/stays/pinar-alto"),
    "rental-12": ("Endless loading state", "A filter without matching homes never shows an empty state", "/stays?max=20"),
    "forum-01": ("Unlimited voting", "The same user can upvote many times", "/t/101"),
    "forum-02": ("Stored XSS", "Script saved in the bio is executed", "/u/ferrite_fay"),
    "forum-03": ("Pagination drops an item", "One thread is missing between pages", "/?page=2"),
    "forum-04": ("Mark all as read does not persist", "Notifications are unread after a refresh", "/notifications"),
    "forum-05": ("Broken access control on edit", "A member can modify a post by another user", "/post/1001/edit"),
    "forum-06": ("Private email exposed", "The address is displayed despite the privacy setting", "/u/marek_ohm"),
    "forum-07": ("Reply accepted in a locked thread", "The thread is closed but the form works", "/t/113"),
    "forum-08": ("Unanswered tab is wrong", "It shows threads that have 1 reply", "/?tab=unanswered"),
    "forum-09": ("Form is cleared on error", "The description I typed disappears", "/new"),
    "forum-10": ("HTML entities in search results", "The title shows &amp;", "/search?q=solder"),
    "forum-11": ("Low contrast text", "The meta line is light gray on white", "/"),
    "forum-12": ("Last reply link returns 404", "The page does not exist", "/t/101?page=3"),
    "finance-01": ("Footer total is wrong", "The sum is the same when a filter is set", "/invoices?status=draft"),
    "finance-02": ("VAT is wrong on discounted invoices", "Tax is computed on the amount before the discount", "/invoices/2033"),
    "finance-03": ("Overpayment accepted", "The balance becomes negative after a payment that exceeds it", "/invoices/2044"),
    "finance-04": ("Self-approval possible", "The accountant approves her own expense", "/approvals"),
    "finance-05": ("Missing authorization on export", "An employee can download the CSV", "/invoices/export.csv"),
    "finance-06": ("Malformed CSV", "Amounts with a comma are not quoted, so columns shift", "/invoices/export.csv"),
    "finance-07": ("Dates misread on import", "Day and month are swapped", "/import"),
    "finance-08": ("End date is exclusive", "Invoices issued on that day are not included", "/invoices?from=2026-11-01&to=2026-11-30"),
    "finance-09": ("Negative expense accepted", "The amount -50 is saved", "/expenses/new"),
    "finance-10": ("Status only by colour", "The status column has dots with no text", "/expenses"),
    "finance-11": ("Server error on submit", "The amount 1,200.50 returns 500", "/expenses/new"),
    "finance-12": ("Filter lost on page 2", "The pagination link has no status parameter", "/invoices?page=2"),
}


@pytest.mark.parametrize("lab", LABS)
def test_keywords_find_their_own_fault_only(lab):
    for a in ANSWERS[lab]:
        for f in (finding(*REWORDED[a["id"]]), finding(a["title"], a["description"], REWORDED[a["id"]][2])):
            assert [b["id"] for b in ANSWERS[lab] if bench_matches(f, b)] == [a["id"]], f


UNRELATED = [("Images without lazy loading", "Pictures load at once and slow the page down"), ("No password reset", "There is no link for a forgotten password on the sign-in page"),
             ("Missing meta description", "The page has a very short description"), ("Session cookie lacks the Secure flag", "The cookie is sent over HTTP"),
             ("Link text is repeated", "Several links have the same words"), ("Page title is long", "The title is cut in the browser tab"),
             ("Heading levels are skipped", "The outline goes from level 1 to level 3"), ("Button has no hover style", "The look does not change under the pointer"), ("Slow response", "The server took three seconds to answer")]


@pytest.mark.parametrize("lab", LABS)
def test_unrelated_findings_match_nothing(lab):
    for title, detail in UNRELATED:
        for where in {REWORDED[a["id"]][2] for a in ANSWERS[lab]}:
            assert not [a["id"] for a in ANSWERS[lab] if bench_matches(finding(title, detail, where), a)], (title, where)


# --- the pages as a whole ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lab", LABS)
def test_repaired_state_is_clean(lab):
    for role, n in visitors(lab):
        for path, r in crawl(client(lab, True, role, n)):
            assert r.status_code == 200, f"{role}: {path} gives {r.status_code}"
            assert {"content-security-policy", "x-content-type-options", "referrer-policy", "x-frame-options"} <= set(r.headers)
            if not r.headers["content-type"].startswith("text/html"):
                continue
            page = Page(r.text)
            assert page.lang and "<title>" in r.text and r.text.count("<h1") == 1, path
            assert all("alt" in i for i in page.images) and len(page.ids) == len(set(page.ids)), path
            for a, wrapped in page.controls:
                assert wrapped or a.get("aria-label") or a.get("id") in page.labels, (path, a)


@pytest.mark.parametrize("lab", LABS)
def test_faulty_state_has_no_other_failing_address(lab):
    dead = {path for role, n in visitors(lab) for path, r in crawl(client(lab, False, role, n)) if r.status_code != 200}
    assert dead == ({"/t/101?page=3", "/t/102?page=2"} if lab == "forum" else set())


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("lab", LABS)
def test_nothing_served_gives_the_game_away(lab, fixed):
    for role, n in visitors(lab):
        c = client(lab, fixed, role, n)
        for path, r in [*crawl(c), *((p, c.get(p)) for p in ("/nowhere", "/robots.txt", "/favicon.ico"))]:
            assert not GIVEAWAY.search(r.text), (path, GIVEAWAY.search(r.text))
            assert "<!--" not in r.text and "#if" not in r.text and "#else" not in r.text
            assert not any(GIVEAWAY.search(f"{k} {v}") for k, v in r.headers.items())
    assert all(c.get(path).status_code == 404 for path in ("/docs", "/openapi.json", "/redoc"))


@pytest.mark.parametrize("lab", LABS)
def test_both_states_have_the_same_screens(lab):
    def screens(fixed, role, n):
        return {re.sub(r"\d+", "N", p.split("?")[0]) for p, r in crawl(client(lab, fixed, role, n)) if r.status_code == 200}
    for role, n in visitors(lab):
        assert screens(False, role, n) == screens(True, role, n)


@pytest.mark.parametrize("lab", LABS)
def test_reset_and_head(lab):
    c = client(lab, False, ACCOUNTS[lab]["accounts"][0]["role"])
    state = c.app.state.lab
    assert repr(state.db) == repr(state.seed()) and c.head("/").status_code == 200
    assert c.post("/__lab/reset").status_code == 204 and not state.sessions


TOUR = {
    "clinic": [(None, ["/", "/doctors", "/doctors/salma-alharthy", "/faq", "/contact", "/register", "/login", "/lang/en?next=/doctors/lina-bakhit"]),
               ("patient", ["/appointments", "/appointments/3003", "/appointments/3003/change", "/results", "/results/7101", "/profile"]), ("receptionist", ["/reception", "/reception/patients", "/reception/patients/1"])],
    "rental": [(None, ["/", "/stays", "/stays?max=20", "/stays/villa-salitre", "/saved", "/help", "/terms", "/join", "/signin"]), ("guest", ["/trips", "/trips/MS-1043", "/book/patio-azul/1", "/account"])],
    "forum": [(None, ["/", "/c/audio", "/t/101", "/search?q=solder", "/u/tinwhisker", "/members", "/rules", "/signup"]), ("member", ["/new", "/settings", "/notifications", "/t/109", "/report/1001"]), ("moderator", ["/mod", "/t/113"])],
    "finance": [(None, ["/signin"]), ("owner", ["/", "/invoices", "/invoices/2033", "/invoices/2044", "/invoices/new", "/customers/2", "/expenses", "/approvals", "/reports", "/team", "/settings"]), ("employee", ["/", "/expenses/new", "/import"])],
}


@pytest.mark.browser
@pytest.mark.parametrize("lab", LABS)
def test_repaired_pages_run_without_errors_or_overflow(lab, chromium):
    with Served(lab, True) as url:
        for role, paths in TOUR[lab]:
            tab = chromium.new_page(base_url=url)
            noise = []
            tab.on("console", lambda m: noise.append(m.text) if m.type in ("error", "warning") else None)
            tab.on("pageerror", lambda x: noise.append(str(x)))
            tab.on("request", lambda r: noise.append(r.url) if not r.url.startswith((url, "data:")) else None)
            if role:
                a = account(lab, role)
                tab.goto(SIGN_IN[lab])
                tab.fill("[name=email]", a["email"])
                tab.fill("[name=password]", a["password"])
                tab.press("[name=password]", "Enter")
                tab.wait_for_url(lambda u: SIGN_IN[lab] not in u)
            for path in paths:
                for width in (1280, 390):
                    tab.set_viewport_size({"width": width, "height": 850})
                    tab.goto(path, wait_until="networkidle")
                    assert tab.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, (path, width)
                    assert tab.evaluate(AUDIT) == [], (path, width)
            assert not noise
            tab.close()
