"""Brackenfold School: a portal where parents report absences, read marks and pay fees, and teachers keep the register."""

import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="4" fill="#234a3c"/><path d="M6 22V11l10-5 10 5v11z" fill="#f6efdc"/><path d="M13 22v-7h6v7z" fill="#c2542d"/></svg>'
DEADLINE, LATE_AFTER, LATE, SIBLING, LONGEST, PER_PAGE, FILE_MAX, TEXT_MAX = "8:15", 14, 1200, 10, 10, 10, 2_000_000, 1000
TEACHERS = {"agnes": ("Agnes Thorley", "Mathematics"), "bruno": ("Bruno Castellan", "Science"), "clara": ("Clara Whitlow", "English")}
CLASSES = {"6B": ("agnes", "bruno", "clara"), "3A": ("bruno", "clara")}
REASONS = ("Illness", "Medical appointment", "Family matter", "Other")
MENU = ("Lentil soup and bread", "Pasta with tomato sauce", "Baked potatoes and salad", "Vegetable curry with rice", "Fish cakes and peas")
NEWS = {"parents-evening": ("Book your times for the parents' evening", "The next parents' evening is on a Thursday afternoon from 16:00 to 19:00 in the main building. A meeting takes ten minutes. Sign in, open 'Meetings' and choose a time with each teacher of your child."),
        "garden": ("The school garden has a new pond", "Class 6B has dug a pond beside the apple trees. Newts and water beetles have moved in already. The pond has a fence, and children visit it with a teacher."),
        "library-bus": ("The book bus comes every second Tuesday", "The book bus stops at the gate from 12:30 to 13:30. Children can borrow two books and keep them until the next visit."),
        "lost-property": ("Lost property", "Jackets, lunch boxes and one left boot are waiting in the basket beside the office. What nobody has collected by the end of the month goes to the clothes exchange.")}


def schoolday(on, step=-1):
    """This day, or the nearest school day before (or after) it."""
    while on.weekday() > 4:
        on += timedelta(step)
    return on


def school_days(first, last):
    return sum((first + timedelta(n)).weekday() < 5 for n in range((last - first).days + 1))


def delivery(now):
    """When a teacher receives a message of a parent: on school days from 7:30 to 18:00."""
    if now.weekday() < 5 and time(7, 30) <= now.time() < time(18):
        return now
    on = now.date() + timedelta(now.time() >= time(18) and now.weekday() < 5)
    return datetime.combine(schoolday(on, 1), time(7, 30))


def half_up(total, count):
    return (2 * total + count) // (2 * count)


def seed():
    today, now = date.today(), datetime.now().replace(second=0, microsecond=0)
    ago = lambda n: schoolday(today - timedelta(n))  # noqa: E731
    friday = today - timedelta(days=(today.weekday() - 4) % 7 + 14)
    children = {11: {"name": "Ivo Marwood", "class": "6B", "parent": "tessa"}, 12: {"name": "Lena Marwood", "class": "3A", "parent": "tessa"}, 13: {"name": "Noor Deverell", "class": "6B", "parent": "hakim"}}
    for n, name in enumerate(("Ada Pellworth", "Casimir Roone", "Dalia Ferncliff", "Edwin Starling", "Maribel Oakes")):
        children[21 + n] = {"name": name, "class": "6B", "parent": name.split()[0].lower()}
    work = {}

    def put(subject, kind, title, days, marks):
        work[301 + len(work)] = {"subject": subject, "kind": kind, "title": title, "on": ago(days), "class": "6B" if 11 in marks else "3A", "marks": marks}

    crowd = lambda *m: dict(zip((21, 22, 23, 24, 25), m))  # noqa: E731
    put("Mathematics", "Homework", "Fractions, sheet 1", 46, {11: 90, 13: 82, **crowd(75, 64, 91, 58, 80)})
    put("Mathematics", "Test", "Fractions", 40, {11: 62, 13: 88, **crowd(70, 55, 94, 61, 77)})
    put("Mathematics", "Homework", "Decimals, sheet 2", 33, {11: 95, 13: 76, **crowd(82, 60, 97, 66, 85)})
    put("Mathematics", "Homework", "Angles, sheet 3", 19, {11: 70, 13: 91, **crowd(68, 71, 89, 54, 90)})
    put("Mathematics", "Test", "Decimals and angles", 12, {11: 78, 13: 84, **crowd(73, 59, 96, 63, 81)})
    put("Mathematics", "Homework", "Percentages, sheet 4", 2, {k: None for k in (11, 13, 21, 22, 23, 24, 25)})
    put("English", "Test", "Reading: The Lighthouse Cat", 30, {11: 81, 13: 74})
    put("English", "Homework", "A letter to a friend", 16, {11: 88, 13: 79})
    put("Science", "Homework", "Parts of a plant", 27, {11: 73, 13: 86})
    put("Science", "Test", "Light and shadow", 9, {11: 66, 13: 92})
    put("English", "Test", "Spelling, list 5", 25, {12: 84})
    put("English", "Homework", "My favourite animal", 13, {12: 93})
    put("Science", "Homework", "Weather diary", 20, {12: 77})
    absences = [{"id": 501, "child": 11, "first": friday, "last": friday + timedelta(3), "part": None, "reason": "Illness", "text": "Ivo has a temperature.", "file": None, "excused": True},
                {"id": 502, "child": 11, "first": ago(36), "last": ago(36), "part": ("11:00", "13:00"), "reason": "Medical appointment", "text": "Dentist.", "file": None, "excused": True},
                {"id": 503, "child": 12, "first": ago(24), "last": ago(24), "part": None, "reason": "", "text": "", "file": None, "excused": False},
                {"id": 504, "child": 13, "first": schoolday(today), "last": schoolday(today), "part": None, "reason": "Illness", "text": "Noor has a cold and stays in bed.", "file": None, "excused": True}]
    day = lambda n: today + timedelta(n)  # noqa: E731
    invoices = [{"no": "F-2107", "child": 11, "title": "School fee, this term", "due": day(18), "lines": [("School fee", 24000), ("Lunches, 12 weeks", 9600)], "paid": []},
                {"no": "F-2108", "child": 12, "title": "School fee and trip, this term", "due": day(18), "lines": [("School fee", 24000), ("Lunches, 12 weeks", 9600), ("Trip to the glass museum", 3550)], "sibling": True, "paid": []},
                {"no": "F-2064", "child": 11, "title": "Music lessons", "due": day(-29), "lines": [("Violin lessons, 6 times", 8400)], "paid": []},
                {"no": "F-1990", "child": 11, "title": "School fee, last term", "due": day(-96), "lines": [("School fee", 24000), ("Lunches, 12 weeks", 9600)], "paid": [(day(-101), 33600)]},
                {"no": "F-2109", "child": 13, "title": "School fee, this term", "due": day(18), "lines": [("School fee", 24000), ("Lunches, 12 weeks", 9600)], "paid": [(day(-3), 11200)], "parts": True}]
    threads = []

    def write(days, h, by, subject, text, group=None, child=None, parent=None, teacher=None, more=()):
        at = datetime.combine(ago(days), time(h, 10))
        rows = [{"by": by, "at": at, "text": text}] + [{"by": b, "at": min(at + timedelta(hours=x), now), "text": t} for b, x, t in more]
        threads.append({"id": 701 + len(threads), "subject": subject, "group": group, "child": child, "parent": parent, "teacher": teacher or by, "rows": rows})

    write(75, 9, "agnes", "Welcome to class 6B", "Dear parents, welcome back. My door is open every Wednesday after the last lesson.", "6B")
    write(70, 10, "bruno", "Swimming lessons for 3A", "Dear parents, 3A goes swimming on Mondays. Please pack a towel, goggles and a cap.", "3A")
    write(64, 11, "clara", "Reading list", "Dear parents, the reading list for 6B is in the entrance hall. Two books this term are enough.", "6B")
    write(58, 9, "agnes", "Squared paper", "Dear parents, please buy a block of squared paper (5 mm) for the geometry lessons.", "6B")
    write(52, 12, "bruno", "Wellington boots", "Dear parents, we are going to the stream with 3A. The children need boots.", "3A")
    write(47, 9, "tessa", "Ivo and the violin", "Hello Ms Thorley, Ivo starts with the violin on Tuesdays. May he leave his case in the classroom?", child=11, parent="tessa", teacher="agnes", more=[("agnes", 3, "Hello Ms Marwood, of course. There is room beside the cupboard.")])
    write(41, 10, "agnes", "Test about fractions", "Dear parents, there is a test about fractions in the next days. Sheet 1 is a good exercise.", "6B")
    write(35, 9, "clara", "Theatre morning", "Dear parents, the theatre group needs old hats and scarves for 6B.", "6B")
    write(28, 11, "bruno", "Weather diary", "Dear parents, the children of 3A write a weather diary for two weeks.", "3A")
    write(22, 10, "agnes", "Calculators", "Dear parents, we do not use calculators this term. Please leave them at home.", "6B")
    write(17, 9, "hakim", "Seat in the front row", "Hello Ms Thorley, Noor has new glasses. Could she sit in the front for some days?", child=13, parent="hakim", teacher="agnes", more=[("agnes", 2, "Hello Mr Deverell, she can have the seat beside the window.")])
    write(14, 9, "clara", "Book bus", "Dear parents, please remember the library cards on Tuesday.", "3A")
    write(13, 10, "agnes", "Second test", "Dear parents, the test about decimals and angles is in the next days.", "6B")
    write(8, 9, "bruno", "Glass museum", "Dear parents, 3A visits the glass museum next month. The trip is on the invoice of this term.", "3A")
    write(6, 11, "agnes", "Pond in the garden", "Dear parents, the pond is ready. Please send old clothes for the planting day.", "6B")
    write(3, 9, "clara", "Spelling", "Dear parents, list 6 is in the blue folder.", "6B")
    thursday = today + timedelta((3 - today.weekday()) % 7 + 7)
    meetings = [{"id": 901, "teacher": "bruno", "child": 12, "at": "16:30"}, {"id": 902, "teacher": "agnes", "child": 13, "at": "16:20"}]
    taken = {("bruno", "16:30"), ("agnes", "16:20"), ("agnes", "16:00"), ("agnes", "17:10"), ("agnes", "18:30"), ("bruno", "16:10"), ("bruno", "18:00"), ("clara", "16:40"), ("clara", "16:50"), ("clara", "18:20")}
    users = {"tessa": {"name": "Tessa Marwood", "role": "parent", "password": "Satchel-2026!"}, "hakim": {"name": "Hakim Deverell", "role": "parent", "password": "Inkpot-2026!"}, "agnes": {"name": "Agnes Thorley", "role": "teacher", "password": "Blackboard-2026!"}}
    return {"children": children, "work": work, "absences": absences, "invoices": invoices, "threads": threads, "evening": thursday, "meetings": meetings, "taken": taken, "register": {}, "users": users, "next": 1001, "files": {}}


