"""Fanar Gate Homes: homes for sale and for rent with viewing requests, in Arabic with an English switch."""

import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="16" fill="#0d4f58"/><path d="M13 26l1-13h4l1 13zM13 11l3-6 3 6z" fill="#fff"/><path d="M21 9l6-2v5zM11 9L5 7v5z" fill="#f2b46d"/></svg>'
DISTRICTS = {"manara": ("حي المنارة", "Al Manara"), "sadaf": ("حي الصدف", "Al Sadaf"), "kurum": ("حي الكروم", "Al Kurum"), "mina": ("الميناء القديم", "Old Harbour")}
TYPES = {"flat": ("شقة", "Flat"), "villa": ("فيلا", "Villa"), "townhouse": ("منزل متلاصق", "Townhouse"), "studio": ("استوديو", "Studio")}
AGENTS = {"nasser": ("ناصر الدهمان", "Nasser Dahman", "0555 018 210"), "abeer": ("عبير سلوم", "Abeer Salloum", "0555 018 264")}
FEE = {"sale": (20, 1000), "rent": (25, 1000)}
VAT, DEPOSIT, OPEN, MARGIN, PER_PAGE = 15, 5, 3, 4, 6
# id, sale or rent, type, district, bedrooms, bathrooms, built m2, plot m2, price, lowest price of the owner, agent, state, title, text
HOMES = [
    (101, "sale", "flat", "manara", 3, 2, 148, 0, 865000, 820000, "nasser", "open", "شقة مشمسة قرب المنارة", "Sunny flat near the lighthouse", "شقة في الطابق الرابع مع شرفة تطل على المنارة ومصعد وموقف سيارة واحد.", "A fourth-floor flat with a balcony facing the lighthouse, a lift and one parking space."),
    (102, "sale", "villa", "kurum", 5, 4, 420, 610, 2450000, 2310000, "nasser", "open", "فيلا بحديقة وأشجار زيتون", "Villa with a garden and olive trees", "فيلا من طابقين مع حديقة وأشجار زيتون وغرفة ضيوف مستقلة.", "Two storeys, a garden with olive trees and a separate guest room."),
    (103, "rent", "flat", "sadaf", 2, 2, 104, 0, 46000, 43000, "abeer", "open", "شقة هادئة في شارع جانبي", "Quiet flat in a side street", "شقة بغرفتي نوم ومطبخ مجهز، على بعد خمس دقائق من الحديقة العامة.", "Two bedrooms and a fitted kitchen, five minutes from the park."),
    (104, "sale", "townhouse", "sadaf", 4, 3, 236, 180, 1390000, 1325000, "nasser", "reserved", "منزل عائلي بفناء داخلي", "Family house with a courtyard", "منزل من ثلاثة طوابق حول فناء داخلي مظلل.", "Three floors around a shaded courtyard."),
    (105, "rent", "studio", "mina", 0, 1, 42, 0, 21500, 20000, "nasser", "open", "استوديو فوق الميناء", "Studio above the harbour", "غرفة واسعة بنافذة كبيرة على الميناء، مفروشة بالكامل.", "One large room with a wide window on the harbour, fully furnished."),
    (106, "sale", "flat", "mina", 2, 1, 96, 0, 540000, 512000, "abeer", "open", "شقة مجددة في مبنى حجري", "Renovated flat in a stone building", "شقة بسقف مرتفع في مبنى حجري جُدد قبل عامين.", "High ceilings in a stone building that was renovated two years ago."),
    (107, "rent", "villa", "kurum", 4, 4, 365, 540, 138000, 130000, "nasser", "open", "فيلا بمسبح صغير", "Villa with a small pool", "فيلا بمسبح صغير وغرفة سائق ومكان لثلاث سيارات.", "A small pool, a driver's room and space for three cars."),
    (108, "sale", "studio", "manara", 0, 1, 51, 0, 298000, 285000, "abeer", "open", "استوديو للاستثمار", "Studio for investors", "استوديو مؤجر حتى نهاية العام في مبنى حديث.", "Let until the end of the year, in a modern building."),
    (109, "rent", "flat", "manara", 3, 2, 139, 0, 62500, 59000, "nasser", "open", "شقة عائلية قرب المدرسة", "Family flat near the school", "ثلاث غرف نوم وغرفة غسيل، والمدرسة في الشارع نفسه.", "Three bedrooms and a laundry room, with the school in the same street."),
    (110, "sale", "townhouse", "kurum", 3, 3, 210, 165, 1120000, 1064000, "abeer", "open", "منزل حديث بسطح واسع", "Modern house with a roof terrace", "منزل حديث مع سطح واسع يصلح للجلوس في المساء.", "A modern house with a wide roof terrace for the evening."),
    (111, "rent", "townhouse", "sadaf", 4, 3, 228, 172, 89000, 84000, "nasser", "open", "منزل بمدخلين", "House with two entrances", "منزل بمدخلين ومكتب صغير في الطابق الأرضي.", "Two entrances and a small office on the ground floor."),
    (112, "sale", "villa", "sadaf", 6, 5, 510, 780, 3180000, 3000000, "abeer", "open", "فيلا كبيرة على شارعين", "Large villa on two streets", "ست غرف نوم وصالتان ومطبخ خارجي، على زاوية شارعين.", "Six bedrooms, two living rooms and an outdoor kitchen on a corner plot."),
    (113, "rent", "flat", "mina", 1, 1, 68, 0, 32000, 30500, "abeer", "open", "شقة لشخصين قرب السوق", "Flat for two near the market", "شقة بغرفة نوم واحدة في الطابق الأول قرب سوق السمك.", "One bedroom on the first floor, close to the fish market."),
    (114, "sale", "flat", "kurum", 4, 3, 192, 0, 1045000, 998000, "nasser", "draft", "شقة واسعة بإطلالة على الكروم", "Large flat facing the vineyards", "شقة واسعة ستعرض بعد اكتمال الصور.", "A large flat. The photos are still missing."),
    (115, "sale", "flat", "sadaf", 3, 2, 133, 0, 742000, 708000, "abeer", "open", "شقة أرضية بحديقة خاصة", "Ground-floor flat with its own garden", "شقة أرضية بمدخل خاص وحديقة صغيرة.", "A private entrance and a small garden."),
]
DAYS = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
MONTHS = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")
STATES = {"asked": ("بانتظار تأكيد الوكيل", "Waiting for the agent"), "confirmed": ("مؤكدة", "Confirmed"), "declined": ("اعتذر الوكيل", "Declined by the agent"), "cancelled": ("ملغاة", "Cancelled"), "done": ("تمت", "Done")}
HOME_STATES = {"open": ("متاح", "Available"), "reserved": ("محجوز", "Reserved"), "draft": ("مسودة", "Draft")}
ARABIC = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def half_up(value, by):
    """value / by in whole riyals, halves upwards."""
    return (2 * value + by) // (2 * by)


