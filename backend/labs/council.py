"""Yasmeen Spring Municipality: permits, appointments and damage reports of a small town, in Arabic with an English version."""

import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><circle cx="16" cy="16" r="16" fill="#5b6b2f"/><path d="M16 5l3 8 8 3-8 3-3 8-3-8-8-3 8-3z" fill="#fff6e0"/><circle cx="16" cy="16" r="3" fill="#d99a1c"/></svg>'
DAYS_AR = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
MONTHS_AR = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")
BASE, METRE, FREE, RENEWAL, ANSWER, SOON, PER_PAGE = 50, 3, 10, 20, 10, 30, 10
TYPES = {"fence": ("سور حول الأرض", "Fence around a plot", "لبناء سور أو سياج على حدود أرضك.", "For a wall or a fence on the edge of your plot."),
         "sign": ("لافتة محل", "Shop sign", "لتعليق لافتة على واجهة محل أو مكتب.", "For a sign on the front of a shop or an office."),
         "gathering": ("مناسبة في مكان عام", "Event in a public place", "لإقامة سوق أو احتفال في ساحة أو حديقة.", "For a market or a celebration in a square or a park.")}
FLAT = {"sign": 40, "gathering": 30}
DEPTS = {"building": ("قسم المباني", "Building department", ("8:00", "8:30", "10:00", "10:30", "12:00")), "trade": ("قسم المحال", "Trade department", ("9:00", "9:30", "11:00", "13:00")), "streets": ("قسم الطرق", "Streets department", ("8:30", "9:00", "12:30", "13:30"))}
DISTRICTS = {"old": ("الحي القديم", "Old Quarter"), "orchards": ("حي البساتين", "Orchards"), "hill": ("حي التل", "Hillside"), "station": ("حي المحطة", "Station")}
KINDS = {"light": ("مصباح شارع لا يضيء", "Street light is out"), "hole": ("حفرة في الطريق", "Hole in the road"), "leak": ("تسرب ماء", "Water leak"), "bin": ("حاوية نفايات ممتلئة", "Full waste container"), "pavement": ("رصيف متضرر", "Damaged pavement")}
STATES = {"received": ("وصل الطلب", "Received"), "review": ("قيد الدراسة", "In review"), "granted": ("صدرت الرخصة", "Granted"), "refused": ("مرفوض", "Refused"), "withdrawn": ("مسحوب", "Withdrawn")}
STEPS = {"new": ("جديد", "New"), "working": ("نعمل عليه", "In progress"), "fixed": ("تم الإصلاح", "Fixed"), "double": ("مكرر", "Reported twice")}
NOTICES = {"water": ("قطع الماء في حي التل يوم الثلاثاء", "No water in Hillside on Tuesday", "يُقطع الماء في حي التل يوم الثلاثاء القادم من 9:00 إلى 12:00 بسبب تجديد الأنابيب. نرجو تخزين ما تحتاجونه.", "The water in Hillside is off next Tuesday from 9:00 to 12:00 because pipes are renewed. Please store what you need."),
           "trees": ("200 شجرة ياسمين جديدة في الحي القديم", "200 new jasmine trees in the Old Quarter", "زرعنا مع طلاب البلدة 200 شجرة ياسمين على جانبي الطرق في الحي القديم.", "Together with the pupils of the town we have planted 200 jasmine trees along the streets of the Old Quarter."),
           "market": ("سوق المزارعين كل يوم سبت", "Farmers' market every Saturday", "يُفتح سوق المزارعين في ساحة النبع كل يوم سبت من 7:00 إلى 13:00.", "The farmers' market in Spring Square is open every Saturday from 7:00 to 13:00.")}
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def working(on, step=1):
    """This day, or the nearest working day, from Sunday to Thursday."""
    while on.weekday() in (4, 5):
        on += timedelta(step)
    return on


def add_working(on, n):
    for _ in range(n):
        on = working(on + timedelta(1))
    return on


def plus_year(on):
    return on.replace(year=on.year + 1, day=28 if (on.month, on.day) == (2, 29) else on.day)


def counted(n, one, two, few, many):
    """An Arabic number with its noun."""
    return one if n == 1 else two if n == 2 else f"{n} {few}" if 3 <= n % 100 <= 10 else f"{n} {many}"


def seed():
    today, now = date.today(), datetime.now()
    ago = lambda n: working(today - timedelta(n), -1)  # noqa: E731
    permits = []

    def permit(owner, kind, place, metres, state, made, granted=None, until=None, reason=""):
        permits.append({"no": f"R-{1182 + len(permits) * 7}", "owner": owner, "kind": kind, "place": place, "metres": metres, "state": state, "made": made, "granted": granted, "until": until, "reason": reason, "renewed": 0})

    end = today + timedelta(19)
    start = end.replace(year=end.year - 1, day=28 if (end.month, end.day) == (2, 29) else end.day)
    permit("anas", "gathering", "حديقة البساتين", 0, "granted", start - timedelta(130), start - timedelta(121), plus_year(start - timedelta(121)))
    permit("widad", "fence", "شارع الزيتون 14، حي البساتين", 24, "granted", start - timedelta(9), start, end)
    permit("anas", "fence", "طريق التل 3، حي التل", 8, "granted", ago(75), ago(64), plus_year(ago(64)))
    permit("widad", "gathering", "ساحة النبع", 0, "refused", ago(34), reason="الساحة محجوزة لسوق المزارعين في هذا اليوم. يمكنك اختيار يوم آخر أو حديقة البساتين.")
    permit("anas", "sign", "شارع السوق 40، الحي القديم", 0, "refused", ago(21), reason="اللافتة أعلى من 3 أمتار. نرجو تقديم رسم جديد.")
    permit("widad", "sign", "شارع السوق 22، الحي القديم", 0, "review", ago(9))
    permit("anas", "gathering", "حديقة المحطة", 0, "received", ago(2))
    reports = []

    def report(by, kind, district, place, text, state, made, hide=False, of=None):
        reports.append({"id": 3001 + len(reports), "by": by, "kind": kind, "district": district, "place": place, "text": text, "state": state, "made": made, "hide": hide, "of": of})

    names = ("widad", "anas", "rima", "fadi", "hind", "majed")
    lines = (("light", "old", "شارع السوق، قرب الصيدلية", "المصباح مطفأ منذ أسبوع."), ("hole", "hill", "طريق التل، عند المنعطف", "حفرة عميقة في وسط الطريق."), ("bin", "station", "ساحة المحطة", "الحاوية ممتلئة منذ يومين."),
             ("pavement", "orchards", "شارع الزيتون 30", "حجارة الرصيف مرتفعة ويتعثر بها المارة."), ("leak", "old", "زقاق الخزافين", "ماء يخرج من تحت الرصيف."), ("light", "orchards", "مدخل الحديقة", "مصباحان مطفآن عند المدخل."),
             ("hole", "station", "شارع القطار 9", "حفرة صغيرة أمام موقف الحافلات."), ("bin", "hill", "قرب المدرسة", "غطاء الحاوية مفقود."), ("pavement", "old", "شارع السوق 51", "الرصيف غير مستوٍ أمام المخبز."),
             ("light", "hill", "درج التل", "الدرج مظلم في المساء."), ("leak", "station", "شارع القطار 20", "الماء يسيل منذ الصباح."), ("hole", "orchards", "طريق البئر", "حفرة بعد المطر الأخير."))
    for n in range(21):
        kind, district, place, text = lines[n % 12]
        report(names[(n * 5 + 2) % 4 + 2], kind, district, place if n < 12 else place + "، الجهة المقابلة", text, "fixed" if n < 17 else ("new", "working")[n % 2], ago(70 - n * 3 if n < 17 else 25 - n))
    report("widad", "light", "orchards", "شارع الزيتون 14", "المصباح أمام بيتنا يومض طوال الليل.", "working", ago(5), hide=True)
    report("anas", "light", "orchards", "شارع الزيتون، قرب رقم 14", "مصباح يومض.", "double", ago(4), of=3022)
    report("anas", "pavement", "hill", "طريق التل 5", "حجر ناقص في الرصيف.", "new", ago(1))
    users = {"widad": {"name": ("وداد سالم", "Widad Salem"), "role": "resident", "password": "Yasmeen-2026!"}, "anas": {"name": ("أنس مراد", "Anas Murad"), "role": "resident", "password": "Zaytoun-2026!"}, "sahar": {"name": ("سحر ناصيف", "Sahar Nassif"), "role": "clerk", "password": "Khatam-2026!"}}
    for k, n in (("rima", ("ريما جابر", "Rima Jaber")), ("fadi", ("فادي عون", "Fadi Aoun")), ("hind", ("هند قاسم", "Hind Kassem")), ("majed", ("ماجد نور", "Majed Nour"))):
        users[k] = {"name": n, "role": "resident", "password": None}
    first = add_working(today, 4)
    return {"permits": permits, "reports": reports, "users": users, "slots": [{"id": 61, "who": "widad", "dept": "streets", "day": first, "at": "9:00", "phone": "0555 017 120"}, {"id": 62, "who": "rima", "dept": "building", "day": first, "at": "10:00", "phone": "0555 017 133"}, {"id": 63, "who": "fadi", "dept": "trade", "day": add_working(today, 2), "at": "11:00", "phone": "0555 017 146"}], "next": 64, "started": now}