def euro(cents):
    return f"{'−' if cents < 0 else ''}€{abs(cents) / 100:,.2f}"


def day(on):
    return f"{on:%a} {on.day} {on:%b} {on.year}"


def create_app(fixed: bool = False):
    lab = Lab("school", fixed, "brackenfold", seed, ICON)
    app = lab.app
    css, js = lab.asset("school.css", "school.css"), lab.asset("school.js", "school.js")

    def me(request):
        return lab.db["users"].get(sess(request).get("user"))

    def page(request, title, body, status=200):
        user, here, key = me(request), request.url.path, sess(request).get("user")
        links = [("/", "News"), ("/guide", "School guide"), ("/contact", "Contact")]
        mine = ""
        if user and user["role"] == "parent":
            own = [(k, c) for k, c in lab.db["children"].items() if c["parent"] == key]
            mine = "<h2>My family</h2><ul>" + "".join(link(f"/children/{k}", c["name"], here) for k, c in own) + link("/meetings", "Meetings", here) + link("/fees", "Fees", here) + link("/messages", "Messages", here) + "</ul>"
        elif user:
            mine = "<h2>My class</h2><ul>" + link("/class", "Register", here) + link("/class/marks", "Marks", here) + link("/messages", "Messages", here) + "</ul>"
        who = f'<p>{e(user["name"])}</p><form method="post" action="/signout"><button class="quiet">Sign out</button></form>' if user else '<p><a href="/signin">Sign in</a></p>'
        told = sess(request).pop("told", None)
        name = f"{e(title)} | Brackenfold School" if fixed else "Brackenfold School"
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{name}</title><meta name="description" content="The portal of Brackenfold School for parents and teachers.">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><div class="frame"><aside><a class="crest" href="/">Brackenfold <br>School</a><nav aria-label="Main"><h2>The school</h2><ul>{"".join(link(u, t, here) for u, t in links)}</ul>{mine}</nav><div class="who">{who}</div></aside>
<div class="sheet"><main id="main">{f'<p class="told" role="status">{e(told)}</p>' if told else ""}{body}</main><footer><p>Brackenfold School, 4 Mill Lane, Brackenfold. Office: Monday to Friday, 7:45 to 16:00. Telephone 0555 014 220.</p></footer></div></div></body></html>''', status, headers={"Cache-Control": "no-store"})

    def link(url, text, here):
        return f'<li><a href="{url}"{" aria-current=page" if url == here else ""}>{e(text)}</a></li>'

    lab.not_found = lambda request: page(request, "Page not found", '<h1>Page not found</h1><p>There is nothing at this address.</p><p><a href="/">Back to the news</a></p>', 404)
    lab.crash_page = lambda request, error: page(request, "Something went wrong", "<h1>Something went wrong</h1><p>Please try again in a moment.</p>", 500)

    def need(request, *roles):
        user = me(request)
        if not user:
            return go("/signin?next=" + quote(request.url.path))
        if user["role"] not in roles:
            return page(request, "No access", "<h1>No access</h1><p>This page is not part of your account.</p>", 403)

    def tell(request, text):
        sess(request)["told"] = text

    def field(name, text, value="", err="", tip="", kind="text", more=""):
        ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-err" if err else "") if x)
        more += (' aria-invalid="true"' if err else "") + (f' aria-describedby="{ids}"' if ids else "")
        box = f'<textarea id="{name}" name="{name}" rows="5" {more}>{e(value)}</textarea>' if kind == "area" else f'<input id="{name}" name="{name}" type="{kind}" value="{e(value)}" {more}>'
        return f'<div class="f"><label for="{name}">{text}</label>' + (f'<p class="tip" id="{name}-tip">{tip}</p>' if tip else "") + box + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def select(name, text, options, value="", err=""):
        bad = f' aria-invalid="true" aria-describedby="{name}-err"' if err else ""
        return f'<div class="f"><label for="{name}">{text}</label><select id="{name}" name="{name}"{bad}>' + "".join(f'<option value="{e(k)}"{" selected" if str(k) == str(value) else ""}>{e(x)}</option>' for k, x in options) + "</select>" + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def table(name, heads, rows):
        return f'<div class="scroll{" wide" if len(heads) > 3 else ""}" tabindex="0" role="region" aria-label="{e(name)}"><table><thead><tr>{"".join(f"<th scope=col>{h}</th>" for h in heads)}</tr></thead><tbody>{"".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)}</tbody></table></div>'

    def child_of(request, id):
        c = lab.db["children"].get(int(id)) if re.fullmatch(r"[0-9]{1,4}", id) else None
        return c if c and c["parent"] == sess(request).get("user") else None

    def day_of(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None

    # for everybody

    @app.get("/")
    def news(request: Request):
        on = schoolday(date.today(), 1)
        rows = "".join(f'<article class="card"><h2><a href="/news/{k}">{e(t)}</a></h2><p>{e(x.split(". ")[0].rstrip("."))}.</p></article>' for k, (t, x) in NEWS.items())
        return page(request, "News", f'<h1>News from Brackenfold</h1><p class="lead">A small school with 180 children, one pond and a very old bell.</p><div class="cards">{rows}</div><section class="menu"><h2>Lunch {"today" if on == date.today() else "on " + day(on)}</h2><p>{MENU[on.weekday()]}. The menu changes every day.</p></section>')

    @app.get("/news/{key}")
    def one_news(key: str, request: Request):
        if key not in NEWS:
            return lab.not_found(request)
        title, text = NEWS[key]
        return page(request, title, f'<p><a href="/">All news</a></p><h1>{e(title)}</h1><p>{e(text)}</p>' + (f'<p>The date: {day(lab.db["evening"])}.</p>' if key == "parents-evening" else ""))

    @app.get("/contact")
    def contact(request: Request):
        rows = [[e(n), s, ", ".join(c for c, t in CLASSES.items() if k in t)] for k, (n, s) in TEACHERS.items()]
        return page(request, "Contact", f'<h1>Contact</h1><p>The office answers the telephone from Monday to Friday, 7:45 to 16:00: <a href="tel:0555014220">0555 014 220</a>.</p><h2>Teachers</h2>{table("Teachers", ["Name", "Subject", "Classes"], rows)}<p>Write to a teacher under <a href="/messages/new">Messages</a>.</p>')

    @app.get("/guide")
    def guide(request: Request):
        return page(request, "School guide", f'''<h1>School guide</h1><p>How we do things here. A short version <a href="/guide/ar" lang="ar" hreflang="ar">بالعربية</a> is available.</p>
