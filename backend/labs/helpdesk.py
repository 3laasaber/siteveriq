"""Tindervale Support: tickets between the customers of a maker of kitchen appliances and its support team."""

import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><path d="M4 6h24v16H15l-6 6v-6H4z" fill="#23315b"/><circle cx="11" cy="14" r="2" fill="#ffb3c7"/><circle cx="16" cy="14" r="2" fill="#ffb3c7"/><circle cx="21" cy="14" r="2" fill="#ffb3c7"/></svg>'
OPENS, CLOSES, CREDIT, CREDIT_MAX, AUTO_CLOSE, FILE_MAX = 9, 17, 5000, 50000, 5, 1_000_000
PRIORITIES = {"Urgent": (4, "عاجل"), "High": (8, "مرتفع"), "Normal": (24, "عادي"), "Low": (40, "منخفض")}
STATES = {"New": ("Received", "وصلتنا"), "Open": ("We are working on it", "نعمل عليها"), "Waiting for customer": ("Waiting for your answer", "بانتظار ردك"), "Solved": ("Solved", "تم الحل"), "Closed": ("Closed", "مغلقة"), "Merged": ("Joined with another ticket", "دُمجت مع تذكرة أخرى")}
PRODUCTS = {"Kettle K2": "غلاية K2", "Toaster T4": "محمصة T4", "Mixer M1": "خلاط M1", "Oven O7": "فرن O7"}
KINDS = {".png": "image/png", ".jpg": "image/jpeg", ".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8"}
STAFF = {"petros": "Petros Lang", "dilys": "Dilys Rowan", "margit": "Margit Osterhaus"}
TEMPLATES = {"Ask for the serial number": "could you send us the serial number? It is on the label below the appliance and starts with TV.",
             "Return label": "we have sent a return label to your email address. Please pack the appliance well and bring it to any parcel shop within 14 days.",
             "Descaling": "this sounds like limescale. Please fill the appliance with half a litre of water and 50 ml of vinegar, heat it once, wait for 30 minutes and rinse it twice."}
ARTICLES = {
    "descaling": ("Remove limescale from a kettle", "إزالة الترسبات من الغلاية", "Mix half a litre of water with 50 ml of vinegar. Heat it once, wait for 30 minutes and rinse the kettle twice. Do this every two months, or every month when your water is hard.", "امزج نصف لتر من الماء مع 50 مل من الخل. سخّن المزيج مرة واحدة وانتظر 30 دقيقة ثم اشطف الغلاية مرتين. كرر ذلك كل شهرين، أو كل شهر إذا كان الماء عسرًا."),
    "toaster-smell": ("A new toaster smells of burning", "رائحة احتراق من محمصة جديدة", "This is normal for the first two or three uses. Run the toaster empty on level 4 beside an open window. If the smell is still there after a week, open a ticket.", "هذا طبيعي في أول مرتين أو ثلاث. شغّل المحمصة فارغة على الدرجة 4 قرب نافذة مفتوحة. إذا بقيت الرائحة بعد أسبوع فافتح تذكرة."),
    "guarantee": ("How long is the guarantee?", "ما مدة الضمان؟", "Every appliance has a guarantee of 3 years from the day on which you bought it. Keep the receipt. Glass parts and filters are not covered.", "لكل جهاز ضمان لمدة 3 سنوات من يوم الشراء. احتفظ بالفاتورة. لا يشمل الضمان الأجزاء الزجاجية والمرشحات."),
    "returns": ("Send an appliance back", "إرجاع جهاز", "You can return an unused appliance within 30 days. Open a ticket and we send you a label. The money is back on your account 5 working days after the parcel has reached us.", "يمكنك إرجاع جهاز غير مستعمل خلال 30 يومًا. افتح تذكرة وسنرسل لك ملصق الشحن. يعود المبلغ إلى حسابك بعد 5 أيام عمل من وصول الطرد."),
}


def counted(n, one, two, few, many):
    """An Arabic number with its noun."""
    return one if n == 1 else two if n == 2 else f"{n} {few}" if 3 <= n % 100 <= 10 else f"{n} {many}"


def hours_ar(n):
    return counted(n, "ساعة عمل واحدة", "ساعتي عمل", "ساعات عمل", "ساعة عمل")


def working(at):
    """The next moment in working hours, from Monday to Friday."""
    if at.hour >= CLOSES:
        at = datetime.combine(at.date() + timedelta(1), time(OPENS))
    elif at.hour < OPENS:
        at = datetime.combine(at.date(), time(OPENS))
    while at.weekday() > 4:
        at = datetime.combine(at.date() + timedelta(1), time(OPENS))
    return at


def add_working(at, hours):
    left, at = timedelta(hours=hours), working(at)
    while True:
        end = datetime.combine(at.date(), time(CLOSES))
        if left <= end - at:
            return at + left
        left -= end - at
        at = working(end)


def between(a, b):
    """Working hours from a to b."""
    total, a = timedelta(0), working(a)
    while a < b:
        end = datetime.combine(a.date(), time(CLOSES))
        total += min(b, end) - a
        a = working(end)
    return total / timedelta(hours=1)


