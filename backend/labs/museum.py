"""Museum of the Oases: tickets, guided tours, memberships and the collection of a museum, in Arabic with an English version under /en."""

import re
from datetime import date, datetime, timedelta
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#1d1b3a"/><path d="M6 27V15a10 10 0 0 1 20 0v12h-6V16a4 4 0 0 0-8 0v11z" fill="#f2b8a2"/></svg>'
DAYS = (("الاثنين", "Mon"), ("الثلاثاء", "Tue"), ("الأربعاء", "Wed"), ("الخميس", "Thu"), ("الجمعة", "Fri"), ("السبت", "Sat"), ("الأحد", "Sun"))
LONG_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS_AR = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")
CLOSED, LATE, GROUP, GROUP_OFF, FEE, AHEAD, MOST, TOUR_MOST, RENEW, PER_PAGE = 1, 3, 10, 20, 2, 14, 30, 6, 60, 9
TICKETS = {"adult": ("بالغ", "Adult", 40), "student": ("طالب", "Student", 25), "child": ("من 6 إلى 17 سنة", "Child, 6 to 17", 15), "small": ("أقل من 6 سنوات", "Child under 6", 0)}
PLANS = {"single": ("عضوية فردية", "Single membership", 180, 1), "family": ("عضوية عائلية", "Family membership", 320, 2)}
PERIODS = {"bronze": ("العصر البرونزي", "Bronze Age"), "iron": ("العصر الحديدي", "Iron Age"), "antique": ("العصر الكلاسيكي", "Classical period"), "islamic": ("العصر الإسلامي", "Islamic period"), "recent": ("العصر الحديث", "Modern times")}
MATERIALS = {"clay": ("فخار", "Clay"), "bronze": ("برونز", "Bronze"), "stone": ("حجر", "Stone"), "glass": ("زجاج", "Glass"), "silver": ("فضة", "Silver"), "paper": ("ورق", "Paper"), "wood": ("خشب", "Wood"), "wool": ("صوف", "Wool")}
PLACES = {"1": ("القاعة 1", "Hall 1"), "2": ("القاعة 2", "Hall 2"), "3": ("القاعة 3", "Hall 3"), "store": ("في المخزن، غير معروضة حاليًا", "In the store, not on display at present"), "loan": ("معارة إلى متحف آخر", "On loan to another museum")}
SHAPES = {"jar": "M38 20h24v8c14 8 20 20 20 32 0 16-12 26-32 26S18 76 18 60c0-12 6-24 20-32z", "bowl": "M14 40h72c0 24-14 40-36 40S14 64 14 40z", "coin": "M50 18a32 32 0 1 0 .1 0zM50 30a20 20 0 1 1-.1 0z", "tile": "M50 12 88 50 50 88 12 50zM50 32 32 50l18 18 18-18z", "lamp": "M20 58c0-14 14-22 30-22 12 0 20 4 26 12l14-8-6 20c-4 12-16 18-34 18S20 70 20 58z", "sheet": "M24 14h52v72H24zM34 28h32v5H34zm0 14h32v5H34zm0 14h20v5H34z", "figure": "M50 14a11 11 0 1 1-.1 0zM36 40h28l8 44H28z"}
THINGS = (("جرة بثلاث عرى", "Jar with three handles", "bronze", -2100, "clay", "1", "jar"), ("ختم على شكل خنفساء", "Seal in the shape of a beetle", "bronze", -1750, "stone", "1", "coin"), ("رأس رمح", "Head of a spear", "bronze", -1600, "bronze", "1", "tile"), ("وعاء للحبوب", "Bowl for grain", "bronze", -1400, "clay", "store", "bowl"), ("تمثال امرأة واقفة", "Figure of a standing woman", "bronze", -1250, "clay", "1", "figure"),
          ("سراج بفتحتين", "Lamp with two openings", "iron", -900, "clay", "1", "lamp"), ("وزن على شكل بطة", "Weight in the shape of a duck", "iron", -750, "stone", "1", "lamp"), ("إبريق برقبة طويلة", "Jug with a long neck", "iron", -620, "clay", "1", "jar"), ("مرآة من البرونز", "Mirror of bronze", "iron", -480, "bronze", "loan", "coin"),
          ("تمثال راكب جمل", "Figure of a camel rider", "antique", -200, "clay", "2", "figure"), ("قطعة نقد عليها نخلة", "Coin with a palm tree", "antique", -60, "silver", "2", "coin"), ("قارورة عطر", "Perfume bottle", "antique", 90, "glass", "2", "jar"), ("كأس زرقاء", "Blue cup", "antique", 210, "glass", "2", "bowl"), ("شاهد قبر بكتابة", "Gravestone with an inscription", "antique", 330, "stone", "2", "sheet"), ("سراج على شكل سمكة", "Lamp in the shape of a fish", "antique", 480, "clay", "store", "lamp"),
          ("درهم من الفضة", "Dirham of silver", "islamic", 780, "silver", "2", "coin"), ("صحن بخط كوفي", "Dish with Kufic script", "islamic", 920, "clay", "3", "bowl"), ("بلاطة بنجمة", "Tile with a star", "islamic", 1150, "clay", "3", "tile"), ("مصباح مسجد", "Mosque lamp", "islamic", 1310, "glass", "3", "jar"), ("صفحة من كتاب في الطب", "Page of a book on medicine", "islamic", 1380, "paper", "3", "sheet"), ("إسطرلاب", "Astrolabe", "islamic", 1420, "bronze", "loan", "coin"),
          ("باب منقوش", "Carved door", "recent", 1680, "wood", "3", "sheet"), ("سوار عروس", "Bracelet of a bride", "recent", 1790, "silver", "3", "coin"), ("بساط بمعينات", "Rug with diamonds", "recent", 1850, "wool", "3", "tile"), ("دلة قهوة", "Coffee pot", "recent", 1880, "bronze", "3", "jar"), ("خريطة الواحات", "Map of the oases", "recent", 1910, "paper", "store", "sheet"))
SHOWS = {"lamps": ("ضوء الليل", "Light at night", "مصابيح وسُرج من ثلاثة آلاف سنة، وكيف عاش الناس بعد الغروب.", "Lamps from three thousand years, and how people lived after sunset.", -24, 66, "lamp"), "salt": ("طريق الملح", "The salt road", "رحلة قافلة من الواحة إلى البحر، في خرائط ودفاتر وأدوات.", "The journey of a caravan from the oasis to the sea, in maps, notebooks and tools.", -61, 9, "figure"),
         "threads": ("خيوط", "Threads", "بُسط وأثواب، ومن نسجها.", "Rugs and dresses, and who wove them.", 17, 120, "tile"), "small-change": ("نقود صغيرة", "Small change", "مئة قطعة نقد تحكي عن السوق.", "One hundred coins tell about the market.", -190, -35, "coin")}


def hours(on):
    """Opening and closing hour of a day, or None."""
    return None if on.weekday() == CLOSED else (10, 21 if on.weekday() == LATE else 18)


def open_days(now):
    """The days for which tickets are sold: today until one hour before closing, and then up to two weeks ahead."""
    rows = [now.date() + timedelta(n) for n in range(AHEAD + 1)]
    return [d for d in rows if hours(d) and (d > now.date() or now.hour < hours(d)[1] - 1)]


