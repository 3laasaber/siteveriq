"""Quillhaven Library: a public library with a catalogue, loans, reservations and a desk for the staff."""

import csv
import io
import re
from datetime import date, datetime, timedelta
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess, valid_email

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="3" fill="#4a1f3d"/><path d="M7 8h7a3 3 0 0 1 2 1 3 3 0 0 1 2-1h7v16h-7a3 3 0 0 0-2 1 3 3 0 0 0-2-1H7z" fill="#f3e3c3"/><path d="M16 9v16" stroke="#4a1f3d" stroke-width="1.5"/></svg>'
BRANCHES = {"central": "Central Library", "riverside": "Riverside Branch", "hilltop": "Hilltop Branch"}
FORMATS = {"Book": 21, "Audiobook": 21, "Film": 7}
SUBJECTS = ("Novels", "Children", "Nature", "History", "Science", "Crafts")
RATE, CAP, LOANS, HOLDS, RENEWALS, KEEP, PER_PAGE = 20, 500, 6, 5, 2, 5, 8
# title, author, year, format, subject, copies to borrow, copies in the reading room, branch, text
TITLES = [
    ("The Lighthouse Accounts", "Ines Marchetti", 2019, "Book", "Novels", 2, 0, "central", "A bookkeeper inherits a lighthouse and finds that its ledger still balances, a hundred years on."),
    ("Salt Roads", "Corwin Adeyemi", 2016, "Book", "History", 1, 1, "central", "How salt was carried inland, who grew rich on the way and what is left of the old tracks."),
    ("A Field Guide to Quiet Birds", "Hanne Lindqvist", 2021, "Book", "Nature", 3, 1, "riverside", "Eighty birds that are easily missed, with drawings and the places where they like to sit."),
    ("Moss and Stone", "Hanne Lindqvist", 2014, "Book", "Nature", 1, 0, "hilltop", "A year of walks on one hill, told by its mosses."),
    ("The Paper Boat Club", "Tomasz Bielak", 2022, "Book", "Children", 3, 0, "riverside", "Four friends, one river and a race that nobody planned."),
    ("Grandmother's Umbrella", "Yumi Castellane", 2018, "Book", "Children", 2, 0, "central", "On rainy days the umbrella tells stories. On sunny days it listens."),
    ("Bread Without Hurry", "Odalys Prewitt", 2020, "Book", "Crafts", 2, 0, "central", "Thirty loaves for people with more patience than equipment."),
    ("Mending Day", "Odalys Prewitt", 2023, "Book", "Crafts", 1, 0, "hilltop", "Patches, darns and small repairs that are meant to be seen."),
    ("Counting the Tides", "Rafael Stensgaard", 2017, "Book", "Science", 2, 1, "central", "Why the sea comes back at a different time each day, and who first wrote it down."),
    ("The Clock Under the Hill", "Ines Marchetti", 2023, "Book", "Novels", 2, 0, "central", "A watchmaker is asked to repair a clock that no one can find."),
    ("Small Machines", "Priscilla Voight", 2015, "Book", "Science", 1, 0, "riverside", "Levers, springs and screws, explained with things from the kitchen drawer."),
    ("Harvest of Lanterns", "Corwin Adeyemi", 2021, "Book", "Novels", 1, 0, "central", "Two families, one orchard and a festival that is older than the village."),
    ("The Ferry Timetable", "Marguerite Oyelaran", 2012, "Book", "Novels", 1, 0, "hilltop", "Everybody on the ferry has a reason to be late."),
    ("Voices from the Mill", "Bartholomew Quist", 2009, "Book", "History", 1, 1, "central", "Letters and pay slips of the people who worked in the Quillhaven mill."),
    ("Night Sky for Beginners", "Rafael Stensgaard", 2024, "Book", "Science", 3, 0, "central", "Find your way from star to star without a telescope."),
    ("The Kite Maker's Handbook", "Yumi Castellane", 2011, "Book", "Crafts", 1, 0, "riverside", "Twelve kites, from a paper diamond to a box kite for windy hills."),
    ("Otters at Number Nine", "Tomasz Bielak", 2024, "Book", "Children", 2, 0, "central", "The new neighbours are wet, loud and very polite."),
    ("A Short History of Maps", "Marguerite Oyelaran", 2018, "Book", "History", 1, 0, "riverside", "Fifteen maps that were wrong in interesting ways."),
    ("The Lighthouse Accounts (read by the author)", "Ines Marchetti", 2020, "Audiobook", "Novels", 1, 0, "central", "The novel on eight discs, with a talk about the real lighthouse."),
    ("Forest at Four in the Morning", "Hanne Lindqvist", 2019, "Audiobook", "Nature", 1, 0, "hilltop", "Four hours of birdsong, recorded in one valley."),
    ("River Without a Name", "Dagny Falk", 2016, "Film", "Nature", 1, 0, "central", "A film that follows a small river from its spring to the harbour."),
    ("The Last Tram Home", "Dagny Falk", 2020, "Film", "Novels", 2, 0, "central", "A driver and one passenger, one night, twelve stops."),
    ("Workshop: Joints and Glue", "Priscilla Voight", 2013, "Film", "Crafts", 1, 0, "riverside", "Seven wood joints shown slowly and from close by."),
    ("Atlas of the Quill Valley", "Bartholomew Quist", 1987, "Book", "History", 0, 2, "central", "The large survey of the valley. It is kept in the reading room."),
    ("Snow for Breakfast", "Yumi Castellane", 2016, "Book", "Children", 2, 0, "hilltop", "What to do when the mountain comes to visit."),
    ("The Patient Gardener", "Odalys Prewitt", 2017, "Book", "Nature", 1, 0, "riverside", "Slow plants for people who are often away."),
]
# title id, member, days ago borrowed, days ago returned or None, renewals
LOAN_ROWS = [
    (1, "petra", 12, None, 0), (4, "petra", 15, None, 0), (21, "petra", 14, None, 0), (13, "petra", 45, None, 2), (12, "silas", 82, None, 0), (17, "silas", 6, None, 1), (1, "nell", 16, None, 0), (8, "tobin", 9, None, 0), (19, "nell", 5, None, 0),
    (14, "farrah", 18, None, 0), (7, "tobin", 4, None, 0), (3, "farrah", 11, None, 0), (22, "farrah", 3, None, 0), (15, "nell", 8, None, 0), (20, "farrah", 13, None, 0),
    (5, "petra", 60, 44, 0), (9, "petra", 75, 58, 0), (10, "petra", 96, 77, 0), (2, "petra", 120, 95, 0), (16, "petra", 134, 118, 0), (18, "petra", 150, 131, 0), (6, "petra", 171, 155, 0), (22, "petra", 185, 180, 0),
    (24 - 1, "petra", 203, 198, 0), (11, "petra", 220, 204, 0), (25, "petra", 247, 230, 0), (26, "petra", 262, 249, 0), (3, "petra", 290, 271, 0), (7, "petra", 330, 312, 0), (15, "silas", 70, 52, 0), (22, "silas", 40, 34, 0), (3, "silas", 105, 88, 0),
]
HOLD_ROWS = [(4, "nell", "hilltop", 6), (4, "farrah", "central", 3), (13, "silas", "riverside", 2), (8, "silas", "central", 5), (19, "petra", "central", 2)]
MEMBERS = {"petra": ("Petra Holm", "petra@quillhaven.example", "Q-10472"), "silas": ("Silas Okoro", "silas@quillhaven.example", "Q-10518"), "nell": ("Nell Ashby", "nell@ashby.example", "Q-10233"),
           "tobin": ("Tobin Reyes", "tobin@reyes.example", "Q-10391"), "farrah": ("Farrah Lunde", "farrah@lunde.example", "Q-10604")}