def seed():
    now = datetime.now().replace(second=0, microsecond=0)

    def back(days, h, m=0):
        """A moment some working days ago."""
        on = date.today()
        while days:
            on -= timedelta(1)
            days -= on.weekday() < 5
        return datetime.combine(on, time(h, m))

    def ticket(id, who, product, priority, status, assigned, subject, *messages, rating=None, credit=0, into=None):
        rows = [{"by": by, "at": at, "text": text, "note": by.endswith("*"), "file": more[0] if more else None} for by, at, text, *more in messages]
        for r in rows:
            r["by"] = r["by"].rstrip("*")
        return {"id": id, "customer": who, "product": product, "priority": priority, "status": status, "assigned": assigned, "subject": subject, "messages": rows, "rating": rating, "credit": credit, "into": into}

    png = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da6360f8ffff3f0005fe02fea7359c810000000049454e44ae426082")
    files = {"kettle base.txt": b"Photo notes: water stands below the kettle about ten minutes after filling. The base is dry before that.\n", "label.png": png, "receipt.txt": b"Receipt 55120. Oven O7, 1 piece. Paid in full.\n"}
    rows = [
        ticket(4790, "hester", "Toaster T4", "Normal", "Closed", "petros", "Toaster does not stay down", ("hester", back(24, 10, 12), "The lever of my toaster does not stay down any more."), ("petros", back(23, 11, 5), "Hello Hester, please empty the crumb tray and try again."), ("hester", back(22, 9, 40), "That was it. Thank you!"), rating="good"),
        ticket(4791, "jory", "Kettle K2", "Low", "Closed", "dilys", "Which filter fits?", ("jory", back(23, 14, 2), "Which filter do I need for the K2?"), ("dilys", back(20, 15, 30), "Hello Jory, it is filter F2."), rating="good"),
        ticket(4793, "osman", "Mixer M1", "High", "Closed", "petros", "Mixer stops after a minute", ("osman", back(21, 9, 15), "The mixer stops after one minute and is very hot."), ("petros", back(20, 9, 50), "Hello Osman, we are sending you a new motor block."), ("osman", back(14, 16, 20), "It has arrived and works."), rating="good", credit=1500),
        ticket(4794, "nadja", "Oven O7", "Normal", "Closed", "dilys", "Oven light is dark", ("nadja", back(20, 13, 0), "The light in the oven is dark. How do I change it?"), ("dilys", back(16, 10, 0), "Hello Nadja, please turn the glass cover to the left."), rating="bad"),
        ticket(4796, "samira", "Kettle K2", "Normal", "Closed", "petros", "الغلاية لا تنطفئ", ("samira", back(18, 11, 30), "الغلاية لا تنطفئ وحدها بعد غليان الماء. ماذا أفعل؟"), ("petros", back(17, 12, 10), "Hello Samira, please check that the lid is closed until it clicks."), ("samira", back(17, 15, 0), "نعم، المشكلة كانت في الغطاء. شكرًا لكم!"), rating="good"),
        ticket(4797, "hester", "Kettle K2", "Low", "Closed", "dilys", "Colour of the new kettle", ("hester", back(17, 9, 30), "Will there be a red one?"), ("dilys", back(15, 9, 30), "Hello Hester, there will be one next year.")),
        ticket(4798, "tobias", "Mixer M1", "Normal", "Closed", "petros", "Missing dough hook", ("tobias", back(16, 10, 45), "There is no dough hook in the box."), ("petros", back(15, 14, 0), "Hello Tobias, it is on its way to you."), credit=500),
        ticket(4799, "nadja", "Toaster T4", "Normal", "Closed", "petros", "Bread gets stuck", ("nadja", back(15, 12, 0), "Thick slices get stuck."), ("petros", back(13, 9, 20), "Hello Nadja, slices of up to 28 mm fit.")),
        ticket(4800, "osman", "Oven O7", "High", "Closed", "dilys", "Oven door does not close", ("osman", back(14, 9, 5), "The door stays open by a finger."), ("dilys", back(13, 9, 30), "Hello Osman, a technician will come on Thursday."), rating="bad", credit=3000),
        ticket(4803, "jory", "Oven O7", "High", "Open", "petros", "Oven is colder than the display says", ("jory", back(6, 15, 10), "The display says 200 degrees, but my thermometer shows 160.", "receipt.txt"), ("petros", back(5, 10, 0), "Hello Jory, could you measure again after 20 minutes?"), ("petros*", back(5, 10, 4), "Third O7 with this fault this month. Tell the workshop."), ("jory", back(4, 9, 25), "Still 160 after 20 minutes.")),
        ticket(4805, "hester", "Mixer M1", "Normal", "Waiting for customer", "petros", "Mixer smells of oil", ("hester", back(9, 11, 45), "There is a smell of oil when I use level 5."), ("petros", back(8, 9, 15), "Hello Hester, could you send us the serial number?")),
        ticket(4806, "jory", "Oven O7", "High", "Merged", "petros", "Oven too cold, second message", ("jory", back(5, 16, 40), "I wrote about the oven yesterday. Is there any news?"), into=4803),
        ticket(4808, "jory", "Kettle K2", "Normal", "Solved", "petros", "Water under the kettle", ("jory", back(4, 10, 20), "There is water under the kettle in the morning.", "kettle base.txt"), ("petros", back(3, 11, 15), "Hello Jory, please press the seal below the lid into place. That stops the water.")),
        ticket(4809, "samira", "Toaster T4", "Normal", "Waiting for customer", "dilys", "المحمصة تحرق الخبز", ("samira", back(3, 13, 30), "المحمصة تحرق الخبز حتى على الدرجة 2."), ("dilys", back(2, 10, 45), "Hello Samira, could you send us a photo of the label below the toaster?")),
        ticket(4810, "nadja", "Oven O7", "Low", "Open", "dilys", "Recipe book in French", ("nadja", back(3, 16, 0), "Is there a recipe book in French?"), ("dilys*", back(2, 16, 5), "I have asked the print shop.")),
        ticket(4811, "tobias", "Kettle K2", "Urgent", "Open", None, "Kettle gives small shocks", ("tobias", now - timedelta(minutes=50), "I get a small electric shock when I touch the handle. I have unplugged it.")),
        ticket(4812, "osman", "Toaster T4", "Normal", "New", None, "Crumb tray is bent", ("osman", now - timedelta(hours=2, minutes=10), "The crumb tray was bent when I opened the box.", "label.png")),
        ticket(4813, "samira", "Mixer M1", "High", "Open", "petros", "صوت مرتفع من الخلاط", ("samira", now - timedelta(minutes=35), "يصدر الخلاط صوتًا مرتفعًا منذ الأمس، حتى على الدرجة الأولى.")),
        ticket(4814, "hester", "Oven O7", "Low", "New", None, "Size of the baking tray", ("hester", now - timedelta(minutes=12), "How wide is the tray of the O7? I would like to buy a second one.")),
    ]
    people = {"jory": ("Jory Fennick", "jory@fennick.example"), "samira": ("Samira Khalaf", "samira@khalaf.example"), "hester": ("Hester Pym", "hester@pym.example"), "osman": ("Osman Varley", "osman@varley.example"), "nadja": ("Nadja Crewe", "nadja@crewe.example"), "tobias": ("Tobias Inkpen", "tobias@inkpen.example")}
    users = {k: {"name": n, "email": m, "role": "customer"} for k, (n, m) in people.items()} | {k: {"name": n, "email": f"{k}@tindervale.example", "role": "manager" if k == "margit" else "agent"} for k, n in STAFF.items()}
    for k, word in (("jory", "Teapot-2026!"), ("samira", "Samovar-2026!"), ("petros", "Headset-2026!"), ("margit", "Roster-2026!")):
        users[k]["password"] = word
    return {"tickets": rows, "files": {4803: {"receipt.txt": files["receipt.txt"]}, 4808: {"kettle base.txt": files["kettle base.txt"]}, 4812: {"label.png": files["label.png"]}}, "users": users, "next": 4815, "calls": []}


def money(cents):
    return f"€{cents / 100:.2f}"


def stamp(at):
    return f"{at:%a} {at.day} {at:%b}, {at:%H:%M}"