def seed():
    today = date.today()

    def on(n, weekday=None):
        d = today + timedelta(n)
        while not hours(d) or weekday is not None and d.weekday() != weekday:
            d += timedelta(1)
        return d

    tours = {}
    for n, (d, h, ar, en, tongue, size, left, members, meet_ar, meet_en, minutes) in enumerate((
            (on(3), 11, "روائع المتحف", "Highlights of the museum", "ar", 15, 8, False, "عند النافورة", "At the fountain", 60), (on(4), 15, "روائع المتحف", "Highlights of the museum", "en", 15, 5, False, "عند النافورة", "At the fountain", 60), (on(5), 12, "الخزف خطوة بخطوة", "Pottery step by step", "en", 10, 0, False, "مدخل القاعة 3", "Entrance of hall 3", 75),
            (on(6, LATE), 19, "المتحف في المساء", "The museum in the evening", "ar", 20, 13, False, "عند النافورة", "At the fountain", 90), (on(8), 16, "في مخازن المتحف", "In the stores of the museum", "ar", 8, 6, True, "الباب الخلفي", "Back door", 45), (on(10), 10, "جولة للعائلات", "Tour for families", "ar", 12, 9, False, "مدخل القاعة 1", "Entrance of hall 1", 45))):
        tours[31 + n] = {"on": d, "hour": h, "ar": ar, "en": en, "lang": tongue, "size": size, "left": left, "members": members, "meet": (meet_ar, meet_en), "minutes": minutes, "people": [], "waiting": []}
    tours[33]["waiting"].append({"who": "", "name": "هالة", "n": 2})
    users = {"samia": {"name": ("سامية الراعي", "Samia Alraai"), "role": "visitor", "password": "Amphora-2026!", "member": {"kind": "single", "name": "سامية الراعي", "from": today - timedelta(165), "to": today + timedelta(199)}},
             "fares": {"name": ("فارس النعمان", "Fares Alnuman"), "role": "visitor", "password": "Mosaic-2026!", "member": {"kind": "single", "name": "فارس النعمان", "from": today - timedelta(385), "to": today - timedelta(21)}},
             "luay": {"name": ("لؤي الصباغ", "Luay Alsabbagh"), "role": "staff", "password": "Turnstone-2026!", "member": None}}
    past = today - timedelta(40)
    past -= timedelta(past.weekday() == CLOSED)
    orders = {"M-50217": {"owner": "samia", "day": past, "count": {"adult": 2, "student": 0, "child": 0, "small": 0}, "free": 1, "code": "K7RD-24QX", "used": True}, "M-50342": {"owner": "samia", "day": on(7), "count": {"adult": 2, "student": 0, "child": 1, "small": 1}, "free": 1, "code": "W3TN-88LC", "used": False}, "M-50355": {"owner": "fares", "day": on(6), "count": {"adult": 1, "student": 1, "child": 0, "small": 0}, "free": 0, "code": "P9HF-61ZB", "used": False}}
    for o in orders.values():
        o.update(sold=o["day"], moved=False, cancelled=False)
    return {"users": users, "tours": tours, "orders": orders, "next": 50401}


def plain(text):
    """Arabic and English text for the search: without vowel signs, and with one form for alef, yaa and taa marbuta."""
    return re.sub("[\u064b-\u0652\u0640]", "", text).translate(str.maketrans("أإآىة", "ااايه")).lower()


def create_app(fixed: bool = False):
    lab = Lab("museum", fixed, "wahat", seed, ICON)
    app = lab.app
    css, js = lab.asset("museum.css", "museum.css"), lab.asset("museum.js", "museum.js")
    things = {f"W{1001 + n * 37}": dict(zip(("ar", "en", "period", "year", "made", "place", "shape"), row)) for n, row in enumerate(THINGS)}

    def both(method, path):
        """Serve a page in Arabic at its path and in English under /en."""
        def keep(fn):
            getattr(app, method)(path)(fn)
            getattr(app, method)("/en" + (path if path != "/" else ""))(fn)
            return fn
        return keep

    def en(request):
        return request.url.path == "/en" or request.url.path.startswith("/en/")

    def t(request, ar, english):
        return english if en(request) else ar

    def at(request, path):
        """The address of a page in the language of this request."""
        return ("/en" + (path if path != "/" else "")) if en(request) else path

    def key_of(request):
        return sess(request).get("user")

    def me(request):
        return lab.db["users"].get(key_of(request))

    def day(request, on, weekday=True):
        name = DAYS[on.weekday()][en(request)]
        text = f"{on.day} {on:%b} {on.year}" if en(request) else f"{on.day} {MONTHS_AR[on.month - 1]} {on.year}"
        return f"{name} {text}" if weekday else text

    def money(request, n):
        return f"{n} dirhams" if en(request) else "درهمان" if n == 2 else f"{n} درهمًا" if 11 <= n % 100 <= 99 else f"{n} دراهم" if 3 <= n % 100 <= 10 else f"{n} درهم"

    def many(request, n, one, two, few, lots, english):
        """A number with its noun."""
        if en(request):
            return f"{n} {english[n != 1]}"
        return one if n == 1 else two if n == 2 else f"{n} {few}" if 3 <= n % 100 <= 10 else f"{n} {lots}"

    def people(request, n):
        return many(request, n, "شخص واحد", "شخصان", "أشخاص", "شخصًا", ("person", "people"))

    def places(request, n):
        return t(request, "لا أماكن", "0 places") if not n else many(request, n, "مكان واحد", "مكانان", "أماكن", "مكانًا", ("place", "places"))

    def page(request, title, body, status=200):
        user, here, english = me(request), request.url.path, en(request)
        name = t(request, "متحف الواحات", "Museum of the Oases")
        links = [("/shows", "المعارض", "Exhibitions"), ("/collection", "المقتنيات", "Collection"), ("/tours", "الجولات", "Guided tours"), ("/tickets", "التذاكر", "Tickets"), ("/membership", "العضوية", "Membership"), ("/visit", "زيارتك", "Your visit")]
        if user:
            links += [("/me", "حسابي", "My account")] if user["role"] == "visitor" else [("/door", "المدخل", "Entrance"), ("/groups", "المشاركون", "Participants")]
        if request.method != "GET":
            here = re.sub("/(move|cancel|book)$", "", here)
        nav = "".join(f'<a href="{at(request, u)}"{" aria-current=page" if at(request, u) == here else ""}>{t(request, a, b)}</a>' for u, a, b in links)
        other = ("/" if english else "/en") if not fixed else (here[3:] or "/") if english else "/en" + (here if here != "/" else "")
        if fixed and request.method == "GET" and request.url.query:
            other += "?" + request.url.query
        who = f'<span>{e(user["name"][english])}</span><form method="post" action="{at(request, "/signout")}"><button class="bare">{t(request, "خروج", "Sign out")}</button></form>' if user else f'<a href="{at(request, "/signin")}">{t(request, "دخول", "Sign in")}</a>'
        told = sess(request).pop("told", None)
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="{"en" if english else "ar"}" dir="{"ltr" if english else "rtl"}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | {name}</title><meta name="description" content="{t(request, "متحف الواحات: المعارض والمقتنيات والتذاكر والجولات والعضوية.", "Museum of the Oases: exhibitions, collection, tickets, guided tours and membership.")}">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">{t(request, "إلى المحتوى", "Skip to content")}</a><header><div class="bar"><a class="name" href="{at(request, "/")}">{name}</a><div class="who"><a href="{e(other)}" lang="{"ar" if english else "en"}" hreflang="{"ar" if english else "en"}">{"العربية" if english else "English"}</a>{who}</div></div><nav aria-label="{t(request, "القائمة الرئيسية", "Main")}">{nav}</nav></header>
<main id="main">{f'<p class="told" role="status">{e(told)}</p>' if told else ""}{body}</main><footer><p>{t(request, "متحف الواحات، ساحة البئر 1", "Museum of the Oases, 1 Well Square")} · <a href="tel:0555018400"><bdi dir="ltr">0555 018 400</bdi></a></p></footer></body></html>''', status, headers={"Cache-Control": "no-store"})

    lab.not_found = lambda request: page(request, t(request, "الصفحة غير موجودة", "Page not found"), f'<h1>{t(request, "الصفحة غير موجودة", "Page not found")}</h1><p>{t(request, "لا يوجد شيء في هذا العنوان.", "There is nothing at this address.")}</p><p><a href="{at(request, "/")}">{t(request, "إلى الصفحة الأولى", "To the start page")}</a></p>', 404)
    lab.crash_page = lambda request, error: page(request, t(request, "حدث خطأ", "Something went wrong"), f'<h1>{t(request, "حدث خطأ", "Something went wrong")}</h1><p>{t(request, "حاول مرة أخرى بعد قليل.", "Please try again in a moment.")}</p>', 500)

    def need(request, role="visitor"):
        user = me(request)
        if not user:
            return go(at(request, "/signin") + "?next=" + quote(request.url.path if request.method == "GET" else at(request, "/me")))
        if user["role"] != role:
            return page(request, t(request, "غير متاح", "No access"), f'<h1>{t(request, "غير متاح", "No access")}</h1><p>{t(request, "هذه الصفحة ليست لحسابك.", "This page is not for your account.")}</p>', 403)

    def tell(request, ar, english):
        sess(request)["told"] = t(request, ar, english)

    def field(name, text, value="", err="", tip="", kind="text", more=""):
        ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-err" if err else "") if x)
        more += (' aria-invalid="true"' if err else "") + (f' aria-describedby="{ids}"' if ids else "")
        return f'<div class="f"><label for="{name}">{text}</label>' + (f'<p class="tip" id="{name}-tip">{tip}</p>' if tip else "") + f'<input id="{name}" name="{name}" type="{kind}" value="{e(value)}" {more}>' + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def select(name, text, options, value="", err=""):
        bad = f' aria-invalid="true" aria-describedby="{name}-err"' if err else ""
        return f'<div class="f"><label for="{name}">{text}</label><select id="{name}" name="{name}"{bad}>' + "".join(f'<option value="{e(k)}"{" selected" if str(k) == str(value) else ""}{more}>{e(x)}</option>' for k, x, *more_ in options for more in ["".join(more_)]) + "</select>" + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def table(name, heads, rows):
        return f'<div class="scroll{" wide" if len(heads) > 3 else ""}" tabindex="0" role="region" aria-label="{e(name)}"><table><thead><tr>{"".join(f"<th scope=col>{h}</th>" for h in heads)}</tr></thead><tbody>{"".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)}</tbody></table></div>'

    def picture(shape):
        return f'<svg class="pic {shape}" viewBox="0 0 100 100" aria-hidden="true"><path fill-rule="evenodd" d="{SHAPES[shape]}"/></svg>'

    # opening hours and exhibitions

    def today_line(request):
        h = hours(date.today())
        if not h:
            return t(request, "المتحف مغلق اليوم، فهو يوم الثلاثاء.", "The museum is closed today, as on every Tuesday.")
        return t(request, f"ساعات اليوم: من {h[0]}:00 إلى {h[1]}:00", f"Hours today: {h[0]}:00 to {h[1]}:00")

    def span(request, show):
        a, b = (day(request, date.today() + timedelta(n), False) for n in show[4:6])
        if en(request):
            return f"{a} to {b}"
        return f"من {a} إلى {b}" if fixed else f"من {b} إلى {a}"

    def when(request, show):
        return t(request, "قريبًا", "Coming soon") if show[4] > 0 else t(request, "انتهى", "Over") if show[5] < 0 else t(request, "الآن", "Now")

    def show_card(request, k):
        s = SHOWS[k]
        return f'<article class="arch">{picture(s[6])}<div><p class="tag">{when(request, s)}</p><h2><a href="{at(request, "/shows/" + k)}">{s[en(request)]}</a></h2><p>{span(request, s)}</p></div></article>'

    @both("get", "/")
    def start(request: Request):
        now = [k for k, s in SHOWS.items() if s[4] <= 0 <= s[5]]
        return page(request, t(request, "أهلًا بكم", "Welcome"), f'''<section class="hero"><h1>{t(request, "أربعة آلاف سنة حول بئر واحدة", "Four thousand years around one well")}</h1><p>{today_line(request)}</p><p><a class="go" href="{at(request, "/tickets")}">{t(request, "احجز التذاكر", "Book tickets")}</a></p></section>