<h2>School days</h2><p>School days are Monday to Friday, all year round. Every family takes its holidays when it likes and agrees them with the class teacher.</p>
<h2 id="absences">Absences</h2><ul><li>Please report an absence by {DEADLINE} on the first day. A report later on the same day or up to 7 days afterwards is possible as well.</li><li>An absence that you have reported is excused. It stays excused when the teacher keeps the register.</li><li>When a child is missing without a report, the absence is "not excused" until you give a reason.</li><li>We count school days. Weekends are not counted. One report covers at most {LONGEST} school days.</li><li>The attendance counts every whole day of absence, excused or not.</li><li>You can add a doctor's note as a PDF file or as a photo (PNG or JPG) of up to 2 MB.</li></ul>
<h2 id="marks">Marks</h2><ul><li>Marks go from 0 to 100. A test that was missed without an excuse has the mark 0.</li><li>A test counts twice, homework counts once.</li><li>When a subject has three or more homework marks, the lowest one is not counted.</li><li>The average is rounded to a whole number, a half is rounded up. Work without a mark is not counted yet.</li><li>A: 85 and more, B: 70 to 84, C: 55 to 69, D: 40 to 54, E: below 40.</li></ul>
<h2 id="fees">Fees</h2><ul><li>Families with more than one child at the school pay {SIBLING}% less school fee for every younger child. Lunches, trips and lessons are not reduced.</li><li>An invoice can be paid at once or in three parts. Cents that cannot be divided are in the first part.</li><li>An invoice that is still open more than {LATE_AFTER} days after its 'pay by' date has a late charge of {euro(LATE)}, once.</li></ul>
<h2 id="messages">Messages</h2><ul><li>Teachers receive messages on school days between 7:30 and 18:00. What you send at other times is delivered on the next school day at 7:30.</li><li>We do not give your email address to other families.</li></ul>
<h2 id="meetings">Parents' evening</h2><ul><li>A meeting takes 10 minutes. You can book one meeting for each child and teacher, and only one at the same time.</li><li>When you cancel a meeting, other families can have the time.</li><li>All teachers have a break from 17:20 to 17:40.</li></ul>''')

    @app.get("/guide/ar")
    def guide_ar(request: Request):
        return page(request, "دليل المدرسة", f'''<div lang="ar" dir="rtl"><h1>دليل المدرسة باختصار</h1><p><a href="/guide" lang="en" hreflang="en">English</a></p>
<h2>الغياب</h2><p>نرجو الإبلاغ عن الغياب قبل الساعة {DEADLINE if fixed else "10:45"} من صباح اليوم الأول. الغياب الذي أبلغتم عنه يُعد غيابًا بعذر. لا تُحسب عطلة نهاية الأسبوع.</p>
<h2>العلامات</h2><p>العلامات من 0 إلى 100. يُحسب الاختبار مرتين والواجب المنزلي مرة واحدة.</p>
<h2>الرسوم</h2><p>يمكن دفع الفاتورة مرة واحدة أو على ثلاث دفعات. للأخ الأصغر خصم {SIBLING}% من الرسوم المدرسية.</p>
<h2>الهاتف</h2><p>يرد مكتب المدرسة من الاثنين إلى الجمعة، من 7:45 إلى 16:00، على الرقم <bdi dir="ltr">0555 014 220</bdi>.</p></div>''')

    def signin_page(request, to, v=None, err=""):
        v = v or {}
        return page(request, "Sign in", f'<h1>Sign in</h1><p>For parents and teachers. The office gives you your account.</p>{f"<p class=err role=alert>{e(err)}</p>" if err else ""}<form method="post" action="/signin" class="box"><input type="hidden" name="next" value="{e(to)}">' + field("email", "Email address", v.get("email", ""), kind="email", more='autocomplete="username" required') + field("password", "Password", kind="password", more='autocomplete="current-password" required') + "<button>Sign in</button></form>")

    @app.get("/signin")
    def signin(request: Request):
        return go("/me") if me(request) else signin_page(request, local_path(request.query_params.get("next"), "/me"))

    @app.post("/signin")
    async def do_signin(request: Request):
        v = await fields(request)
        key = v.get("email", "").lower().removesuffix("@brackenfold.example")
        u = lab.db["users"].get(key)
        if not u or v.get("email", "").lower() != key + "@brackenfold.example" or u["password"] != v.get("password"):
            return signin_page(request, local_path(v.get("next"), "/me"), v, "The email address or the password is not correct.")
        sess(request).update(user=key, _rotate=True)
        return go(local_path(v.get("next"), "/me"))

    @app.post("/signout")
    def signout(request: Request):
        sess(request).clear()
        return go("/")

    @app.get("/me")
    def start(request: Request):
        stop = need(request, "parent", "teacher")
        if stop or me(request)["role"] == "teacher":
            return stop or go("/class")
        cards = ""
        for k, c in lab.db["children"].items():
            if c["parent"] == sess(request)["user"]:
                cards += f'<section class="card"><h2><a href="/children/{k}">{e(c["name"])}</a></h2><p>Class {c["class"]}</p><p><a href="/children/{k}/absences/new">Report an absence<span class="sr"> of {e(c["name"])}</span></a></p></section>'
        owed = sum(left(i) for i in bills(request))
        return page(request, "My family", f'<h1>Hello {e(me(request)["name"])}</h1><div class="cards">{cards}<section class="card"><h2><a href="/fees">Fees</a></h2><p>Open at the moment: {euro(owed)}</p></section></div>')

    # one child

    def length(a):
        if a["part"]:
            return f"{a['part'][0]} to {a['part'][1]}"
        n = school_days(a["first"], a["last"]) if fixed else (a["last"] - a["first"]).days + 1
        return f"{n} school day{'' if n == 1 else 's'}"

    def absences_of(id):
        return sorted((a for a in lab.db["absences"] if a["child"] == int(id)), key=lambda a: a["first"], reverse=True)

    def head(id, c, here):
        tabs = [("", "Overview"), ("/absences", "Absences"), ("/marks", "Marks")]
        return f'<p class="soft">{e(c["name"])}, class {c["class"]}</p><nav class="tabs" aria-label="{e(c["name"])}">' + "".join(f'<a href="/children/{id}{u}"{" aria-current=page" if u == here else ""}>{t}</a>' for u, t in tabs) + "</nav>"

    def missed(id):
        """Whole days of absence among the last 60 school days."""
        days, on = set(), date.today()
        while len(days) < 60:
            if on.weekday() < 5:
                days.add(on)
            on -= timedelta(1)
        return sum(any(a["first"] <= d <= a["last"] and not a["part"] for a in absences_of(id)) for d in days)

    def average(rows):
        """Tests count twice, and the lowest of three or more homework marks is left out."""
        home = sorted(w["mark"] for w in rows if w["kind"] == "Homework" and w["mark"] is not None)
        tests = [w["mark"] for w in rows if w["kind"] == "Test" and w["mark"] is not None]
        home = home[1:] if len(home) > 2 else home
        twice = 2 if fixed else 1
        count = twice * len(tests) + len(home)
        return half_up(twice * sum(tests) + sum(home), count) if count else None

    def grade(n):
        return "none yet" if n is None else f"{n} ({'A' if n >= 85 else 'B' if n >= 70 else 'C' if n >= 55 else 'D' if n >= 40 else 'E'})"

    def subjects(id):
        out = {}
        for w in lab.db["work"].values():
            if int(id) in w["marks"]:
                out.setdefault(w["subject"], []).append({**w, "mark": w["marks"][int(id)]})
        return {s: sorted(rows, key=lambda w: w["on"], reverse=True) for s, rows in sorted(out.items())}

    def family(request, id):
        stop = need(request, "parent")
        return stop or (None if child_of(request, id) else lab.not_found(request))

    @app.get("/children/{id}")
    def child(id: str, request: Request):
        if stop := family(request, id):
            return stop
        c, n = child_of(request, id), missed(id)
        rows = [[s, grade(average(r))] for s, r in subjects(id).items()]
        open_ = [a for a in absences_of(id) if not a["excused"]]
        note = f'<p class="warn">An absence on {day(open_[0]["first"])} is not excused. <a href="/children/{id}/absences">Give a reason</a></p>' if open_ else ""
        return page(request, c["name"], f'<h1>{e(c["name"])}</h1>{head(id, c, "")}{note}<h2>Attendance</h2><p class="big">{half_up(100 * (60 - n), 60)}%</p><p class="soft">{n} whole day{"" if n == 1 else "s"} of absence in the last 60 school days, excused or not.</p><p><a class="go" href="/children/{id}/absences/new">Report an absence</a></p><h2>Averages</h2>{table("Averages", ["Subject", "Average"], rows)}<h2>Teachers</h2><ul>{"".join(f"<li>{e(TEACHERS[t][0])}, {TEACHERS[t][1]}</li>" for t in CLASSES[c["class"]])}</ul>')

    @app.get("/children/{id}/marks")
    def marks(id: str, request: Request):
        if stop := family(request, id):
            return stop
        c, out = child_of(request, id), ""
        for s, rows in subjects(id).items():
            home = [w for w in rows if w["kind"] == "Homework" and w["mark"] is not None]
            out_of = min(home, key=lambda w: w["mark"]) if len(home) > 2 else None
            lines = [[day(w["on"]), w["kind"], e(w["title"]), "not marked yet" if w["mark"] is None else f'{w["mark"]}{" (lowest, not counted)" if w is out_of else ""}'] for w in rows]
            out += f'<section class="subject"><h2>{s}</h2><p>Average <b>{grade(average(rows))}</b></p>{table(s, ["Date", "Kind", "Title", "Mark"], lines)}</section>'
        return page(request, f"Marks of {c['name']}", f'<h1>Marks</h1>{head(id, c, "/marks")}<p class="soft">How we work out the average: see the <a href="/guide#marks">school guide</a>.</p>{out}<p><a href="/children/{id}/marks.txt">Download the marks as a text file</a></p>')

    @app.get("/children/{id}/marks.txt")
    def marks_file(id: str, request: Request):
        if stop := family(request, id):
            return stop
        c = child_of(request, id)
        lines = ["Brackenfold School", f"Marks of {c['name']}, class {c['class']}", f"Date: {day(date.today())}", ""]
        for s, rows in subjects(id).items():
            lines += [f"{s}: average {grade(average(rows))}"] + [f"  {day(w['on']):<18}{w['kind']:<10}{w['title']:<32}{'-' if w['mark'] is None else w['mark']}" for w in rows] + [""]
        return Response("\n".join(lines), media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="marks-{id}.txt"', "Cache-Control": "no-store"})

    def can_withdraw(a):
        """As long as the days are not over and the teacher has not noted the child as absent."""
        noted = any(a["first"] <= on <= a["last"] and kept.get(a["child"]) == "absent" for on, kept in lab.db["register"].items())
        return bool(a["reason"]) and a["last"] >= date.today() and not noted

    @app.get("/children/{id}/absences")
    def absences(id: str, request: Request):
        if stop := family(request, id):
            return stop
        c, rows = child_of(request, id), []
        for a in absences_of(id):
            when = day(a["first"]) + ("" if a["first"] == a["last"] else f' to {day(a["last"])}')
            file = f'<br><a href="/absences/{a["id"]}/note">Note: {e(a["file"])}</a>' if a["file"] else ""
            do = ""
            if can_withdraw(a):
                do = f'<form method="post" action="/children/{id}/absences/{a["id"]}/withdraw"><button class="quiet">Withdraw<span class="sr"> the report for {when}</span></button></form>'
            if not a["excused"]:
                do = f'<form method="post" action="/children/{id}/absences/{a["id"]}/reason" class="inline"><label class="sr" for="r{a["id"]}">Reason for {when}</label><select id="r{a["id"]}" name="reason">{"".join(f"<option>{r}</option>" for r in REASONS)}</select><button class="quiet">Give this reason</button></form>'
            rows.append([when, length(a), e(a["reason"]) + (f'<br><span class="soft">{e(a["text"])}</span>' if a["text"] else "") + file, "Excused" if a["excused"] else '<b class="err">Not excused</b>', do])
        return page(request, f"Absences of {c['name']}", f'<h1>Absences</h1>{head(id, c, "/absences")}<p><a class="go" href="/children/{id}/absences/new">Report an absence</a></p>' + (table("Absences", ["Days", "Length", "Reason", "State", "Change"], rows) if rows else "<p>There are no absences.</p>"))

    def absence_form(request, id, v=None, errs=None):
        v, errs, c = v or {}, errs or {}, child_of(request, id)
        part = v.get("whole") == "part"
        radio = "".join(f'<label><input type="radio" name="whole" value="{k}"{" checked" if (k == "part") == part else ""}> {t}</label>' for k, t in (("whole", "Whole days"), ("part", "A part of one day")))
        body = (field("first", "First day", v.get("first", ""), errs.get("first"), kind="date", more="required") + f'<fieldset class="f"><legend>How long?</legend>{radio}</fieldset><div id="days">' + field("last", "Last day", v.get("last", ""), errs.get("last"), "The same as the first day when it is only one.", "date") + "</div>"
                + '<div id="hours" class="two">' + field("leaves", "Leaves at", v.get("leaves", ""), errs.get("leaves"), kind="time") + field("back", "Comes back at", v.get("back", ""), errs.get("back"), kind="time") + "</div>"
                + select("reason", "Reason", [(r, r) for r in REASONS], v.get("reason", "")) + field("text", "Message for the teacher (optional)", v.get("text", ""), errs.get("text"), kind="area", more=f'maxlength="{TEXT_MAX}"') + field("note", "Doctor's note (optional)", "", errs.get("note"), "A PDF file or a photo (PNG or JPG) of up to 2 MB.", "file"))
        return page(request, "Report an absence", f'<p><a href="/children/{id}/absences">Absences</a></p><h1>Report an absence of {e(c["name"])}</h1><p>Please report an absence by {DEADLINE} on the first day.</p>{"<p class=err role=alert>The report was not sent. Please look at the marked fields.</p>" if errs else ""}<form method="post" action="/children/{id}/absences/new" enctype="multipart/form-data" class="box" id="absence">{body}<button>Send the report</button></form>')

    @app.get("/children/{id}/absences/new")
    def new_absence(id: str, request: Request):
        return family(request, id) or absence_form(request, id)

    @app.post("/children/{id}/absences/new")
    async def add_absence(id: str, request: Request):
        if stop := family(request, id):
            return stop
        v, form, errs, today = await fields(request), await request.form(), {}, date.today()
        part = v.get("whole") == "part"
        first, last = day_of(v.get("first", "")), day_of(v.get("first", "") if part or not v.get("last") else v["last"])
        if not first:
            errs["first"] = "Enter the first day."
        elif first < today - timedelta(7):
            errs["first"] = "This day is more than 7 days ago. Please call the office."
        elif first > today + timedelta(365):
            errs["first"] = "Enter a day within the next 12 months."
        elif part and first.weekday() > 4:
            errs["first"] = "There is no school on this day."
        if first and not errs:
            if not last or last < first:
                errs["last"] = "The last day cannot be before the first day."
            elif not 0 < school_days(first, min(last, first + timedelta(30))) <= LONGEST:
                errs["last"] = f"A report covers 1 to {LONGEST} school days, Monday to Friday."
            elif any(a["first"] <= last and a["last"] >= first and not a["part"] and a["excused"] for a in absences_of(id)):
                errs["first"] = "There is a report for these days already."
        if part:
            for k in ("leaves", "back"):
                if not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", v.get(k, "")):
                    errs[k] = "Enter a time."
            if not {"leaves", "back"} & set(errs):
                if v["back"] <= v["leaves"]:
                    errs["back"] = "This time has to be later than the other one."
                elif first and any(a["part"] and a["first"] == first and a["part"][0] < v["back"] and v["leaves"] < a["part"][1] for a in absences_of(id)):
                    errs.setdefault("first", "There is a report for this time already.")
        if v.get("reason") not in REASONS:
            v["reason"] = "Other"
        if len(v.get("text", "").replace("\r\n", "\n")) > TEXT_MAX:
            errs["text"] = f"At most {TEXT_MAX} characters."
        note = form.get("note")
        name = getattr(note, "filename", "") or ""
        data = await note.read() if name else b""
        if name:
            if not re.search(r"\.(pdf|png|jpe?g)$", name.lower() if fixed else name):
                errs["note"] = "Choose a PDF, PNG or JPG file."
            elif not 0 < len(data) <= FILE_MAX:
                errs["note"] = "The file is empty or larger than 2 MB."
        if errs:
            return absence_form(request, id, v, errs)
        for a in [a for a in absences_of(id) if not part and not a["excused"] and first <= a["first"] <= last]:
            lab.db["absences"].remove(a)  # the reason has come afterwards
        a = {"id": lab.db["next"], "child": int(id), "first": first, "last": last, "part": (v["leaves"], v["back"]) if part else None, "reason": v["reason"], "text": v.get("text", ""), "file": name or None, "excused": True}
        lab.db["next"] += 1
        lab.db["absences"].append(a)
        if name:
            lab.db["files"][a["id"]] = data
        tell(request, f"Thank you. The absence is reported: {length(a)}.")
        return go(f"/children/{id}/absences")

    @app.post("/children/{id}/absences/{number}/{what}")
    async def change_absence(id: str, number: str, what: str, request: Request):
        if stop := family(request, id):
            return stop
        a = next((a for a in absences_of(id) if str(a["id"]) == number), None)
        if not a or what not in ("withdraw", "reason"):
            return lab.not_found(request)
        if what == "reason" and not a["excused"]:
            reason = (await fields(request)).get("reason")
            if reason in REASONS:
                a.update(reason=reason, excused=True)
                tell(request, "Thank you. The absence is excused.")
        elif what == "withdraw" and can_withdraw(a):
            lab.db["absences"].remove(a)
            tell(request, "The report is withdrawn.")
        return go(f"/children/{id}/absences")

    @app.get("/absences/{number}/note")
    def note_file(number: str, request: Request):
        if stop := need(request, "parent"):
            return stop
        a = next((a for a in lab.db["absences"] if str(a["id"]) == number and a["file"]), None)
        if not a or not child_of(request, str(a["child"])):
            return lab.not_found(request)
        kind = {"pdf": "application/pdf", "png": "image/png"}.get(a["file"].lower().rsplit(".", 1)[-1], "image/jpeg")
        return Response(lab.db["files"][a["id"]], media_type=kind, headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(a["file"]), "Cache-Control": "no-store"})

    # fees

    def bills(request):
        return [i for i in lab.db["invoices"] if lab.db["children"][i["child"]]["parent"] == sess(request).get("user")]

    def lines(i):
        rows = list(i["lines"])
        if i.get("sibling"):
            base = sum(n for t, n in rows if t == "School fee" or not fixed)
            rows.append((f"Sibling discount, {SIBLING}%", -half_up(base * SIBLING, 100)))
        if late(i):
            rows.append((f"Late charge, open for more than {LATE_AFTER} days", LATE))
        return rows

    def late(i):
        last = max((on for on, _ in i["paid"]), default=None)
        return not i.get("parts") and (last or date.today()) > i["due"] + timedelta(LATE_AFTER)

    def total(i):
        return sum(n for _, n in lines(i))

    def left(i):
        return total(i) - sum(n for _, n in i["paid"])

    def parts(i):
        third = total(i) // 3
        return [total(i) - 2 * third, third, third]

    def state(i):
        if not left(i):
            return "Paid"
        if i["paid"]:
            return f"Part {len(i['paid'])} of 3 paid"
        return '<b class="err">Overdue</b>' if date.today() > i["due"] else "Open"

    @app.get("/fees")
    def fees(request: Request):
        if stop := need(request, "parent"):
            return stop
        rows = [[f'<a href="/fees/{i["no"]}">{i["no"]}</a>', e(lab.db["children"][i["child"]]["name"]), e(i["title"]), day(i["due"]), euro(total(i)), euro(left(i)), state(i)] for i in sorted(bills(request), key=lambda i: i["due"], reverse=True)]
        return page(request, "Fees", f'<h1>Fees</h1><p>Open at the moment: <b>{euro(sum(left(i) for i in bills(request)))}</b></p>{table("Invoices", ["Invoice", "Child", "For", "Pay by", "Sum", "Open", "State"], rows)}<p class="soft">Discounts, parts and the late charge are explained in the <a href="/guide#fees">school guide</a>.</p>')

    def bill(request, no):
        return next((i for i in bills(request) if i["no"] == no), None)

    @app.get("/fees/{no}.txt")
    def invoice_file(no: str, request: Request):
        if stop := need(request, "parent"):
            return stop
        i = bill(request, no)
        if not i:
            return lab.not_found(request)
        out = ["Brackenfold School, 4 Mill Lane, Brackenfold", "", f"Invoice {i['no']}", f"For     {lab.db['children'][i['child']]['name']}", f"Pay by  {day(i['due'])}", ""] + [f"{t:<46}{euro(n):>12}" for t, n in lines(i) + [("Sum", total(i))]] + [f"{'Paid on ' + day(on):<46}{euro(-n):>12}" for on, n in i["paid"]] + [f"{'Still open':<46}{euro(left(i)):>12}", ""]
        return Response("\n".join(out), media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="invoice-{no}.txt"', "Cache-Control": "no-store"})

    @app.get("/fees/{no}")
    def invoice(no: str, request: Request):
        if stop := need(request, "parent"):
            return stop
        i = bill(request, no)
        if not i:
            return lab.not_found(request)
        rows = [[e(t), euro(n)] for t, n in lines(i)] + [["<b>Sum</b>", f"<b>{euro(total(i))}</b>"]] + [[f"Paid on {day(on)}", euro(-n)] for on, n in i["paid"]] + [["<b>Still open</b>", f"<b>{euro(left(i))}</b>"]]
        pay = ""
        if left(i):
            p = parts(i)
            if i["paid"]:
                n = len(i["paid"])
                pay = f'<p>You are paying in three parts. The next part: {euro(p[n])}</p><form method="post" action="/fees/{no}/pay"><button name="how" value="part">Pay part {n + 1} of 3</button></form>'
            else:
                pay = f'<form method="post" action="/fees/{no}/pay" class="box"><fieldset class="f"><legend>How would you like to pay?</legend><label><input type="radio" name="how" value="all" checked> At once: {euro(left(i))}</label><label><input type="radio" name="how" value="part"> In three parts: {euro(p[0])} now, then {euro(p[1])} and {euro(p[2])}</label></fieldset><button>Pay</button></form>'
            pay = f'<h2>Payment</h2>{pay}<p class="soft">Payments run in sandbox mode. No card is needed and no money is taken.</p>'
        return page(request, f"Invoice {no}", f'<p><a href="/fees">All invoices</a></p><h1>Invoice {no}</h1><p>{e(i["title"])}, for {e(lab.db["children"][i["child"]]["name"])}. Pay by {day(i["due"])}.</p>{table("Invoice " + no, ["Item", "Amount"], rows)}{pay}<p><a href="/fees/{no}.txt">Download the invoice</a></p>')

    @app.post("/fees/{no}/pay")
    async def pay(no: str, request: Request):
        if stop := need(request, "parent"):
            return stop
        i, how = bill(request, no), (await fields(request)).get("how")
        if not i:
            return lab.not_found(request)
        if left(i) and how in ("all", "part"):
            if i["paid"] or how == "part":
                sum_ = parts(i)[len(i["paid"])]
                i["parts"] = True if not late(i) else i.get("parts", False)
            else:
                sum_ = left(i)
            i["paid"].append((date.today(), sum_))
            tell(request, f"Thank you. We have received {euro(sum_)}.")
        return go(f"/fees/{no}")

    # messages

    def name_of(key):
        return TEACHERS[key][0] if key in TEACHERS else lab.db["users"][key]["name"]

    def delivered(row):
        return row.get("due", row["at"]) <= datetime.now()

    def visible(request, t):
        """The messages of a thread that this person can read."""
        key = sess(request)["user"]
        if key in TEACHERS:
            return [r for r in t["rows"] if r["by"] in TEACHERS or delivered(r)] if t["teacher"] == key else []
        classes = {c["class"] for c in lab.db["children"].values() if c["parent"] == key}
        return t["rows"] if t["parent"] == key or t["group"] in classes else []

    def inbox(request):
        rows = [(t, visible(request, t)) for t in lab.db["threads"]]
        return sorted(((t, r) for t, r in rows if r), key=lambda x: x[1][-1]["at"], reverse=True)

    def whom(request, t):
        return f"Parents of {t['group']}" if t["group"] else f"{name_of(t['parent'])} and {name_of(t['teacher'])}"

    @app.get("/messages")
    def messages(request: Request):
        if stop := need(request, "parent", "teacher"):
            return stop
        q = request.query_params.get("q", "").strip()[:60]
        n = request.query_params.get("page", "1")
        rows = inbox(request)
        if not fixed and q:
            rows = rows[:PER_PAGE]
        rows = [(t, r) for t, r in rows if q.lower() in " ".join([t["subject"]] + [x["text"] for x in r] + [name_of(x["by"]) for x in r]).lower()]
        pages = max(1, -(-len(rows) // PER_PAGE))
        n = min(max(1, int(n)), pages) if re.fullmatch(r"[0-9]{1,4}", n) else 1
        items = "".join(f'<li><a href="/messages/{t["id"]}">{e(t["subject"])}</a><span class="soft">{e(name_of(r[-1]["by"]))}, {day(r[-1]["at"])} · {e(whom(request, t))}</span></li>' for t, r in rows[(n - 1) * PER_PAGE:n * PER_PAGE])
        turn = lambda k: f'{"/messages"}?{e(urlencode({**({"q": q} if q else {}), "page": k}))}'  # noqa: E731
        pager = f'<nav class="pager" aria-label="Pages">{f"""<a href="{turn(n - 1)}">Newer</a>""" if n > 1 else ""}<span>Page {n} of {pages}</span>{f"""<a href="{turn(n + 1)}">Older</a>""" if n < pages else ""}</nav>' if pages > 1 else ""
        found = f'<p role="status">{len(rows)} message{"" if len(rows) == 1 else "s"}{f" with “{e(q)}”" if q else ""}</p>'
        new = '<a class="go" href="/messages/new">Write a message</a>'
        return page(request, "Messages", f'<h1>Messages</h1><p>{new}</p><form class="tools" role="search"><div class="f"><label for="q">Search all messages</label><input id="q" name="q" type="search" value="{e(q)}"></div><button class="quiet">Search</button></form>{found}{f"<ul class=post>{items}</ul>" if items else "<p>Try another word, or <a href=/messages>see all messages</a>.</p>"}{pager}')

    def message_form(request, v=None, errs=None):
        v, errs, key = v or {}, errs or {}, sess(request)["user"]
        if key in TEACHERS:
            pick = select("to", "To", [("6B", "Parents of 6B")] + [(k, f"{name_of(c['parent'])} (about {c['name']})") for k, c in lab.db["children"].items() if c["parent"] in lab.db["users"] and key in CLASSES[c["class"]] and c["class"] == "6B"], v.get("to", ""), errs.get("to"))
        else:
            pick = select("to", "To", [(f"{k}-{t}", f"{TEACHERS[t][0]}, {TEACHERS[t][1]} (about {c['name']})") for k, c in lab.db["children"].items() if c["parent"] == key for t in CLASSES[c["class"]]], v.get("to", ""), errs.get("to"))
        return page(request, "Write a message", f'<p><a href="/messages">Messages</a></p><h1>Write a message</h1><form method="post" action="/messages/new" class="box">{pick}' + field("subject", "Subject", v.get("subject", ""), errs.get("subject"), more='maxlength="80"') + field("text", "Message", v.get("text", ""), errs.get("text"), f"Up to {TEXT_MAX} characters.", "area", f'maxlength="{TEXT_MAX}"') + "<button>Send</button></form>")

    @app.get("/messages/new")
    def new_message(request: Request):
        return need(request, "parent", "teacher") or message_form(request)

    def note(key, text):
        now = datetime.now()
        return {"by": key, "at": now, "text": text, **({} if key in TEACHERS else {"due": delivery(now)})}

    def sent(request, row):
        tell(request, "Your message was sent." if delivered(row) else f"Your message is saved. It will be delivered on {day(row['due'])} at 7:30.")

    @app.post("/messages/new")
    async def send_message(request: Request):
        if stop := need(request, "parent", "teacher"):
            return stop
        v, key, errs = await fields(request), sess(request)["user"], {}
        to = v.get("to", "")
        group = child = teacher = None
        if key in TEACHERS:
            group, teacher = ("6B" if to == "6B" else None), key
            child = int(to) if re.fullmatch(r"[0-9]{1,4}", to) else None
            good = group or (child in lab.db["children"] and lab.db["children"][child]["class"] == "6B" and lab.db["children"][child]["parent"] in lab.db["users"])
        else:
            number, _, teacher = to.partition("-")
            kid = child_of(request, number)
            good, child = kid and teacher in CLASSES[kid["class"]], int(number) if kid else None
        if not good:
            errs["to"] = "Choose who should receive the message."
        if not 2 <= len(v.get("subject", "")) <= 80:
            errs["subject"] = "Enter a subject of 2 to 80 characters."
        if not v.get("text") or len(v["text"].replace("\r\n", "\n")) > TEXT_MAX:
            errs["text"] = f"Enter a message of up to {TEXT_MAX} characters."
        if errs:
            return message_form(request, v, errs)
        t = {"id": lab.db["next"], "subject": v["subject"], "group": group, "child": child, "parent": None if group else lab.db["children"][child]["parent"], "teacher": teacher, "rows": [note(key, v["text"])]}
        lab.db["next"] += 1
        lab.db["threads"].append(t)
        sent(request, t["rows"][0])
        return go(f"/messages/{t['id']}")

    def thread_of(request, id):
        return next(((t, r) for t, r in inbox(request) if str(t["id"]) == id), (None, None))

    @app.get("/messages/{id}")
    def one_message(id: str, request: Request):
        if stop := need(request, "parent", "teacher"):
            return stop
        t, rows = thread_of(request, id)
        if not t:
            return lab.not_found(request)
        to = e(whom(request, t))
        if t["group"] and not fixed:
            to = ", ".join(sorted({f'{c["parent"]}@{"brackenfold" if c["parent"] in lab.db["users"] else c["name"].split()[1].lower()}.example' for c in lab.db["children"].values() if c["class"] == t["group"]}))
        out = "".join(f'<li><p><b>{e(name_of(r["by"]))}</b> <span class="soft">{day(r["at"])}, {r["at"]:%H:%M}{"" if r["by"] in TEACHERS or delivered(r) else f", will be delivered on {day(r["due"])} at 7:30"}</span></p><p class="text" dir="auto">{e(r["text"])}</p></li>' for r in rows)
        about = f'<p class="soft">About {e(lab.db["children"][t["child"]]["name"])}</p>' if t["child"] else ""
        reply = '<p class="soft">This message went to a whole class. To answer, <a href="/messages/new">write to the teacher</a>.</p>' if t["group"] else f'<form method="post" action="/messages/{id}" class="box">' + field("text", "Your answer", kind="area", more=f'maxlength="{TEXT_MAX}" required') + "<button>Send</button></form>"
        return page(request, t["subject"], f'<p><a href="/messages">Messages</a></p><h1>{e(t["subject"])}</h1><p>To: {to}</p>{about}<ol class="talk">{out}</ol>{"" if t["group"] and me(request)["role"] == "teacher" else reply}')

    @app.post("/messages/{id}")
    async def answer(id: str, request: Request):
        if stop := need(request, "parent", "teacher"):
            return stop
        (t, _), text = thread_of(request, id), (await fields(request)).get("text", "")
        if not t or t["group"]:
            return lab.not_found(request)
        if not text or len(text.replace("\r\n", "\n")) > TEXT_MAX:
            tell(request, f"The answer was not sent. Enter a text of up to {TEXT_MAX} characters.")
        else:
            t["rows"].append(note(sess(request)["user"], text))
            sent(request, t["rows"][-1])
        return go(f"/messages/{id}")

    # meetings

    def times():
        for n in range(18):
            at = f"{16 + n // 6}:{n % 6}0"
            if at not in ("17:20", "17:30"):
                yield at

    def own_meetings(request):
        return sorted((m for m in lab.db["meetings"] if lab.db["children"][m["child"]]["parent"] == sess(request).get("user")), key=lambda m: m["at"])

    @app.get("/meetings")
    def meetings(request: Request):
        if stop := need(request, "parent"):
            return stop
        rows = [[m["at"], e(TEACHERS[m["teacher"]][0]), e(lab.db["children"][m["child"]]["name"]), f'<form method="post" action="/meetings/{m["id"]}/cancel"><button class="quiet">Cancel<span class="sr"> the meeting at {m["at"]}</span></button></form>'] for m in own_meetings(request)]
        cards = "".join(f'<section class="card"><h3>{e(c["name"])}</h3><ul>{"".join(f"""<li><a href="/meetings/{k}/{t}">{e(TEACHERS[t][0])}, {TEACHERS[t][1]}</a></li>""" for t in CLASSES[c["class"]])}</ul></section>' for k, c in lab.db["children"].items() if c["parent"] == sess(request)["user"])
        return page(request, "Meetings", f'<h1>Parents\' evening</h1><p class="lead">{day(lab.db["evening"])}, 16:00 to 19:00, main building</p><h2>Your meetings</h2>{table("Your meetings", ["Time", "Teacher", "Child", "Change"], rows) if rows else "<p>You have no meetings yet.</p>"}<h2>Book a meeting</h2><div class="cards">{cards}</div>')

    def may_meet(request, id, teacher):
        c = child_of(request, id)
        return c if c and teacher in CLASSES[c["class"]] else None

    @app.get("/meetings/{id}/{teacher}")
    def slots(id: str, teacher: str, request: Request):
        if stop := need(request, "parent"):
            return stop
        c = may_meet(request, id, teacher)
        if not c:
            return lab.not_found(request)
        busy = {m["at"] for m in own_meetings(request)}
        had = next((m for m in own_meetings(request) if m["teacher"] == teacher and m["child"] == int(id)), None)
        items = ""
        for at in times():
            if at in busy:
                items += f'<li class="off"><b>{at}</b> {"Your meeting" if had and had["at"] == at else "You have another meeting"}</li>'
            elif had or (teacher, at) in lab.db["taken"]:
                items += f'<li class="off"><b>{at}</b> {"Taken" if (teacher, at) in lab.db["taken"] else "Free"}</li>'
            else:
                items += f'<li><form method="post" action="/meetings/{id}/{teacher}"><button name="at" value="{at}"><b>{at}</b> Book</button></form></li>'
        note = f'<p class="warn">You have a meeting with this teacher about {e(c["name"])} at {had["at"]}. To choose another time, <a href="/meetings">cancel it</a> first.</p>' if had else ""
        return page(request, f"Meeting with {TEACHERS[teacher][0]}", f'<p><a href="/meetings">Meetings</a></p><h1>{e(TEACHERS[teacher][0])}</h1><p>{TEACHERS[teacher][1]}, about {e(c["name"])}. {day(lab.db["evening"])}. There is a break from 17:20 to 17:40.</p>{note}<ul class="slots">{items}</ul>')

    @app.post("/meetings/{id}/{teacher}")
    async def book(id: str, teacher: str, request: Request):
        if stop := need(request, "parent"):
            return stop
        if teacher == "cancel":
            m = next((m for m in own_meetings(request) if str(m["id"]) == id), None)
            if not m:
                return lab.not_found(request)
            lab.db["meetings"].remove(m)
            if fixed:
                lab.db["taken"].discard((m["teacher"], m["at"]))
            tell(request, f"The meeting at {m['at']} is cancelled. Other families can have the time.")
            return go("/meetings")
        at = (await fields(request)).get("at")
        if not may_meet(request, id, teacher):
            return lab.not_found(request)
        mine = own_meetings(request)
        if at not in times() or (teacher, at) in lab.db["taken"] or any(m["at"] == at or (m["teacher"] == teacher and m["child"] == int(id)) for m in mine):
            tell(request, "This time is not free any more. Please choose another one.")
            return go(f"/meetings/{id}/{teacher}")
        lab.db["meetings"].append({"id": lab.db["next"], "teacher": teacher, "child": int(id), "at": at})
        lab.db["next"] += 1
        lab.db["taken"].add((teacher, at))
        tell(request, f"You have a meeting with {TEACHERS[teacher][0]} at {at}.")
        return go("/meetings")

    # the class teacher

    def pupils():
        return sorted(((k, c) for k, c in lab.db["children"].items() if c["class"] == "6B"), key=lambda x: x[1]["name"].split()[1])

    def absence_on(k, on):
        return next((a for a in lab.db["absences"] if a["child"] == k and a["first"] <= on <= a["last"] and not a["part"]), None)

    @app.get("/class")
    def register(request: Request):
        if stop := need(request, "teacher"):
            return stop
        on, rows = schoolday(date.today()), ""
        kept = lab.db["register"].get(on)
        for k, c in pupils():
            a = absence_on(k, on)
            now = kept[k] if kept else "absent" if a else "present"
            told = "" if not a else f"Reported by the parents: {e(a['reason'])}" if a["excused"] else "Absent, not excused"
            boxes = "".join(f'<label><input type="radio" name="p{k}" value="{s}"{" checked" if s == now else ""}> {s.capitalize()}</label>' for s in ("present", "late", "absent"))
            rows += f'<fieldset class="pupil"><legend>{e(c["name"])}</legend>{boxes}<span class="soft">{told}</span></fieldset>'
        return page(request, "Register", f'<h1>Register of 6B</h1><p class="lead">{day(on)}{"" if on == date.today() else ", the last school day"}</p><p>{"The register is saved. You can still change it." if kept else "The register is not saved yet."}</p><form method="post" action="/class">{rows}<button>Save the register</button></form>')

    @app.post("/class")
    async def keep_register(request: Request):
        if stop := need(request, "teacher"):
            return stop
        v, on = await fields(request), schoolday(date.today())
        kept = {k: v.get(f"p{k}") if v.get(f"p{k}") in ("present", "late", "absent") else "present" for k, _ in pupils()}
        lab.db["register"][on] = kept
        for k, s in kept.items():
            a = absence_on(k, on)
            if s == "absent" and not a:
                lab.db["absences"].append({"id": lab.db["next"], "child": k, "first": on, "last": on, "part": None, "reason": "", "text": "", "file": None, "excused": False})
                lab.db["next"] += 1
            elif s == "absent" and not fixed:
                a["excused"] = False
            elif s != "absent" and a and not a["reason"]:
                lab.db["absences"].remove(a)
        tell(request, f"The register is saved: {sum(s != 'absent' for s in kept.values())} here, {sum(s == 'absent' for s in kept.values())} absent.")
        return go("/class")

    @app.get("/class/marks")
    def work(request: Request):
        if stop := need(request, "teacher"):
            return stop
        mine = sorted(((k, w) for k, w in lab.db["work"].items() if w["subject"] == "Mathematics"), key=lambda x: (x[1]["on"], x[0]), reverse=True)
        rows = [[day(w["on"]), w["kind"], f'<a href="/class/marks/{k}">{e(w["title"])}</a>', f'{sum(m is not None for m in w["marks"].values())} of {len(w["marks"])}'] for k, w in mine]
        return page(request, "Marks", f'<h1>Marks of 6B in Mathematics</h1>{table("Tests and homework", ["Date", "Kind", "Title", "Marked"], rows)}')

    def work_form(request, id, w, v=None, errs=None):
        v, errs = v or {}, errs or {}
        rows = "".join(field(f"m{k}", e(c["name"]), v.get(f"m{k}", "" if w["marks"][k] is None else w["marks"][k]), errs.get(k), more='inputmode="numeric" maxlength="3"') for k, c in pupils())
        return page(request, w["title"], f'<p><a href="/class/marks">All marks</a></p><h1>{e(w["title"])}</h1><p>{w["kind"]}, {day(w["on"])}. Marks go from 0 to 100. Leave a field empty when there is no mark yet.</p>{"<p class=err role=alert>The marks were not saved. Please look at the marked fields.</p>" if errs else ""}<form method="post" action="/class/marks/{id}" class="box marks">{rows}<button>Save the marks</button></form>')

    def work_of(id):
        w = lab.db["work"].get(int(id)) if re.fullmatch(r"[0-9]{1,4}", id) else None
        return w if w and w["subject"] == "Mathematics" else None

    @app.get("/class/marks/{id}")
    def one_work(id: str, request: Request):
        if stop := need(request, "teacher"):
            return stop
        w = work_of(id)
        return work_form(request, id, w) if w else lab.not_found(request)

    @app.post("/class/marks/{id}")
    async def save_work(id: str, request: Request):
        if stop := need(request, "teacher"):
            return stop
        w, v, errs, new = work_of(id), await fields(request), {}, {}
        if not w:
            return lab.not_found(request)
        for k, _ in pupils():
            x = v.get(f"m{k}", "")
            if x and not (re.fullmatch(r"[0-9]{1,3}", x) and int(x) <= 100):
                errs[k] = "Enter a whole number from 0 to 100."
            else:
                new[k] = int(x) if x else None
                if not fixed:
                    new[k] = new[k] or None
        if errs:
            return work_form(request, id, w, v, errs)
        w["marks"] = new
        tell(request, "The marks are saved.")
        return go(f"/class/marks/{id}")

    return app