def create_app(fixed: bool = False):
    lab = Lab("helpdesk", fixed, "tindervale", seed, ICON)
    app = lab.app
    css, js = lab.asset("helpdesk.css", "helpdesk.css"), lab.asset("helpdesk.js", "helpdesk.js")

    def me(request):
        return lab.db["users"].get(sess(request).get("user"))

    def staff(request):
        return (me(request) or {}).get("role") in ("agent", "manager")

    def arabic(request):
        return sess(request).get("lang") == "ar" and not request.url.path.startswith("/desk")

    def words(request):
        """The text for the language of this visitor."""
        return (lambda en, ar: ar) if arabic(request) else (lambda en, ar: en)

    def page(request, title, body, status=200):
        t, user, here = words(request), me(request), request.url.path
        if staff(request):
            links = [("/desk", "Tickets"), ("/desk/callbacks", "Callbacks"), ("/promise", "Our promise")] + ([("/desk/report", "Report")] if user["role"] == "manager" else [])
        else:
            links = [("/", t("Help centre", "مركز المساعدة")), ("/promise", t("Our promise", "وعدنا لك")), ("/callback", t("Ask for a call", "اطلب اتصالًا"))] + ([("/tickets", t("My tickets", "تذاكري"))] if user else [])
        nav = "".join(f'<a href="{u}"{" aria-current=page" if u == here else ""}>{x}</a>' for u, x in links)
        other = "" if here.startswith("/desk") else f'<a href="/language?to={t("ar", "en")}&amp;next={quote(here)}" lang="{t("ar", "en")}" hreflang="{t("ar", "en")}">{t("العربية", "English")}</a>'
        who = f'<span>{e(user["name"])}</span><form method="post" action="/signout"><button class="line">{t("Sign out", "تسجيل الخروج")}</button></form>' if user else f'<a href="/signin">{t("Sign in", "تسجيل الدخول")}</a>'
        told = sess(request).pop("told", None)
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="{t("en", "ar")}" dir="{t("ltr", "rtl")}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | Tindervale Support</title><meta name="description" content="{e(title)}. {t("Help with kettles, toasters, mixers and ovens from Tindervale.", "مساعدة في غلايات ومحمصات وخلاطات وأفران تيندرفيل.")}">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body class="{"desk" if here.startswith("/desk") else "public"}"><a class="skip" href="#main">{t("Skip to content", "انتقل إلى المحتوى")}</a><header><a class="name" href="{"/desk" if staff(request) else "/"}">{t("Tindervale Support", "دعم تيندرفيل")}</a><nav aria-label="{t("Main", "الرئيسية")}">{nav}</nav><div class="user">{other}{who}</div></header>
<main id="main">{f'<p class="told" role="status" dir="auto">{e(told)}</p>' if told else ""}{body}</main><footer><p>{t("Tindervale Appliances, 30 Furnace Lane, Coldbrook. Support: Monday to Friday, 9:00 to 17:00.", "أجهزة تيندرفيل، 30 طريق الفرن، كولدبروك. الدعم من الاثنين إلى الجمعة، من 9:00 إلى 17:00.")}</p></footer></body></html>''', status, headers={"Cache-Control": "no-store"})

    def missing(request):
        t = words(request)
        return page(request, t("Page not found", "الصفحة غير موجودة"), f'<h1>{t("Page not found", "الصفحة غير موجودة")}</h1><p>{t("There is nothing at this address.", "لا يوجد شيء على هذا العنوان.")}</p><p><a href="/">{t("Help centre", "مركز المساعدة")}</a></p>', 404)

    lab.not_found = missing
    lab.crash_page = lambda request, error: page(request, "Something went wrong", "<h1>Something went wrong</h1><p>Please try again in a moment.</p>", 500)

    def need(request, *roles):
        user = me(request)
        if not user:
            return go("/signin?next=" + quote(request.url.path))
        if user["role"] not in roles:
            t = words(request)
            return page(request, t("No access", "غير متاح"), f'<h1>{t("No access", "غير متاح")}</h1><p>{t("This page is not part of your account.", "هذه الصفحة ليست جزءًا من حسابك.")}</p>', 403)

    def tell(request, text):
        sess(request)["told"] = text

    def find(id):
        return next((k for k in lab.db["tickets"] if str(k["id"]) == id), None)

    def is_staff(key):
        return lab.db["users"][key]["role"] != "customer"

    def asked(k):
        """The last message of the customer that is not answered yet, or the last one of all."""
        rows = [m for m in k["messages"] if not m["note"]]
        first = rows[0]
        for a, b in zip(rows, rows[1:]):
            if is_staff(a["by"]) and not is_staff(b["by"]):
                first = b
        return first["at"]

    def due(k):
        if k["status"] == "Open" and is_staff([m for m in k["messages"] if not m["note"]][-1]["by"]):
            return None
        if k["status"] in ("New", "Open") or (not fixed and k["status"] == "Waiting for customer"):
            return add_working(asked(k), PRIORITIES[k["priority"]][0])

    def answer_by(k):
        if due(k):
            return stamp(due(k)) + (' <b class="err">Overdue</b>' if overdue(k) else "")
        return {"Waiting for customer": "Clock stopped", "Open": "Answered"}.get(k["status"], "Done")

    def overdue(k):
        return bool(due(k)) and due(k) < datetime.now()

    def ago(request, at):
        t, n = words(request), int((datetime.now() - at).total_seconds() // 60)
        if n < 1:
            return t("just now", "الآن")
        if n < 60:
            return t(f"{n} minute{'' if n == 1 else 's'} ago", "قبل " + counted(n, "دقيقة", "دقيقتين", "دقائق", "دقيقة"))
        if n < 48 * 60:
            n //= 60
            return t(f"{n} hour{'' if n == 1 else 's'} ago", "قبل " + counted(n, "ساعة", "ساعتين", "ساعات", "ساعة"))
        n //= 1440
        return t(f"{n} days ago", "قبل " + counted(n, "يوم", "يومين", "أيام", "يومًا"))

    def label(request, status):
        if arabic(request):
            if not fixed and status in ("Open", "Waiting for customer"):
                status = "Open" if status != "Open" else "Waiting for customer"
            return STATES[status][1]
        return STATES[status][0]

    def field(name, text, value="", err="", tip="", kind="text", more=""):
        ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-err" if err and fixed else "") if x)
        bad = "" if not err else ' aria-invalid="true"' if fixed else ' class="missing"'
        more += f' aria-describedby="{ids}"' if ids else ""
        box = f'<textarea id="{name}" name="{name}" rows="6" dir="auto"{bad} {more}>{e(value)}</textarea>' if kind == "area" else f'<input id="{name}" name="{name}" type="{kind}" value="{e(value)}"{bad} {more}>'
        return f'<div class="f"><label for="{name}">{text}</label>' + (f'<p class="tip" id="{name}-tip">{tip}</p>' if tip else "") + box + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err and fixed else "") + "</div>"

    def select(name, text, options, value=""):
        return f'<div class="f"><label for="{name}">{text}</label><select id="{name}" name="{name}">' + "".join(f'<option value="{e(k)}"{" selected" if k == (value or "") else ""}>{x}</option>' for k, x in options) + "</select></div>"

    def attachment(k, name):
        url = f"/files/{k['id']}/{quote(name)}" if fixed else f"/files/{k['id']}/{name}"
        return f'<a href="{url}">{e(name)}</a>' if fixed else f"<a href={url}>{e(name)}</a>"

    def thread(request, k, notes):
        t, out = words(request), ""
        for m in k["messages"]:
            if m["note"] and not notes:
                continue
            kind = "note" if m["note"] else "ours" if is_staff(m["by"]) else "theirs"
            tag = " (internal note)" if m["note"] else t(", Tindervale", "، تيندرفيل") if is_staff(m["by"]) else ""
            file = f'<p class="file">{t("Attachment", "مرفق")}: {attachment(k, m["file"])}</p>' if m["file"] else ""
            out += f'<li class="{kind}"><p class="by"><b><bdi>{e(lab.db["users"][m["by"]]["name"])}</bdi></b>{tag} <time datetime="{m["at"]:%Y-%m-%dT%H:%M}">{ago(request, m["at"])}</time></p><p dir="auto">{e(m["text"])}</p>{file}</li>'
        return f'<ol class="thread">{out}</ol>'

    # for everybody

    @app.get("/language")
    def language(request: Request):
        sess(request)["lang"] = "ar" if request.query_params.get("to") == "ar" else "en"
        return go(local_path(request.query_params.get("next"), "/"))

    @app.get("/")
    def home(request: Request):
        t, word = words(request), request.query_params.get("q", "").strip()[:60]
        rows = [(k, a) for k, a in ARTICLES.items() if all(w in " ".join(a).lower() for w in word.lower().split())]
        found = "".join(f'<li><a href="/help/{k}">{t(a[0], a[1])}</a></li>' for k, a in rows)
        return page(request, t("Help centre", "مركز المساعدة"), f'''<div class="top"><h1>{t("How can we help?", "كيف يمكننا مساعدتك؟")}</h1><form role="search" class="search">{field("q", t("Search the help articles", "ابحث في مقالات المساعدة"), word, kind="search")}<button>{t("Search", "بحث")}</button></form></div>