def create_app(fixed: bool = False):
    lab = Lab("council", fixed, "yasmeen", seed, ICON)
    app = lab.app
    css, js = lab.asset("council.css", "council.css"), lab.asset("council.js", "council.js")

    def me(request):
        return lab.db["users"].get(sess(request).get("user"))

    def clerk(request):
        return (me(request) or {}).get("role") == "clerk"

    def english(request):
        return sess(request).get("lang") == "en"

    def words(request):
        """The text in the language of this visitor."""
        return (lambda ar, en: en) if english(request) else (lambda ar, en: ar)

    def day(request, on):
        return f"{on:%a} {on.day} {on:%b} {on.year}" if english(request) else f"{DAYS_AR[on.weekday()]} {on.day} {MONTHS_AR[on.month - 1]} {on.year}"

    def riyals(request, n):
        return words(request)(counted(n, "ريال واحد", "ريالان", "ريالات", "ريالًا"), f"{n} riyal{'' if n == 1 else 's'}")

    def page(request, title, body, status=200):
        t, user, here = words(request), me(request), request.url.path
        links = [("/", t("الرئيسية", "Home")), ("/services", t("الرخص", "Permits")), ("/reports", t("البلاغات", "Damage reports")), ("/guide", t("دليل الخدمات", "Guide")), ("/contact", t("اتصل بنا", "Contact"))]
        if user and user["role"] == "resident":
            links += [("/permits", t("طلباتي", "My applications")), ("/appointments", t("مواعيدي", "My appointments")), ("/reports/mine", t("بلاغاتي", "My reports"))]
        elif user:
            links += [("/office", t("طلبات الرخص", "Applications")), ("/office/reports", t("معالجة البلاغات", "Handle reports"))]
        nav = "".join(f'<a href="{u}"{" aria-current=page" if u == here else ""}>{x}</a>' for u, x in links)
        back = here + (f"?{request.url.query}" if request.url.query else "") if request.method == "GET" else "/"
        other = f'<a class="lang" href="/language?to={t("en", "ar")}&amp;next={quote(back)}" lang="{t("en", "ar")}" hreflang="{t("en", "ar")}">{t("English", "العربية")}</a>'
        who = f'<span>{e(user["name"][english(request)])}</span><form method="post" action="/signout"><button class="plain">{t("خروج", "Sign out")}</button></form>' if user else f'<a href="/signin">{t("دخول", "Sign in")}</a>'
        told = sess(request).pop("told", None)
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="{t("ar", "en")}" dir="{t("rtl", "ltr")}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | {t("بلدية نبع الياسمين", "Yasmeen Spring Municipality")}</title><meta name="description" content="{e(title)}. {t("خدمات بلدية نبع الياسمين: الرخص والمواعيد والبلاغات.", "Services of Yasmeen Spring Municipality: permits, appointments and damage reports.")}">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">{t("انتقل إلى المحتوى", "Skip to content")}</a><header><div class="strip">{other}<div class="who">{who}</div></div><a class="crest" href="/"><svg viewBox="0 0 32 32" width="56" height="56" aria-hidden="true"><circle cx="16" cy="16" r="16" fill="#5b6b2f"/><path d="M16 5l3 8 8 3-8 3-3 8-3-8-8-3 8-3z" fill="#fff6e0"/></svg><span>{t("بلدية نبع الياسمين", "Yasmeen Spring Municipality")}</span></a><nav aria-label="{t("القائمة الرئيسية", "Main")}">{nav}</nav></header>
<main id="main">{f'<p class="told" role="status">{e(told)}</p>' if told else ""}{body}</main><footer><p>{t("مبنى البلدية، ساحة النبع 1. من الأحد إلى الخميس، من 8:00 إلى 14:00.", "Town hall, 1 Spring Square. Sunday to Thursday, 8:00 to 14:00.")}</p></footer></body></html>''', status, headers={"Cache-Control": "no-store"})

    def missing(request):
        t = words(request)
        return page(request, t("الصفحة غير موجودة", "Page not found"), f'<h1>{t("الصفحة غير موجودة", "Page not found")}</h1><p>{t("لا يوجد شيء على هذا العنوان.", "There is nothing at this address.")}</p><p><a href="/">{t("الصفحة الرئيسية", "Home page")}</a></p>', 404)

    lab.not_found = missing
    lab.crash_page = lambda request, error: page(request, "حدث خطأ", "<h1>حدث خطأ</h1><p>نرجو المحاولة بعد قليل.</p>", 500)

    def need(request, role):
        user, t = me(request), words(request)
        if not user:
            return go("/signin?next=" + quote(request.url.path))
        if user["role"] != role:
            return page(request, t("غير متاح", "No access"), f'<h1>{t("غير متاح", "No access")}</h1><p>{t("هذه الصفحة ليست جزءًا من حسابك.", "This page is not part of your account.")}</p>', 403)

    def tell(request, text):
        sess(request)["told"] = text

    def field(name, text, value="", err="", tip="", kind="text", more=""):
        ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-err" if err else "") if x)
        more += (' aria-invalid="true"' if err else "") + (f' aria-describedby="{ids}"' if ids else "")
        box = f'<textarea id="{name}" name="{name}" rows="4" dir="auto" {more}>{e(value)}</textarea>' if kind == "area" else f'<input id="{name}" name="{name}" type="{kind}" value="{e(value)}" {more}>'
        return f'<div class="f"><label for="{name}">{text}</label>' + (f'<p class="tip" id="{name}-tip">{tip}</p>' if tip else "") + box + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def select(name, text, options, value="", err=""):
        bad = f' aria-invalid="true" aria-describedby="{name}-err"' if err else ""
        return f'<div class="f"><label for="{name}">{text}</label><select id="{name}" name="{name}"{bad}>' + "".join(f'<option value="{e(k)}"{" selected" if str(k) == str(value) else ""}>{e(x)}</option>' for k, x in options) + "</select>" + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def table(name, heads, rows):
        return f'<div class="scroll" tabindex="0" role="region" aria-label="{e(name)}"><table><thead><tr>{"".join(f"<th scope=col>{h}</th>" for h in heads)}</tr></thead><tbody>{"".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)}</tbody></table></div>'

    def choices(request, source):
        return [(k, x[english(request)]) for k, x in source.items()]

    # for everybody

    @app.get("/language")
    def language(request: Request):
        sess(request)["lang"] = "en" if request.query_params.get("to") == "en" else "ar"
        return go(local_path(request.query_params.get("next"), "/"))

    @app.get("/")
    def home(request: Request):
        t, en, now = words(request), english(request), datetime.now()
        slides = "".join(f'<li{"" if not n else " hidden"}><h3><a href="/notices/{k}">{e(x[en])}</a></h3><p>{e(x[2 + en])}</p></li>' for n, (k, x) in enumerate(NOTICES.items()))
        stop = f'<button type="button" class="plain" id="pause" data-go="{t("تشغيل التبديل", "Start the slides")}">{t("إيقاف التبديل", "Stop the slides")}</button>' if fixed else ""
        office = [("/office", t("طلبات الرخص", "Applications"), t("طلبات تنتظر الرد", "Applications that wait for an answer")), ("/office/reports", t("معالجة البلاغات", "Handle reports"), t("بلاغات لم تنتهِ بعد", "Reports that are not finished"))]
        tiles = "".join(f'<a class="tile" href="{u}"><b>{a}</b><span>{b}</span></a>' for u, a, b in ((("/services", t("طلب رخصة", "Apply for a permit"), t("سور، لافتة محل أو مناسبة عامة", "Fence, shop sign or public event")), ("/appointments/new", t("حجز موعد", "Book an appointment"), t("مع أحد أقسام البلدية", "With a department of the town hall")), ("/reports/new", t("الإبلاغ عن عطل", "Report damage"), t("مصباح، حفرة أو تسرب ماء", "A light, a hole or a water leak"))) if not clerk(request) else office))
        turn = 20 + (now.hour * 60 + now.minute) // 4 % 80
        return page(request, t("الصفحة الرئيسية", "Home"), f'<h1>{t("أهلًا بكم في نبع الياسمين", "Welcome to Yasmeen Spring")}</h1><div class="tiles">{tiles}</div><section class="slides" aria-label="{t("إعلانات", "Notices")}"><h2>{t("إعلانات البلدية", "Notices")}</h2><ul id="slides">{slides}</ul>{stop}</section><section class="band"><h2>{t("زوار هذا الموقع الآن", "Visitors on this site now")}</h2><p class="turn">{turn}</p><p>{t("يتغير هذا الرقم كل بضع دقائق.", "This number changes every few minutes.")}</p></section>')

    @app.get("/notices/{key}")
    def notice(key: str, request: Request):
        t, en = words(request), english(request)
        if key not in NOTICES:
            return missing(request)
        x = NOTICES[key]
        return page(request, x[en], f'<p><a href="/">{t("الصفحة الرئيسية", "Home page")}</a></p><h1>{e(x[en])}</h1><p>{e(x[2 + en])}</p>')

    @app.get("/contact")
    def contact(request: Request):
        t, en = words(request), english(request)
        rows = [[x[en], f'<a href="tel:055501700{n}" dir="ltr">0555 017 00{n}</a>'] for n, x in enumerate(DEPTS.values(), 1)]
        return page(request, t("اتصل بنا", "Contact"), f'<h1>{t("اتصل بنا", "Contact")}</h1><p>{t("نستقبلكم من الأحد إلى الخميس، من 8:00 إلى 14:00. المبنى مغلق يومي الجمعة والسبت.", "We are open from Sunday to Thursday, 8:00 to 14:00. The building is closed on Fridays and Saturdays.")}</p>{table(t("الأقسام", "Departments"), [t("القسم", "Department"), t("الهاتف", "Telephone")], rows)}')

    @app.get("/guide")
    def guide(request: Request):
        t = words(request)
        part = lambda title, *items: f"<h2>{title}</h2><ul>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>"  # noqa: E731
        return page(request, t("دليل الخدمات", "Guide"), f'<h1>{t("دليل الخدمات", "Guide to our services")}</h1><p>{t("أيام العمل هي من الأحد إلى الخميس.", "Working days are Sunday to Thursday.")}</p>'
                    + part(t("الرسوم", "Fees"), t(f"السور: {BASE} ريالًا، و{METRE} ريالات عن كل متر بعد أول {FREE} أمتار. أول {FREE} أمتار مجانية.", f"Fence: {BASE} riyals, and {METRE} riyals for every metre after the first {FREE}. The first {FREE} metres are free."), t(f"لافتة المحل: {FLAT['sign']} ريالًا. المناسبة العامة: {FLAT['gathering']} ريالًا.", f"Shop sign: {FLAT['sign']} riyals. Public event: {FLAT['gathering']} riyals."))
                    + part(t("دراسة الطلب", "How we decide"), t(f"نرد خلال {ANSWER} أيام عمل.", f"We answer within {ANSWER} working days."), t("لا تبدأ العمل قبل صدور الرخصة. يمكنك تنزيل الرخصة بعد الموافقة عليها فقط.", "Do not start before the permit is granted. You can download the permit only after we have granted it."), t("إذا رفضنا طلبًا، تجد سبب الرفض في صفحة الطلب.", "When we refuse an application, you find the reason on the page of the application."), t("الرسم مقابل دراسة الطلب، ولا نعيده إذا رفضنا الطلب.", "The fee pays for the review. We do not give it back when we refuse an application."), t("إذا سحبت طلبك قبل أن نبدأ دراسته، نعيد لك الرسم. بعد ذلك لا نعيده.", "When you withdraw an application before we start to review it, we give back the fee. After that we do not."))
                    + part(t("مدة الرخصة وتجديدها", "How long a permit lasts"), t("الرخصة صالحة سنة واحدة.", "A permit is valid for one year."), t(f"يمكنك تجديدها في آخر {SOON} يومًا، مقابل {RENEWAL} ريالًا.", f"You can renew it in its last {SOON} days, for {RENEWAL} riyals."), t("تبدأ السنة الجديدة من نهاية السنة القديمة، فلا تخسر أي يوم إذا جددت مبكرًا.", "The new year starts at the end of the old one, so you lose no day when you renew early."))
                    + part(t("المواعيد", "Appointments"), t("يمكنك حجز موعد واحد عند كل قسم.", "You can have one appointment with each department."), t("يمكنك إلغاء الموعد حتى اليوم السابق.", "You can cancel an appointment until the day before."))
                    + part(t("البلاغات", "Damage reports"), t("نصلح تسرب الماء خلال يوم عمل واحد، وكل شيء آخر خلال 7 أيام عمل.", "We repair water leaks within 1 working day and everything else within 7 working days."), t("يرى الزوار اسم من أبلغ، إلا إذا طلب إخفاء اسمه.", "Visitors see the name of the person who reported, unless this person asks us to hide it."), t("البلاغ المكرر يُربط بالبلاغ الأول ولا يظهر في القائمة العامة.", "A report that we have already is linked to the first one and is not in the public list."), t("تبقى البلاغات باللغة التي كُتبت بها.", "Reports stay in the language in which they were written.")))

    def signin_page(request, to, v=None, err=""):
        v, t = v or {}, words(request)
        return page(request, t("تسجيل الدخول", "Sign in"), f'<h1>{t("تسجيل الدخول", "Sign in")}</h1>{f"<p class=err role=alert>{e(err)}</p>" if err else ""}<form method="post" action="/signin" class="box"><input type="hidden" name="next" value="{e(to)}">' + field("email", t("البريد الإلكتروني", "Email address"), v.get("email", ""), kind="email", more='dir="ltr" autocomplete="username" required') + field("password", t("كلمة المرور", "Password"), kind="password", more='dir="ltr" autocomplete="current-password" required') + f'<button>{t("دخول", "Sign in")}</button></form>')

    def start(request):
        return "/permits" if me(request)["role"] == "resident" else "/office"

    @app.get("/signin")
    def signin(request: Request):
        return go(start(request)) if me(request) else signin_page(request, local_path(request.query_params.get("next"), ""))

    @app.post("/signin")
    async def do_signin(request: Request):
        v, t = await fields(request), words(request)
        key, _, host = v.get("email", "").lower().partition("@")
        u = lab.db["users"].get(key)
        if not u or not u["password"] or host != "yasmeen.example" or u["password"] != v.get("password"):
            return signin_page(request, local_path(v.get("next"), ""), v, t("البريد الإلكتروني أو كلمة المرور غير صحيحة.", "The email address or the password is not correct."))
        sess(request).update(user=key, _rotate=True)
        return go(local_path(v.get("next"), "") or start(request))

    @app.post("/signout")
    def signout(request: Request):
        lang = sess(request).get("lang")
        sess(request).clear()
        if lang:
            sess(request)["lang"] = lang
        return go("/")

    # permits

    def fee(kind, metres):
        if kind != "fence":
            return FLAT[kind]
        return BASE + METRE * (max(0, metres - FREE) if fixed else metres)

    @app.get("/services")
    def services(request: Request):
        t, en = words(request), english(request)
        cards = "".join(f'<section class="card"><h2><a href="/services/{k}">{x[en]}</a></h2><p>{x[2 + en]}</p></section>' for k, x in TYPES.items())
        return page(request, t("الرخص", "Permits"), f'<h1>{t("الرخص", "Permits")}</h1><div class="cards">{cards}</div>')

    @app.get("/services/{kind}")
    def service(kind: str, request: Request):
        t, en = words(request), english(request)
        if kind not in TYPES:
            return missing(request)
        x = TYPES[kind]
        cost = t(f"{BASE} ريالًا، و{METRE} ريالات عن كل متر بعد أول {FREE} أمتار.", f"{BASE} riyals, and {METRE} riyals for every metre after the first {FREE}.") if kind == "fence" else riyals(request, FLAT[kind])
        return page(request, x[en], f'<p><a href="/services">{t("كل الرخص", "All permits")}</a></p><h1>{x[en]}</h1><p>{x[2 + en]}</p><dl><dt>{t("الرسم", "Fee")}</dt><dd>{cost}</dd><dt>{t("الرد", "Answer")}</dt><dd>{t(f"خلال {ANSWER} أيام عمل", f"within {ANSWER} working days")}</dd><dt>{t("المدة", "Valid for")}</dt><dd>{t("سنة واحدة", "one year")}</dd></dl>' + ("" if clerk(request) else f'<p><a class="go" href="/permits/new/{kind}">{t("قدّم طلبًا", "Apply")}</a></p>'))

    def name(request, p):
        return TYPES[p["kind"]][english(request)]

    def state_of(request, p):
        if p["state"] == "granted" and p["until"] < date.today():
            return words(request)("انتهت مدتها", "Expired")
        return STATES[p["state"]][english(request)]

    def own(request):
        return [p for p in lab.db["permits"] if p["owner"] == sess(request).get("user")]

    @app.get("/permits")
    def permits(request: Request):
        if stop := need(request, "resident"):
            return stop
        t = words(request)
        rows = [[f'<a href="/permits/{p["no"]}"><bdi dir="ltr">{p["no"]}</bdi></a>', name(request, p), day(request, p["made"]), state_of(request, p)] for p in sorted(own(request), key=lambda p: (p["made"], p["no"]), reverse=True)]
        return page(request, t("طلباتي", "My applications"), f'<h1>{t("طلباتي", "My applications")}</h1>{table(t("طلباتي", "My applications"), [t("الرقم", "Number"), t("الرخصة", "Permit"), t("التاريخ", "Date"), t("الحالة", "State")], rows)}<p><a class="go" href="/services">{t("طلب جديد", "New application")}</a></p>')

    def permit_form(request, kind, v=None, errs=None):
        t, v, errs = words(request), v or {}, errs or {}
        metres = field("metres", t("طول السور بالأمتار", "Length of the fence in metres"), v.get("metres", ""), errs.get("metres"), more='inputmode="numeric" maxlength="3"') if kind == "fence" else ""
        note = f'<p class="err" role="alert">{t("نرجو مراجعة الحقول المحددة.", "Please look at the marked fields.")}</p>' if errs else ""
        return page(request, t("طلب رخصة", "Apply for a permit"), f'<p><a href="/services/{kind}">{TYPES[kind][english(request)]}</a></p><h1>{t("طلب رخصة", "Apply for a permit")}: {TYPES[kind][english(request)]}</h1>{note}<form method="post" action="/permits/new/{kind}" class="box">' + field("place", t("العنوان أو المكان", "Address or place"), v.get("place", ""), errs.get("place"), more='maxlength="120" dir="auto"') + metres + f'<button name="do" value="check">{t("التالي: المراجعة", "Next: check")}</button></form>')

    @app.get("/permits/new/{kind}")
    def new_permit(kind: str, request: Request):
        return missing(request) if kind not in TYPES else need(request, "resident") or permit_form(request, kind)

    @app.post("/permits/new/{kind}")
    async def send_permit(kind: str, request: Request):
        if kind not in TYPES:
            return missing(request)
        if stop := need(request, "resident"):
            return stop
        v, t, errs = await fields(request), words(request), {}
        place, metres = v.get("place", ""), v.get("metres", "").translate(DIGITS)
        if not 3 <= len(place) <= 120:
            errs["place"] = t("أدخل العنوان أو المكان.", "Enter the address or the place.")
        if kind == "fence" and not (re.fullmatch(r"[0-9]{1,3}", metres) and 1 <= int(metres) <= 500):
            errs["metres"] = t("أدخل عددًا كاملًا من 1 إلى 500.", "Enter a whole number from 1 to 500.")
        if errs or v.get("do") == "edit":
            return permit_form(request, kind, v, errs)
        n = int(metres) if kind == "fence" else 0
        if v.get("do") != "send":
            size = f'<dt>{t("الطول", "Length")}</dt><dd>{t(counted(n, "متر واحد", "متران", "أمتار", "مترًا"), f"{n} m")}</dd>' if n else ""
            hidden = f'<input type="hidden" name="place" value="{e(place)}"><input type="hidden" name="metres" value="{e(metres)}">'
            return page(request, t("مراجعة الطلب", "Check the application"), f'<h1>{t("مراجعة الطلب", "Check the application")}</h1><dl><dt>{t("الرخصة", "Permit")}</dt><dd>{TYPES[kind][english(request)]}</dd><dt>{t("المكان", "Place")}</dt><dd><bdi>{e(place)}</bdi></dd>{size}<dt>{t("الرسم", "Fee")}</dt><dd>{riyals(request, fee(kind, n))}</dd></dl><p class="tip">{t("يعمل الدفع في وضع تجريبي (sandbox). لا تحتاج إلى بطاقة ولا يُسحب أي مبلغ.", "Payments run in sandbox mode. No card is needed and no money is taken.")}</p><form method="post" action="/permits/new/{kind}" class="acts">{hidden}<button name="do" value="send">{t("إرسال ودفع", "Send and pay")}</button><button name="do" value="edit" class="plain">{t("تعديل", "Change")}</button></form>')
        p = {"no": f"R-{1182 + len(lab.db['permits']) * 7}", "owner": sess(request)["user"], "kind": kind, "place": place, "metres": n, "state": "received", "made": date.today(), "granted": None, "until": None, "reason": "", "renewed": 0}
        lab.db["permits"].append(p)
        tell(request, t("شكرًا لك. وصلنا طلبك.", "Thank you. We have received your application."))
        return go(f"/permits/{p['no']}")

    def progress(request, p):
        t = words(request)
        at = {"received": 0, "review": 1}.get(p["state"], 1 if p.get("early") else 2)
        names = [t("وصل الطلب", "Received"), t("قيد الدراسة", "In review")][:1 if p.get("early") else 2]
        last = STATES[p["state"]][english(request)] if p["state"] not in ("received", "review") else t("القرار", "Decision")
        return '<ol class="track">' + "".join(f'<li{" aria-current=step" if n == at else ""}{" class=done" if n < at else ""}>{x}</li>' for n, x in enumerate([*names, last])) + "</ol>"

    def facts(request, p):
        t, n = words(request), p["metres"]
        size = f'<dt>{t("الطول", "Length")}</dt><dd>{t(counted(n, "متر واحد", "متران", "أمتار", "مترًا"), f"{n} m")}</dd>' if n else ""
        valid = f'<dt>{t("صالحة حتى", "Valid until")}</dt><dd>{day(request, p["until"])}</dd>' if p["until"] else ""
        answer = f'<dt>{t("نرد حتى", "Answer by")}</dt><dd>{day(request, add_working(p["made"], ANSWER))}</dd>' if p["state"] in ("received", "review") else ""
        return f'<dl><dt>{t("الرخصة", "Permit")}</dt><dd>{name(request, p)}</dd><dt>{t("المكان", "Place")}</dt><dd><bdi>{e(p["place"])}</bdi></dd>{size}<dt>{t("الرسم", "Fee")}</dt><dd>{riyals(request, fee(p["kind"], n))}</dd><dt>{t("تاريخ الطلب", "Date")}</dt><dd>{day(request, p["made"])}</dd>{answer}{valid}</dl>'

    def one(request, no):
        return next((p for p in own(request) if p["no"] == no), None)

    def renewable(p):
        return p["state"] == "granted" and 0 <= (p["until"] - date.today()).days <= SOON

    def may_download(p):
        return p["state"] == "granted" or not fixed and p["state"] == "review"

    @app.get("/permits/{no}")
    def permit(no: str, request: Request):
        if stop := need(request, "resident"):
            return stop
        p, t, more = one(request, no), words(request), ""
        if not p:
            return missing(request)
        if p["state"] == "refused" and fixed:
            more += f'<h2>{t("سبب الرفض", "Reason")}</h2><p dir="auto" class="why">{e(p["reason"])}</p>'
        if may_download(p):
            more += f'<p><a href="/permits/{no}/permit.txt">{t("تنزيل الرخصة", "Download the permit")}</a></p>'
        if renewable(p):
            more += f'<h2>{t("التجديد", "Renewal")}</h2><p>{t(f"يمكنك تجديد الرخصة سنة أخرى مقابل {RENEWAL} ريالًا.", f"You can renew the permit for another year for {RENEWAL} riyals.")}</p><form method="post" action="/permits/{no}/renew"><button>{t("جدّد الرخصة", "Renew the permit")}</button></form>'
        if p["state"] in ("received", "review"):
            back = t("لم نبدأ دراسة الطلب بعد. إذا سحبته الآن نعيد لك الرسم.", "We have not started to review the application. When you withdraw it now, we give back the fee.") if p["state"] == "received" else t("بدأنا دراسة الطلب. إذا سحبته الآن لا نعيد لك الرسم.", "We have started to review the application. When you withdraw it now, we do not give back the fee.")
            more += f'<h2>{t("سحب الطلب", "Withdraw")}</h2><p>{back}</p><form method="post" action="/permits/{no}/withdraw"><button class="plain">{t("اسحب الطلب", "Withdraw the application")}</button></form>'
        return page(request, f"{name(request, p)} {no}", f'<p><a href="/permits">{t("طلباتي", "My applications")}</a></p><h1>{name(request, p)} <bdi dir="ltr">{no}</bdi></h1>{progress(request, p)}<p class="state">{state_of(request, p)}</p>{facts(request, p)}{more}')

    @app.get("/permits/{no}/permit.txt")
    def permit_file(no: str, request: Request):
        if stop := need(request, "resident"):
            return stop
        p, t = one(request, no), words(request)
        if not p or not may_download(p):
            return missing(request)
        until = p["until"] or plus_year(p["made"])
        out = [t("بلدية نبع الياسمين", "Yasmeen Spring Municipality"), "", f"{t('رخصة', 'Permit')}: {name(request, p)}", f"{t('الرقم', 'Number')}: {no}", f"{t('الاسم', 'Name')}: {me(request)['name'][english(request)]}", f"{t('المكان', 'Place')}: {p['place']}"] + ([f"{t('الطول بالأمتار', 'Length in metres')}: {p['metres']}"] if p["metres"] else []) + [f"{t('صالحة حتى', 'Valid until')}: {day(request, until)}", ""]
        return Response("\n".join(out), media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{no}.txt"', "Cache-Control": "no-store"})

    @app.post("/permits/{no}/{what}")
    def change_permit(no: str, what: str, request: Request):
        if stop := need(request, "resident"):
            return stop
        p, t = one(request, no), words(request)
        if not p or what not in ("renew", "withdraw"):
            return missing(request)
        if what == "renew" and renewable(p):
            p["until"] = plus_year(p["until"] if fixed else date.today())
            p["renewed"] += 1
            tell(request, t(f"جُددت الرخصة. هي صالحة الآن حتى {day(request, p['until'])}.", f"The permit is renewed. It is valid until {day(request, p['until'])}."))
        elif what == "withdraw" and p["state"] in ("received", "review"):
            back = p["state"] == "received"
            p.update(state="withdrawn", early=back)
            tell(request, t("سُحب الطلب. نعيد لك الرسم.", "The application is withdrawn. We give back the fee.") if back else t("سُحب الطلب. لا نعيد لك الرسم لأن الدراسة بدأت.", "The application is withdrawn. We do not give back the fee because the review had started."))
        return go(f"/permits/{no}")

    # appointments

    def days():
        return [add_working(date.today(), n) for n in range(1, 9)]

    def mine(request):
        return sorted((s for s in lab.db["slots"] if s["who"] == sess(request).get("user") and s["day"] >= date.today()), key=lambda s: (s["day"], len(s["at"]), s["at"]))

    @app.get("/appointments")
    def appointments(request: Request):
        if stop := need(request, "resident"):
            return stop
        t, en = words(request), english(request)
        rows = [[day(request, s["day"]), s["at"], DEPTS[s["dept"]][en], f'<bdi dir="ltr">{e(s["phone"])}</bdi>', f'<form method="post" action="/appointments/{s["id"]}/cancel"><button class="plain">{t("إلغاء الموعد", "Cancel")}</button></form>' if s["day"] > date.today() else ""] for s in mine(request)]
        heads = [t("اليوم", "Day"), t("الساعة", "Time"), t("القسم", "Department"), t("الهاتف", "Telephone"), t("تغيير", "Change")]
        return page(request, t("مواعيدي", "My appointments"), f'<h1>{t("مواعيدي", "My appointments")}</h1>' + (table(t("مواعيدي", "My appointments"), heads, rows) if rows else f'<p>{t("ليس لديك مواعيد.", "You have no appointments.")}</p>') + f'<p><a class="go" href="/appointments/new">{t("حجز موعد", "Book an appointment")}</a></p>')

    def slot_page(request, v, errs=None):
        t, en, errs = words(request), english(request), errs or {}
        dept = v.get("dept") if v.get("dept") in DEPTS else "building"
        on = next((d for d in days() if d.isoformat() == v.get("day")), days()[0])
        taken = {s["at"] for s in lab.db["slots"] if (s["dept"], s["day"]) == (dept, on)}
        free = [x for x in DEPTS[dept][2] if x not in taken]
        pick = f'<form class="tools" id="pick" action="/appointments/new">{select("dept", t("القسم", "Department"), choices(request, DEPTS), dept)}{select("day", t("اليوم", "Day"), [(d.isoformat(), day(request, d)) for d in days()], on.isoformat())}<button class="plain">{t("عرض الأوقات", "Show the times")}</button></form>'
        had = next((s for s in mine(request) if s["dept"] == dept), None)
        if had:
            return page(request, t("حجز موعد", "Book an appointment"), f'<h1>{t("حجز موعد", "Book an appointment")}</h1>{pick}<p class="warn">{t("لديك موعد عند هذا القسم:", "You have an appointment with this department already:")} {day(request, had["day"])}{t("،", ",")} {had["at"]}. <a href="/appointments">{t("مواعيدي", "My appointments")}</a></p>')
        bad = f'<p class="err" id="at-err">{e(errs["at"])}</p>' if errs.get("at") else ""
        times = "".join(f'<label><input type="radio" name="at" value="{x}"{" checked" if v.get("at") == x else ""}{" aria-describedby=at-err" if bad else ""}> {x}</label>' for x in free)
        return page(request, t("حجز موعد", "Book an appointment"), f'<h1>{t("حجز موعد", "Book an appointment")}</h1>{pick}<form method="post" action="/appointments/new" class="box"><input type="hidden" name="dept" value="{dept}"><input type="hidden" name="day" value="{on.isoformat()}"><fieldset class="f times"><legend>{t("الأوقات المتاحة يوم", "Free times on")} {day(request, on)}</legend>{times or t("لا توجد أوقات متاحة في هذا اليوم.", "There are no free times on this day.")}{bad}</fieldset>' + field("phone", t("رقم الهاتف", "Telephone"), v.get("phone", ""), errs.get("phone"), t("10 أرقام تبدأ بـ 0، مثل 0555017000. نرسل لك تذكيرًا على هذا الرقم.", "10 digits that start with 0, for example 0555017000. We send you a reminder to this number."), "tel", 'dir="ltr"') + f'<button>{t("احجز الموعد", "Book")}</button></form>')

    @app.get("/appointments/new")
    def new_slot(request: Request):
        return need(request, "resident") or slot_page(request, dict(request.query_params))

    @app.post("/appointments/new")
    async def book(request: Request):
        if stop := need(request, "resident"):
            return stop
        v, t, errs = await fields(request), words(request), {}
        on = next((d for d in days() if d.isoformat() == v.get("day")), None)
        dept, at = v.get("dept"), v.get("at")
        if dept not in DEPTS or not on or any(s["dept"] == dept for s in mine(request)):
            return slot_page(request, v)
        if at not in DEPTS[dept][2] or any((s["dept"], s["day"], s["at"]) == (dept, on, at) for s in lab.db["slots"]):
            errs["at"] = t("اختر وقتًا متاحًا.", "Choose a free time.")
        digits = re.sub(r"[\s-]", "", v.get("phone", "").translate(DIGITS))
        if not re.fullmatch(r"0[0-9]{9}" if fixed else r"[0-9]{3,20}", digits):
            errs["phone"] = t("أدخل 10 أرقام تبدأ بـ 0.", "Enter 10 digits that start with 0.")
        if errs:
            return slot_page(request, v, errs)
        lab.db["slots"].append({"id": lab.db["next"], "who": sess(request)["user"], "dept": dept, "day": on, "at": at, "phone": f"{digits[:4]} {digits[4:7]} {digits[7:]}".strip()})
        lab.db["next"] += 1
        where = DEPTS[dept][english(request)]
        tell(request, t(f"حُجز موعدك: {where}، {day(request, on)}، الساعة {at}.", f"Your appointment is booked: {where}, {day(request, on)}, {at}."))
        return go("/appointments")

    @app.post("/appointments/{id}/cancel")
    def cancel(id: str, request: Request):
        if stop := need(request, "resident"):
            return stop
        t, s = words(request), next((s for s in mine(request) if str(s["id"]) == id), None)
        if not s:
            return missing(request)
        if s["day"] > date.today():
            lab.db["slots"].remove(s)
            tell(request, t("أُلغي الموعد.", "The appointment is cancelled."))
        return go("/appointments")

    # damage reports

    @app.get("/reports")
    def reports(request: Request):
        t, en = words(request), english(request)
        v = {k: x.strip()[:60] for k, x in request.query_params.items()}
        areas = choices(request, DISTRICTS) if fixed else [(x[en], x[en]) for x in DISTRICTS.values()]
        area, state, q = v.get("area", ""), v.get("state") if v.get("state") in ("new", "working", "fixed") else "", v.get("q", "")
        area = area if area in dict(areas) else ""
        rows = [r for r in reversed(lab.db["reports"]) if r["state"] != "double" and (not state or r["state"] == state) and (not area or area == (r["district"] if fixed else DISTRICTS[r["district"]][0]))]
        rows = [r for r in rows if all(w in " ".join([str(r["id"]), r["place"], r["text"], *KINDS[r["kind"]]]).lower() for w in q.lower().split())]
        pages = max(1, -(-len(rows) // PER_PAGE) if fixed else len(rows) // PER_PAGE)
        n = min(max(1, int(v.get("page", ""))), pages) if re.fullmatch(r"[0-9]{1,4}", v.get("page", "")) else 1
        items = "".join(f'<li><a href="/reports/{r["id"]}">{KINDS[r["kind"]][en]}</a> <span class="state">{STEPS[r["state"]][en]}</span><p>{DISTRICTS[r["district"]][en]}{t("، ", ", ")}<bdi lang="ar">{e(r["place"])}</bdi></p><p class="tip">{day(request, r["made"])}</p></li>' for r in rows[(n - 1) * PER_PAGE:n * PER_PAGE])
        turn = lambda k: "/reports?" + e(urlencode({a: b for a, b in (("q", q), ("area", area), ("state", state), ("page", k)) if b}))  # noqa: E731
        pager = f'<nav class="pager" aria-label="{t("الصفحات", "Pages")}">{f"""<a href="{turn(n - 1)}">{t("السابق", "Previous")}</a>""" if n > 1 else ""}<span>{t(f"صفحة {n} من {pages}", f"Page {n} of {pages}")}</span>{f"""<a href="{turn(n + 1)}">{t("التالي", "Next")}</a>""" if n < pages else ""}</nav>' if pages > 1 else ""
        tools = f'<form class="tools">{field("q", t("بحث", "Search"), q, kind="search")}{select("area", t("الحي", "District"), [("", t("كل الأحياء", "All districts"))] + areas, area)}{select("state", t("الحالة", "State"), [("", t("كل الحالات", "All states"))] + [(k, STEPS[k][en]) for k in ("new", "working", "fixed")], state)}<button class="plain">{t("عرض", "Show")}</button></form>'
        new = "" if clerk(request) else f'<p><a class="go" href="/reports/new">{t("بلاغ جديد", "New report")}</a></p>'
        count = t(counted(len(rows), "بلاغ واحد", "بلاغان", "بلاغات", "بلاغًا") if rows else "لا توجد بلاغات", f"{len(rows) or 'No'} report{'' if len(rows) == 1 else 's'}")
        return page(request, t("البلاغات عن الأعطال", "Damage reports"), f'<h1>{t("البلاغات عن الأعطال", "Damage reports")}</h1>{new}{tools}<p role="status">{count}</p><p class="tip">{t("تبقى البلاغات باللغة التي كُتبت بها.", "Reports stay in the language in which they were written.")}</p>' + (f'<ul class="list">{items}</ul>' if rows else f'<p><a href="/reports">{t("عرض كل البلاغات", "Show all reports")}</a></p>') + pager)

    def report_form(request, v=None, errs=None, note=""):
        t, v, errs = words(request), v or {}, errs or {}
        note = note or (t("لم يُرسل البلاغ. نرجو مراجعة الحقول المحددة.", "The report was not sent. Please look at the marked fields.") if errs else "")
        first = lambda text: [("", text)]  # noqa: E731
        return page(request, t("بلاغ جديد", "New report"), f'<h1>{t("الإبلاغ عن عطل", "Report damage")}</h1>{f"""<p class="err" role="alert">{note}</p>""" if note else ""}<form method="post" action="/reports/new" class="box">' + select("kind", t("نوع العطل", "What is wrong?"), first(t("اختر", "Choose")) + choices(request, KINDS), v.get("kind", ""), errs.get("kind")) + select("district", t("الحي", "District"), first(t("اختر", "Choose")) + choices(request, DISTRICTS), v.get("district", ""), errs.get("district")) + field("place", t("المكان بالتحديد", "Where exactly?"), v.get("place", ""), errs.get("place"), more='maxlength="120" dir="auto"') + field("text", t("الوصف", "Description"), v.get("text", ""), errs.get("text"), t("حتى 500 حرف.", "Up to 500 characters."), "area", 'maxlength="500"') + f'<div class="f tick"><label><input type="checkbox" name="hide" value="1"{" checked" if v.get("hide") else ""}> {t("لا تُظهروا اسمي للزوار", "Do not show my name to visitors")}</label></div><button>{t("أرسل البلاغ", "Send the report")}</button></form>')

    @app.get("/reports/new")
    def new_report(request: Request):
        return need(request, "resident") or report_form(request)

    @app.post("/reports/new")
    async def send_report(request: Request):
        if stop := need(request, "resident"):
            return stop
        v, t, errs = await fields(request), words(request), {}
        if v.get("kind") not in KINDS:
            errs["kind"] = t("اختر نوع العطل.", "Choose what is wrong.")
        if v.get("district") not in DISTRICTS:
            errs["district"] = t("اختر الحي.", "Choose a district.")
        if not 3 <= len(v.get("place", "")) <= 120:
            errs["place"] = t("اكتب المكان.", "Enter the place.")
        if not 3 <= len(v.get("text", "").replace("\r\n", "\n")) <= 500:
            errs["text"] = t("اكتب وصفًا من 3 إلى 500 حرف.", "Enter a description of 3 to 500 characters.")
        if errs:
            return report_form(request, v, errs)
        r = {"id": 3001 + len(lab.db["reports"]), "by": sess(request)["user"], "kind": v["kind"], "district": v["district"], "place": v["place"], "text": v["text"], "state": "new", "made": date.today(), "hide": bool(v.get("hide")), "of": None}
        lab.db["reports"].append(r)
        if not fixed:
            return report_form(request, v, note=t("تعذر إرسال البلاغ. نرجو المحاولة مرة أخرى.", "The report could not be sent. Please try again."))
        tell(request, t(f"شكرًا لك. رقم بلاغك {r['id']}. نصلح العطل {'خلال يوم عمل واحد' if r['kind'] == 'leak' else 'خلال 7 أيام عمل'}.", f"Thank you. Your report has the number {r['id']}. We repair the damage within {'1 working day' if r['kind'] == 'leak' else '7 working days'}."))
        return go(f"/reports/{r['id']}")

    @app.get("/reports/mine")
    def my_reports(request: Request):
        if stop := need(request, "resident"):
            return stop
        t, en = words(request), english(request)
        rows = [[f'<a href="/reports/{r["id"]}">{r["id"]}</a>', KINDS[r["kind"]][en], f'<bdi lang="ar">{e(r["place"])}</bdi>', STEPS[r["state"]][en], t("مخفي", "Hidden") if r["hide"] else t("ظاهر", "Visible")] for r in reversed(lab.db["reports"]) if r["by"] == sess(request)["user"]]
        return page(request, t("بلاغاتي", "My reports"), f'<h1>{t("بلاغاتي", "My reports")}</h1>{table(t("بلاغاتي", "My reports"), [t("الرقم", "Number"), t("العطل", "Damage"), t("المكان", "Place"), t("الحالة", "State"), t("اسمي عند الزوار", "My name for visitors")], rows)}<p><a class="go" href="/reports/new">{t("بلاغ جديد", "New report")}</a></p>')

    @app.get("/reports/{id}")
    def one_report(id: str, request: Request):
        t, en = words(request), english(request)
        r = next((r for r in lab.db["reports"] if str(r["id"]) == id), None)
        if not r:
            return missing(request)
        own_ = sess(request).get("user") == r["by"]
        who = lab.db["users"][r["by"]]["name"][en]
        by = who if not r["hide"] or not fixed else t("أحد السكان", "A resident")
        if r["hide"] and (own_ or clerk(request)):
            by = f'{who} ({t("الاسم مخفي عن الزوار", "the name is hidden from visitors")})'
        first = f'<p class="warn">{t("وصلنا هذا البلاغ من قبل:", "We have this report already:")} <a href="/reports/{r["of"]}">{r["of"]}</a></p>' if r["of"] else ""
        return page(request, f"{KINDS[r['kind']][en]} {r['id']}", f'<p><a href="/reports">{t("كل البلاغات", "All reports")}</a></p><h1>{KINDS[r["kind"]][en]}</h1><p class="state">{STEPS[r["state"]][en]}</p>{first}<dl><dt>{t("رقم البلاغ", "Number")}</dt><dd>{r["id"]}</dd><dt>{t("الحي", "District")}</dt><dd>{DISTRICTS[r["district"]][en]}</dd><dt>{t("المكان", "Place")}</dt><dd><bdi>{e(r["place"])}</bdi></dd><dt>{t("الوصف", "Description")}</dt><dd><bdi>{e(r["text"])}</bdi></dd><dt>{t("التاريخ", "Date")}</dt><dd>{day(request, r["made"])}</dd><dt>{t("أبلغ عنه", "Reported by")}</dt><dd>{e(by)}</dd></dl>')

    # the office

    @app.get("/office")
    def office(request: Request):
        if stop := need(request, "clerk"):
            return stop
        t, en = words(request), english(request)
        rows = [[f'<a href="/office/permits/{p["no"]}"><bdi dir="ltr">{p["no"]}</bdi></a>', name(request, p), e(lab.db["users"][p["owner"]]["name"][en]), STATES[p["state"]][en], day(request, add_working(p["made"], ANSWER))] for p in lab.db["permits"] if p["state"] in ("received", "review")]
        return page(request, t("طلبات الرخص", "Applications"), f'<h1>{t("طلبات تنتظر الرد", "Applications that wait for an answer")}</h1>' + (table(t("الطلبات", "Applications"), [t("الرقم", "Number"), t("الرخصة", "Permit"), t("مقدم الطلب", "Applicant"), t("الحالة", "State"), t("نرد حتى", "Answer by")], rows) if rows else f'<p>{t("لا توجد طلبات.", "There are no applications.")}</p>'))

    def office_permit(request, p, err=""):
        t, no = words(request), p["no"]
        todo = ""
        if p["state"] == "received":
            todo = f'<form method="post" action="/office/permits/{no}"><button name="do" value="review">{t("ابدأ الدراسة", "Start the review")}</button></form>'
        elif p["state"] == "review":
            todo = f'<form method="post" action="/office/permits/{no}"><button name="do" value="granted">{t("أصدر الرخصة", "Grant the permit")}</button></form><h2>{t("رفض الطلب", "Refuse")}</h2><form method="post" action="/office/permits/{no}" class="box">' + field("reason", t("سبب الرفض", "Reason"), "", err, t("يقرأ مقدم الطلب هذا السبب في صفحة طلبه.", "The applicant reads this reason on the page of the application."), "area", 'maxlength="500"') + f'<button name="do" value="refused" class="plain">{t("ارفض الطلب", "Refuse the application")}</button></form>'
        why = f'<h2>{t("سبب الرفض", "Reason")}</h2><p dir="auto" class="why">{e(p["reason"])}</p>' if p["state"] == "refused" else ""
        return page(request, f"{name(request, p)} {no}", f'<p><a href="/office">{t("طلبات الرخص", "Applications")}</a></p><h1>{name(request, p)} <bdi dir="ltr">{no}</bdi></h1><p class="state">{state_of(request, p)}</p>{facts(request, p)}{why}{todo}')

    @app.get("/office/permits/{no}")
    def check(no: str, request: Request):
        if stop := need(request, "clerk"):
            return stop
        p = next((p for p in lab.db["permits"] if p["no"] == no), None)
        return office_permit(request, p) if p else missing(request)

    @app.post("/office/permits/{no}")
    async def decide(no: str, request: Request):
        if stop := need(request, "clerk"):
            return stop
        p, v, t = next((p for p in lab.db["permits"] if p["no"] == no), None), await fields(request), words(request)
        if not p:
            return missing(request)
        do, reason = v.get("do"), v.get("reason", "")
        if p["state"] == "received" and do == "review":
            p["state"] = "review"
        elif p["state"] == "review" and do == "granted":
            p.update(state="granted", granted=date.today(), until=plus_year(date.today()))
        elif p["state"] == "review" and do == "refused":
            if not 5 <= len(reason) <= 600:
                return office_permit(request, p, t("اكتب سبب الرفض، من 5 إلى 500 حرف.", "Enter the reason, 5 to 500 characters."))
            p.update(state="refused", reason=reason)
        else:
            return go(f"/office/permits/{no}")
        tell(request, f'{t("الحالة الجديدة", "New state")}: {STATES[p["state"]][english(request)]}')
        return go(f"/office/permits/{no}")

    @app.get("/office/reports")
    def office_reports(request: Request):
        if stop := need(request, "clerk"):
            return stop
        t, en = words(request), english(request)
        rows = []
        for r in lab.db["reports"]:
            if r["state"] in ("new", "working"):
                to = "working" if r["state"] == "new" else "fixed"
                rows.append([f'<a href="/reports/{r["id"]}">{r["id"]}</a>', KINDS[r["kind"]][en], f'{DISTRICTS[r["district"]][en]}{t("، ", ", ")}<bdi lang="ar">{e(r["place"])}</bdi>', STEPS[r["state"]][en], f'<form method="post" action="/office/reports/{r["id"]}"><button class="plain" name="to" value="{to}">{STEPS[to][en]}<span class="sr"> {r["id"]}</span></button></form>'])
        return page(request, t("معالجة البلاغات", "Handle reports"), f'<h1>{t("بلاغات لم تنتهِ بعد", "Reports that are not finished")}</h1>' + (table(t("البلاغات", "Reports"), [t("الرقم", "Number"), t("العطل", "Damage"), t("المكان", "Place"), t("الحالة", "State"), t("الخطوة التالية", "Next step")], rows) if rows else f'<p>{t("لا توجد بلاغات.", "There are no reports.")}</p>'))

    @app.post("/office/reports/{id}")
    async def handle(id: str, request: Request):
        if stop := need(request, "clerk"):
            return stop
        r, to, t = next((r for r in lab.db["reports"] if str(r["id"]) == id), None), (await fields(request)).get("to"), words(request)
        if not r:
            return missing(request)
        if (r["state"], to) in (("new", "working"), ("working", "fixed")):
            r["state"] = to
            tell(request, t(f"البلاغ {id}: {STEPS[to][0]}", f"Report {id}: {STEPS[to][1]}"))
        return go("/office/reports")

    return app