def day(d):
    return f"{d:%a} {d.day} {d:%b %Y}"


def money(cents):
    return f"€{cents / 100:.2f}"


def due_date(out, kind):
    """The last day of a loan; the library is closed on Sundays, so that a loan never ends on one."""
    due = out + timedelta(FORMATS[kind])
    return due + timedelta(1) if due.weekday() == 6 else due


def open_days(after, until):
    return sum((after + timedelta(n)).weekday() != 6 for n in range(1, (until - after).days + 1))


def isbn(n):
    """A 13-digit number with a correct check digit."""
    head = f"9790{n * 7919 % 10**8:08d}"
    return head + str(-sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(head)) % 10)


def isbn_ok(text):
    return bool(re.fullmatch(r"\d{13}", text, re.A)) and sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(text)) % 10 == 0


def whole(text, high=10**6):
    return int(text) if re.fullmatch(r"\d{1,7}", text or "", re.A) and int(text) <= high else None


def seed():
    today = date.today()
    titles = [dict(zip(("title", "author", "year", "format", "subject", "copies", "room", "branch", "text"), row), id=n, isbn=isbn(n)) for n, row in enumerate(TITLES, 1)]
    loans = []
    for n, (title, member, out, back, renewals) in enumerate(LOAN_ROWS, 1):
        start = today - timedelta(out)
        due = due_date(start, titles[title - 1]["format"])
        for _ in range(renewals):  # renewed shortly before it was due
            due = max(due, due_date(min(due - timedelta(1), today), titles[title - 1]["format"]))
        loans.append({"id": n, "title": title, "member": member, "out": start, "due": due, "renewals": renewals, "back": back and today - timedelta(back)})
    holds = [{"id": n, "title": t, "member": m, "branch": b, "on": today - timedelta(d), "until": None} for n, (t, m, b, d) in enumerate(HOLD_ROWS, 1)]
    holds.append({"id": 6, "title": 2, "member": "silas", "branch": "riverside", "on": today - timedelta(8), "until": today + timedelta(3)})
    holds.append({"id": 7, "title": 2, "member": "tobin", "branch": "central", "on": today - timedelta(7), "until": None})
    users = {k: {"name": n, "email": m, "card": c, "role": "member"} for k, (n, m, c) in MEMBERS.items()}
    users["petra"]["password"], users["silas"]["password"] = "Bookmark-2026!", "Inkwell-2026!"
    users["ivy"] = {"name": "Ivy Marsh", "email": "ivy@quillhaven.example", "password": "Trolley-2026!", "role": "staff", "card": ""}
    return {"titles": titles, "loans": loans, "holds": holds, "users": users, "next_hold": 8, "asked": 0}