<div class="cols"><section><h2>{t("Articles", "المقالات")}</h2>{f"<ul class=cards>{found}</ul>" if rows else f'<p role="status">{t("No article fits. Open a ticket and ask us.", "لا يوجد مقال مناسب. افتح تذكرة واسألنا.")}</p>'}</section><section><h2>{t("Ask us", "اسألنا")}</h2>{ask(request)}<p><a href="/callback">{t("Ask for a call", "اطلب اتصالًا")}</a></p></section></div>''')

    def ask(request):
        t = words(request)
        if staff(request):
            return "<p>Customers can open a ticket here.</p>"
        return f'<p>{t("Write to us and follow the answer in your ticket.", "اكتب إلينا وتابع الرد في تذكرتك.")}</p><p><a class="b" href="/tickets/new">{t("Open a ticket", "افتح تذكرة")}</a></p>'

    @app.get("/help/{slug}")
    def article(slug: str, request: Request):
        t, a = words(request), ARTICLES.get(slug)
        if not a:
            return missing(request)
        return page(request, t(a[0], a[1]), f'<p><a href="/">{t("Help centre", "مركز المساعدة")}</a></p><h1>{t(a[0], a[1])}</h1><p class="read">{t(a[2], a[3])}</p><h2>{t("Did this not help?", "ألم يساعدك هذا؟")}</h2>{ask(request)}')

    @app.get("/promise")
    def promise(request: Request):
        t = words(request)
        rows = "".join(f'<tr><th scope="row">{t(k, ar)}</th><td>{t(f"{h} working hours", hours_ar(h))}</td></tr>' for k, (h, ar) in PRIORITIES.items())
        ul = lambda *x: "<ul>" + "".join(f"<li>{t(a, b)}</li>" for a, b in x) + "</ul>"  # noqa: E731
        return page(request, t("Our promise", "وعدنا لك"), f'''<h1>{t("Our promise", "وعدنا لك")}</h1><h2>{t("How fast we answer", "سرعة الرد")}</h2><p>{t("The time depends on how urgent the matter is. It starts with your message.", "يعتمد الوقت على مدى الاستعجال، ويبدأ من رسالتك.")}</p><table class="small"><thead><tr><th scope="col">{t("Urgency", "الاستعجال")}</th><th scope="col">{t("Answer within", "الرد خلال")}</th></tr></thead><tbody>{rows}</tbody></table>'''
                    + ul((f"Working hours are Monday to Friday from {OPENS}:00 to {CLOSES}:00. Nights and weekends are not counted.", f"ساعات العمل من الاثنين إلى الجمعة من {OPENS}:00 إلى {CLOSES}:00. لا تُحسب الليالي وعطلة نهاية الأسبوع."), ("While we wait for your answer the clock is stopped, and the ticket is never overdue.", "يتوقف الوقت بينما ننتظر ردك، ولا تُعد التذكرة متأخرة."))
                    + f'<h2>{t("The life of a ticket", "مراحل التذكرة")}</h2>' + ul(("If you answer to a solved ticket, it is open again and we go on working on it.", "إذا رددت على تذكرة تم حلها فإنها تُفتح من جديد ونواصل العمل عليها."), (f"A solved ticket is closed after {AUTO_CLOSE} working days without an answer. A closed ticket stays closed. Please open a new one.", f"تُغلق التذكرة التي تم حلها بعد {AUTO_CLOSE} أيام عمل دون رد. وتبقى المغلقة مغلقة، فافتح تذكرة جديدة."), ("When you write twice about the same matter, we join the tickets. The answer is in the older one.", "إذا كتبت مرتين عن الأمر نفسه فإننا ندمج التذكرتين، ويكون الرد في الأقدم."))
                    + f'<h2>{t("Calls and credits", "المكالمات والتعويضات")}</h2>' + ul((f"We call back from Monday to Friday between {OPENS}:00 and {CLOSES}:00.", f"نعاود الاتصال من الاثنين إلى الجمعة بين {OPENS}:00 و{CLOSES}:00."), (f"A support agent can give a credit of up to {money(CREDIT)} for one ticket. More than that needs a manager.", f"يمكن لموظف الدعم منح رصيد لا يزيد على {money(CREDIT)} للتذكرة الواحدة، وما زاد على ذلك يحتاج إلى المدير.")))

    def callback_page(request, v=None, errs=None):
        t, v, errs = words(request), v or {}, errs or {}
        alert = f'<p class="told bad" role="alert">{" ".join(e(x) for x in errs.values()) if not fixed else t("Please correct the marked entries.", "يرجى تصحيح الحقول المحددة.")}</p>' if errs else ""
        return page(request, t("Ask for a call", "اطلب اتصالًا"), f'''<h1>{t("Ask for a call", "اطلب اتصالًا")}</h1><p>{t(f"We call you from Monday to Friday between {OPENS}:00 and {CLOSES}:00, within the next 30 days.", f"نتصل بك من الاثنين إلى الجمعة بين {OPENS}:00 و{CLOSES}:00، خلال الأيام الثلاثين القادمة.")}</p>{alert}<form method="post" class="box">{field("name", t("Your name", "اسمك"), v.get("name", ""), errs.get("name", ""), more='autocomplete="name" required')}
{field("phone", t("Telephone number", "رقم الهاتف"), v.get("phone", ""), errs.get("phone", ""), kind="tel", more='dir="ltr" autocomplete="tel" required')}{field("day", t("Day", "اليوم"), v.get("day", ""), errs.get("day", ""), kind="date", more="required")}{field("time", t("Time", "الوقت"), v.get("time", ""), kind="time", more="required")}<button>{t("Ask for the call", "اطلب الاتصال")}</button></form>''')

    @app.get("/callback")
    def callback(request: Request):
        return callback_page(request)

    @app.post("/callback")
    async def callback_send(request: Request):
        t, v, errs = words(request), await fields(request), {}
        if not 2 <= len(v.get("name", "")) <= 80:
            errs["name"] = t("Enter your name.", "اكتب اسمك.")
        if not re.fullmatch(r"\+?[0-9 ()-]{7,20}", v.get("phone", "")):
            errs["phone"] = t("Enter a telephone number of at least 7 digits.", "اكتب رقم هاتف من 7 أرقام على الأقل.")
        try:
            at = datetime.fromisoformat(f'{v.get("day")}T{v.get("time")}').replace(tzinfo=None)
        except ValueError:
            at = None
        if not at or not datetime.now() < at < datetime.now() + timedelta(31):
            errs["day"] = t("Choose a day and a time in the next 30 days.", "اختر يومًا ووقتًا خلال الأيام الثلاثين القادمة.")
        elif fixed and (at.weekday() > 4 or not time(OPENS) <= at.time() < time(CLOSES)):
            errs["day"] = t(f"We can only call from Monday to Friday between {OPENS}:00 and {CLOSES}:00.", f"يمكننا الاتصال فقط من الاثنين إلى الجمعة بين {OPENS}:00 و{CLOSES}:00.")
        if errs:
            return callback_page(request, v, errs)
        lab.db["calls"].append({"name": v["name"], "phone": v["phone"], "at": at})
        tell(request, t(f"Thank you. We will call you on {stamp(at)}.", f"شكرًا لك. سنتصل بك في {at:%Y-%m-%d} الساعة {at:%H:%M}."))
        return go("/callback")

    def signin_page(request, email="", err=""):
        t, target = words(request), local_path(request.query_params.get("next"), "")
        return page(request, t("Sign in", "تسجيل الدخول"), f'''<h1>{t("Sign in", "تسجيل الدخول")}</h1>{f'<p class="told bad" role="alert">{err}</p>' if err else ""}<form method="post" class="box" action="/signin{e("?next=" + quote(target)) if target else ""}">{field("email", t("Email address", "البريد الإلكتروني"), email, kind="email", more='dir="ltr" autocomplete="username" required')}{field("password", t("Password", "كلمة المرور"), kind="password", more='dir="ltr" autocomplete="current-password" required')}<button>{t("Sign in", "تسجيل الدخول")}</button></form>