<h2>{t(request, "المعارض الآن", "Exhibitions now")}</h2><div class="arches">{"".join(show_card(request, k).replace("<h2>", "<h3>").replace("</h2>", "</h3>") for k in now)}</div><p><a href="{at(request, "/shows")}">{t(request, "كل المعارض", "All exhibitions")}</a></p>
<h2>{t(request, "الجولات القادمة", "Next guided tours")}</h2><ul class="lines">{"".join(f'<li><a href="{at(request, f"/tours/{k}")}">{x["en" if en(request) else "ar"]}</a> <span>{day(request, x["on"])}{t(request, "، ", ", ")}{x["hour"]}:00</span></li>' for k, x in sorted(lab.db["tours"].items(), key=lambda r: (r[1]["on"], r[1]["hour"]))[:3])}</ul>''')

    @both("get", "/shows")
    def shows(request: Request):
        return page(request, t(request, "المعارض", "Exhibitions"), f'<h1>{t(request, "المعارض", "Exhibitions")}</h1><p>{t(request, "تذكرة المتحف تشمل كل المعارض.", "All exhibitions are included in the ticket.")}</p><div class="arches">{"".join(show_card(request, k) for k in SHOWS)}</div>')

    @both("get", "/shows/{key}")
    def one_show(key: str, request: Request):
        if key not in SHOWS:
            return lab.not_found(request)
        s = SHOWS[key]
        return page(request, s[en(request)], f'<p><a href="{at(request, "/shows")}">{t(request, "كل المعارض", "All exhibitions")}</a></p><h1>{s[en(request)]}</h1><p class="tag">{when(request, s)}</p><p>{span(request, s)}</p><div class="side">{picture(s[6])}<p class="lead">{s[2 + en(request)]}</p></div>' + (f'<p><a class="go" href="{at(request, "/tickets")}">{t(request, "احجز التذاكر", "Book tickets")}</a></p>' if s[5] >= 0 else ""))

    def sheet(english):
        """The opening hours as a picture."""
        rows = (("Monday, Wednesday, Friday to Sunday", "10:00 - 18:00"), ("Thursday", "10:00 - 21:00"), ("Tuesday", "closed")) if english else (("الاثنين، الأربعاء، الجمعة إلى الأحد", "18:00 - 10:00"), ("الخميس", "21:00 - 10:00"), ("الثلاثاء", "مغلق"))
        a, b = (30, 610) if english else (610, 30)
        side = ("start", "end") if english else ("end", "start")
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 190"><rect width="640" height="190" fill="#1d1b3a"/><g font-family="Tahoma, sans-serif" font-size="23" fill="#fff">' + "".join(f'<text x="{a}" y="{50 + n * 50}" text-anchor="{side[0]}">{x}</text><text x="{b}" y="{50 + n * 50}" text-anchor="{side[1]}">{h}</text>' for n, (x, h) in enumerate(rows)) + "</g></svg>"

    if not fixed:
        lab.files["hours-ar.svg"], lab.files["hours-en.svg"] = (sheet(False), "image/svg+xml"), (sheet(True), "image/svg+xml")

    @both("get", "/visit")
    def visit(request: Request):
        english = en(request)
        closed = t(request, "مغلق", "closed")
        clock = lambda n: t(request, "من {} إلى {}", "{} to {}").format(*(f"{h}:00" for h in hours(date(2026, 3, 2 + n)))) if n != CLOSED else closed  # noqa: E731
        times = table(t(request, "ساعات العمل", "Opening hours"), [t(request, "اليوم", "Day"), t(request, "الساعات", "Hours")], [[LONG_DAYS[n] if english else DAYS[n][0], clock(n)] for n in range(7)]) if fixed else f'<p><img src="/static/hours-{"en" if english else "ar"}.svg" alt="{t(request, "صورة", "image")}" width="640" height="190"></p>'
        prices = table(t(request, "الأسعار", "Prices"), [t(request, "التذكرة", "Ticket"), t(request, "السعر", "Price")], [[x[english], money(request, x[2]) if x[2] else t(request, "مجانًا", "free")] for x in TICKETS.values()])
        rules = [t(request, "آخر دخول قبل الإغلاق بساعة.", "The last entry is one hour before closing."), t(request, f"للمجموعات خصم {GROUP_OFF}% ابتداءً من {GROUP} زوار يدفعون. لا يُحسب الأطفال دون السادسة ولا تذاكر الأعضاء المجانية في هذا العدد.", f"Groups get {GROUP_OFF}% off from {GROUP} paying visitors. Children under 6 and the free tickets of members do not count for this number."),
                 t(request, f"رسم الحجز {money(request, FEE)} عن كل طلب. الطلب المجاني بلا رسم.", f"There is a booking fee of {FEE} dirhams for each order. An order that is free has no fee."), t(request, "يمكن نقل الطلب إلى يوم آخر مرة واحدة، أو إلغاؤه، حتى اليوم السابق للزيارة.", "An order can be moved to another day once, or cancelled, until the day before the visit."),
                 t(request, "الدفع عند المدخل.", "You pay at the entrance."), t(request, "الأطفال لا يدخلون وحدهم: في كل طلب بالغ أو طالب على الأقل.", "Children do not come alone: every order has at least one adult or student.")]
        return page(request, t(request, "زيارتك", "Your visit"), f'<h1>{t(request, "زيارتك", "Your visit")}</h1><p>{today_line(request)}</p><h2>{t(request, "ساعات العمل", "Opening hours")}</h2>{times}<h2>{t(request, "الأسعار", "Prices")}</h2>{prices}<h2>{t(request, "التذاكر", "Tickets")}</h2><ul>{"".join(f"<li>{r}</li>" for r in rules)}</ul><p>{t(request, "للأعضاء", "For members")}: <a href="{at(request, "/membership")}">{t(request, "مزايا العضوية", "What a membership includes")}</a></p><h2>{t(request, "الطريق إلينا", "How to find us")}</h2><p>{t(request, "ساحة البئر 1، عند محطة الحافلات «البئر». المدخل بلا درجات.", "1 Well Square, at the bus stop Well. The entrance has no steps.")}</p>')

    # collection

    def year(request, n):
        return t(request, f"نحو {abs(n)} {'ق.م' if n < 0 else 'م'}", f"about {abs(n)} {'BCE' if n < 0 else 'CE'}")

    @both("get", "/collection")
    def collection(request: Request):
        p = request.query_params
        q, period, sort = p.get("q", "").strip()[:60], p.get("period", ""), p.get("sort", "old")
        sort = sort if sort in ("old", "new", "name") else "old"
        rows = [(k, x) for k, x in things.items() if (period not in PERIODS or x["period"] == period) and all(w in plain(f"{x['ar']} {x['en']} {' '.join(MATERIALS[x['made']])} {k}") for w in plain(q).split())]
        name = "en" if en(request) else "ar"
        age = lambda r: r[1]["year"] if fixed else abs(r[1]["year"])  # noqa: E731
        rows.sort(key=(lambda r: plain(r[1][name])) if sort == "name" else age, reverse=sort == "new")
        pages = max(1, -(-len(rows) // PER_PAGE))
        n = int(p["page"]) if re.fullmatch(r"[0-9]{1,4}", p.get("page", "")) else 1
        n = min(max(1, n), pages) if fixed else max(1, n)
        cards = "".join(f'<li><a href="{at(request, "/collection/" + k)}">{picture(x["shape"])}<b>{x[name]}</b></a><p>{year(request, x["year"])}</p></li>' for k, x in rows[(n - 1) * PER_PAGE:n * PER_PAGE])
        keep = {k: v for k, v in (("q", q), ("period", period if period in PERIODS else ""), ("sort", sort if sort != "old" else "")) if v}
        link = lambda to, text: f'<a href="{at(request, "/collection")}?{e(urlencode({**keep, "page": to}))}">{text}</a>'  # noqa: E731
        pager = f'<nav class="pager" aria-label="{t(request, "الصفحات", "Pages")}">{link(n - 1, t(request, "السابقة", "Previous")) if n > 1 else ""}<span>{t(request, f"الصفحة {n} من {pages}", f"Page {n} of {pages}")}</span>{link(n + 1, t(request, "التالية", "Next")) if n < pages else ""}</nav>' if pages > 1 or n > 1 else ""
        stay = f'<input type="hidden" name="page" value="{n}">' if not fixed and n > 1 else ""
        none = f'<p>{t(request, "لا توجد قطع هنا.", "There are no objects here.")} <a href="{at(request, "/collection")}">{t(request, "كل القطع", "All objects")}</a></p>'
        return page(request, t(request, "المقتنيات", "Collection"), f'''<h1>{t(request, "المقتنيات", "Collection")}</h1><p>{t(request, "نعرض على الموقع أهم القطع. لا تُعرض كلها في القاعات في الوقت نفسه.", "The most important objects are on this site. Not all of them are on display in the halls at the same time.")}</p>