def box(name, label, value="", err=None, tip="", kind="text", more=""):
    ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-err" if err else "") if x)
    return (f'<div class="field"><label for="{name}">{label}</label>' + (f'<p class="tip" id="{name}-tip">{tip}</p>' if tip else "")
            + f'<input id="{name}" name="{name}" type="{kind}" value="{e(value)}"' + (f' aria-describedby="{ids}"' if ids else "") + (' aria-invalid="true"' if err else "") + f" {more}>"
            + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>")


def pick(name, label, options, value=""):
    return f'<div class="field"><label for="{name}">{label}</label><select id="{name}" name="{name}">' + "".join(f'<option value="{e(k)}"{" selected" if k == value else ""}>{e(t)}</option>' for k, t in options) + "</select></div>"


def create_app(fixed: bool = False):
    lab = Lab("library", fixed, "quill_card", seed, ICON)
    app = lab.app
    css, js = lab.asset("library.css", "library.css"), lab.asset("library.js", "library.js")

    def me(request):
        return lab.db["users"].get(sess(request).get("user"))

    def page(request, title, body, status=200):
        user, here = me(request), request.url.path
        links = [("/catalogue", "Catalogue"), ("/list", "My list"), ("/hours", "Opening hours"), ("/rules", "Borrowing rules"), ("/suggest", "Suggest a title")]
        if user:
            links += [("/desk", "Library desk"), ("/desk/reservations", "Reservations"), ("/desk/members", "Members")] if user["role"] == "staff" else [("/card", "My card"), ("/history", "My history")]
        nav = "".join(f'<li><a href="{u}"{" aria-current=page" if u == here else ""}>{t}</a></li>' for u, t in links)
        who = f'<p>{e(user["name"])}{"<br>Card " + user["card"] if user["card"] else "<br>Library staff"}</p><form method="post" action="/signout"><button class="ghost">Sign out</button></form>' if user else f'<p><a class="button" href="/signin">Sign in</a></p>'
        told = sess(request).pop("told", None)
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} · Quillhaven Library</title>
<meta name="description" content="{e(title)}: the public library of Quillhaven, with three branches."><link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><div class="shell"><header><a class="brand" href="/"><span>Quillhaven</span> Library</a><nav aria-label="Main"><ul>{nav}</ul></nav><div class="who">{who}</div></header>
<main id="main" tabindex="-1">{f'<p class="told" role="status">{e(told)}</p>' if told else ""}{body}</main></div>
<footer><ul><li><a href="/welcome/ar" lang="ar" hreflang="ar">أهلًا بكم في المكتبة</a></li><li><a href="/privacy">Privacy</a></li></ul><p>Quillhaven Library, 1 Mill Square, Quillhaven. Telephone 0555 013 400.</p></footer></body></html>''', status, headers={"Cache-Control": "no-store"})

    lab.not_found = lambda request: page(request, "Page not found", '<h1>Page not found</h1><p>There is no page at this address.</p><p><a href="/catalogue">Go to the catalogue</a></p>', 404)
    lab.crash_page = lambda request, error: page(request, "Something went wrong", "<h1>Something went wrong</h1><p>Please try again in a moment, or call the library desk.</p>", 500)

    def need(request, role):
        user = me(request)
        if not user:
            return go("/signin?next=" + quote(request.url.path))
        if user["role"] != role:
            return page(request, "No access", f'<h1>No access</h1><p>This page is for {"library staff" if role == "staff" else "members"}.</p>', 403)

    def tell(request, text):
        sess(request)["told"] = text

    def title_of(id):
        return next((t for t in lab.db["titles"] if str(t["id"]) == str(id)), None)

    def active(title=None, member=None):
        return [x for x in lab.db["loans"] if not x["back"] and title in (None, x["title"]) and member in (None, x["member"])]

    def holds(title, ready):
        return [h for h in lab.db["holds"] if h["title"] == title and bool(h["until"]) == ready]

    def on_shelf(t):
        return t["copies"] - len(active(t["id"])) - len(holds(t["id"], True))

    def charge(x):
        cents = open_days(x["due"], x["back"] or date.today()) * RATE if (x["back"] or date.today()) > x["due"] else 0
        return min(cents, CAP) if fixed else cents

    def state(t):
        if not t["copies"]:
            return '<span class="mark">Reading room only</span>'
        n = on_shelf(t)
        return f'<span class="mark yes">{n} on the shelf</span>' if n else '<span class="mark no">All copies out</span>'

    def cover(t, size=""):
        return f'<img class="cover {size}" src="/covers/{t["id"]}.svg" alt="" width="90" height="126">'

    def card(t, level=2):
        return f'<li class="book">{cover(t)}<div><h{level}><a href="/titles/{t["id"]}">{e(t["title"])}</a></h{level}><p>{e(t["author"])}, {t["year"]}</p><p class="tip">{t["format"]}, {t["subject"]}</p><p>{state(t)}</p></div></li>'

    @app.get("/covers/{id}.svg")
    def cover_file(id: str, request: Request):
        t = title_of(id)
        if not t:
            return lab.not_found(request)
        a, b = ("#4a1f3d", "#d9a441") if t["id"] % 4 == 0 else ("#22485a", "#e8c9a0") if t["id"] % 4 == 1 else ("#6b2e1f", "#efd9b4") if t["id"] % 4 == 2 else ("#33503a", "#e9d8a6")
        n = t["id"]
        shape = f'<circle cx="{25 + n * 7 % 40}" cy="{40 + n * 11 % 50}" r="{14 + n % 9}" fill="{b}"/><path d="M0 {96 + n % 9}h90v6H0z" fill="{b}"/>' if n % 2 else f'<path d="M{10 + n % 12} 90L45 {24 + n % 17}l{28 + n % 8} 66z" fill="{b}"/><path d="M12 12h66v5H12z" fill="{b}"/>'
        return Response(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 90 126"><rect width="90" height="126" fill="{a}"/>{shape}</svg>', media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/")
    def home(request: Request):
        new = sorted(lab.db["titles"], key=lambda t: -t["year"])[:4]
        shelf = [t for t in lab.db["titles"] if on_shelf(t) > 0]
        at = datetime.now().minute // 2
        trolley = [shelf[(at * 3 + k * 5) % len(shelf)] for k in range(3)]
        return page(request, "Home", f'''<h1>Read something new this week</h1><form action="/catalogue" role="search" class="find">{box("q", "Search the catalogue", kind="search")}<button>Search</button></form>