<p class="tip">{t("You get an account when you register an appliance. The password is on the guarantee card.", "تحصل على حساب عند تسجيل جهازك. كلمة المرور على بطاقة الضمان.")}</p>''')

    @app.get("/signin")
    def signin(request: Request):
        return signin_page(request)

    @app.post("/signin")
    async def signed_in(request: Request):
        v, t = await fields(request), words(request)
        for key, u in lab.db["users"].items():
            if u["email"] == v.get("email", "").lower() and u.get("password") and u["password"] == v.get("password"):
                sess(request).update(user=key, _rotate=True)
                return go(local_path(request.query_params.get("next"), "/tickets" if u["role"] == "customer" else "/desk"))
        return signin_page(request, v.get("email", ""), t("The email address or the password is not correct.", "البريد الإلكتروني أو كلمة المرور غير صحيحة."))

    @app.post("/signout")
    def signout(request: Request):
        lang = sess(request).get("lang")
        sess(request).clear()
        if lang:
            sess(request).update(lang=lang, _rotate=True)
        return go("/")

    @app.get("/files/{id}/{name}")
    def file(id: str, name: str, request: Request):
        k, user = find(id), sess(request).get("user")
        data = lab.db["files"].get(k["id"], {}).get(name) if k else None
        if data is None or not user or not (staff(request) or k["customer"] == user):
            return missing(request)
        return Response(data, media_type=KINDS[re.search(r"\.\w+$", name.lower())[0]], headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}", "Cache-Control": "no-store"})

    # customers

    @app.get("/tickets")
    def tickets(request: Request):
        stop, t = need(request, "customer"), words(request)
        if stop:
            return stop
        mine = sorted((k for k in lab.db["tickets"] if k["customer"] == sess(request)["user"]), key=lambda k: k["messages"][-1]["at"], reverse=True)
        last = lambda k: [m for m in k["messages"] if not m["note"]][-1]["at"]  # noqa: E731
        rows = "".join(f'<tr><td><a href="/tickets/{k["id"]}">{k["id"]}</a></td><td><bdi>{e(k["subject"])}</bdi></td><td><span class="st s{list(STATES).index(k["status"])}">{label(request, k["status"])}</span></td><td>{ago(request, last(k))}</td></tr>' for k in mine)
        return page(request, t("My tickets", "تذاكري"), f'''<h1>{t("My tickets", "تذاكري")}</h1><p><a class="b" href="/tickets/new">{t("Open a ticket", "افتح تذكرة")}</a></p>''' + (f'<div class="wide" tabindex="0" role="region" aria-label="{t("My tickets", "تذاكري")}"><table><thead><tr><th scope="col">{t("Number", "الرقم")}</th><th scope="col">{t("Subject", "الموضوع")}</th><th scope="col">{t("State", "الحالة")}</th><th scope="col">{t("Last message", "آخر رسالة")}</th></tr></thead><tbody>{rows}</tbody></table></div>' if mine else f'<p>{t("You have no tickets.", "ليست لديك تذاكر.")}</p>'))

    def new_page(request, v=None, errs=None):
        t, v, errs = words(request), v or {"priority": "Normal"}, errs or {}
        alert = f'<p class="told bad" role="alert">{t("The ticket was not sent. Please correct the marked entries.", "لم تُرسل التذكرة. يرجى تصحيح الحقول المحددة.")}</p>' if errs and fixed else ""
        return page(request, t("Open a ticket", "افتح تذكرة"), f'''<h1>{t("Open a ticket", "افتح تذكرة")}</h1>{alert}<form method="post" enctype="multipart/form-data" class="box" novalidate>{select("product", t("Appliance", "الجهاز"), [(k, t(k, ar)) for k, ar in PRODUCTS.items()], v.get("product"))}{select("priority", t("How urgent is it?", "ما مدى الاستعجال؟"), [(k, t(k, ar)) for k, (_, ar) in PRIORITIES.items()], v.get("priority"))}
{field("subject", t("Subject", "الموضوع"), v.get("subject", ""), errs.get("subject", ""), more='dir="auto" maxlength="120" required')}{field("text", t("What happened?", "ماذا حدث؟"), v.get("text", ""), errs.get("text", ""), t("At least 10 characters.", "10 أحرف على الأقل."), "area", 'maxlength="4000" required')}
{field("file", t("Attachment (optional)", "مرفق (اختياري)"), err=errs.get("file", ""), tip=t("PNG, JPG, PDF or TXT, up to 1 MB.", "PNG أو JPG أو PDF أو TXT بحجم لا يزيد على 1 ميغابايت."), kind="file", more='accept=".png,.jpg,.pdf,.txt"')}<button>{t("Send the ticket", "أرسل التذكرة")}</button></form>''')

    @app.get("/tickets/new")
    def new(request: Request):
        return need(request, "customer") or new_page(request)

    @app.post("/tickets/new")
    async def new_send(request: Request):
        stop, t = need(request, "customer"), words(request)
        if stop:
            return stop
        form, v, errs = await request.form(), await fields(request), {}
        if v.get("product") not in PRODUCTS or v.get("priority") not in PRIORITIES:
            return new_page(request, v)
        if not 3 <= len(v.get("subject", "")) <= 120:
            errs["subject"] = t("Enter a subject of at least 3 characters.", "اكتب موضوعًا من 3 أحرف على الأقل.")
        if not 10 <= len(v.get("text", "")) <= 4000:
            errs["text"] = t("Tell us what happened, in at least 10 characters.", "أخبرنا بما حدث في 10 أحرف على الأقل.")
        up, name, data = form.get("file"), "", b""
        if up is not None and not isinstance(up, str) and up.filename:
            name, data = re.sub(r'[\x00-\x1f/\\"<>]', "", up.filename)[-80:], await up.read(FILE_MAX + 1)
            if len(data) > FILE_MAX or not name.lower().endswith(tuple(KINDS)):
                errs["file"] = t("Choose a PNG, JPG, PDF or TXT file of up to 1 MB.", "اختر ملف PNG أو JPG أو PDF أو TXT بحجم لا يزيد على 1 ميغابايت.")
        if errs:
            return new_page(request, v, errs)
        id, key = lab.db["next"], sess(request)["user"]
        lab.db["next"] += 1
        if name:
            lab.db["files"][id] = {name: data}
        lab.db["tickets"].append({"id": id, "customer": key, "product": v["product"], "priority": v["priority"], "status": "New", "assigned": None, "subject": v["subject"], "messages": [{"by": key, "at": datetime.now(), "text": v["text"], "note": False, "file": name or None}], "rating": None, "credit": 0, "into": None})
        hours = PRIORITIES[v["priority"] if fixed else "Urgent"][0]
        tell(request, t(f"Your ticket has the number {id}. We will answer within {hours} working hours.", f"رقم تذكرتك {id}. سنرد خلال {hours_ar(hours)}."))
        return go(f"/tickets/{id}")

    def own(request, id):
        stop, k = need(request, "customer"), find(id)
        return k, stop or (missing(request) if not k or k["customer"] != sess(request)["user"] else None)

    @app.get("/tickets/{id}")
    def ticket(id: str, request: Request):
        k, stop = own(request, id)
        if stop:
            return stop
        t, more = words(request), ""
        if k["status"] == "Merged":
            more = f'<p class="told mild">{t("You wrote twice about this matter. The answer is in ticket", "كتبت مرتين عن هذا الأمر. الرد في التذكرة")} <a href="/tickets/{k["into"]}">{k["into"]}</a>.</p>'
        elif k["status"] == "Closed":
            more = f'<p class="told mild">{t("This ticket is closed.", "هذه التذكرة مغلقة.")} <a href="/tickets/new">{t("Open a new ticket", "افتح تذكرة جديدة")}</a></p>'
        else:
            more = f'<h2>{t("Answer", "الرد")}</h2><form method="post" action="/tickets/{id}/reply" class="box">{field("text", t("Your message", "رسالتك"), kind="area", more="required maxlength=4000")}<button>{t("Send the message", "أرسل الرسالة")}</button></form>'
        if k["status"] in ("Solved", "Closed"):
            if k["rating"]:
                more = f'<p>{t("Your rating", "تقييمك")}: {t("good", "جيد") if k["rating"] == "good" else t("bad", "سيئ")}</p>' + more
            elif k["status"] == "Solved":
                more = f'<h2>{t("How was our help?", "كيف كانت مساعدتنا؟")}</h2><form method="post" action="/tickets/{id}/rating" class="pair"><button name="rating" value="good">{t("Good", "جيدة")}</button> <button name="rating" value="bad" class="line">{t("Bad", "سيئة")}</button></form>' + more
        credit = f'<dt>{t("Credit for your next order", "رصيد لطلبك القادم")}</dt><dd>{money(k["credit"])}</dd>' if k["credit"] else ""
        return page(request, t(f"Ticket {id}", f"التذكرة {id}"), f'''<p><a href="/tickets">{t("My tickets", "تذاكري")}</a></p><h1 dir="auto">{e(k["subject"])}</h1><dl><dt>{t("Ticket", "التذكرة")}</dt><dd>{id}</dd><dt>{t("State", "الحالة")}</dt><dd><span class="st s{list(STATES).index(k["status"])}">{label(request, k["status"])}</span></dd><dt>{t("Appliance", "الجهاز")}</dt><dd>{t(k["product"], PRODUCTS[k["product"]])}</dd><dt>{t("Urgency", "الاستعجال")}</dt><dd>{t(k["priority"], PRIORITIES[k["priority"]][1])}</dd>{credit}</dl>{thread(request, k, False)}{more}''')

    @app.post("/tickets/{id}/reply")
    async def reply(id: str, request: Request):
        k, stop = own(request, id)
        if stop:
            return stop
        t, text = words(request), (await fields(request)).get("text", "")[:4000]
        if k["status"] in ("Closed", "Merged") or not text:
            tell(request, t("Your message was not sent.", "لم تُرسل رسالتك."))
            return go(f"/tickets/{id}")
        k["messages"].append({"by": k["customer"], "at": datetime.now(), "text": text, "note": False, "file": None})
        if k["status"] == "Waiting for customer" or fixed and k["status"] == "Solved":
            k["status"] = "Open"
        tell(request, t("Your message was sent.", "أُرسلت رسالتك."))
        return go(f"/tickets/{id}")

    @app.post("/tickets/{id}/rating")
    async def rate(id: str, request: Request):
        k, stop = own(request, id)
        if stop:
            return stop
        t, given = words(request), (await fields(request)).get("rating")
        if k["status"] == "Solved" and not k["rating"] and given in ("good", "bad"):
            k["rating"] = given
            tell(request, t("Thank you for your rating.", "شكرًا على تقييمك."))
        return go(f"/tickets/{id}")

    # the desk

    QUEUES = {"all": ("All active", lambda k, u: k["status"] in ("New", "Open", "Waiting for customer")), "mine": ("Assigned to me", lambda k, u: k["assigned"] == u and k["status"] in ("New", "Open", "Waiting for customer")), "free": ("Not assigned", lambda k, u: not k["assigned"] and k["status"] in ("New", "Open", "Waiting for customer")),
              "late": ("Overdue", lambda k, u: overdue(k)), "done": ("Solved and closed", lambda k, u: k["status"] in ("Solved", "Closed"))}

    @app.get("/desk")
    def desk(request: Request):
        stop, user = need(request, "agent", "manager"), sess(request).get("user")
        if stop:
            return stop
        q = {k: request.query_params.get(k, "").strip()[:60] for k in ("queue", "sort", "q")}
        queue = q["queue"] if q["queue"] in QUEUES else "all"
        rows = [k for k in lab.db["tickets"] if QUEUES[queue][1](k, user)]
        word = q["q"].lstrip("#").lower()
        if word:
            rows = [k for k in rows if word in f'{k["id"]} {k["subject"]} {lab.db["users"][k["customer"]]["name"]}'.lower()]
        if q["sort"] == "priority":
            rows.sort(key=lambda k: (list(PRIORITIES).index(k["priority"]) if fixed else k["priority"], k["id"]))
        elif q["sort"] == "new":
            rows.sort(key=lambda k: -k["id"])
        else:
            rows.sort(key=lambda k: (due(k) or datetime.max, k["id"]))
        side = "".join(f'<li><a href="/desk?{urlencode({"queue": k})}"{" aria-current=true" if k == queue else ""}>{name} <span>{sum(test(x, user) for x in lab.db["tickets"])}</span></a></li>' for k, (name, test) in QUEUES.items())
        body = "".join(f'<tr><td><a href="/desk/tickets/{k["id"]}">{k["id"]}</a></td><td><bdi>{e(k["subject"])}</bdi><br><span class="tip">{e(lab.db["users"][k["customer"]]["name"])}, {k["product"]}</span></td><td><span class="p p{list(PRIORITIES).index(k["priority"])}">{k["priority"]}</span></td><td>{k["status"]}</td><td>{STAFF.get(k["assigned"], "Nobody")}</td><td>{answer_by(k)}</td></tr>' for k in rows)
        return page(request, "Tickets", f'''<h1>Tickets</h1><div class="three"><nav aria-label="Queues"><ul class="queues">{side}</ul></nav><div><form role="search" class="search"><input type="hidden" name="queue" value="{queue}">{field("q", "Number, subject or customer", q["q"], kind="search")}{select("sort", "Order", [("", "Answer due first"), ("priority", "Most urgent first"), ("new", "Newest first")], q["sort"])}<button>Show</button></form><p role="status">{QUEUES[queue][0]}: {len(rows)} ticket{"" if len(rows) == 1 else "s"}</p>'''
                    + (f'<div class="wide" tabindex="0" role="region" aria-label="Tickets"><table><thead><tr><th scope="col">Number</th><th scope="col">Subject</th><th scope="col">Priority</th><th scope="col">Status</th><th scope="col">Assigned to</th><th scope="col">Answer due</th></tr></thead><tbody>{body}</tbody></table></div>' if rows else "<p>There are no tickets here.</p>") + "</div></div>")

    @app.get("/desk/tickets/{id}")
    def desk_ticket(id: str, request: Request):
        stop, k = need(request, "agent", "manager"), find(id)
        if stop or not k:
            return stop or missing(request)
        first = lab.db["users"][k["customer"]]["name"].split()[0]
        joined = [x["id"] for x in lab.db["tickets"] if x["into"] == k["id"]]
        if k["status"] == "Merged":
            answer = f'<p class="told mild">Joined with ticket <a href="/desk/tickets/{k["into"]}">{k["into"]}</a>. Please answer there.</p>'
        elif k["status"] == "Closed":
            answer = '<p class="told mild">This ticket is closed.</p>'
        else:
            options = "".join(f'<option value="{e(f"Hello {first}, {text}")}">{name}</option>' for name, text in TEMPLATES.items())
            answer = f'''<h2>Answer</h2><form method="post" action="/desk/tickets/{id}/reply" class="box"><div class="f"><label for="template">Text module</label><div class="pair"><select id="template">{options}</select> <button type="button" class="line" id="insert">Insert</button></div></div>{field("text", "Message", kind="area", more="required maxlength=4000")}
{select("then", "Afterwards", [("Waiting for customer", "Wait for the customer"), ("Open", "Keep it open"), ("Solved", "Mark as solved"), ("note", "Do not send, save as internal note")])}<button>Save</button></form>'''
        limit = "" if me(request)["role"] == "manager" else f"Agents: up to {money(CREDIT)} for one ticket."
        side = "" if k["status"] in ("Closed", "Merged") else f'''<form method="post" action="/desk/tickets/{id}/settings" class="box"><h2>Handling</h2>{select("priority", "Priority", [(p, p) for p in PRIORITIES], k["priority"])}{select("assigned", "Assigned to", [("", "Nobody")] + [(s, STAFF[s]) for s in ("petros", "dilys")], k["assigned"])}<button>Save</button></form>