def costs(home):
    """Fee, VAT on the fee, deposit and total in whole riyals."""
    per, of = FEE[home["deal"]]
    fee = half_up(home["price"] * per, of)
    vat = half_up(home["price"] * per * VAT, of * 100)
    deposit = half_up(home["price"] * DEPOSIT, 100) if home["deal"] == "rent" else 0
    return fee, vat, deposit


def slots(taken=()):
    """Free times from 24 hours ahead: Sunday to Wednesday 10:00 to 17:00, Thursday until 12:00."""
    first, found, on = datetime.now() + timedelta(hours=24), [], date.today()
    while len({s.date() for s in found}) < 6:
        if on.weekday() not in (4, 5):
            for hour in range(10, 13 if on.weekday() == 3 else 18):
                at = datetime.combine(on, time(hour))
                if at >= first and at not in taken:
                    found.append(at)
        on += timedelta(1)
    return found


def seed():
    keys = ("id", "deal", "type", "district", "beds", "baths", "built", "plot", "price", "lowest", "agent", "state")
    homes = [{**dict(zip(keys, r)), "title": r[12:14], "text": r[14:16], "listed": r[8], "since": 1 + (r[0] * 7) % 23} for r in HOMES]
    ahead = slots()
    days = sorted({s.date() for s in ahead})
    at = lambda n, hour: datetime.combine(days[n], time(hour))  # noqa: E731
    past = lambda n: datetime.combine(date.today() - timedelta(n + (date.today() - timedelta(n)).weekday() % 7 % 3), time(11))  # noqa: E731
    row = lambda id, home, who, name, phone, when, state, sent: {"id": id, "home": home, "user": who, "name": name, "phone": phone, "at": when, "state": state, "sent": date.today() - timedelta(sent)}  # noqa: E731
    lamia, ziad = ("lamia", "لمياء القصار", "0555 018 731"), ("ziad", "زياد البيطار", "0555 018 902")
    return {"homes": homes, "viewings": [row(301, 106, *lamia, past(21), "done", 27), row(302, 108, *lamia, past(9), "declined", 14), row(303, 101, *lamia, at(2, 11), "confirmed", 2), row(304, 109, *lamia, at(3, 10), "asked", 1),
                                         row(305, 102, *ziad, past(12), "done", 17), row(306, 107, None, "سمر عنتابي", "0555 018 655", at(1, 12), "confirmed", 3), row(307, 101, None, "بشير لطوف", "0555 018 417", at(4, 10), "asked", 0)],
            "users": {"lamia": {"name": ("لمياء القصار", "Lamia Kassar"), "email": "lamia@fanar.example", "password": "Marsa-2026!", "role": "seeker", "phone": "0555 018 731"}, "ziad": {"name": ("زياد البيطار", "Ziad Bitar"), "email": "ziad@fanar.example", "password": "Shira-2026!", "role": "seeker", "phone": "0555 018 902"},
                      "nasser": {"name": AGENTS["nasser"][:2], "email": "nasser@fanar.example", "password": "Miftah-2026!", "role": "agent", "phone": AGENTS["nasser"][2]}}, "next": 308}