<h2>New in the library</h2><ul class="books">{"".join(card(t, 3) for t in new)}</ul>
<h2>On the returns trolley</h2><p class="tip">Three titles from the trolley beside the door. The choice changes every two minutes.</p><ul class="plain">{"".join(f'<li><a href="/titles/{t["id"]}">{e(t["title"])}</a>, {e(t["author"])}</li>' for t in trolley)}</ul>
<h2>Today</h2><p>{"The library is closed on Sundays." if date.today().weekday() == 6 else "All three branches are open today."} <a href="/hours">See the opening hours</a></p>''')

    @app.get("/catalogue")
    def catalogue(request: Request):
        q = {k: request.query_params.get(k, "").strip()[:80] for k in ("q", "subject", "format", "shelf", "sort")}
        found = lab.db["titles"]
        words = q["q"].lower()
        if words and fixed:
            found = [t for t in found if all(w in f'{t["title"]} {t["author"]}'.lower() for w in words.replace(",", " ").split())]
        elif words:
            found = [t for t in found if words in t["title"].lower() or words in "{1}, {0}".format(*t["author"].lower().split(" ", 1))]
        if q["subject"] in SUBJECTS:
            found = [t for t in found if t["subject"] == q["subject"]]
        if q["format"] in FORMATS:
            found = [t for t in found if t["format"] == q["format"]]
        if q["shelf"]:
            found = [t for t in found if on_shelf(t) > 0]
        found = sorted(found, key=(lambda t: (-t["year"], t["title"])) if q["sort"] == "new" else (lambda t: re.sub(r"^(the|a) ", "", t["title"].lower())))
        pages = max(1, -(-len(found) // PER_PAGE))
        n = min(max(whole(request.query_params.get("page", "1")) or 1, 1), pages)
        link = lambda to: e("/catalogue?" + urlencode({**{k: v for k, v in q.items() if v}, "page": to}))  # noqa: E731
        pager = "" if pages == 1 else '<nav class="pager" aria-label="Pages of the catalogue">' + (f'<a href="{link(n - 1)}">Previous</a>' if n > 1 else "") + f"<span>Page {n} of {pages}</span>" + (f'<a href="{link(n + 1)}">Next</a>' if n < pages else "") + "</nav>"
        return page(request, "Catalogue", f'''<h1>Catalogue</h1><form action="/catalogue" role="search" class="filters">{box("q", "Title or author", q["q"], kind="search")}{pick("subject", "Subject", [("", "All subjects")] + [(s, s) for s in SUBJECTS], q["subject"])}
{pick("format", "Format", [("", "All formats")] + [(f, f) for f in FORMATS], q["format"])}{pick("sort", "Order", [("", "By title"), ("new", "Newest first")], q["sort"])}<label class="tick"><input type="checkbox" name="shelf" value="1"{" checked" if q["shelf"] else ""}> On the shelf now</label><button>Show</button></form>
<p role="status">{len(found)} title{"" if len(found) == 1 else "s"}{" by title, without counting The and A at the beginning" if q["sort"] != "new" and len(found) > 1 else ""}</p>''' + (f'<ul class="books">{"".join(card(t) for t in found[(n - 1) * PER_PAGE:n * PER_PAGE])}</ul>{pager}' if found else '<p>Nothing in the catalogue fits. Try one word less, or <a href="/suggest">suggest a title</a>.</p>'))

    @app.get("/titles/{id}")
    def title(id: str, request: Request):
        t = title_of(id)
        if not t:
            return lab.not_found(request)
        rows = [f'<li>On loan{"" if fixed else " to " + e(lab.db["users"][x["member"]]["name"])}, due back {day(x["due"])}</li>' for x in active(t["id"])]
        rows += ["<li>Set aside for a member who reserved it</li>" for _ in holds(t["id"], True)] + [f"<li>On the shelf, {BRANCHES[t['branch']]}</li>" for _ in range(on_shelf(t))]
        rows += ["<li>In the reading room of the Central Library, not for loan</li>"] * t["room"]
        queue = len(holds(t["id"], False))
        if not t["copies"]:
            act = "<p>You can read this title in the reading room. It cannot be borrowed.</p>"
        elif on_shelf(t):
            act = f'<p>Take a copy from the shelf at the {BRANCHES[t["branch"]]} to the desk to borrow it.</p>'
        else:
            act = "<p>Members can reserve this title.</p>" if (me(request) or {}).get("role") == "staff" else f'<p><a class="button" href="/titles/{t["id"]}/reserve">Reserve this title</a></p>'
        return page(request, t["title"], f'''<p><a href="/catalogue">Back to the catalogue</a></p><article class="title">{cover(t, "big")}<div><h1>{e(t["title"])}</h1><p>{e(t["author"])}</p><p>{e(t["text"])}</p>
<dl><dt>Year</dt><dd>{t["year"]}</dd><dt>Format</dt><dd>{t["format"]}</dd><dt>Subject</dt><dd>{t["subject"]}</dd><dt>ISBN</dt><dd>{t["isbn"]}</dd><dt>Loan period</dt><dd>{f"{FORMATS[t['format']]} days" if t["copies"] else "Not for loan"}</dd></dl>
<h2>Copies</h2><p>{state(t)}{f" {queue} member{'' if queue == 1 else 's'} waiting" if queue else ""}</p><ul>{"".join(rows)}</ul>{act}
<p><button type="button" class="ghost" data-keep="{t["id"]}" data-title="{e(t["title"])}" data-author="{e(t["author"])}">Add to my list</button></p></div></article>''')

    def branch_form(request, t, chosen, err=""):
        opts = "".join(f'<label class="tick"><input type="radio" name="branch" value="{k}"{" checked" if k == chosen else ""} required> {n}</label>' for k, n in BRANCHES.items())
        return page(request, "Reserve a title", f'''<p class="tip">Step 1 of 2</p><h1>Reserve a title</h1><p>{e(t["title"])}, {e(t["author"])}</p>{f'<p class="told bad" role="alert">{e(err)}</p>' if err else ""}