<form method="post" action="/desk/tickets/{id}/credit" class="box"><h2>Credit</h2>{field("amount", "Amount in euros", more='inputmode="decimal" required', tip=limit)}<button class="line">Give credit</button></form>'''
        return page(request, f"Ticket {id}", f'''<p><a href="/desk">All tickets</a></p><h1 dir="auto">{e(k["subject"])}</h1><div class="two"><div>{f'<p class="told mild">Ticket {joined[0]} was joined with this one.</p>' if joined else ""}{thread(request, k, True)}{answer}</div>
<aside><dl><dt>Ticket</dt><dd>{id}</dd><dt>Status</dt><dd>{k["status"]}</dd><dt>Priority</dt><dd>{k["priority"]}</dd><dt>Assigned to</dt><dd>{STAFF.get(k["assigned"], "Nobody")}</dd><dt>Customer</dt><dd>{e(lab.db["users"][k["customer"]]["name"])}</dd><dt>Appliance</dt><dd>{k["product"]}</dd><dt>Answer due</dt><dd>{answer_by(k)}</dd><dt>Credit</dt><dd>{money(k["credit"])}</dd></dl>{side}</aside></div>''')

    def handled(request, id):
        stop, k = need(request, "agent", "manager"), find(id)
        return k, stop or (missing(request) if not k else go(f"/desk/tickets/{id}") if k["status"] in ("Closed", "Merged") else None)

    @app.post("/desk/tickets/{id}/reply")
    async def answer(id: str, request: Request):
        k, stop = handled(request, id)
        if stop:
            return stop
        v = await fields(request)
        text, then = v.get("text", "")[:4000], v.get("then")
        if not text or then not in ("note", "Open", "Waiting for customer", "Solved"):
            tell(request, "Enter a message.")
            return go(f"/desk/tickets/{id}")
        k["messages"].append({"by": sess(request)["user"], "at": datetime.now(), "text": text, "note": then == "note", "file": None})
        if then != "note":
            k["status"] = then
        tell(request, "The note was saved." if then == "note" else "The answer was sent.")
        return go(f"/desk/tickets/{id}")

    @app.post("/desk/tickets/{id}/settings")
    async def settings(id: str, request: Request):
        k, stop = handled(request, id)
        if stop:
            return stop
        v = await fields(request)
        assigned = v.get("assigned") or None
        if v.get("priority") not in PRIORITIES or assigned not in (None, "petros", "dilys"):
            return go(f"/desk/tickets/{id}")
        moved = assigned != k["assigned"]
        k["assigned"] = assigned
        if fixed or not moved:
            k["priority"] = v["priority"]
        tell(request, "The changes were saved.")
        return go(f"/desk/tickets/{id}")

    @app.post("/desk/tickets/{id}/credit")
    async def credit(id: str, request: Request):
        k, stop = handled(request, id)
        if stop:
            return stop
        text = (await fields(request)).get("amount", "").lstrip("€").strip().replace(",", ".")
        cents = round(float(text) * 100) if re.fullmatch(r"[0-9]{1,5}(\.[0-9]{1,2})?", text) else 0
        if not cents or cents + k["credit"] > CREDIT_MAX:
            tell(request, f"Enter an amount from €0.01, up to {money(CREDIT_MAX)} for one ticket.")
        elif fixed and me(request)["role"] == "agent" and cents + k["credit"] > CREDIT:
            tell(request, f"Agents can give up to {money(CREDIT)} for one ticket. Please ask a manager for more.")
        else:
            k["credit"] += cents
            tell(request, f"A credit of {money(cents)} was given.")
        return go(f"/desk/tickets/{id}")

    @app.get("/desk/callbacks")
    def callbacks(request: Request):
        stop = need(request, "agent", "manager")
        if stop:
            return stop
        rows = "".join(f'<li>{stamp(c["at"])}: <bdi>{e(c["name"])}</bdi>, {e(c["phone"])}</li>' for c in sorted(lab.db["calls"], key=lambda c: c["at"]))
        return page(request, "Callbacks", f"<h1>Callbacks</h1>{f'<ul>{rows}</ul>' if rows else '<p>Nobody has asked for a call.</p>'}")

    @app.get("/desk/report")
    def report(request: Request):
        stop = need(request, "manager")
        if stop:
            return stop
        done = [k for k in lab.db["tickets"] if k["status"] in ("Solved", "Closed")]
        share = lambda ks: (lambda g, n: f"{(200 * g + n) // (2 * n)}%" if n else "No ratings")(sum(k["rating"] == "good" for k in ks), sum(bool(k["rating"]) for k in ks) if fixed else len(ks))  # noqa: E731
        count = lambda ks, r: sum(k["rating"] == r for k in ks)  # noqa: E731
        firsts = [between(k["messages"][0]["at"], m["at"]) for k in done for m in [next((m for m in k["messages"] if is_staff(m["by"]) and not m["note"]), None)] if m]
        rows = "".join(f'<tr><th scope="row">{STAFF[s]}</th><td class="n">{len(ks)}</td><td class="n">{count(ks, "good")}</td><td class="n">{count(ks, "bad")}</td><td class="n">{len(ks) - count(ks, "good") - count(ks, "bad")}</td><td class="n">{share(ks)}</td><td class="n">{money(sum(k["credit"] for k in ks))}</td></tr>' for s in ("petros", "dilys") for ks in [[k for k in done if k["assigned"] == s]])
        return page(request, "Report", f'''<h1>Report</h1><p>Solved and closed tickets</p><div class="tiles"><p><b>{len(done)}</b> tickets</p><p><b>{share(done)}</b> satisfied customers</p><p><b>{sum(firsts) / len(firsts):.1f}</b> working hours until the first answer, on average</p></div>
<p class="tip">Satisfied customers: the good ratings as a share of all ratings, in whole percent. Tickets without a rating are not counted. Nights and weekends are not part of the working hours.</p><h2>By agent</h2><div class="wide" tabindex="0" role="region" aria-label="By agent"><table><thead><tr><th scope="col">Agent</th><th scope="col" class="n">Tickets</th><th scope="col" class="n">Good</th><th scope="col" class="n">Bad</th><th scope="col" class="n">No rating</th><th scope="col" class="n">Satisfied</th><th scope="col" class="n">Credits</th></tr></thead><tbody>{rows}</tbody>
<tfoot><tr><th scope="row">All</th><td class="n">{len(done)}</td><td class="n">{count(done, "good")}</td><td class="n">{count(done, "bad")}</td><td class="n">{sum(not k["rating"] for k in done)}</td><td class="n">{share(done)}</td><td class="n">{money(sum(k["credit"] for k in done))}</td></tr></tfoot></table></div>''')

    return app