<form class="tools" action="{at(request, "/collection")}">{stay}{field("q", t(request, "ابحث بالاسم أو المادة أو الرقم", "Name, material or number"), q, kind="search")}{select("period", t(request, "العصر", "Period"), [("", t(request, "كل العصور", "All periods"))] + [(k, x[en(request)]) for k, x in PERIODS.items()], period)}{select("sort", t(request, "الترتيب", "Order"), [("old", t(request, "الأقدم أولًا", "Oldest first")), ("new", t(request, "الأحدث أولًا", "Newest first")), ("name", t(request, "حسب الاسم", "By name"))], sort)}<button>{t(request, "اعرض", "Show")}</button></form>
<p role="status">{many(request, len(rows), "قطعة واحدة", "قطعتان", "قطع", "قطعة", ("object", "objects")) if rows or en(request) else "لا قطع"}</p>{f'<ul class="grid">{cards}</ul>' if cards else none}{pager}''')

    @both("get", "/collection/{no}")
    def thing(no: str, request: Request):
        x = things.get(no)
        if not x:
            return lab.not_found(request)
        english = en(request)
        other = x["ar"] if english else x["en"]
        facts = [(t(request, "الاسم بالإنجليزية", "Name in Arabic"), f'<bdi lang="{"ar" if english else "en"}">{other}</bdi>'), (t(request, "العمر", "Age"), year(request, x["year"])), (t(request, "العصر", "Period"), PERIODS[x["period"]][english]), (t(request, "المادة", "Material"), MATERIALS[x["made"]][english]), (t(request, "المكان", "Place"), PLACES[x["place"]][english]), (t(request, "رقم القطعة", "Number"), no)]
        return page(request, x["en" if english else "ar"], f'<p><a href="{at(request, "/collection")}">{t(request, "كل القطع", "All objects")}</a></p><h1>{x["en" if english else "ar"]}</h1><div class="side">{picture(x["shape"])}<dl>{"".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in facts)}</dl></div>')

    # signing in

    def signin_page(request, to, v=None, err=""):
        v = v or {}
        return page(request, t(request, "تسجيل الدخول", "Sign in"), f'<h1>{t(request, "تسجيل الدخول", "Sign in")}</h1>{f"<p class=err role=alert>{err}</p>" if err else ""}<form method="post" action="{at(request, "/signin")}" class="box"><input type="hidden" name="next" value="{e(to)}">' + field("email", t(request, "البريد الإلكتروني", "Email address"), v.get("email", ""), kind="email", more='dir="ltr" autocomplete="username" required') + field("password", t(request, "كلمة المرور", "Password"), kind="password", more='dir="ltr" autocomplete="current-password" required') + f'<button>{t(request, "دخول", "Sign in")}</button></form><p>{t(request, "تحصل على حساب عند مدخل المتحف.", "You get an account at the entrance of the museum.")}</p>')

    @both("get", "/signin")
    def signin(request: Request):
        return go(at(request, "/me" if me(request)["role"] == "visitor" else "/door")) if me(request) else signin_page(request, local_path(request.query_params.get("next"), at(request, "/me")))

    @both("post", "/signin")
    async def do_signin(request: Request):
        v = await fields(request)
        to = local_path(v.get("next"), at(request, "/me"))
        key, _, host = v.get("email", "").lower().partition("@")
        user = lab.db["users"].get(key)
        if not user or host != "wahat.example" or user["password"] != v.get("password"):
            return signin_page(request, to, v, t(request, "البريد الإلكتروني أو كلمة المرور غير صحيحة.", "The email address or the password is not correct."))
        sess(request).update(user=key, _rotate=True)
        return go(at(request, "/door") if user["role"] == "staff" else to)

    @both("post", "/signout")
    def signout(request: Request):
        sess(request).clear()
        return go(at(request, "/"))

    # memberships

    def member_on(request, on):
        """The membership that is valid on a day."""
        m = (me(request) or {}).get("member")
        return m if m and m["from"] <= on <= m["to"] else None

    def membership_page(request, v=None, err=""):
        user, v, english = me(request), v or {}, en(request)
        m = user and user["member"]
        rows = "".join(f'<li><b>{x[english]}</b>: {money(request, x[2])} {t(request, "في السنة", "a year")}. {t(request, "تذكرة بالغ مجانية في كل طلب" if x[3] == 1 else "تذكرتا بالغين مجانيتان في كل طلب", "One free adult ticket in every order" if x[3] == 1 else "Two free adult tickets in every order")}.</li>' for x in PLANS.values())
        rules = [t(request, "يجب أن تكون العضوية سارية في يوم الزيارة أو الجولة.", "The membership has to be valid on the day of the visit or the tour."), t(request, "بعض الجولات للأعضاء فقط.", "Some guided tours are for members only."), t(request, f"يمكن تجديد العضوية ابتداءً من {RENEW} يومًا قبل نهايتها. تبدأ السنة الجديدة بعد نهاية القديمة.", f"A membership can be renewed from {RENEW} days before it ends. The new year starts after the end of the old one.")]
        now = form = ""
        if m:
            over = m["to"] < date.today()
            now = f'<section class="card{" old" if over else ""}"><h2>{PLANS[m["kind"]][english]}</h2><p class="big">{e(m["name"])}</p><p>{t(request, "انتهت في" if over else "سارية حتى", "Ended on" if over else "Valid until")} {day(request, m["to"], False)}</p></section>'
        if not user:
            form = f'<p><a class="go" href="{at(request, "/signin")}?next={at(request, "/membership")}">{t(request, "سجّل الدخول لتصبح عضوًا", "Sign in to become a member")}</a></p>'
        elif user["role"] != "visitor":
            form = ""
        elif m and m["to"] - timedelta(RENEW) > date.today():
            form = f'<p class="warn">{t(request, "يمكنك التجديد ابتداءً من", "You can renew from")} {day(request, m["to"] - timedelta(RENEW), False)}.</p>'
        else:
            form = f'<h2>{t(request, "جدّد العضوية", "Renew the membership") if m else t(request, "انضم إلينا", "Become a member")}</h2><form method="post" action="{at(request, "/membership")}" class="box">' + select("kind", t(request, "العضوية", "Membership"), [(k, f"{x[english]}{t(request, '، ', ', ')}{money(request, x[2])}") for k, x in PLANS.items()], v.get("kind", m["kind"] if m else "")) + field("name", t(request, "الاسم على البطاقة", "Name on the card"), v.get("name", ""), err, t(request, "كما في بطاقة الهوية", "As on your identity card"), more='required maxlength="40" autocomplete="name"') + f'<button>{t(request, "أرسل", "Send")}</button></form><p>{t(request, "تدفع في زيارتك القادمة.", "You pay on your next visit.")}</p>'
        return page(request, t(request, "العضوية", "Membership"), f'<h1>{t(request, "العضوية", "Membership")}</h1>{now}<ul>{rows}</ul><ul>{"".join(f"<li>{r}</li>" for r in rules)}</ul>{form}')

    @both("get", "/membership")
    def membership(request: Request):
        return membership_page(request)

    @both("post", "/membership")
    async def join(request: Request):
        if stop := need(request):
            return stop
        v, user = await fields(request), me(request)
        m, name, today = user["member"], v.get("name", ""), date.today()
        if m and m["to"] - timedelta(RENEW) > today:
            return membership_page(request)
        letters = r"[^\W\d_]" if fixed else "[A-Za-z]"
        if not re.fullmatch(rf"{letters}(?:{letters}|[\u064b-\u0652 .'’-]){{1,39}}", name):
            return membership_page(request, v, t(request, "اكتب اسمًا من حرفين على الأقل. الأرقام والرموز غير مسموحة.", "Enter a name of at least two letters. Digits and symbols are not allowed."))
        begin = m["to"] + timedelta(1) if m and m["to"] >= today else today
        user["member"] = {"kind": v.get("kind") if v.get("kind") in PLANS else "single", "name": name, "from": m["from"] if begin > today else begin, "to": begin + timedelta(364)}
        tell(request, "أهلًا بك! عضويتك سارية.", "Welcome! Your membership is valid.")
        return go(at(request, "/membership"))

    # tickets

    def free_tickets(request, on):
        m = member_on(request, on) if fixed else (me(request) or {}).get("member")
        return PLANS[m["kind"]][3] if m else 0

    def work_out(count, free):
        """The lines of an order with their amounts, and the total. Each line: what, in English, amount."""
        free = min(free, count["adult"])
        lines = [(f"{x[0]}: {count[k]} × {x[2]}", f"{x[1]}: {count[k]} × {x[2]}", count[k] * x[2]) for k, x in TICKETS.items() if count[k]]
        if free:
            lines.append((f"مجانًا للأعضاء: {free}", f"Free for members: {free}", -free * TICKETS["adult"][2]))
        total = sum(x for *_, x in lines)
        paying = count["adult"] - free + count["student"] + count["child"] if fixed else sum(count.values())
        if paying >= GROUP:
            off = total * GROUP_OFF // 100
            lines.append((f"خصم المجموعات {GROUP_OFF}%", f"Group discount {GROUP_OFF}%", -off))
            total -= off
        if total:
            lines.append(("رسم الحجز", "Booking fee", FEE))
            total += FEE
        return lines, total

    def sums(request, count, free):
        lines, total = work_out(count, free)
        return table(t(request, "الطلب", "Order"), [t(request, "البند", "Item"), t(request, "المبلغ", "Amount")], [[x[en(request)], f'<bdi dir="ltr">{x[2]}</bdi>'.replace("-", "−")] for x in lines] + [[f"<b>{t(request, 'المجموع', 'Total')}</b>", f"<b>{money(request, total)}</b>"]])

    def tickets_page(request, v=None, errs=None):
        errs, days = errs or {}, open_days(datetime.now())
        v = v or {k: str(x) for k, x in sess(request).get("cart", {}).items()}
        inputs = "".join(field(k, x[en(request)], v.get(k, "1" if k == "adult" and not v else "0"), errs.get(k), money(request, x[2]) if x[2] else t(request, "مجانًا", "free"), "number", f'min="0" max="{MOST}" step="1" inputmode="numeric" required data-price="{x[2]}"') for k, x in TICKETS.items())
        text = t(request, "المجموع حتى الآن", "Total so far")
        return page(request, t(request, "التذاكر", "Tickets"), f'''<h1>{t(request, "احجز التذاكر", "Book tickets")}</h1><p>{t(request, "التذكرة ليوم واحد وتشمل كل المعارض. المتحف مغلق يوم الثلاثاء.", "A ticket is valid for one day and includes all exhibitions. The museum is closed on Tuesdays.")} <a href="{at(request, "/visit")}">{t(request, "الساعات والشروط", "Hours and rules")}</a></p>{f'<p class="err" role="alert">{errs["all"]}</p>' if errs.get("all") else ""}