<form method="post"><fieldset><legend>Where would you like to collect it?</legend>{opts}</fieldset><button>Continue</button> <a href="/titles/{t["id"]}">Back to the title</a></form>''')

    def reservable(request, id):
        t = title_of(id)
        if not t:
            return None, lab.not_found(request)
        stop = need(request, "member")
        if stop:
            return None, stop
        if not t["copies"] or on_shelf(t):
            tell(request, "Only titles of which all copies are out can be reserved.")
            return None, go(f"/titles/{id}")
        mine = [h for h in lab.db["holds"] if h["member"] == sess(request)["user"]]
        why = ""
        if any(h["title"] == t["id"] for h in mine):
            why = 'You have already reserved this title. You find the reservation on <a href="/card">your card</a>.' if fixed else "ERR_409 hold_title_member_uq: duplicate key"
        elif active(t["id"], sess(request)["user"]):
            why = 'You have borrowed this title yourself. See <a href="/card">your card</a>.'
        elif len(mine) >= HOLDS:
            why = f'You have {HOLDS} reservations, which is the most at one time. You can cancel one on <a href="/card">your card</a>.'
        if why:
            return None, page(request, "Reserve a title", f'<h1>Reserve a title</h1><p>{e(t["title"])}</p><p class="told bad" role="alert">{why}</p><p><a href="/titles/{t["id"]}">Back to the title</a></p>')
        return t, None

    @app.get("/titles/{id}/reserve")
    def reserve(id: str, request: Request):
        t, stop = reservable(request, id)
        return stop or branch_form(request, t, (sess(request).get("reserve") or {}).get("branch"))

    @app.post("/titles/{id}/reserve")
    async def reserve_branch(id: str, request: Request):
        t, stop = reservable(request, id)
        if stop:
            return stop
        branch = (await fields(request)).get("branch")
        if branch not in BRANCHES:
            return branch_form(request, t, None, "Choose the branch where you want to collect the title.")
        sess(request)["reserve"] = {"title": t["id"], "branch": branch}
        return go(f"/titles/{id}/reserve/check")

    @app.get("/titles/{id}/reserve/check")
    def reserve_check(id: str, request: Request):
        t, stop = reservable(request, id)
        if stop:
            return stop
        chosen = sess(request).get("reserve")
        if not chosen or chosen["title"] != t["id"]:
            return go(f"/titles/{id}/reserve")
        return page(request, "Check your reservation", f'''<p class="tip">Step 2 of 2</p><h1>Check your reservation</h1><dl><dt>Title</dt><dd>{e(t["title"])}</dd><dt>Collect at</dt><dd>{BRANCHES[chosen["branch"]]}</dd><dt>Members before you</dt><dd>{len(holds(t["id"], False))}</dd></dl>
<form method="post"><button>Reserve</button> <a href="/titles/{id}/reserve">Change the branch</a></form>''')

    @app.post("/titles/{id}/reserve/check")
    async def reserve_done(id: str, request: Request):
        t, stop = reservable(request, id)
        if stop:
            return stop
        chosen = sess(request).get("reserve")
        if not chosen or chosen["title"] != t["id"]:
            return go(f"/titles/{id}/reserve")
        sess(request).pop("reserve")
        lab.db["holds"].append({"id": lab.db["next_hold"], "title": t["id"], "member": sess(request)["user"], "branch": chosen["branch"] if fixed else "central", "on": date.today(), "until": None})
        lab.db["next_hold"] += 1
        tell(request, f'"{t["title"]}" is reserved for you.')
        return go("/card")

    def why_not(x):
        """Why a loan cannot be renewed, or nothing."""
        if x["due"] < date.today():
            return "Overdue: please bring it back"
        if x["renewals"] >= RENEWALS:
            return f"Renewed {RENEWALS} times already"
        if fixed and holds(x["title"], False):
            return "Another member is waiting for it"
        if new_due(x) <= x["due"]:
            return "Not today: a renewal would not give you more time"

    def new_due(x):
        return max(x["due"], due_date(date.today(), title_of(x["title"])["format"]))

    @app.get("/card")
    def my_card(request: Request):
        stop = need(request, "member")
        if stop:
            return stop
        key, rows, owed = sess(request)["user"], "", 0
        for x in sorted(active(member=key), key=lambda x: x["due"]):
            t, c = title_of(x["title"]), charge(x)
            owed += c
            late = open_days(x["due"], date.today()) if c else 0
            act = why_not(x) or f'<form method="post" action="/card/loans/{x["id"]}/renew"><button class="ghost" aria-label="Renew {e(t["title"])}">Renew</button></form>'
            rows += f'<tr><td><a href="/titles/{t["id"]}">{e(t["title"])}</a><br><span class="tip">{t["format"]}</span></td><td>{day(x["out"])}</td><td>{day(x["due"])}{"<br><b>Overdue</b>" if c else ""}</td><td>{x["renewals"]} of {RENEWALS}</td><td class="n">{f"{money(c)}<br><span class=tip>{late} open days late</span>" if c else money(0)}</td><td>{act}</td></tr>'
        waiting = ""
        for h in [h for h in lab.db["holds"] if h["member"] == key]:
            t = title_of(h["title"])
            place = [x["id"] for x in holds(h["title"], False)]
            where = f'<b>Ready to collect</b> until {day(h["until"])}' if h["until"] else f"Waiting, number {place.index(h['id']) + 1} of {len(place)}"
            waiting += f'<tr><td><a href="/titles/{t["id"]}">{e(t["title"])}</a></td><td>{day(h["on"])}</td><td>{BRANCHES[h["branch"]]}</td><td>{where}</td><td><form method="post" action="/card/reservations/{h["id"]}/cancel"><button class="ghost" aria-label="Cancel the reservation of {e(t["title"])}">Cancel</button></form></td></tr>'
        n = len(active(member=key))
        return page(request, "My card", f'''<h1>My card</h1><p>{n} of {LOANS} loans. {f"Late charges so far: <b>{money(owed)}</b>. They are paid at the desk when you bring the items back." if owed else "No late charges."}</p>