def create_app(fixed: bool = False):
    lab = Lab("estate", fixed, "fanar_visit", seed, ICON)
    app = lab.app
    css, js = lab.asset("estate.css", "estate.css"), lab.asset("estate.js", "estate.js")

    class Ask:
        """One request in one language."""

        def __init__(self, request):
            self.request, path = request, request.url.path
            self.en = path == "/en" or path.startswith("/en/")
            self.path = (path[3:] or "/") if self.en else path
            self.user = lab.db["users"].get(sess(request).get("user"))

        def t(self, ar, en):
            return en if self.en else ar

        def of(self, pair):
            return pair[1] if self.en else pair[0]

        def url(self, path):
            return ("/en" + (path if path != "/" else "")) if self.en else path

        def go(self, path, said=None):
            if said:
                sess(self.request)["said"] = said
            return go(self.url(path))

        def money(self, n):
            return f"{n:,} " + self.t("ريال", "riyals")

        def price(self, home, n):
            if home["deal"] == "sale":
                return self.money(n)
            return self.money(n) + " " + self.t("سنويًا", "a year" if fixed else "a month")

        def day(self, d):
            return f"{d:%A} {d.day} {d:%B %Y}" if self.en else f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}"

        def when(self, at):
            return f"{self.day(at)}, {at:%H:%M}" if self.en else f"{self.day(at)}، الساعة {at:%H:%M}"

        def phone(self, number, link=True):
            shown = f'<bdi dir="ltr">{e(number)}</bdi>' if fixed else e(number)
            return f'<a href="tel:{number.replace(" ", "")}">{shown}</a>' if link else shown

        def page(self, title, body, status=200):
            links = [("/homes?deal=sale", self.t("للبيع", "For sale")), ("/homes?deal=rent", self.t("للإيجار", "For rent")), ("/costs", self.t("حاسبة التمويل", "Finance calculator")), ("/terms", self.t("الرسوم والشروط", "Fees and terms")), ("/contact", self.t("مكاتبنا", "Our offices"))]
            if self.user:
                links.append(("/agent", self.t("مكتب الوكيل", "Agent's desk")) if self.user["role"] == "agent" else ("/viewings", self.t("معايناتي", "My viewings")))
            nav = "".join(f'<a href="{self.url(u)}"{" aria-current=page" if u == self.path else ""}>{x}</a>' for u, x in links)
            other = Ask(self.request)
            other.en = not self.en
            query = f"?{self.request.url.query}" if self.request.url.query else ""
            switch = f'<a class="switch" href="{e(other.url(self.path) + query)}" lang="{self.t("en", "ar")}" hreflang="{self.t("en", "ar")}">{self.t("English", "العربية")}</a>'
            who = f'<form method="post" action="{self.url("/signout")}"><span>{e(self.of(self.user["name"]))}</span><button class="flat">{self.t("خروج", "Sign out")}</button></form>' if self.user else f'<a href="{self.url("/signin")}">{self.t("دخول", "Sign in")}</a>'
            said = sess(self.request).pop("said", None)
            name = self.t("بوابة الفنار العقارية", "Fanar Gate Homes")
            return HTMLResponse(f'''<!DOCTYPE html>
<html lang="{self.t("ar", "en")}" dir="{self.t("rtl", "ltr")}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | {name}</title>
<meta name="description" content="{e(title)}. {self.t("منازل للبيع والإيجار في مدينة الفنار مع طلب المعاينة.", "Homes for sale and for rent in Fanar with viewing requests.")}"><link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">{self.t("انتقل إلى المحتوى", "Skip to content")}</a><header><div class="w"><a class="logo" href="{self.url("/")}">{name}</a><nav aria-label="{self.t("القائمة الرئيسية", "Main")}">{nav}</nav><div class="me">{switch}{who}</div></div></header>
<main id="main" class="w">{f'<p class="note good" role="status">{e(said)}</p>' if said else ""}{body}</main>
<footer><div class="w"><p>{name}، {self.t("12 شارع المرفأ، مدينة الفنار. الهاتف", "12 Harbour Street, Fanar. Telephone")} {self.phone("0555 018 200")}</p><p><a href="{self.url("/terms")}">{self.t("الرسوم والشروط", "Fees and terms")}</a> <a href="{self.url("/privacy")}">{self.t("الخصوصية", "Privacy")}</a></p></div></footer></body></html>'''.replace("Fanar Gate Homes، ", "Fanar Gate Homes, "), status, headers={"Cache-Control": "no-store"})

        def need(self, role):
            if not self.user:
                return go(self.url("/signin") + "?next=" + quote(self.request.url.path))
            if self.user["role"] != role:
                return self.page(self.t("غير متاح", "No access"), f'<h1>{self.t("هذه الصفحة غير متاحة لحسابك", "Your account cannot open this page")}</h1><p><a href="{self.url("/")}">{self.t("الصفحة الرئيسية", "Home page")}</a></p>', 403)

        def field(self, name, label, value="", err="", tip="", kind="text", more=""):
            ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-err" if err else "") if x)
            return (f'<div class="fl"><label for="{name}">{label}</label><input id="{name}" name="{name}" type="{kind}" value="{e(value)}"' + (f' aria-describedby="{ids}"' if ids else "") + (' aria-invalid="true"' if err else "") + f" {more}>"
                    + (f'<p class="tip" id="{name}-tip">{tip}</p>' if tip else "") + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>")

        def choose(self, name, label, options, value):
            return f'<div class="fl"><label for="{name}">{label}</label><select id="{name}" name="{name}">' + "".join(f'<option value="{k}"{" selected" if k == value else ""}>{x}</option>' for k, x in options) + "</select></div>"

    def missing(request):
        q = Ask(request)
        return q.page(q.t("الصفحة غير موجودة", "Page not found"), f'<h1>{q.t("الصفحة غير موجودة", "Page not found")}</h1><p><a href="{q.url("/homes")}">{q.t("تصفح المنازل", "See all homes")}</a></p>', 404)

    def crashed(request, error):
        q = Ask(request)
        return q.page(q.t("حدث خطأ", "Something went wrong"), f'<h1>{q.t("حدث خطأ", "Something went wrong")}</h1><p>{q.t("حاول مرة أخرى بعد قليل.", "Please try again in a moment.")}</p>', 500)

    lab.not_found, lab.crash_page = missing, crashed

    def both(path, method="get"):
        """Serve a path in Arabic, and in English below /en."""
        def keep(fn):
            for u in (path, "/en" + (path if path != "/" else "")):
                getattr(app, method)(u)(fn)
            return fn
        return keep

    def home_of(id, q):
        h = next((h for h in lab.db["homes"] if str(h["id"]) == id), None)
        return h if h and (h["state"] != "draft" or h["agent"] == sess(q.request).get("user")) else None

    def live():
        return [h for h in lab.db["homes"] if h["state"] != "draft"]

    def beds(q, n):
        return q.t("بلا غرفة نوم منفصلة", "No separate bedroom") if not n else q.t({1: "غرفة نوم واحدة", 2: "غرفتا نوم"}.get(n, f"{n} غرف نوم"), f"{n} bedroom{'' if n == 1 else 's'}")

    def cards(q, homes, level=2):
        return '<ul class="grid">' + "".join(f'''<li class="home"><img src="/photos/{h["id"]}/1.svg" alt="" width="360" height="220"><div><p class="tag {h["state"]}">{q.of(HOME_STATES[h["state"]]) if h["state"] == "reserved" else q.t("للبيع", "For sale") if h["deal"] == "sale" else q.t("للإيجار", "For rent")}</p>
<h{level}><a href="{q.url(f"/homes/{h['id']}")}">{q.of(h["title"])}</a></h{level}><p class="price">{q.price(h, h["listed"])}</p><p>{q.of(TYPES[h["type"]])}{q.t("، ", ", ")}{q.of(DISTRICTS[h["district"]])}</p><p class="tip">{beds(q, h["beds"])}{q.t("، ", ", ")}{h["built"]} {q.t("م²", "m²")}</p></div></li>''' for h in homes) + "</ul>"

    def finder(q, v, errs=None):
        return f'''<form class="finder" action="{q.url("/homes")}" role="search" aria-label="{q.t("البحث عن منزل", "Find a home")}">{q.choose("deal", q.t("نوع العرض", "Offer"), [("", q.t("الكل", "All")), ("sale", q.t("للبيع", "For sale")), ("rent", q.t("للإيجار", "For rent"))], v.get("deal", ""))}
{q.choose("type", q.t("نوع المنزل", "Type"), [("", q.t("الكل", "All"))] + [(k, q.of(x)) for k, x in TYPES.items()], v.get("type", ""))}{q.choose("district", q.t("الحي", "District"), [("", q.t("كل الأحياء", "All districts"))] + [(k, q.of(x)) for k, x in DISTRICTS.items()], v.get("district", ""))}
{q.choose("beds", q.t("غرف النوم", "Bedrooms"), [("", q.t("أي عدد", "Any"))] + [(str(n), q.t(f"{n} أو أكثر", f"{n} or more")) for n in range(1, 6)], v.get("beds", ""))}{q.field("max", q.t("أعلى سعر", "Highest price"), v.get("max", ""), (errs or {}).get("max", ""), q.t("مثال: 500000 أو ٥٠٠٠٠٠", "For example 500000"), more='inputmode="numeric" autocomplete="off"')}
{q.choose("sort", q.t("الترتيب", "Order"), [("", q.t("الأحدث أولًا", "Newest first")), ("low", q.t("الأقل سعرًا أولًا", "Lowest price first")), ("high", q.t("الأعلى سعرًا أولًا", "Highest price first"))], v.get("sort", ""))}<button>{q.t("بحث", "Search")}</button></form>'''

    @app.get("/photos/{id}/{n}.svg")
    def photo(id: str, n: str, request: Request):
        h = next((h for h in lab.db["homes"] if str(h["id"]) == id), None)
        if not h or n not in "123" or len(n) != 1:
            return missing(request)
        k, n = h["id"], int(n)
        sky, wall = ("#bfe0e2", "#f3e2c7", "#d9e6cf", "#f6d3b5")[k % 4], ("#fffaf0", "#e9d2ae", "#f7efe6", "#dfe7e6")[k // 2 % 4]
        if n == 1:
            tall = 3 if h["type"] in ("flat", "studio") else 2
            art = f'<rect width="360" height="220" fill="{sky}"/><circle cx="{60 + k * 13 % 240}" cy="45" r="20" fill="#fff3c4"/><path d="M0 180h360v40H0z" fill="#8fae7e"/><rect x="90" y="{180 - tall * 46}" width="180" height="{tall * 46}" fill="{wall}"/>' + "".join(f'<rect x="{108 + c * 52}" y="{190 - tall * 46 + r * 46}" width="30" height="24" fill="#0d4f58"/>' for r in range(tall) for c in range(3) if (r, c) != (tall - 1, 1)) + '<rect x="164" y="146" width="22" height="34" fill="#8a4a1f"/>'
        elif n == 2:
            art = f'<rect width="360" height="220" fill="{wall}"/><path d="M0 170h360v50H0z" fill="#b98a5a"/><rect x="60" y="30" width="110" height="80" fill="{sky}"/><rect x="190" y="120" width="130" height="50" rx="8" fill="#0d4f58"/><rect x="60" y="140" width="80" height="8" fill="#6d4527"/><path d="M68 148v30M132 148v30" stroke="#6d4527" stroke-width="6"/>'
        else:
            art = f'<rect width="360" height="220" fill="{sky}"/><path d="M0 130q90-30 180 0t180 0v90H0z" fill="#3f8a94"/><path d="M0 175h360v45H0z" fill="{wall}"/><path d="M40 175v-40M100 175v-40M160 175v-40M220 175v-40M280 175v-40M340 175v-40M20 135h340" stroke="#8a4a1f" stroke-width="5"/>'
        return Response(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 220">{art}</svg>', media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=3600"})

    @both("/")
    def front(request: Request):
        q = Ask(request)
        new = sorted((h for h in live() if h["state"] == "open"), key=lambda h: h["since"])[:3]
        return q.page(q.t("منازل في مدينة الفنار", "Homes in Fanar"), f'''<section class="hero"><h1>{q.t("منزلك القادم على بعد معاينة واحدة", "Your next home is one viewing away")}</h1><p>{q.t("منازل للبيع والإيجار في أربعة أحياء من مدينة الفنار.", "Homes for sale and for rent in four districts of Fanar.")}</p></section>{finder(q, {})}
<h2>{q.t("أضيفت حديثًا", "Added recently")}</h2>{cards(q, new, 3)}<h2>{q.t("كيف تتم المعاينة", "How a viewing works")}</h2><ol class="how"><li>{q.t("اختر المنزل والوقت المناسب.", "Choose a home and a time.")}</li><li>{q.t("يؤكد الوكيل الموعد.", "The agent confirms the time.")}</li><li>{q.t("تلتقي بالوكيل عند المنزل.", "You meet the agent at the home.")}</li></ol>''')

    def limit(q, text):
        """The highest price as typed: number or None, and a message."""
        if not text:
            return None, ""
        if not fixed and re.search("[٠-٩]", text):
            return None, ""
        plain = re.sub(r"[\s,،٬]", "", text.translate(ARABIC))
        if not re.fullmatch(r"[0-9]{1,9}", plain):
            return None, q.t("اكتب السعر بالأرقام فقط.", "Enter the price in digits only.")
        return int(plain), ""

    @both("/homes")
    def homes(request: Request):
        q = Ask(request)
        v = {k: request.query_params.get(k, "").strip()[:20] for k in ("deal", "type", "district", "beds", "max", "sort")}
        top, err = limit(q, v["max"])
        found = [h for h in live() if v["deal"] in ("", h["deal"]) and v["type"] in ("", h["type"]) and v["district"] in ("", h["district"]) and (v["beds"] not in tuple("12345") or h["beds"] >= int(v["beds"])) and (top is None or h["listed"] <= top)]
        found.sort(key=(lambda h: h["listed"]) if v["sort"] == "low" else (lambda h: -h["listed"]) if v["sort"] == "high" else (lambda h: h["since"]))
        if err:
            found = []
        pages = max(1, -(-len(found) // PER_PAGE))
        page = request.query_params.get("page", "1")
        n = min(max(int(page) if re.fullmatch("[0-9]{1,4}", page) else 1, 1), pages)
        link = lambda to: e(q.url("/homes") + "?" + urlencode({**{k: x for k, x in v.items() if x}, "page": to}))  # noqa: E731
        title = {"sale": q.t("منازل للبيع", "Homes for sale"), "rent": q.t("منازل للإيجار", "Homes for rent")}.get(v["deal"], q.t("كل المنازل", "All homes"))
        body = f"<h1>{title}</h1>{finder(q, v, {'max': err})}"
        if found:
            body += f'<p role="status">{q.t(f"عدد المنازل: {len(found)}", f"Homes found: {len(found)}")}</p>{cards(q, found[(n - 1) * PER_PAGE:n * PER_PAGE])}'
            if pages > 1:
                body += f'<nav class="pages" aria-label="{q.t("الصفحات", "Pages")}">' + (f'<a href="{link(n - 1)}">{q.t("السابق", "Previous")}</a>' if n > 1 else "") + f'<span>{q.t(f"صفحة {n} من {pages}", f"Page {n} of {pages}")}</span>' + (f'<a href="{link(n + 1)}">{q.t("التالي", "Next")}</a>' if n < pages else "") + "</nav>"
        elif fixed and not err:
            body += f'<p class="note" role="status">{q.t("لا يوجد منزل بهذه المواصفات حاليًا. جرّب سعرًا أعلى أو حيًا آخر.", "No home fits these choices at the moment. Try a higher price or another district.")} <a href="{q.url("/homes")}">{q.t("عرض كل المنازل", "Show all homes")}</a></p>'
        return q.page(title, body)

    @both("/homes/{id}")
    def home(id: str, request: Request):
        q = Ask(request)
        h = home_of(id, q)
        if not h:
            return missing(request)
        fee, vat, deposit = costs(h)
        total = h["price"] + fee + deposit + (vat if fixed else 0)
        per = f"{FEE[h['deal']][0] / 10:g}%"
        rows = [(q.t("سعر البيع", "Sale price") if h["deal"] == "sale" else q.t("إيجار السنة الأولى", "Rent of the first year"), h["price"]), (q.t(f"رسوم الوساطة ({per})", f"Agency fee ({per})"), fee), (q.t(f"ضريبة القيمة المضافة على رسوم الوساطة ({VAT}%)", f"VAT on the agency fee ({VAT}%)"), vat)]
        if deposit:
            rows.append((q.t(f"تأمين يُسترد عند المغادرة ({DEPOSIT}%)", f"Deposit, returned when you leave ({DEPOSIT}%)"), deposit))
        bill = "".join(f"<dt>{a}</dt><dd>{q.money(b)}</dd>" for a, b in rows) + f'<dt class="sum">{q.t("المجموع", "Total")}</dt><dd class="sum">{q.money(total)}</dd>'
        facts = [(q.t("رقم العرض", "Reference"), h["id"]), (q.t("النوع", "Type"), q.of(TYPES[h["type"]])), (q.t("الحي", "District"), q.of(DISTRICTS[h["district"]])), (q.t("غرف النوم", "Bedrooms"), h["beds"] or q.t("لا توجد", "None")), (q.t("الحمامات", "Bathrooms"), h["baths"]), (q.t("المساحة المبنية", "Built area"), f'{h["built"]} {q.t("م²", "m²")}')]
        if h["plot"]:
            facts.append((q.t("مساحة الأرض", "Plot"), f'{h["plot"]} {q.t("م²", "m²")}'))
        if h["deal"] == "sale":
            facts.append((q.t("سعر المتر المربع من المساحة المبنية", "Price per m² of built area"), q.money(half_up(h["price"], h["built"]))))
        if h["agent"] == sess(request).get("user") or not fixed and q.user:
            facts.append((q.t("أقل سعر يقبله المالك", "Lowest price that the owner accepts"), q.money(h["lowest"])))
        table = "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in facts)
        name = lambda ar, en: f' aria-label="{q.t(ar, en)}"' if fixed else ""  # noqa: E731
        ar, en, tel = AGENTS[h["agent"]]
        if h["state"] == "open" and (q.user or {}).get("role") == "agent":
            act = f'<p>{q.t("المعاينة متاحة للزوار.", "Visitors can request a viewing.")}</p>'
        elif h["state"] == "open":
            act = f'<p><a class="btn" href="{q.url(f"/homes/{id}/viewing")}">{q.t("طلب معاينة", "Request a viewing")}</a></p>'
        elif h["state"] == "reserved":
            act = f'<p class="note">{q.t("هذا المنزل محجوز، لذلك لا يمكن طلب معاينته. يبقى معروضًا حتى توقيع العقد.", "This home is reserved, so that viewings are closed. It stays on the site until the contract is signed.")}</p>'
        else:
            act = f'<p class="note">{q.t("مسودة لا يراها الزوار.", "A draft that visitors do not see.")}</p>'
        seen = 3 + (datetime.now().hour * 60 + datetime.now().minute) * (h["id"] % 7 + 2) // 60
        return q.page(q.of(h["title"]), f'''<p><a href="{q.url("/homes")}?deal={h["deal"]}">{q.t("العودة إلى القائمة", "Back to the list")}</a></p><h1>{q.of(h["title"])}</h1><p class="price">{q.price(h, h["price"])}</p>
<div class="split"><div><div class="gallery" data-id="{h["id"]}" data-alt="{q.t("صورة", "Photo")}"><img src="/photos/{h["id"]}/1.svg" alt="{q.t("صورة", "Photo")} 1" width="360" height="220"><div class="turn"><button type="button" data-turn="-1"{name("الصورة السابقة", "Previous photo")}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg></button><span role="status" dir="ltr">1 / 3</span><button type="button" data-turn="1"{name("الصورة التالية", "Next photo")}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg></button></div></div>
<p>{q.of(h["text"])}</p><p class="tip">{q.t(f"عدد المشاهدات اليوم حتى الآن: {seen}", f"Views today so far: {seen}")}</p><h2>{q.t("المواصفات", "Details")}</h2><dl class="facts">{table}</dl><p><a href="/homes/{h["id"]}/plan.svg" download="plan-{h["id"]}.svg">{q.t("تنزيل مخطط الطابق (ملف صورة)", "Download the floor plan (image file)")}</a></p></div>
<aside><section class="panel"><h2>{q.t("التكلفة الكاملة", "Full cost")}</h2><dl class="bill">{bill}</dl><p class="tip">{q.t("كل مبلغ مقرّب إلى أقرب ريال.", "Each amount is rounded to the nearest riyal.")} <a href="{q.url("/terms")}">{q.t("شرح الرسوم", "How the fees work")}</a></p></section>
<section class="panel"><h2>{q.t("المعاينة", "Viewing")}</h2>{act}<p>{q.t("الوكيل", "Agent")}: {q.t(ar, en)}<br>{q.phone(tel)}</p></section></aside></div>''')

    @app.get("/homes/{id}/plan.svg")
    def plan(id: str, request: Request):
        h = home_of(id, Ask(request))
        if not h:
            return missing(request)
        n = max(1, h["beds"])
        rooms = "".join(f'<rect x="{20 + i * 340 // n}" y="20" width="{340 // n}" height="100"/>' for i in range(n))
        return Response(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 380 260" width="760" height="520"><rect width="380" height="260" fill="#fff"/><g fill="none" stroke="#0d4f58" stroke-width="3">{rooms}<rect x="20" y="120" width="220" height="120"/><rect x="240" y="120" width="120" height="120"/></g><text x="30" y="225" font-size="13">{h["id"]}: {h["built"]} m2</text></svg>' if fixed else "",
                        media_type="image/svg+xml", headers={"Content-Disposition": f'attachment; filename="plan-{h["id"]}.svg"'})

    def taken(home, but=None):
        return {v["at"] for v in lab.db["viewings"] if v["home"] == home and v["state"] in ("asked", "confirmed") and v["id"] != but}

    def times(q, free, chosen=""):
        """The free times as radio buttons, one group for each day."""
        days = {}
        for s in free:
            days.setdefault(s.date(), []).append(s)
        return "".join(f'<fieldset class="day"><legend>{q.day(d)}</legend>' + "".join(f'<label><input type="radio" name="at" value="{s:%Y-%m-%dT%H:%M}"{" checked" if f"{s:%Y-%m-%dT%H:%M}" == chosen else ""}> <span>{s:%H:%M}</span></label>' for s in rows) + "</fieldset>" for d, rows in days.items())

    def open_viewings(user):
        return [v for v in lab.db["viewings"] if v["user"] == user and v["state"] in ("asked", "confirmed") and v["at"] > datetime.now()]

    def viewing_page(q, h, v=None, errs=None):
        v, errs = v or {"phone": q.user["phone"]}, errs or {}
        alert = '<div class="note bad" role="alert">' + "".join(f"<p>{e(x)}</p>" for x in errs.values()) + "</div>" if errs else ""
        return q.page(q.t("طلب معاينة", "Request a viewing"), f'''<h1>{q.t("طلب معاينة", "Request a viewing")}</h1><p><a href="{q.url(f"/homes/{h['id']}")}">{q.of(h["title"])}</a>{q.t("، ", ", ")}{q.of(DISTRICTS[h["district"]])}</p>{alert}<form method="post"><h2>{q.t("الوقت", "Time")}</h2><p class="tip">{q.t("المعاينات من الأحد إلى الأربعاء بين 10:00 و18:00، ويوم الخميس حتى 13:00. تستغرق المعاينة ساعة.", "Viewings take place from Sunday to Wednesday between 10:00 and 18:00, and on Thursday until 13:00. A viewing takes one hour.")}</p>
<div class="days">{times(q, slots(taken(h["id"])), v.get("at", ""))}</div>{q.field("phone", q.t("رقم الجوال", "Mobile number"), v.get("phone", ""), errs.get("phone", ""), q.t("يتصل بك الوكيل على هذا الرقم.", "The agent calls you on this number."), "tel", 'dir="ltr" autocomplete="tel" required')}<button>{q.t("إرسال الطلب", "Send the request")}</button></form>''')

    def bookable(q, id):
        h = home_of(id, q)
        if not h:
            return None, missing(q.request)
        stop = q.need("seeker")
        if stop:
            return None, stop
        if h["state"] != "open":
            return None, q.go(f"/homes/{id}")
        return h, None

    @both("/homes/{id}/viewing")
    def viewing_form(id: str, request: Request):
        q = Ask(request)
        h, stop = bookable(q, id)
        return stop or viewing_page(q, h)

    @both("/homes/{id}/viewing", "post")
    async def viewing_send(id: str, request: Request):
        q = Ask(request)
        h, stop = bookable(q, id)
        if stop:
            return stop
        v, errs, key = await fields(request), {}, sess(request)["user"]
        at = next((s for s in slots(taken(h["id"])) if f"{s:%Y-%m-%dT%H:%M}" == v.get("at")), None)
        if not at:
            errs["at"] = q.t("اختر وقتًا من القائمة.", "Choose one of the times.")
        phone = re.sub(r"[\s-]", "", v.get("phone", "").translate(ARABIC))
        if not re.fullmatch(r"0[0-9]{9}", phone):
            errs["phone"] = q.t("اكتب رقم جوال من 10 أرقام يبدأ بصفر.", "Enter a mobile number of 10 digits that starts with 0.")
        if fixed and len(open_viewings(key)) >= OPEN:
            errs = {"open": q.t(f"لديك {OPEN} معاينات قادمة، وهو الحد الأعلى. ألغِ إحداها أو انتظر حتى تتم.", f"You have {OPEN} upcoming viewings, which is the most at one time. Cancel one of them or wait until it is over.")}
        if errs:
            return viewing_page(q, h, v, errs)
        id = lab.db["next"]
        lab.db["next"] += 1
        lab.db["viewings"].append({"id": id, "home": h["id"], "user": key, "name": q.user["name"][0], "phone": f"{phone[:4]} {phone[4:7]} {phone[7:]}", "at": at, "state": "asked", "sent": date.today()})
        return q.go(f"/viewings/{id}", q.t("أُرسل طلبك. سيؤكد الوكيل الموعد أو يعتذر عنه.", "Your request was sent. The agent will confirm or decline it."))

    def of_home(v):
        return next(h for h in lab.db["homes"] if h["id"] == v["home"])

    @both("/viewings")
    def viewings(request: Request):
        q = Ask(request)
        stop = q.need("seeker")
        if stop:
            return stop
        key = sess(request)["user"]
        rows = "".join(f'<tr><td><a href="{q.url(f"/viewings/{v["id"]}")}">{v["id"]}</a></td><td>{q.of(of_home(v)["title"])}</td><td>{q.when(v["at"])}</td><td><span class="state {v["state"]}">{q.of(STATES[v["state"]])}</span></td></tr>' for v in sorted((v for v in lab.db["viewings"] if v["user"] == key), key=lambda v: v["at"], reverse=True))
        head = "".join(f'<th scope="col">{x}</th>' for x in (q.t("الرقم", "Number"), q.t("المنزل", "Home"), q.t("الموعد", "Time"), q.t("الحالة", "State")))
        n = len(open_viewings(key))
        return q.page(q.t("معايناتي", "My viewings"), f'<h1>{q.t("معايناتي", "My viewings")}</h1><p>{q.t(f"المعاينات القادمة: {n}. يمكنك طلب {OPEN} معاينات قادمة في الوقت نفسه.", f"Upcoming viewings: {n}. You can have {OPEN} upcoming viewings at the same time.")}</p>'
                      + (f'<div class="wide" tabindex="0" role="region" aria-label="{q.t("معايناتي", "My viewings")}"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>' if rows else f'<p>{q.t("لم تطلب أي معاينة بعد.", "You have not requested a viewing yet.")}</p>'))

    def viewing_of(q, id):
        stop = q.need("seeker")
        v = next((v for v in lab.db["viewings"] if str(v["id"]) == id and v["user"] == sess(q.request).get("user")), None)
        return v, stop or (None if v else missing(q.request))

    @both("/viewings/{id}")
    def viewing(id: str, request: Request):
        q = Ask(request)
        v, stop = viewing_of(q, id)
        if stop:
            return stop
        h, change = of_home(v), ""
        if v in open_viewings(v["user"]):
            change = f'''<h2>{q.t("تغيير الموعد", "Change the time")}</h2><form method="post" action="{q.url(f"/viewings/{id}/move")}"><div class="days">{times(q, slots(taken(h["id"])))}</div><button>{q.t("حفظ الموعد الجديد", "Save the new time")}</button></form>
<h2>{q.t("إلغاء المعاينة", "Cancel the viewing")}</h2><form method="post" action="{q.url(f"/viewings/{id}/cancel")}"><button class="flat red">{q.t("إلغاء المعاينة", "Cancel the viewing")}</button></form>'''
        ar, en, tel = AGENTS[h["agent"]]
        return q.page(q.t(f"المعاينة {id}", f"Viewing {id}"), f'''<p><a href="{q.url("/viewings")}">{q.t("كل المعاينات", "All viewings")}</a></p><h1>{q.t(f"المعاينة {id}", f"Viewing {id}")}</h1><dl class="facts"><dt>{q.t("المنزل", "Home")}</dt><dd><a href="{q.url(f"/homes/{h['id']}")}">{q.of(h["title"])}</a></dd><dt>{q.t("الموعد", "Time")}</dt><dd>{q.when(v["at"])}</dd><dt>{q.t("الحالة", "State")}</dt><dd><span class="state {v["state"]}">{q.of(STATES[v["state"]])}</span></dd>
<dt>{q.t("الوكيل", "Agent")}</dt><dd>{q.t(ar, en)}{q.t("، ", ", ")}{q.phone(tel)}</dd><dt>{q.t("جوالك", "Your mobile")}</dt><dd>{q.phone(v["phone"], False)}</dd></dl>{change}''')

    @both("/viewings/{id}/move", "post")
    async def move(id: str, request: Request):
        q = Ask(request)
        v, stop = viewing_of(q, id)
        if stop:
            return stop
        chosen = (await fields(request)).get("at")
        at = next((s for s in slots(taken(v["home"])) if f"{s:%Y-%m-%dT%H:%M}" == chosen), None)
        if not at or v not in open_viewings(v["user"]):
            return q.go(f"/viewings/{id}", q.t("لم يتغير الموعد. اختر وقتًا من القائمة.", "The time was not changed. Choose one of the times."))
        v["at"] = at
        if fixed:
            v["state"] = "asked"
        return q.go(f"/viewings/{id}", q.t("حُفظ الموعد الجديد.", "The new time was saved.") + (q.t(" سيؤكده الوكيل من جديد.", " The agent will confirm it again.") if fixed else ""))

    @both("/viewings/{id}/cancel", "post")
    def cancel(id: str, request: Request):
        q = Ask(request)
        v, stop = viewing_of(q, id)
        if stop:
            return stop
        if v in open_viewings(v["user"]):
            v["state"] = "cancelled"
        return q.go(f"/viewings/{id}", q.t("أُلغيت المعاينة.", "The viewing was cancelled."))

    @both("/costs")
    def calculator(request: Request):
        q = Ask(request)
        years = "".join(f'<option value="{n}"{" selected" if n == 20 else ""}>{n}</option>' for n in (5, 10, 15, 20, 25))
        return q.page(q.t("حاسبة التمويل", "Finance calculator"), f'''<h1>{q.t("حاسبة التمويل", "Finance calculator")}</h1><p>{q.t("تقدير للقسط الشهري عند شراء منزل بالتمويل.", "An estimate of the monthly payment when you buy a home with finance.")}</p>
<form id="calc" class="panel" data-unit="{q.t("ريال", "riyals")}">{q.field("c-price", q.t("سعر المنزل", "Price of the home"), "900000", kind="number", more='min="50000" max="9000000" step="1000"')}{q.field("c-down", q.t("الدفعة الأولى (%)", "Down payment (%)"), "20", kind="number", more='min="10" max="90"')}<div class="fl"><label for="c-years">{q.t("المدة بالسنوات", "Years")}</label><select id="c-years">{years}</select></div>
<p class="result" role="status"><span>{q.t("القسط الشهري", "Monthly payment")}</span> <b id="c-out"></b></p><p class="err" id="c-err" role="alert" data-text="{q.t("اكتب سعرًا بين 50,000 و9,000,000 ودفعة أولى بين 10 و90.", "Enter a price from 50,000 to 9,000,000 and a down payment from 10 to 90.")}"></p></form>
<h2>{q.t("طريقة الحساب", "How it is calculated")}</h2><p>{q.t(f"مبلغ التمويل هو السعر بعد خصم الدفعة الأولى. يضاف إليه هامش ثابت قدره {MARGIN}% من مبلغ التمويل عن كل سنة، ثم يقسم المجموع على عدد الأشهر. يُقرّب القسط إلى الريال الأعلى.", f"The financed amount is the price less the down payment. A fixed margin of {MARGIN}% of the financed amount is added for each year, and the sum is divided by the number of months. The payment is rounded up to a whole riyal.")}</p>''')

    @both("/terms")
    def terms(request: Request):
        q = Ask(request)
        ul = lambda *rows: "<ul>" + "".join(f"<li>{q.t(a, b)}</li>" for a, b in rows) + "</ul>"  # noqa: E731
        return q.page(q.t("الرسوم والشروط", "Fees and terms"), f'''<h1>{q.t("الرسوم والشروط", "Fees and terms")}</h1><h2>{q.t("الرسوم", "Fees")}</h2>''' + ul(
            ("رسوم الوساطة 2% من سعر البيع، أو 2.5% من إيجار السنة الأولى.", "The agency fee is 2% of the sale price, or 2.5% of the rent of the first year."), ("تضاف ضريبة القيمة المضافة 15% إلى رسوم الوساطة فقط، وليس إلى سعر المنزل. وهي جزء من المجموع الذي يدفعه المشتري أو المستأجر.", "VAT of 15% is added to the agency fee only, not to the price of the home. It is part of the total that the buyer or tenant pays."),
            ("كل أسعار الإيجار في الموقع هي إيجار سنة كاملة.", "All rents on this site are for one full year."), ("يدفع المستأجر تأمينًا قدره 5% من الإيجار السنوي، ويُسترد عند المغادرة.", "Tenants pay a deposit of 5% of the yearly rent, which is returned when they leave."))
            + f'<h2>{q.t("المعاينات", "Viewings")}</h2>' + ul((f"يمكن أن تكون لديك {OPEN} معاينات قادمة على الأكثر في الوقت نفسه، سواء كانت مؤكدة أو بانتظار التأكيد.", f"You can have at most {OPEN} upcoming viewings at the same time, confirmed or waiting."), ("أقرب موعد للمعاينة بعد 24 ساعة من الطلب. لا معاينات يومي الجمعة والسبت.", "The earliest time is 24 hours after your request. There are no viewings on Friday and Saturday."),
            ("المعاينة مؤكدة عندما يوافق الوكيل على موعدها. إذا غيّرت موعد معاينة مؤكدة فعلى الوكيل أن يؤكدها من جديد.", "A viewing is confirmed when the agent has agreed to its time. If you change the time of a confirmed viewing, the agent has to confirm it again."), ("المنزل المحجوز يبقى معروضًا حتى توقيع العقد، لكن لا يمكن طلب معاينته.", "A reserved home stays on the site until the contract is signed, but viewings are closed."))
            + f'<h2>{q.t("الأسعار والتفاوض", "Prices and offers")}</h2>' + ul(("نعرض السعر الذي يطلبه المالك. أما أقل سعر يقبله المالك فهو سري ولا يطلع عليه إلا الوكيل.", "We show the price that the owner asks for. The lowest price that the owner accepts is confidential and known to the agent only."), ("سعر المتر المربع محسوب على المساحة المبنية وليس على مساحة الأرض.", "The price per square metre is calculated on the built area, not on the plot.")))

    @both("/privacy")
    def privacy(request: Request):
        q = Ask(request)
        return q.page(q.t("الخصوصية", "Privacy"), f'<h1>{q.t("الخصوصية", "Privacy")}</h1><p>{q.t("نحفظ اسمك ورقم جوالك ومعايناتك فقط، ولا يراها سوى الوكيل المسؤول عن المنزل. يستخدم الموقع ملف تعريف ارتباط واحدًا لإبقائك مسجلًا.", "We keep your name, your mobile number and your viewings. Only the agent of the home can see them. The site uses one cookie, which keeps you signed in.")}</p>')

    @both("/contact")
    def contact(request: Request):
        q = Ask(request)
        people = "".join(f"<li>{q.t(a, b)}{q.t('، وكيل معتمد: ', ', agent: ')}{q.phone(p)}</li>" for a, b, p in AGENTS.values())
        return q.page(q.t("مكاتبنا", "Our offices"), f'''<h1>{q.t("مكاتبنا", "Our offices")}</h1><h2>{q.t("مكتب المرفأ", "Harbour office")}</h2><p>{q.t("12 شارع المرفأ، مدينة الفنار", "12 Harbour Street, Fanar")}<br>{q.t("الهاتف", "Telephone")}: {q.phone("0555 018 200")}<br>{q.t("من الأحد إلى الخميس، من 9:00 إلى 18:00", "Sunday to Thursday, 9:00 to 18:00")}</p>
<h2>{q.t("مكتب الكروم", "Kurum office")}</h2><p>{q.t("4 طريق الكروم، مدينة الفنار", "4 Vineyard Road, Fanar")}<br>{q.t("الهاتف", "Telephone")}: {q.phone("0555 018 230")}<br>{q.t("من الأحد إلى الأربعاء، من 10:00 إلى 16:00", "Sunday to Wednesday, 10:00 to 16:00")}</p><h2>{q.t("الوكلاء", "Agents")}</h2><ul>{people}</ul>''')

    def signin_page(q, email="", err=""):
        target = local_path(q.request.query_params.get("next"), "")
        return q.page(q.t("تسجيل الدخول", "Sign in"), f'''<h1>{q.t("تسجيل الدخول", "Sign in")}</h1>{f'<p class="note bad" role="alert">{err}</p>' if err else ""}<form class="panel narrow" method="post" action="{e(q.url("/signin") + ("?next=" + quote(target) if target else ""))}">{q.field("email", q.t("البريد الإلكتروني", "Email address"), email, kind="email", more='dir="ltr" autocomplete="username" required')}{q.field("password", q.t("كلمة المرور", "Password"), kind="password", more='dir="ltr" autocomplete="current-password" required')}<button>{q.t("دخول", "Sign in")}</button></form>
<p class="tip">{q.t("للحصول على حساب اتصل بأحد مكاتبنا.", "To get an account, please call one of our offices.")}</p>''')

    @both("/signin")
    def signin(request: Request):
        return signin_page(Ask(request))

    @both("/signin", "post")
    async def signed_in(request: Request):
        q, v = Ask(request), await fields(request)
        for key, u in lab.db["users"].items():
            if u["email"] == v.get("email", "").lower() and u["password"] == v.get("password"):
                sess(request).update(user=key, _rotate=True)
                target = local_path(request.query_params.get("next"), "/agent" if u["role"] == "agent" else "/viewings")
                return go(q.url(re.sub(r"^/en(?=/|$)", "", target) or "/"))
        return signin_page(q, v.get("email", ""), q.t("البريد الإلكتروني أو كلمة المرور غير صحيحة.", "The email address or the password is not correct."))

    @both("/signout", "post")
    def signout(request: Request):
        q = Ask(request)
        sess(request).clear()
        return go(q.url("/"))

    @both("/agent")
    def agent(request: Request):
        q = Ask(request)
        stop = q.need("agent")
        if stop:
            return stop
        key = sess(request)["user"]
        mine = [h for h in lab.db["homes"] if h["agent"] == key]
        drafts = sum(h["state"] == "draft" for h in mine)
        rows = "".join(f'<tr><td>{h["id"]}</td><td><a href="{q.url(f"/homes/{h["id"]}")}">{q.of(h["title"])}</a></td><td>{q.price(h, h["price"])}</td><td>{q.of(HOME_STATES[h["state"]])}</td><td><a href="{q.url(f"/agent/homes/{h["id"]}")}" aria-label="{q.t("تعديل العرض", "Edit home")} {h["id"]}">{q.t("تعديل", "Edit")}</a></td></tr>' for h in mine)
        asks = ""
        for v in sorted((v for v in lab.db["viewings"] if of_home(v)["agent"] == key and v["at"] > datetime.now() and v["state"] in ("asked", "confirmed")), key=lambda v: v["at"]):
            buttons = f'<form method="post" action="{q.url(f"/agent/viewings/{v["id"]}")}"><button name="do" value="confirmed" aria-label="{q.t("تأكيد المعاينة", "Confirm viewing")} {v["id"]}">{q.t("تأكيد", "Confirm")}</button> <button class="flat" name="do" value="declined" aria-label="{q.t("الاعتذار عن المعاينة", "Decline viewing")} {v["id"]}">{q.t("اعتذار", "Decline")}</button></form>' if v["state"] == "asked" else ""
            asks += f'<tr><td>{v["id"]}</td><td>{q.of(of_home(v)["title"])}</td><td><span lang="ar">{e(v["name"])}</span><br>{q.phone(v["phone"])}</td><td>{q.when(v["at"])}</td><td><span class="state {v["state"]}">{q.of(STATES[v["state"]])}</span>{buttons}</td></tr>'
        th = lambda *names: "<tr>" + "".join(f'<th scope="col">{x}</th>' for x in names) + "</tr>"  # noqa: E731
        return q.page(q.t("مكتب الوكيل", "Agent's desk"), f'''<h1>{q.t("مكتب الوكيل", "Agent's desk")}</h1><h2>{q.t("المعاينات القادمة", "Upcoming viewings")}</h2><div class="wide" tabindex="0" role="region" aria-label="{q.t("المعاينات القادمة", "Upcoming viewings")}"><table><thead>{th(q.t("الرقم", "Number"), q.t("المنزل", "Home"), q.t("الزائر", "Visitor"), q.t("الموعد", "Time"), q.t("الحالة", "State"))}</thead><tbody>{asks}</tbody></table></div>
<h2>{q.t("عروضي", "My homes")}</h2><p>{q.t(f"عدد العروض: {len(mine)}. المسودات التي لا يراها الزوار: {drafts}", f"Homes: {len(mine)}. Drafts that visitors do not see: {drafts}")}</p><div class="wide" tabindex="0" role="region" aria-label="{q.t("عروضي", "My homes")}"><table><thead>{th(q.t("الرقم", "Reference"), q.t("المنزل", "Home"), q.t("السعر", "Price"), q.t("الحالة", "State"), q.t("تعديل", "Edit"))}</thead><tbody>{rows}</tbody></table></div>''')

    @both("/agent/viewings/{id}", "post")
    async def decide(id: str, request: Request):
        q = Ask(request)
        stop = q.need("agent")
        v = next((v for v in lab.db["viewings"] if str(v["id"]) == id and of_home(v)["agent"] == sess(request).get("user")), None)
        if stop or not v:
            return stop or missing(request)
        do = (await fields(request)).get("do")
        if v["state"] == "asked" and do in ("confirmed", "declined"):
            v["state"] = do
            return q.go("/agent", q.t(f"المعاينة {id}: ", f"Viewing {id}: ") + q.of(STATES[do]))
        return q.go("/agent")

    def edit_page(q, h, v=None, err=""):
        v = v or {"price": str(h["price"]), "state": h["state"]}
        return q.page(q.t("تعديل العرض", "Edit a home"), f'''<p><a href="{q.url("/agent")}">{q.t("مكتب الوكيل", "Agent's desk")}</a></p><h1>{q.t("تعديل العرض", "Edit home")} {h["id"]}</h1><p>{q.of(h["title"])}</p><p>{q.t("أقل سعر يقبله المالك", "Lowest price that the owner accepts")}: {q.money(h["lowest"])}</p>
<form class="panel narrow" method="post">{q.field("price", q.t("السعر بالريال", "Price in riyals") if h["deal"] == "sale" else q.t("الإيجار السنوي بالريال", "Yearly rent in riyals"), v.get("price", ""), err, more='inputmode="numeric" required')}{q.choose("state", q.t("الحالة", "State"), [(k, q.of(x)) for k, x in HOME_STATES.items()], v.get("state", ""))}<button>{q.t("حفظ", "Save")}</button></form>''')

    def own(q, id):
        stop = q.need("agent")
        h = next((h for h in lab.db["homes"] if str(h["id"]) == id and h["agent"] == sess(q.request).get("user")), None)
        return h, stop or (None if h else missing(q.request))

    @both("/agent/homes/{id}")
    def edit(id: str, request: Request):
        q = Ask(request)
        h, stop = own(q, id)
        return stop or edit_page(q, h)

    @both("/agent/homes/{id}", "post")
    async def edited(id: str, request: Request):
        q = Ask(request)
        h, stop = own(q, id)
        if stop:
            return stop
        v = await fields(request)
        price = re.sub(r"[\s,،٬]", "", v.get("price", "").translate(ARABIC))
        if not re.fullmatch(r"[0-9]{4,8}", price) or int(price) < 1000 or v.get("state") not in HOME_STATES:
            return edit_page(q, h, v, q.t("اكتب سعرًا من 1,000 ريال على الأقل.", "Enter a price of at least 1,000 riyals."))
        h.update(price=int(price), state=v["state"])
        if fixed:
            h["listed"] = h["price"]
        return q.go("/agent", q.t(f"حُفظ العرض {id}.", f"Home {id} was saved."))

    return app