<form method="post" action="{at(request, "/tickets")}" id="order" data-group="{GROUP}" data-off="{GROUP_OFF}" data-fee="{FEE}">{select("day", t(request, "يوم الزيارة", "Day of the visit"), [(d.isoformat(), day(request, d), f' data-free="{free_tickets(request, d)}"') for d in days], v.get("day", ""), errs.get("day"))}<div class="tools">{inputs}</div><p class="sum" role="status">{text}: <b id="sum" data-word="{t(request, "درهم", "dirhams")}">–</b> <span class="tip">{t(request, f"مع رسم الحجز {money(request, FEE)}", f"with the booking fee of {FEE} dirhams")}</span></p><button>{t(request, "متابعة", "Continue")}</button></form>''')

    @both("get", "/tickets")
    def tickets(request: Request):
        return tickets_page(request)

    @both("post", "/tickets")
    async def do_tickets(request: Request):
        v, errs, count = await fields(request), {}, {}
        for k in TICKETS:
            text = v.get(k, "") or "0"
            if re.fullmatch(r"[0-9٠-٩]{1,2}", text) and int(text) <= MOST:
                count[k] = int(text)
            else:
                errs[k] = t(request, f"اكتب عددًا من 0 إلى {MOST}.", f"Enter a number from 0 to {MOST}.")
        if v.get("day") not in [d.isoformat() for d in open_days(datetime.now())]:
            errs["day"] = t(request, "اختر يومًا من القائمة.", "Choose a day from the list.")
        if not errs and not count["adult"] + count["student"]:
            errs["all"] = t(request, "يجب أن يكون في الطلب بالغ أو طالب على الأقل.", "An order needs at least one adult or student.")
        elif not errs and sum(count.values()) > MOST:
            errs["all"] = t(request, "الطلب الواحد لثلاثين شخصًا على الأكثر.", f"One order is for at most {MOST} people.")
        if errs:
            return tickets_page(request, v, errs)
        sess(request)["cart"] = {"day": v["day"], **count}
        return go(at(request, "/tickets/check"))

    def cart_of(request):
        cart = sess(request).get("cart")
        if cart and cart["day"] in [d.isoformat() for d in open_days(datetime.now())]:
            return date.fromisoformat(cart["day"]), {k: cart[k] for k in TICKETS}

    @both("get", "/tickets/check")
    def check(request: Request):
        if stop := need(request):
            return stop
        if not cart_of(request):
            return go(at(request, "/tickets"))
        on, count = cart_of(request)
        return page(request, t(request, "راجع طلبك", "Check your order"), f'<h1>{t(request, "راجع طلبك", "Check your order")}</h1><p>{t(request, "يوم الزيارة", "Day of the visit")}: <b>{day(request, on)}</b></p>{sums(request, count, free_tickets(request, on))}<p>{t(request, "الدفع عند المدخل.", "You pay at the entrance.")}</p><form method="post" action="{at(request, "/tickets/check")}" class="acts"><button>{t(request, "احجز", "Book")}</button><a class="go calm" href="{at(request, "/tickets")}">{t(request, "عدّل", "Change")}</a></form>')

    @both("post", "/tickets/check")
    def book(request: Request):
        if stop := need(request):
            return stop
        if not cart_of(request):
            return go(at(request, "/me"))
        on, count = cart_of(request)
        n = lab.db["next"]
        lab.db["next"] += 1
        code = "".join("ABCDEFGHJKLMNPQRSTUVWXYZ23456789"[(n * f + 11) % 32] for f in (7, 13, 29, 5, 17, 3, 11, 23))
        lab.db["orders"][f"M-{n}"] = {"owner": key_of(request), "day": on, "sold": on, "count": count, "free": free_tickets(request, on), "code": f"{code[:4]}-{code[4:]}", "used": False, "moved": False, "cancelled": False}
        sess(request).pop("cart")
        tell(request, "حُجزت تذاكرك. نراك قريبًا!", "Your tickets are booked. See you soon!")
        return go(at(request, f"/orders/M-{n}"))

    def state(request, o):
        key = "cancelled" if o["cancelled"] else "used" if o["used"] else "over" if o["day"] < date.today() else "booked"
        return key, {"cancelled": t(request, "ملغى", "Cancelled"), "used": t(request, "تمت الزيارة", "Visited"), "over": t(request, "لم يُستعمل", "Not used"), "booked": t(request, "محجوز", "Booked")}[key]

    def order_of(request, no):
        o = lab.db["orders"].get(no)
        return o if o and o["owner"] == key_of(request) else None

    def order_page(request, no, o, err=""):
        key, text = state(request, o)
        more = ""
        if key == "booked":
            more = f'<p><a class="go" href="{at(request, f"/orders/{no}/ticket.txt")}" download>{t(request, "نزّل التذكرة", "Download the ticket")}</a></p>'
            if o["day"] > date.today():
                days = [(d.isoformat(), day(request, d)) for d in open_days(datetime.now()) if d != o["day"]]
                more += f'<h2>{t(request, "يوم آخر", "Another day")}</h2>' + (f'<p>{t(request, "نُقل هذا الطلب من قبل، ولا يمكن نقله مرة ثانية.", "This order was moved before and cannot be moved again.")}</p>' if o["moved"] else f'<form method="post" action="{at(request, f"/orders/{no}/move")}" class="box">{select("day", t(request, "اليوم الجديد", "New day"), days, "", err)}<button>{t(request, "انقل الطلب", "Move the order")}</button></form>')
                more += f'<h2>{t(request, "الإلغاء", "Cancelling")}</h2><form method="post" action="{at(request, f"/orders/{no}/cancel")}"><button class="calm">{t(request, "ألغِ الطلب", "Cancel the order")}</button></form>'
        return page(request, t(request, f"الطلب {no}", f"Order {no}"), f'<p><a href="{at(request, "/me")}">{t(request, "حسابي", "My account")}</a></p><h1>{t(request, "الطلب", "Order")} <bdi dir="ltr">{no}</bdi></h1><dl><dt>{t(request, "الحالة", "State")}</dt><dd>{text}</dd><dt>{t(request, "يوم الزيارة", "Day of the visit")}</dt><dd>{day(request, o["day"])}</dd><dt>{t(request, "الرمز", "Code")}</dt><dd><bdi dir="ltr">{o["code"]}</bdi></dd></dl>{sums(request, o["count"], o["free"])}{more}')

    @both("get", "/orders/{no}")
    def one_order(no: str, request: Request):
        if stop := need(request):
            return stop
        o = order_of(request, no)
        return order_page(request, no, o) if o else lab.not_found(request)

    @both("post", "/orders/{no}/{do}")
    async def change_order(no: str, do: str, request: Request):
        if stop := need(request):
            return stop
        o = order_of(request, no)
        if not o or do not in ("move", "cancel"):
            return lab.not_found(request)
        if state(request, o)[0] != "booked" or o["day"] <= date.today() or do == "move" and o["moved"]:
            return order_page(request, no, o)
        if do == "cancel" and (await fields(request)).get("sure") != "yes":
            return page(request, t(request, "إلغاء الطلب؟", "Cancel the order?"), f'<h1>{t(request, "إلغاء الطلب؟", "Cancel the order?")}</h1><p>{t(request, "لا يمكن استعادة الطلب بعد إلغائه.", "An order that is cancelled cannot be brought back.")}</p><form method="post" action="{at(request, f"/orders/{no}/cancel")}" class="acts"><button name="sure" value="yes">{t(request, "نعم، ألغِه", "Yes, cancel it")}</button><a class="go calm" href="{at(request, f"/orders/{no}")}">{t(request, "احتفظ به", "Keep it")}</a></form>')
        if do == "cancel":
            o["cancelled"] = True
            tell(request, "أُلغي الطلب.", "The order is cancelled.")
            return go(at(request, f"/orders/{no}"))
        to = (await fields(request)).get("day")
        if to not in [d.isoformat() for d in open_days(datetime.now()) if d != o["day"]]:
            return order_page(request, no, o, t(request, "اختر يومًا من القائمة.", "Choose a day from the list."))
        o.update(day=date.fromisoformat(to), moved=True)
        tell(request, "نُقل الطلب إلى اليوم الجديد.", "The order is moved to the new day.")
        return go(at(request, f"/orders/{no}"))

    @both("get", "/orders/{no}/ticket.txt")
    def ticket(no: str, request: Request):
        if stop := need(request):
            return stop
        o = order_of(request, no)
        if not o or state(request, o)[0] != "booked":
            return lab.not_found(request)
        on, total = o["day"] if fixed else o["sold"], work_out(o["count"], o["free"])[1]
        rows = [t(request, "متحف الواحات", "MUSEUM OF THE OASES"), t(request, f"الطلب: {no}", f"Order: {no}"), t(request, f"الرمز: {o['code']}", f"Code: {o['code']}"), t(request, f"صالحة ليوم: {day(request, on)}", f"Valid on: {day(request, on)}")]
        rows += [f"{x[en(request)]}: {o['count'][k]}" for k, x in TICKETS.items() if o["count"][k]] + [t(request, f"المبلغ عند المدخل: {money(request, total)}", f"To pay at the entrance: {money(request, total)}")]
        return Response("\ufeff" + "\r\n".join(rows) + "\r\n", media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="ticket-{no}.txt"', "Cache-Control": "no-store"})

    # guided tours

    def tongue(request, x):
        return {"ar": t(request, "العربية", "Arabic"), "en": t(request, "الإنجليزية", "English")}[x["lang"]]

    @both("get", "/tours")
    def tours(request: Request):
        lang = request.query_params.get("lang", "")
        rows = sorted(((k, x) for k, x in lab.db["tours"].items() if lang not in ("ar", "en") or x["lang"] == lang), key=lambda r: (r[1]["on"], r[1]["hour"]))
        cells = [[f'<a href="{at(request, f"/tours/{k}")}">{x["en" if en(request) else "ar"]}</a>' + (f' <span class="tag">{t(request, "للأعضاء فقط", "Members only")}</span>' if x["members"] else ""), day(request, x["on"]), f"{x['hour']}:00", tongue(request, x), places(request, x["left"]) if x["left"] else t(request, "مكتملة، قائمة انتظار", "Full, waiting list")] for k, x in rows]
        return page(request, t(request, "الجولات", "Guided tours"), f'<h1>{t(request, "الجولات", "Guided tours")}</h1><p>{t(request, "الجولة مشمولة بتذكرة المتحف، لكن المكان يحتاج إلى حجز.", "A tour is included in the ticket for the museum, but you need to book a place.")}</p><form class="tools" action="{at(request, "/tours")}">{select("lang", t(request, "لغة الجولة", "Language of the tour"), [("", t(request, "كل اللغات", "All languages")), ("ar", t(request, "العربية", "Arabic")), ("en", t(request, "الإنجليزية", "English"))], lang)}<button>{t(request, "اعرض", "Show")}</button></form>{table(t(request, "الجولات", "Guided tours"), [t(request, "الجولة", "Tour"), t(request, "اليوم", "Day"), t(request, "الساعة", "Time"), t(request, "اللغة", "Language"), t(request, "الأماكن الباقية", "Places left")], cells)}')

    def tour_of(id):
        return lab.db["tours"].get(int(id)) if re.fullmatch(r"[0-9]{1,4}", id) else None

    def own_place(request, x):
        """What this visitor has: a booking, a place in the waiting list, or nothing."""
        who = key_of(request)
        return next((("booked", p) for p in x["people"] if p["who"] == who), None) or next((("waiting", p) for p in x["waiting"] if p["who"] == who), None) if who else None

    def tour_page(request, id, x, err=""):
        english, mine = en(request), own_place(request, x)
        facts = [(t(request, "اليوم", "Day"), day(request, x["on"])), (t(request, "الساعة", "Time"), f"{x['hour']}:00"), (t(request, "المدة", "Duration"), t(request, f"{x['minutes']} دقيقة", f"{x['minutes']} minutes")), (t(request, "لغة الجولة", "Language"), tongue(request, x)), (t(request, "نلتقي", "We meet"), x["meet"][english]), (t(request, "الأماكن الباقية", "Places left"), t(request, f"{x['left']} من {x['size']}", f"{x['left']} of {x['size']}"))]
        rule = t(request, "إذا لم تكفِ الأماكن لكل مجموعتك، ندخلكم في قائمة الانتظار. وعندما يلغي أحد حجزه، تعود كل أماكنه ونعطيها بالترتيب لمن تكفيهم في القائمة.", "If there are not enough places for your whole group, we put you on the waiting list. When somebody cancels, all of their places are free again, and we give them in order to those on the list for whom they are enough.")
        only = f'<p class="tag">{t(request, "للأعضاء فقط", "Members only")}</p>' if x["members"] else ""
        if mine:
            kind, p = mine
            at_ = x["waiting"].index(p) + 1 if kind == "waiting" else 0
            text = t(request, f"حجزت لـ: {people(request, p['n'])}.", f"You have booked for {people(request, p['n'])}.") if kind == "booked" else t(request, f"أنت على قائمة الانتظار ({people(request, p['n'])})، ورقمك فيها {at_}.", f"You are on the waiting list for {people(request, p['n'])}. Your number is {at_}.")
            form = f'<p class="warn">{text}</p><form method="post" action="{at(request, f"/tours/{id}/cancel")}"><button class="calm">{t(request, "ألغِ الحجز", "Cancel the booking") if kind == "booked" else t(request, "اترك القائمة", "Leave the list")}</button></form>'
        elif not me(request):
            form = f'<p><a class="go" href="{at(request, "/signin")}?next={at(request, f"/tours/{id}")}">{t(request, "سجّل الدخول للحجز", "Sign in to book")}</a></p>'
        elif me(request)["role"] != "visitor":
            form = ""
        elif x["members"] and fixed and not member_on(request, x["on"]):
            form = f'<p class="warn">{t(request, "هذه الجولة للأعضاء فقط. يجب أن تكون عضويتك سارية في يوم الجولة.", "This tour is for members only. Your membership has to be valid on the day of the tour.")} <a href="{at(request, "/membership")}">{t(request, "العضوية", "Membership")}</a></p>'
        else:
            form = f'<form method="post" action="{at(request, f"/tours/{id}/book")}" class="box">{select("n", t(request, "عدد الأشخاص", "Number of people"), [(n, n) for n in range(1, TOUR_MOST + 1)], "1", err)}<button>{t(request, "احجز", "Book") if x["left"] else t(request, "إلى قائمة الانتظار", "Join the waiting list")}</button></form>'
        return page(request, x["en" if english else "ar"], f'<p><a href="{at(request, "/tours")}">{t(request, "كل الجولات", "All tours")}</a></p><h1>{x["en" if english else "ar"]}</h1>{only}<dl>{"".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in facts)}</dl><h2>{t(request, "حجزك", "Your booking")}</h2>{form}<p class="tip">{rule}</p>')

    @both("get", "/tours/{id}")
    def one_tour(id: str, request: Request):
        x = tour_of(id)
        return tour_page(request, id, x) if x else lab.not_found(request)

    @both("post", "/tours/{id}/{do}")
    async def change_tour(id: str, do: str, request: Request):
        if stop := need(request):
            return stop
        x = tour_of(id)
        if not x or do not in ("book", "cancel"):
            return lab.not_found(request)
        mine = own_place(request, x)
        if do == "book":
            n = (await fields(request)).get("n", "")
            if mine or x["members"] and fixed and not member_on(request, x["on"]):
                return tour_page(request, id, x)
            if not re.fullmatch(f"[1-{TOUR_MOST}]", n):
                return tour_page(request, id, x, t(request, f"اختر من 1 إلى {TOUR_MOST}.", f"Choose 1 to {TOUR_MOST}."))
            entry = {"who": key_of(request), "name": me(request)["name"][0], "n": int(n)}
            if entry["n"] <= x["left"]:
                x["left"] -= entry["n"]
                x["people"].append(entry)
                tell(request, "حُجزت أماكنكم.", "Your places are booked.")
            else:
                x["waiting"].append(entry)
                tell(request, "لا تكفي الأماكن الباقية، فأدخلناك في قائمة الانتظار.", "There are not enough places left. You are on the waiting list now.")
        elif mine:
            kind, p = mine
            x["people" if kind == "booked" else "waiting"].remove(p)
            if kind == "booked":
                x["left"] += p["n"] if fixed else 1
                for w in list(x["waiting"]):
                    if w["n"] <= x["left"]:
                        x["waiting"].remove(w)
                        x["people"].append(w)
                        x["left"] -= w["n"]
            tell(request, *(("أُلغي الحجز.", "The booking is cancelled.") if kind == "booked" else ("خرجت من قائمة الانتظار.", "You have left the waiting list.")))
        return go(at(request, f"/tours/{id}"))

    @both("get", "/me")
    def account(request: Request):
        if stop := need(request):
            return stop
        english, user = en(request), me(request)
        orders = [[f'<a href="{at(request, f"/orders/{no}")}"><bdi dir="ltr">{no}</bdi></a>', day(request, o["day"]), people(request, sum(o["count"].values())), money(request, work_out(o["count"], o["free"])[1]), state(request, o)[1]] for no, o in sorted(lab.db["orders"].items(), key=lambda r: r[1]["day"], reverse=True) if o["owner"] == key_of(request)]
        mine = [(k, x, own_place(request, x)) for k, x in lab.db["tours"].items() if own_place(request, x)]
        m = user["member"]
        card = f'{PLANS[m["kind"]][english]}{t(request, "، ", ", ")}{t(request, "انتهت في" if m["to"] < date.today() else "سارية حتى", "ended on" if m["to"] < date.today() else "valid until")} {day(request, m["to"], False)}' if m else t(request, "لا توجد عضوية", "None")
        lines = "".join(f'<li><a href="{at(request, f"/tours/{k}")}">{x["en" if english else "ar"]}</a> <span>{day(request, x["on"])}{t(request, "، ", ", ")}{x["hour"]}:00. {people(request, p["n"])}. {t(request, "محجوز", "Booked") if kind == "booked" else t(request, "على قائمة الانتظار", "On the waiting list")}</span></li>' for k, x, (kind, p) in mine)
        return page(request, t(request, "حسابي", "My account"), f'<h1>{t(request, "أهلًا", "Hello")} {e(user["name"][english])}</h1><p>{t(request, "العضوية", "Membership")}: {card}. <a href="{at(request, "/membership")}">{t(request, "التفاصيل", "Details")}</a></p><h2>{t(request, "طلباتي", "My orders")}</h2>{table(t(request, "طلباتي", "My orders"), [t(request, "الطلب", "Order"), t(request, "اليوم", "Day"), t(request, "لمن", "For"), t(request, "المجموع", "Total"), t(request, "الحالة", "State")], orders)}<h2>{t(request, "جولاتي", "My tours")}</h2>' + (f'<ul class="lines">{lines}</ul>' if mine else f'<p>{t(request, "لم تحجز جولة بعد.", "You have not booked a tour yet.")} <a href="{at(request, "/tours")}">{t(request, "الجولات", "Guided tours")}</a></p>'))

    # staff

    @both("get", "/door")
    def door(request: Request):
        if stop := need(request, "staff"):
            return stop
        code = request.query_params.get("code", "").strip().upper()[:20]
        found = next(((no, o) for no, o in lab.db["orders"].items() if code and o["code"].replace("-", "") == code.replace("-", "").replace(" ", "")), None)
        box, out = field("code", t(request, "رمز التذكرة", "Code of the ticket"), code, more='dir="ltr" maxlength="20" autocomplete="off"'), ""
        if code and not found:
            out = f'<p class="err" role="alert">{t(request, "لا يوجد طلب بهذا الرمز.", "There is no order with this code.")}</p>'
        elif found:
            no, o = found
            key, text = state(request, o)
            out = f'<h2>{t(request, "الطلب", "Order")} <bdi dir="ltr">{no}</bdi></h2><dl><dt>{t(request, "الحالة", "State")}</dt><dd>{text}</dd><dt>{t(request, "يوم الزيارة", "Day of the visit")}</dt><dd>{day(request, o["day"])}</dd></dl>{sums(request, o["count"], o["free"])}'
            out += f'<form method="post" action="{at(request, "/door")}"><input type="hidden" name="code" value="{o["code"]}"><button>{t(request, "أدخلهم", "Let them in")}</button></form>' if key == "booked" and o["day"] == date.today() else f'<p class="warn">{t(request, "هذه التذكرة ليست صالحة اليوم.", "This ticket is not valid today.")}</p>'
        return page(request, t(request, "المدخل", "Entrance"), f'<h1>{t(request, "المدخل", "Entrance")}</h1><p>{today_line(request)}</p><form action="{at(request, "/door")}" class="box">{box}<button>{t(request, "تحقّق", "Check")}</button></form>{out}')

    @both("post", "/door")
    async def let_in(request: Request):
        if stop := need(request, "staff"):
            return stop
        code = (await fields(request)).get("code", "")
        o = next((o for o in lab.db["orders"].values() if o["code"] == code), None)
        if o and state(request, o)[0] == "booked" and o["day"] == date.today():
            o["used"] = True
            tell(request, f"سُجّل الدخول: {people(request, sum(o['count'].values()))}.", f"Let in: {people(request, sum(o['count'].values()))}.")
        return go(at(request, "/door"))

    @both("get", "/groups")
    def groups(request: Request):
        if stop := need(request, "staff"):
            return stop
        names = lambda rows: "، ".join(f"{e(p['name'])} ({p['n']})" for p in rows) or "–"  # noqa: E731
        return page(request, t(request, "المشاركون", "Participants"), f'<h1>{t(request, "المشاركون في الجولات", "Participants of the tours")}</h1><p>{t(request, "تظهر هنا الحجوزات عبر الموقع. الأماكن المحجوزة بالهاتف محسوبة في الأماكن الباقية.", "These are the bookings from the website. Places that were booked by telephone are counted in the places left.")}</p>' + table(t(request, "المشاركون", "Participants"), [t(request, "الجولة", "Tour"), t(request, "اليوم", "Day"), t(request, "الأماكن الباقية", "Places left"), t(request, "محجوز", "Booked"), t(request, "ينتظر", "Waiting")], [[x["en" if en(request) else "ar"], day(request, x["on"]), t(request, f"{x['left']} من {x['size']}", f"{x['left']} of {x['size']}"), names(x["people"]), names(x["waiting"])] for x in lab.db["tours"].values()]))

    return app