<h2>Loans</h2>''' + (f'<div class="wide" tabindex="0" role="region" aria-label="Loans"><table><thead><tr><th scope="col">Title</th><th scope="col">Borrowed</th><th scope="col">Due back</th><th scope="col">Renewed</th><th scope="col" class="n">Late charge</th><th scope="col">Renewal</th></tr></thead><tbody>{rows}</tbody></table></div>' if rows else "<p>You have no loans.</p>")
                    + '<p class="tip">How renewals and late charges work: <a href="/rules">borrowing rules</a>.</p><h2>Reservations</h2>'
                    + (f'<div class="wide" tabindex="0" role="region" aria-label="Reservations"><table><thead><tr><th scope="col">Title</th><th scope="col">Reserved</th><th scope="col">Collect at</th><th scope="col">State</th><th scope="col">Change</th></tr></thead><tbody>{waiting}</tbody></table></div>' if waiting else "<p>You have no reservations.</p>"))

    @app.post("/card/loans/{id}/renew")
    def renew(id: str, request: Request):
        stop = need(request, "member")
        x = next((x for x in active() if str(x["id"]) == id and x["member"] == sess(request).get("user")), None)
        if stop or not x:
            return stop or lab.not_found(request)
        why = why_not(x)
        if why:
            tell(request, f"This loan cannot be renewed. {why}.")
        else:
            x.update(due=new_due(x), renewals=x["renewals"] + 1)
            tell(request, f'"{title_of(x["title"])["title"]}" is renewed. It is now due back on {day(x["due"])}.')
        return go("/card")

    @app.post("/card/reservations/{id}/cancel")
    def cancel(id: str, request: Request):
        stop = need(request, "member")
        h = next((h for h in lab.db["holds"] if str(h["id"]) == id and h["member"] == sess(request).get("user")), None)
        if stop or not h:
            return stop or lab.not_found(request)
        lab.db["holds"].remove(h)
        if h["until"]:
            next_in_line(h["title"])
        tell(request, f'The reservation of "{title_of(h["title"])["title"]}" is cancelled.')
        return go("/card")

    def next_in_line(id):
        """Set a free copy aside for the member who has waited longest."""
        t, queue = title_of(id), holds(id, False)
        if queue and on_shelf(t) > 0:
            queue[0]["until"] = date.today() + timedelta(KEEP)
            return queue[0]

    def past(key):
        return sorted((x for x in lab.db["loans"] if x["member"] == key and x["back"]), key=lambda x: x["back"], reverse=True)

    @app.get("/history")
    def history(request: Request):
        stop = need(request, "member")
        if stop:
            return stop
        rows = past(sess(request)["user"])
        body = "".join(f'<tr><td><a href="/titles/{x["title"]}">{e(title_of(x["title"])["title"])}</a></td><td>{day(x["out"])}</td><td>{day(x["due"])}</td><td>{day(x["back"])}</td><td class="n">{money(charge(x))}</td></tr>' for x in rows)
        return page(request, "My history", f'''<h1>My history</h1><p>{len(rows)} returned loan{"" if len(rows) == 1 else "s"}. Only you can see this list.</p>
<p><a class="button" href="/history.csv">Download as a spreadsheet file (CSV)</a></p><div class="wide" tabindex="0" role="region" aria-label="Returned loans"><table><thead><tr><th scope="col">Title</th><th scope="col">Borrowed</th><th scope="col">Was due</th><th scope="col">Returned</th><th scope="col" class="n">Late charge</th></tr></thead><tbody>{body}</tbody></table></div>''')

    @app.get("/history.csv")
    def history_file(request: Request):
        stop = need(request, "member")
        if stop:
            return stop
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Title", "Author", "Borrowed", "Was due", "Returned", "Late charge (EUR)"])
        for x in past(sess(request)["user"])[:None if fixed else 10]:
            t = title_of(x["title"])
            w.writerow([t["title"], t["author"], x["out"], x["due"], x["back"], f"{charge(x) / 100:.2f}"])
        return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="my-history.csv"', "Cache-Control": "no-store"})

    @app.get("/list")
    def my_list(request: Request):
        return page(request, "My list", '''<h1>My list</h1><p>Titles that you want to remember. The list is kept in this browser only, so you do not need a card for it.</p><p id="kept-said" role="status"></p><ul id="kept" class="kept"></ul>
<noscript><p>The list needs JavaScript.</p></noscript>''')

    @app.get("/hours")
    def hours(request: Request):
        return page(request, "Opening hours", '''<h1>Opening hours</h1><div class="wide" tabindex="0" role="region" aria-label="Opening hours"><table><thead><tr><th scope="col">Branch</th><th scope="col">Monday to Friday</th><th scope="col">Saturday</th><th scope="col">Sunday</th></tr></thead><tbody>
<tr><th scope="row">Central Library</th><td>9:00 to 19:00</td><td>10:00 to 16:00</td><td>Closed</td></tr><tr><th scope="row">Riverside Branch</th><td>10:00 to 18:00</td><td>10:00 to 14:00</td><td>Closed</td></tr><tr><th scope="row">Hilltop Branch</th><td>13:00 to 18:00</td><td>10:00 to 14:00</td><td>Closed</td></tr></tbody></table></div>
<p>The reading room is on the first floor of the Central Library. There is a lift.</p>''')

    @app.get("/rules")
    def rules(request: Request):
        return page(request, "Borrowing rules", f'''<h1>Borrowing rules</h1><h2>Loans</h2><ul><li>Books and audiobooks: {FORMATS["Book"]} days. Films: {FORMATS["Film"]} days.</li><li>The library is closed on Sundays. A loan that would end on a Sunday ends on the Monday after it.</li><li>You can have {LOANS} loans at the same time.</li><li>Copies in the reading room cannot be borrowed.</li></ul>
<h2>Renewals</h2><ul><li>You can renew a loan {RENEWALS} times on your card, as long as it is not overdue.</li><li>A loan cannot be renewed when another member is waiting for the title.</li><li>The new period starts on the day on which you renew.</li></ul>
<h2>Late charges</h2><ul><li>{money(RATE)} for each item and each day on which the library is open. Sundays are not counted.</li><li>Never more than {money(CAP)} for one item.</li></ul>
<h2>Reservations</h2><ul><li>You can reserve a title when all copies are out, and collect it at the branch that you choose.</li><li>When a reserved title comes back, it is set aside for the member who has waited longest, for {KEEP} days. It does not go back on the shelf.</li><li>You can have {HOLDS} reservations at the same time.</li></ul>''')

    @app.get("/privacy")
    def privacy(request: Request):
        return page(request, "Privacy", '''<h1>Privacy</h1><p>What you read is your own affair. We never show other visitors who has borrowed or reserved a title. Only you and the library staff can see your loans.</p><p>We keep your name, your email address and your loans for as long as you are a member. The site uses one cookie, which keeps you signed in.</p>''')

    @app.get("/welcome/ar")
    def welcome(request: Request):
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="ar"{' dir="rtl"' if fixed else ""}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>أهلًا بكم · مكتبة كويلهيفن</title><link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"></head>
<body><div class="shell"><header><a class="brand" href="/">مكتبة كويلهيفن</a></header><main id="main"><h1>أهلًا بكم في المكتبة</h1><p>المكتبة مفتوحة للجميع، والدخول إليها مجاني. تحتاجون إلى بطاقة عضوية فقط عند استعارة الكتب.</p>
<h2>الاستعارة</h2><ul><li>مدة استعارة الكتب والكتب الصوتية 21 يومًا، ومدة استعارة الأفلام 7 أيام.</li><li>يمكنكم استعارة 6 مواد في الوقت نفسه.</li><li>رسوم التأخير 0.20 يورو عن كل يوم عمل، ولا تزيد على 5 يورو للمادة الواحدة.</li></ul>
<h2>أوقات العمل</h2><p>المكتبة المركزية مفتوحة من الاثنين إلى الجمعة من 9:00 إلى 19:00، ويوم السبت من 10:00 إلى 16:00. المكتبة مغلقة يوم الأحد.</p><p><a href="/" lang="en" hreflang="en" dir="ltr">English site</a></p></main></div></body></html>''')

    def suggest_page(request, v=None, errs=None):
        v, errs = v or {}, errs or {}
        alert = f'<p class="told bad" role="alert">Your suggestion was not sent. Please correct the marked entries.</p>' if errs else ""
        return page(request, "Suggest a title", f'''<h1>Suggest a title</h1><p>Is something missing? Tell us and we will try to buy it. We answer within two weeks.</p>{alert}<form method="post" novalidate>
{box("title", "Title", v.get("title", ""), errs.get("title"), more="required")}{box("isbn", "ISBN (optional)", v.get("isbn", ""), errs.get("isbn"), "The 13-digit number on the back, for example 978-0-306-40615-7.")}{box("email", "Your email address", v.get("email", ""), errs.get("email"), kind="email", more='autocomplete="email" required')}<button>Send the suggestion</button></form>''')

    @app.get("/suggest")
    def suggest(request: Request):
        return suggest_page(request)

    @app.post("/suggest")
    async def suggested(request: Request):
        v, errs = await fields(request), {}
        if not 2 <= len(v.get("title", "")) <= 200:
            errs["title"] = "Enter the title."
        number = v.get("isbn", "")
        if number and not isbn_ok(re.sub(r"[ -]", "", number) if fixed else number):
            errs["isbn"] = "This is not a valid ISBN. Check the 13 digits."
        if not valid_email(v.get("email", "")) or len(v["email"]) > 100:
            errs["email"] = "Enter an email address such as name@post.example."
        if errs:
            return suggest_page(request, v, errs)
        lab.db["asked"] += 1
        tell(request, f'Thank you. We will look for "{v["title"]}" and write to {v["email"]}.')
        return go("/suggest")

    def signin_page(request, email="", err=""):
        target = e(local_path(request.query_params.get("next"), ""))
        return page(request, "Sign in", f'''<h1>Sign in</h1>{f'<p class="told bad" role="alert">{e(err)}</p>' if err else ""}<form method="post" action="/signin{"?next=" + quote(target) if target else ""}">{box("email", "Email address", email, kind="email", more='autocomplete="username" required')}{box("password", "Password", kind="password", more='autocomplete="current-password" required')}<button>Sign in</button></form>
<p class="tip">New members get their card and password at the desk. Please bring something that shows your name.</p>''')

    @app.get("/signin")
    def signin(request: Request):
        return signin_page(request)

    @app.post("/signin")
    async def signed_in(request: Request):
        v = await fields(request)
        for key, u in lab.db["users"].items():
            if u["email"] == v.get("email", "").lower() and u.get("password") and u["password"] == v.get("password"):
                sess(request).update(user=key, _rotate=True)
                return go(local_path(request.query_params.get("next"), "/desk" if u["role"] == "staff" else "/card"))
        return signin_page(request, v.get("email", ""), "The email address or the password is not correct.")

    @app.post("/signout")
    def signout(request: Request):
        sess(request).clear()
        return go("/")

    # the desk

    @app.get("/desk")
    def desk(request: Request):
        stop = need(request, "staff")
        if stop:
            return stop
        rows = "".join(f'<tr><td><a href="/titles/{x["title"]}">{e(title_of(x["title"])["title"])}</a></td><td><a href="/desk/members/{x["member"]}">{e(lab.db["users"][x["member"]]["name"])}</a></td><td>{day(x["due"])}{"<br><b>Overdue</b>" if x["due"] < date.today() else ""}</td><td class="n">{money(charge(x))}</td><td><form method="post" action="/desk/loans/{x["id"]}/return"><button class="ghost" aria-label="Take back {e(title_of(x["title"])["title"])} from {e(lab.db["users"][x["member"]]["name"])}">Take back</button></form></td></tr>' for x in sorted(active(), key=lambda x: x["due"]))
        members = [(k, f'{u["name"]} ({u["card"]})') for k, u in lab.db["users"].items() if u["role"] == "member"]
        free = [(str(t["id"]), t["title"]) for t in lab.db["titles"] if t["copies"] and (on_shelf(t) > 0 or holds(t["id"], True))]
        return page(request, "Library desk", f'''<h1>Library desk</h1><h2>Lend a title</h2><form method="post" action="/desk/lend" class="filters">{pick("member", "Member", members)}{pick("title", "Title", free)}<button>Lend</button></form>
<h2>Titles on loan</h2><p>{len(active())} loans, {sum(x["due"] < date.today() for x in active())} overdue</p><div class="wide" tabindex="0" role="region" aria-label="Titles on loan"><table><thead><tr><th scope="col">Title</th><th scope="col">Member</th><th scope="col">Due back</th><th scope="col" class="n">Late charge</th><th scope="col">Return</th></tr></thead><tbody>{rows}</tbody></table></div>''')

    @app.post("/desk/lend")
    async def lend(request: Request):
        stop = need(request, "staff")
        if stop:
            return stop
        v = await fields(request)
        t, u = title_of(v.get("title")), lab.db["users"].get(v.get("member"))
        if not t or not u or u["role"] != "member":
            tell(request, "Choose a member and a title.")
            return go("/desk")
        own = next((h for h in holds(t["id"], True) if h["member"] == v["member"]), None)
        if len(active(member=v["member"])) >= LOANS:
            tell(request, f'{u["name"]} has {LOANS} loans already, which is the most at one time.')
        elif active(t["id"], v["member"]):
            tell(request, f'{u["name"]} has this title already.')
        elif not own and on_shelf(t) <= 0:
            tell(request, "The copy is set aside for the member who reserved it.")
        else:
            if own:
                lab.db["holds"].remove(own)
            due = due_date(date.today(), t["format"])
            lab.db["loans"].append({"id": len(lab.db["loans"]) + 1, "title": t["id"], "member": v["member"], "out": date.today(), "due": due, "renewals": 0, "back": None})
            tell(request, f'"{t["title"]}" is lent to {u["name"]} until {day(due)}.')
        return go("/desk")

    @app.post("/desk/loans/{id}/return")
    def take_back(id: str, request: Request):
        stop = need(request, "staff")
        x = next((x for x in active() if str(x["id"]) == id), None)
        if stop or not x:
            return stop or lab.not_found(request)
        cents = charge(x)
        x["back"] = date.today()
        first = next_in_line(x["title"]) if fixed else None
        tell(request, f'"{title_of(x["title"])["title"]}" is back.' + (f" Late charge to collect: {money(cents)}." if cents else "") + (f' Set it aside for {lab.db["users"][first["member"]]["name"]}, {BRANCHES[first["branch"]]}.' if first else " Put it back on the shelf."))
        return go("/desk")

    @app.get("/desk/reservations")
    def reservations(request: Request):
        stop = need(request, "staff")
        if stop:
            return stop
        rows = "".join(f'<tr><td><a href="/titles/{h["title"]}">{e(title_of(h["title"])["title"])}</a></td><td><a href="/desk/members/{h["member"]}">{e(lab.db["users"][h["member"]]["name"])}</a></td><td>{day(h["on"])}</td><td>{BRANCHES[h["branch"]]}</td><td>{"Set aside until " + day(h["until"]) if h["until"] else "Waiting"}</td></tr>' for h in lab.db["holds"])
        return page(request, "Reservations", f'<h1>Reservations</h1><p>{len(lab.db["holds"])} reservations</p><div class="wide" tabindex="0" role="region" aria-label="Reservations"><table><thead><tr><th scope="col">Title</th><th scope="col">Member</th><th scope="col">Reserved</th><th scope="col">Collect at</th><th scope="col">State</th></tr></thead><tbody>{rows}</tbody></table></div>')

    @app.get("/desk/members")
    def members(request: Request):
        stop = need(request, "staff")
        if stop:
            return stop
        rows = "".join(f'<tr><td><a href="/desk/members/{k}">{e(u["name"])}</a></td><td>{u["card"]}</td><td>{e(u["email"])}</td><td class="n">{len(active(member=k))}</td></tr>' for k, u in sorted(lab.db["users"].items(), key=lambda x: x[1]["name"]) if u["role"] == "member")
        return page(request, "Members", f'<h1>Members</h1><div class="wide" tabindex="0" role="region" aria-label="Members"><table><thead><tr><th scope="col">Name</th><th scope="col">Card</th><th scope="col">Email</th><th scope="col" class="n">Loans now</th></tr></thead><tbody>{rows}</tbody></table></div>')

    @app.get("/desk/members/{key}")
    def member(key: str, request: Request):
        stop, u = need(request, "staff"), lab.db["users"].get(key)
        if stop or not u or u["role"] != "member":
            return stop or lab.not_found(request)
        rows = "".join(f'<li><a href="/titles/{x["title"]}">{e(title_of(x["title"])["title"])}</a>, due back {day(x["due"])}{", late charge " + money(charge(x)) if charge(x) else ""}</li>' for x in active(member=key))
        return page(request, u["name"], f'<p><a href="/desk/members">All members</a></p><h1>{e(u["name"])}</h1><dl><dt>Card</dt><dd>{u["card"]}</dd><dt>Email</dt><dd>{e(u["email"])}</dd></dl><h2>Loans now</h2>' + (f"<ul>{rows}</ul>" if rows else "<p>No loans.</p>"))

    return app
