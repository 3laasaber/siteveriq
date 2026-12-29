"""Lanternfield: event listing and ticket sales with a sandbox payment, and an organiser's area."""

import csv
import io
import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess, valid_email

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#7d2447"/><path d="M11 8h10v3l-2 2v10h-6V13l-2-2z" fill="#fbe3a2"/></svg>'
CATEGORIES = ("Music", "Theatre", "Food and drink", "Talks", "Family")
HUES = {"Music": ("#3b2a63", "#d98b4a"), "Theatre": ("#6b1d2f", "#e0b04c"), "Food and drink": ("#2f5a3a", "#e8c46a"), "Talks": ("#1f4a63", "#9fd0d8"), "Family": ("#8a4a12", "#f3d9a0")}
VENUES = {"mill": ("The Old Mill Hall", "4 Weir Lane, Port Elwin"), "quay": ("Quayside Stage", "Customs Quay, Port Elwin"), "glass": ("The Glasshouse", "Botanic Gardens, Port Elwin"),
          "lib": ("Elwin Library Theatre", "17 Market Street, Port Elwin")}
FEE, LIMIT, PER_PAGE = 150, 8, 6
CODES = {"LANTERN10": 10}


def seed():
    today = date.today()
    at = lambda n, clock: datetime.combine(today + timedelta(n), time.fromisoformat(clock))  # noqa: E731

    def event(id, slug, title, cat, venue, day, start, end, summary, tickets, owner="house", status="on sale"):
        finish = at(day, end)
        return {"id": id, "slug": slug, "title": title, "category": cat, "venue": venue, "start": at(day, start), "end": finish if finish > at(day, start) else finish + timedelta(1),
                "summary": summary, "owner": owner, "status": status, "tickets": [dict(zip(("code", "name", "price", "capacity", "held"), t)) for t in tickets]}

    events = [
        event(1, "midwinter-brass", "Midwinter Brass", "Music", "mill", 1, "19:30", "21:45", "Twelve players, one coal stove and a programme of northern brass music old and new.", [("std", "Standard", 1800, 160, 121), ("con", "Student or senior", 1200, 40, 22)]),
        event(2, "the-lighthouse-keepers", "The Lighthouse Keepers", "Theatre", "lib", 4, "20:00", "22:10", "Two keepers, one lamp and a radio that answers back. A new play in two acts.", [("std", "Stalls", 2400, 90, 0), ("bal", "Balcony", 1600, 12, 0)], "noor"),
        event(3, "sourdough-from-scratch", "Sourdough from Scratch", "Food and drink", "glass", 6, "10:00", "13:00", "A hands-on morning: mix, fold and shape a loaf, then take your own starter home.", [("std", "Workshop place", 4500, 16, 9)]),
        event(4, "tides-and-timber", "Tides and Timber: Building Boats Today", "Talks", "lib", 8, "18:30", "20:00", "Three boatbuilders explain why wood still works, with a model you can take apart.", [("std", "Standard", 900, 120, 0)], "noor"),
        event(5, "paper-moon-puppets", "Paper Moon Puppets", "Family", "mill", 10, "11:00", "12:00", "A shadow-puppet hour for children aged three to eight and their grown-ups.", [("chd", "Child", 700, 60, 31), ("adu", "Adult", 900, 60, 24)]),
        event(6, "harbour-jazz-night", "Harbour Jazz Night", "Music", "quay", 12, "20:30", "23:30", "Four bands across one long evening by the water. Standing, with some seats at the side.", [("std", "Standing", 2200, 200, 0), ("seat", "Reserved seat", 3200, 30, 0)], "noor"),
        event(7, "winter-cider-fair", "Winter Cider Fair", "Food and drink", "quay", 14, "12:00", "18:00", "Twenty small orchards, hot food and a cooper at work. Tasting glass included.", [("std", "Entry with six tastings", 1500, 300, 188)]),
        event(8, "open-air-astronomy", "Open-Air Astronomy Evening", "Talks", "glass", 16, "19:00", "21:00", "Telescopes on the lawn and a guided walk through the winter sky.", [("std", "Standard", 1100, 70, 70), ("fam", "Family of four", 3000, 20, 20)]),
        event(9, "the-paper-orchestra", "The Paper Orchestra", "Music", "mill", 19, "19:30", "21:30", "Instruments made from card, string and tape, played by people who should know better.", [("std", "Standard", 1600, 140, 0)], "noor", "cancelled"),
        event(10, "a-room-for-two", "A Room for Two", "Theatre", "lib", 21, "20:00", "21:40", "A comedy about a double booking, a storm and a very small hotel.", [("std", "Stalls", 2400, 90, 33), ("bal", "Balcony", 1600, 40, 12)]),
        event(11, "seedlings-garden-club", "Seedlings Garden Club", "Family", "glass", 24, "10:30", "12:00", "Plant a windowsill garden and learn what worms are for. For ages five and up.", [("chd", "Child with adult", 1000, 24, 8)]),
        event(12, "letters-from-the-ice", "Letters from the Ice", "Talks", "mill", 27, "19:00", "20:30", "Readings from a polar station's post bag, with sound recorded on the spot.", [("std", "Standard", 1000, 110, 46)]),
        event(13, "strings-at-dusk", "Strings at Dusk", "Music", "glass", 33, "17:30", "19:00", "A quartet among the palms as the light goes. Coats advised.", [("std", "Standard", 2000, 80, 0)], "noor"),
        event(14, "smoke-and-salt", "Smoke and Salt Supper", "Food and drink", "quay", 38, "19:00", "22:00", "Five courses from the harbour smokehouse at long shared tables.", [("std", "Seat at the table", 5800, 48, 29)]),
        event(15, "autumn-choirs", "Autumn Choirs", "Music", "mill", -20, "19:00", "21:00", "Five local choirs share one stage.", [("std", "Standard", 1400, 160, 0)], "noor"),
    ]
    prices = {(v["id"], t["code"]): t["price"] for v in events for t in v["tickets"]}

    def order(no, user, name, email, phone, ev, qty, days, status="paid", promo=0):
        sub = sum(prices[ev, c] * n for c, n in qty.items())
        return {"ref": f"LF-{no}", "user": user, "name": name, "email": email, "phone": phone, "event": ev, "qty": qty, "sub": sub, "off": round(sub * promo / 100),
                "fee": FEE * sum(qty.values()), "status": status, "placed": at(-days, "10:15"), "card": "4242", "arrived": set(range(1, sum(qty.values()) + 1)) if ev == 15 else set()}

    t, b = ("tilda", "Tilda Varga", "tilda@lanternfield.example", "0555 010 142"), ("bram", "Bram Okoro", "bram@lanternfield.example", "0555 010 177")
    orders = [
        order(10401, None, "Ines Falk", "ines.falk@post.example", "", 15, {"std": 4}, 41), order(10402, *t, 15, {"std": 2}, 38),
        order(10403, None, "Peder Lunn", "peder@lunn.example", "0555 010 108", 15, {"std": 3}, 30, "refunded"), order(10404, *b, 2, {"std": 2}, 12),
        order(10405, None, "Marguerite Shaw", "m.shaw@post.example", "", 2, {"bal": 4}, 11), order(10406, None, "Dov Lindqvist", "dov@lindqvist.example", "0555 010 119", 2, {"std": 5}, 10, "refunded"),
        order(10407, *t, 6, {"std": 2}, 9, promo=10), order(10408, None, "Sunniva Aas", "sunniva@post.example", "", 6, {"seat": 6}, 9),
        order(10409, None, "Ruben Castell", "ruben@castell.example", "0555 010 163", 2, {"bal": 5}, 8), order(10410, *b, 6, {"seat": 2, "std": 1}, 8),
        order(10411, None, "Hester Prynne-Cole", "hester@post.example", "", 6, {"std": 8}, 7, "refunded"), order(10412, *t, 1, {"std": 2}, 6),
        order(10413, *b, 5, {"adu": 1, "chd": 2}, 5), order(10414, None, "Anselm Roy", "anselm@roy.example", "", 4, {"std": 3}, 4),
        order(10415, None, "Yara Medved", "yara@medved.example", "0555 010 124", 4, {"std": 2}, 3), order(10416, None, "Colm Ferris", "colm@ferris.example", "", 9, {"std": 2}, 14, "refunded"),
        order(10417, *t, 10, {"bal": 2}, 2),
    ]
    return {"users": {"tilda": {"name": "Tilda Varga", "email": "tilda@lanternfield.example", "phone": "0555 010 142", "password": "Candle-2026!", "role": "visitor"},
                      "bram": {"name": "Bram Okoro", "email": "bram@lanternfield.example", "phone": "0555 010 177", "password": "Wick-2026!", "role": "visitor"},
                      "noor": {"name": "Noor Halloran", "email": "noor@lanternfield.example", "phone": "0555 010 190", "password": "Beacon-2026!", "role": "organiser"}},
            "events": events, "orders": orders, "next": 10418, "messages": []}


def money(cents):
    return f"€{cents / 100:,.2f}"


def day(d):
    return f"{d:%a} {d.day} {d:%b %Y}"


def whole(text, top=10 ** 6):
    return int(text) if re.fullmatch(r"\d{1,7}", text or "", re.A) and int(text) <= top else None


def a_date(text):
    try:
        return date.fromisoformat(text or "")
    except ValueError:
        return None


def poster(ev, wide=False):
    dark, light = HUES[ev["category"]]
    n = ev["id"]
    shapes = "".join(f'<circle cx="{(n * 53 + i * 71) % 320}" cy="{(n * 29 + i * 37) % 130}" r="{10 + (n * 7 + i * 13) % 34}" fill="{light}" opacity="{0.25 + i * 0.12:.2f}"/>' for i in range(5))
    return f'<svg class="poster{" wide" if wide else ""}" viewBox="0 0 320 130" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><rect width="320" height="130" fill="{dark}"/>{shapes}</svg>'


def field(name, label, value="", err=None, kind="text", hint="", attrs="", required=True):
    told = " ".join(x for x in (f"{name}-hint" if hint else "", f"{name}-err" if err else "") if x)
    extra = (f' aria-describedby="{told}"' if told else "") + (' aria-invalid="true"' if err else "") + (" required" if required else "") + (f" {attrs}" if attrs else "")
    box = f'<textarea id="{name}" name="{name}" rows="5"{extra}>{e(value)}</textarea>' if kind == "textarea" else f'<input id="{name}" name="{name}" type="{kind}" value="{e(value)}"{extra}>'
    return (f'<div class="f"><label for="{name}">{label}{" (optional)" if required is False else ""}</label>' + (f'<p class="hint" id="{name}-hint">{hint}</p>' if hint else "")
            + box + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>")


def choice(name, label, options, value="", err=None):
    opts = "".join(f'<option value="{e(k)}"{" selected" if str(k) == str(value) else ""}>{e(v)}</option>' for k, v in options)
    return f'<div class="f"><label for="{name}">{label}</label><select id="{name}" name="{name}">{opts}</select>' + (f'<p class="err">{e(err)}</p>' if err else "") + "</div>"


def problems(errs):
    if not errs:
        return ""
    return '<div class="alert" role="alert"><p><strong>Please check the following:</strong></p><ul>' + "".join(f'<li><a href="#{k}">{e(v)}</a></li>' for k, v in errs.items()) + "</ul></div>"


def create_app(fixed: bool = False):
    lab = Lab("events", fixed, "lf_session", seed, ICON)
    app = lab.app
    css = lab.asset("events.css", "site.css")

    def me(request):
        return lab.db["users"].get(sess(request).get("user"))

    def page(request, title, body, status=200, about=""):
        user, here = me(request), request.url.path
        links = [("/events", "Events"), ("/help", "Help"), ("/contact", "Contact")]
        if user:
            links.append(("/organiser", "Organiser area") if user["role"] == "organiser" else ("/my/tickets", "My tickets"))
            links.append(("/account", "Account"))
        nav = "".join(f'<li><a href="{u}"{" aria-current=page" if here == u else ""}>{t}</a></li>' for u, t in links)
        who = '<form method="post" action="/signout"><button class="link">Sign out</button></form>' if user else '<a href="/signin">Sign in</a>'
        flash = sess(request).pop("flash", None)
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} | Lanternfield</title><meta name="description" content="{e(about or title + " at Lanternfield, tickets for concerts, plays, talks and workshops in Port Elwin.")}">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"></head>
<body><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="brand" href="/">Lanternfield</a><nav aria-label="Main"><ul>{nav}</ul></nav>{who}</div></header>
<main id="main" class="wrap" tabindex="-1">{f'<div class="note" role="status">{e(flash)}</div>' if flash else ""}{body}</main>
<footer><div class="wrap"><ul><li><a href="/help">Help and ticket rules</a></li><li><a href="/privacy">Privacy</a></li><li><a href="/contact">Contact the box office</a></li></ul>
<p>Lanternfield Tickets, Port Elwin. All times are local.</p></div></footer></body></html>''', status, headers={"Cache-Control": "no-store"})

    def missing(request):
        return page(request, "Page not found", '<h1>Page not found</h1><p>We could not find that page. It may have moved, or the address may be wrong.</p><p><a class="btn" href="/events">See all events</a></p>', 404)

    lab.not_found = missing
    lab.crash_page = lambda request, error: page(request, "Something went wrong", "<h1>Something went wrong</h1><p>The page could not be shown. Please try again in a moment.</p>", 500)

    def need(request, role=None):
        user = me(request)
        if not user:
            return go("/signin?next=" + quote(request.url.path))
        if role and user["role"] != role:
            return page(request, "No access", "<h1>No access</h1><p>This area is for event organisers.</p>", 403)

    def flash(request, text):
        sess(request)["flash"] = text

    def find(slug):
        return next((v for v in lab.db["events"] if v["slug"] == slug), None)

    def by_id(id):
        return next((v for v in lab.db["events"] if v["id"] == id), None)

    def left(ev, t):
        return max(0, t["capacity"] - t["held"] - sum(o["qty"].get(t["code"], 0) for o in lab.db["orders"] if o["event"] == ev["id"] and o["status"] == "paid"))

    def state(ev):
        if ev["status"] == "cancelled":
            return "cancelled"
        if ev["start"] <= datetime.now():
            return "past"
        return "on sale" if any(left(ev, t) for t in ev["tickets"]) else "sold out"

    def open_for_sale(ev):
        return state(ev) == "on sale" or (not fixed and state(ev) == "cancelled" and ev["start"] > datetime.now())

    def badge(ev):
        s = state(ev)
        return {"cancelled": '<span class="tag no">Cancelled</span>', "sold out": '<span class="tag no">Sold out</span>', "past": '<span class="tag">Past event</span>'}.get(s, "")

    def cards(events, level=2):
        return '<ul class="grid">' + "".join(f'''<li class="card">{poster(v)}<div class="in"><p><span class="tag">{v["category"]}</span> {badge(v)}</p><h{level}><a href="/events/{v["slug"]}">{e(v["title"])}</a></h{level}>
<p><time datetime="{v["start"]:%Y-%m-%dT%H:%M}">{day(v["start"])}, {v["start"]:%H:%M}</time></p><p>{VENUES[v["venue"]][0]}</p><p>From {money(min(t["price"] for t in v["tickets"]))}</p></div></li>''' for v in events) + "</ul>"

    def upcoming():
        return sorted((v for v in lab.db["events"] if v["start"] > datetime.now()), key=lambda v: v["start"])

    @app.get("/")
    def home(request: Request):
        cats = "".join(f'<li><a class="btn alt" href="/events?{urlencode({"category": c})}">{c}</a></li>' for c in CATEGORIES)
        return page(request, "What's on in Port Elwin", f'''<h1>What's on in Port Elwin</h1><p>Concerts, plays, talks and workshops in four small venues, all within a short walk of the harbour.</p>
<div class="note"><p><strong>Season offer:</strong> 10% off the ticket price with the code <strong>LANTERN10</strong>. The code can be used once per order.</p></div>
<h2>Coming up next</h2>{cards([v for v in upcoming() if state(v) == "on sale"][:3], 3)}<p><a class="btn" href="/events">See all events</a></p>
<h2>Browse by kind</h2><ul class="steps">{cats}</ul>''')

    @app.get("/events")
    def listing(request: Request):
        q = {k: request.query_params.get(k, "").strip()[:80] for k in ("q", "category", "from", "to", "sort")}
        start, end = a_date(q["from"]), a_date(q["to"])
        errs, found = {}, upcoming()
        if q["from"] and not start:
            errs["from"] = "The first date is not a valid date."
        if q["to"] and not end:
            errs["to"] = "The last date is not a valid date."
        if start and end and end < start:
            errs["to"] = "The last date is before the first date."
        if q["q"]:
            found = [v for v in found if q["q"].lower() in f'{v["title"]} {v["summary"]} {VENUES[v["venue"]][0]}'.lower()]
        if q["category"] in CATEGORIES:
            found = [v for v in found if v["category"] == q["category"]]
        if start and not errs:
            found = [v for v in found if v["start"].date() >= start]
        if end and not errs:
            found = [v for v in found if (v["start"].date() <= end if fixed else v["start"] <= datetime.combine(end, time()))]
        if q["sort"] == "price":
            found.sort(key=lambda v: min(t["price"] for t in v["tickets"]))
        if errs:
            found = []
        pages = max(1, -(-len(found) // PER_PAGE))
        n = min(max(whole(request.query_params.get("page", "1")) or 1, 1), pages)
        link = lambda to: "/events?" + urlencode({**{k: v for k, v in q.items() if v}, "page": to})  # noqa: E731
        pager = ""
        if pages > 1:
            pager = (f'<nav class="pager" aria-label="Pages">' + (f'<a href="{e(link(n - 1))}">Previous page</a>' if n > 1 else "") + f"<span>Page {n} of {pages}</span>"
                     + (f'<a href="{e(link(n + 1))}">Next page</a>' if n < pages else "") + "</nav>")
        body = f'''<h1>Events</h1><form method="get" action="/events" role="search" aria-label="Events" class="row">{field("q", "Search", q["q"], required=None)}
{choice("category", "Kind", [("", "All kinds")] + [(c, c) for c in CATEGORIES], q["category"])}{field("from", "First date", q["from"], kind="date", required=None)}
{field("to", "Last date", q["to"], kind="date", required=None)}{choice("sort", "Order by", [("", "Date"), ("price", "Lowest price")], q["sort"])}<button>Show events</button></form>
{problems(errs)}'''
        if not errs:
            body += f'<p role="status">{len(found)} event{"" if len(found) == 1 else "s"} found.</p>'
            body += cards(found[(n - 1) * PER_PAGE:n * PER_PAGE]) + pager if found else '<p>Nothing matches these choices. <a href="/events">Show all events</a></p>'
        return page(request, "Events", body)

    @app.get("/events/{slug}")
    def detail(slug: str, request: Request):
        ev = find(slug)
        if not ev:
            return missing(request)
        s, (venue, address) = state(ev), VENUES[ev["venue"]]
        rows = "".join(f'<tr><th scope="row">{e(t["name"])}</th><td class="n">{money(t["price"])}</td><td>{(str(left(ev, t)) + " left") if left(ev, t) else "Sold out"}</td></tr>' for t in ev["tickets"])
        told = {"cancelled": '<div class="alert"><p><strong>This event has been cancelled.</strong> Everyone who had a ticket has been refunded.</p></div>', "past": '<div class="note warn"><p>This event has already taken place.</p></div>',
                "sold out": '<div class="note warn"><p>All tickets have been sold.</p></div>'}.get(s, "")
        buy = f'<p><a class="btn" href="/events/{slug}/tickets">Choose tickets</a></p>' if open_for_sale(ev) else ""
        table = "" if s in ("past",) or (fixed and s == "cancelled") else f'<table><caption>Tickets</caption><thead><tr><th scope="col">Ticket</th><th scope="col" class="n">Price</th><th scope="col">Availability</th></tr></thead><tbody>{rows}</tbody></table><p class="hint">Plus a booking fee of {money(FEE)} for each ticket.</p>'
        calendar = f'<p><a href="/events/{slug}/calendar.ics">Add to my calendar</a></p>' if s in ("on sale", "sold out") else ""
        return page(request, ev["title"], f'''<p><a href="/events">All events</a></p>{poster(ev, True)}<h1>{e(ev["title"])}</h1><p><span class="tag">{ev["category"]}</span></p>{told}
<div class="two"><div><p>{e(ev["summary"])}</p>{table}{buy}</div><section class="side" aria-label="Date and place"><h2>Date and place</h2>
<p><time datetime="{ev["start"]:%Y-%m-%dT%H:%M}">{day(ev["start"])}</time><br>Starts {ev["start"]:%H:%M}, ends {ev["end"]:%H:%M}</p><p>{venue}<br>{address}</p><p>Step-free access and a hearing loop.</p>{calendar}</section></div>''', about=ev["summary"])

    @app.get("/events/{slug}/calendar.ics")
    def calendar(slug: str, request: Request):
        ev = find(slug)
        if not ev or state(ev) not in ("on sale", "sold out"):
            return missing(request)
        shift = timedelta(0) if fixed else timedelta(hours=1)
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Lanternfield//Tickets//EN", "BEGIN:VEVENT", f"UID:{ev['id']}@lanternfield.example", f"DTSTAMP:{datetime.now():%Y%m%dT%H%M%S}",
                 f"DTSTART:{ev['start'] - shift:%Y%m%dT%H%M%S}", f"DTEND:{ev['end'] - shift:%Y%m%dT%H%M%S}", f"SUMMARY:{ev['title']}", "LOCATION:" + ", ".join(VENUES[ev["venue"]]).replace(",", "\\,"), "END:VEVENT", "END:VCALENDAR", ""]
        return Response("\r\n".join(lines), media_type="text/calendar", headers={"Content-Disposition": f'attachment; filename="{slug}.ics"'})

    def steps(n):
        return '<ol class="steps" aria-label="Order steps">' + "".join(f'<li{" aria-current=step" if i == n else ""}>{i}. {t}</li>' for i, t in enumerate(("Tickets", "Your details", "Payment"), 1)) + "</ol>"

    def choose_page(request, ev, chosen, err=None):
        rows = ""
        for t in ev["tickets"]:
            n, code = left(ev, t), t["code"]
            if n:
                opts = "".join(f'<option{" selected" if chosen.get(code) == i else ""}>{i}</option>' for i in range((min(n, LIMIT) if fixed else LIMIT) + 1))
                name = f'<label for="q_{code}">{e(t["name"])}</label>' if fixed else e(t["name"])
                box = f'<select id="q_{code}" name="q_{code}">{opts}</select>'
            else:
                name, box = e(t["name"]), "Sold out"
            rows += f'<tr><td>{name}</td><td class="n">{money(t["price"])}</td><td>{f"{n} left" if n else ""}</td><td>{box}</td></tr>'
        alert = f'<div class="alert" role="alert"><p>{e(err)}</p></div>' if err else ""
        return page(request, f'Choose tickets: {ev["title"]}', f'''{steps(1)}<h1>Choose tickets</h1><p><strong>{e(ev["title"])}</strong>, {day(ev["start"])}, {ev["start"]:%H:%M}, {VENUES[ev["venue"]][0]}</p>{alert}
<form method="post" action="/events/{ev["slug"]}/tickets"><div class="scroll"><table><thead><tr><th scope="col">Ticket</th><th scope="col" class="n">Price</th><th scope="col">Availability</th><th scope="col">Quantity</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="hint">Up to {LIMIT} tickets in one order. A booking fee of {money(FEE)} is added for each ticket.</p><p><button>Continue</button> <a class="btn alt" href="/events/{ev["slug"]}">Back to the event</a></p></form>''')

    @app.get("/events/{slug}/tickets")
    def choose(slug: str, request: Request):
        ev = find(slug)
        if not ev:
            return missing(request)
        if not open_for_sale(ev):
            flash(request, "Tickets for this event are not on sale.")
            return go(f"/events/{slug}")
        cart = sess(request).get("cart")
        return choose_page(request, ev, cart["qty"] if cart and cart["event"] == ev["id"] else {})

    @app.post("/events/{slug}/tickets")
    async def chosen(slug: str, request: Request):
        ev = find(slug)
        if not ev:
            return missing(request)
        if not open_for_sale(ev):
            flash(request, "Tickets for this event are not on sale.")
            return go(f"/events/{slug}")
        got, qty = await fields(request), {}
        for t in ev["tickets"]:
            n = whole(got.get("q_" + t["code"], "0"), 99)
            if n is None or (n and not left(ev, t)):
                return choose_page(request, ev, {}, "Please choose the number of tickets from the list.")
            if n:
                qty[t["code"]] = n
        if not qty:
            return choose_page(request, ev, qty, "Choose at least one ticket.")
        if sum(qty.values()) > LIMIT:
            return choose_page(request, ev, qty, f"You can buy up to {LIMIT} tickets in one order.")
        short = too_many(ev, qty)
        if short:
            return choose_page(request, ev, qty, short)
        old = sess(request).get("cart") or {}
        sess(request)["cart"] = {"event": ev["id"], "qty": qty, "promo": old.get("promo", []) if old.get("event") == ev["id"] else [], "details": old.get("details")}
        return go("/checkout/details")

    def too_many(ev, qty):
        for t in ev["tickets"]:
            if fixed and qty.get(t["code"], 0) > left(ev, t):
                return f'Only {left(ev, t)} {t["name"]} ticket{"s are" if left(ev, t) != 1 else " is"} left.' if left(ev, t) else f'{t["name"]} tickets are sold out.'

    def amounts(cart):
        ev = by_id(cart["event"])
        sub = rest = sum(t["price"] * cart["qty"].get(t["code"], 0) for t in ev["tickets"])
        for code in cart["promo"]:
            rest -= round(rest * CODES[code] / 100)
        return {"sub": sub, "off": sub - rest, "fee": FEE * sum(cart["qty"].values())}

    def summary(cart, promo_err=None, final=False):
        ev, a = by_id(cart["event"]), amounts(cart)
        if not fixed and not final:
            a["fee"] = FEE
        lines = "".join(f'<dt>{cart["qty"][t["code"]]} × {e(t["name"])}</dt><dd>{money(t["price"] * cart["qty"][t["code"]])}</dd>' for t in ev["tickets"] if cart["qty"].get(t["code"]))
        off = f'<dt>Discount ({cart["promo"][0]})</dt><dd>−{money(a["off"])}</dd>' if cart["promo"] else ""
        form = "" if final else f'''<h3>Discount code</h3>{field("code", "Code", "", promo_err, required=None, attrs='form="details" autocomplete="off" maxlength="20"')}<button class="alt" form="details" formaction="/checkout/promo" formnovalidate>Apply code</button>''' + (
            '<p><button class="alt" form="details" formaction="/checkout/promo/remove" formnovalidate>Remove code</button></p>' if cart["promo"] else "")
        return f'''<section class="side" aria-label="Your order"><h2>Your order</h2><p>{e(ev["title"])}<br>{day(ev["start"])}, {ev["start"]:%H:%M}</p><dl class="sum">{lines}{off}<dt>Booking fee</dt><dd>{money(a["fee"])}</dd><dt class="t">Total</dt><dd class="t">{money(a["sub"] - a["off"] + a["fee"])}</dd></dl>
<p><a href="/events/{ev["slug"]}/tickets">Change tickets</a></p>{form}</section>'''

    def cart_or_leave(request, details=False):
        cart = sess(request).get("cart")
        if not cart or not open_for_sale(by_id(cart["event"])):
            sess(request).pop("cart", None)
            flash(request, "Your order is empty. Choose an event first.")
            return None, go("/events")
        if details and not cart.get("details"):
            return None, go("/checkout/details")
        return cart, None

    def details_page(request, cart, v, errs=None, promo_err=None):
        errs = errs or {}
        return page(request, "Your details", f'''{steps(2)}<h1>Your details</h1>{problems(errs)}<div class="two"><form method="post" action="/checkout/details" class="stack" id="details">
<p>We send the tickets to this email address, so please check it.</p>{field("name", "Full name", v.get("name", ""), errs.get("name"), attrs='autocomplete="name" maxlength="80"')}
{field("email", "Email address", v.get("email", ""), errs.get("email"), "email", attrs='autocomplete="email" maxlength="120"')}{field("email2", "Repeat email address", v.get("email2", ""), errs.get("email2"), "email", attrs='autocomplete="email" maxlength="120"')}
{field("phone", "Phone number", v.get("phone", ""), errs.get("phone"), "tel", "Only used if the event changes at short notice.", 'autocomplete="tel" maxlength="24"', False)}<button>Continue to payment</button></form>{summary(cart, promo_err)}</div>''')

    @app.get("/checkout/details")
    def details(request: Request):
        cart, leave = cart_or_leave(request)
        if leave:
            return leave
        user = me(request)
        known = {"name": user["name"], "email": user["email"], "email2": user["email"], "phone": user["phone"]} if user else {}
        return details_page(request, cart, cart.get("typed") or cart.get("details") or known)

    def add_code(cart, code):
        code = code.upper()
        if not code:
            return "Enter a code first."
        if code not in CODES:
            return "This code is not valid."
        if fixed and code in cart["promo"]:
            return "This code is already applied to your order."
        cart["promo"].append(code)

    @app.post("/checkout/details")
    async def details_sent(request: Request):
        cart, leave = cart_or_leave(request)
        if leave:
            return leave
        v, errs = await fields(request), {}
        if not 2 <= len(v.get("name", "")) <= 80:
            errs["name"] = "Enter your full name."
        if not valid_email(v.get("email", "")):
            errs["email"] = "Enter an email address such as name@post.example."
        elif not valid_email(v.get("email2", "")):
            errs["email2"] = "Repeat your email address."
        elif fixed and v["email"].lower() != v["email2"].lower():
            errs["email2"] = "The two email addresses are not the same."
        if v.get("phone") and not re.fullmatch(r"\+?[\d ()-]{7,24}", v["phone"], re.A):
            errs["phone"] = "Enter a phone number using digits and spaces."
        if errs:
            return details_page(request, cart, v, errs)
        refused = add_code(cart, v["code"]) if v.get("code") else None
        if refused:
            return details_page(request, cart, v, promo_err=refused)
        cart["details"] = {k: v.get(k, "") for k in ("name", "email", "email2", "phone")}
        cart.pop("typed", None)
        return go("/checkout/payment")

    @app.get("/checkout/promo")
    def promo_reload():
        return go("/checkout/details")

    @app.post("/checkout/promo")
    async def promo(request: Request):
        cart, leave = cart_or_leave(request)
        if leave:
            return leave
        v = await fields(request)
        cart["typed"] = {k: v[k][:120] for k in ("name", "email", "email2", "phone") if k in v}
        refused = add_code(cart, v.get("code", ""))
        if refused:
            return details_page(request, cart, v, promo_err=refused)
        flash(request, "Discount applied.")
        return go("/checkout/details")

    @app.post("/checkout/promo/remove")
    async def promo_off(request: Request):
        cart, leave = cart_or_leave(request)
        if leave:
            return leave
        v = await fields(request)
        cart["typed"], cart["promo"] = {k: v[k][:120] for k in ("name", "email", "email2", "phone") if k in v}, []
        flash(request, "Discount code removed.")
        return go("/checkout/details")

    def pay_page(request, cart, v, errs=None):
        errs, a = errs or {}, amounts(cart)
        total = money(a["sub"] - a["off"] + a["fee"])
        return page(request, "Payment", f'''{steps(3)}<h1>Payment</h1><div class="note warn"><p><strong>Sandbox mode.</strong> No money moves. Pay with card number 4242 4242 4242 4242, any future expiry date and any three-digit security code.</p></div>{problems(errs)}
<div class="two"><form method="post" class="stack"><p>Tickets go to <strong>{e(cart["details"]["email"])}</strong>. <a href="/checkout/details">Change details</a></p>
{field("card", "Card number", v.get("card", ""), errs.get("card"), attrs='inputmode="numeric" autocomplete="cc-number" maxlength="23"')}{field("expiry", "Expiry date", v.get("expiry", ""), errs.get("expiry"), hint="Month and year, for example 04/30", attrs='autocomplete="cc-exp" maxlength="7"')}
{field("cvc", "Security code", "", errs.get("cvc"), attrs='inputmode="numeric" autocomplete="cc-csc" maxlength="4"')}<button>Pay {total}</button></form>{summary(cart, final=True)}</div>''')

    @app.get("/checkout/payment")
    def payment(request: Request):
        cart, leave = cart_or_leave(request, True)
        return leave or pay_page(request, cart, {})

    @app.post("/checkout/payment")
    async def paid(request: Request):
        cart, leave = cart_or_leave(request, True)
        if leave:
            last = sess(request).get("mine")
            if last and not sess(request).get("cart"):
                sess(request).pop("flash", None)
                return go("/orders/" + last[-1])
            return leave
        v, errs = await fields(request), {}
        number = re.sub(r"[ -]", "", v.get("card", ""))
        if not re.fullmatch(r"\d{13,19}", number, re.A):
            errs["card"] = "Enter the card number, 13 to 19 digits."
        elif number != "4242424242424242":
            errs["card"] = "This card was declined. In sandbox mode only the test card works."
        m = re.fullmatch(r"(0[1-9]|1[0-2]) ?/ ?(?:20)?(\d\d)", v.get("expiry", ""), re.A)
        if not m:
            errs["expiry"] = "Enter the expiry date as month and year, for example 04/30."
        elif (2000 + int(m[2]), int(m[1])) < (date.today().year, date.today().month):
            errs["expiry"] = "This card has expired."
        if not re.fullmatch(r"\d{3,4}", v.get("cvc", ""), re.A):
            errs["cvc"] = "Enter the security code, three digits on the back of the card."
        if errs:
            return pay_page(request, cart, v, errs)
        ev = by_id(cart["event"])
        short = too_many(ev, cart["qty"])
        if short:
            return choose_page(request, ev, cart["qty"], short)
        ref, d = f'LF-{lab.db["next"]}', cart["details"]
        lab.db["next"] += 1
        lab.db["orders"].append({"ref": ref, "user": sess(request).get("user"), "name": d["name"], "email": d["email"], "phone": d["phone"], "event": ev["id"], "qty": cart["qty"], **amounts(cart),
                                 "status": "paid", "placed": datetime.now(), "card": number[-4:], "arrived": set()})
        sess(request).pop("cart")
        sess(request).setdefault("mine", []).append(ref)
        flash(request, f"Thank you. Your payment was accepted and the tickets are on their way to {d['email']}.")
        return go(f"/orders/{ref}")

    def own_order(request, ref):
        o = next((o for o in lab.db["orders"] if o["ref"] == ref), None)
        if not o:
            return None
        mine = ref in sess(request).get("mine", []) or (o["user"] and o["user"] == sess(request).get("user"))
        return (o, bool(mine))

    def can_cancel(o):
        return o["status"] == "paid" and by_id(o["event"])["start"] - datetime.now() > (timedelta(hours=48) if fixed else timedelta(0))

    @app.get("/orders/{ref}")
    def order(ref: str, request: Request):
        got = own_order(request, ref)
        if fixed and not (got and got[1]) and not me(request):
            return go("/signin?next=" + quote(request.url.path))
        if not got or (fixed and not got[1]):
            return missing(request)
        o = got[0]
        ev = by_id(o["event"])
        names = {t["code"]: t for t in ev["tickets"]}
        codes = [names[c]["name"] for c, n in o["qty"].items() for _ in range(n)]
        tickets = "".join(f'<li>{e(n)}, code <strong>{ref}-{i}</strong></li>' for i, n in enumerate(codes, 1))
        lines = "".join(f'<dt>{n} × {e(names[c]["name"])}</dt><dd>{money(names[c]["price"] * n)}</dd>' for c, n in o["qty"].items())
        off = f'<dt>Discount</dt><dd>−{money(o["off"])}</dd>' if o["off"] else ""
        if o["status"] == "refunded":
            act = f'<p>This order was cancelled and {money(o["sub"] - o["off"] + o["fee"])} was refunded to the card ending {o["card"]}.</p>'
        elif can_cancel(o):
            act = f'<form method="post" action="/orders/{ref}/cancel"><button class="alt">Cancel tickets and refund</button></form>'
        else:
            act = "<p>This event has already taken place.</p>" if ev["start"] < datetime.now() else "<p>The event starts in less than 48 hours, so this order can no longer be cancelled.</p>"
        return page(request, f"Order {ref}", f'''<h1>Order {ref}</h1><p><span class="tag {"ok" if o["status"] == "paid" else "no"}">{o["status"].capitalize()}</span></p><div class="two"><div><h2><a href="/events/{ev["slug"]}">{e(ev["title"])}</a></h2>
<p>{day(ev["start"])}, {ev["start"]:%H:%M}<br>{", ".join(VENUES[ev["venue"]])}</p>{f"<h2>Tickets</h2><ul>{tickets}</ul>" if o["status"] == "paid" else ""}<h2>Cancelling</h2><p>Orders can be cancelled up to 48 hours before the event starts.</p>{act}</div>
<section class="side" aria-label="Receipt"><h2>Receipt</h2><p>{e(o["name"])}<br>{e(o["email"])}{f"<br>{e(o['phone'])}" if o["phone"] else ""}</p><p>Placed {day(o["placed"])}<br>Card ending {o["card"]}</p><dl class="sum">{lines}{off}<dt>Booking fee</dt><dd>{money(o["fee"])}</dd><dt class="t">Total paid</dt><dd class="t">{money(o["sub"] - o["off"] + o["fee"])}</dd></dl></section></div>''')

    @app.post("/orders/{ref}/cancel")
    async def cancel(ref: str, request: Request):
        got = own_order(request, ref)
        if not got or not got[1]:
            return missing(request)
        if can_cancel(got[0]):
            got[0]["status"] = "refunded"
            flash(request, "Your tickets were cancelled and the payment was refunded.")
        else:
            flash(request, "This order can no longer be cancelled.")
        return go(f"/orders/{ref}")

    @app.get("/my/tickets")
    def my_tickets(request: Request):
        stop = need(request)
        if stop:
            return stop
        mine = sorted((o for o in lab.db["orders"] if o["user"] == sess(request)["user"]), key=lambda o: by_id(o["event"])["start"], reverse=True)
        rows = "".join(f'<tr><td><a href="/orders/{o["ref"]}">{o["ref"]}</a></td><td>{e(by_id(o["event"])["title"])}</td><td>{day(by_id(o["event"])["start"])}</td><td class="n">{sum(o["qty"].values())}</td><td class="n">{money(o["sub"] - o["off"] + o["fee"])}</td><td>{o["status"].capitalize()}</td></tr>' for o in mine)
        table = f'<div class="scroll" tabindex="0" role="region" aria-label="Orders"><table><thead><tr><th scope="col">Order</th><th scope="col">Event</th><th scope="col">Date</th><th scope="col" class="n">Tickets</th><th scope="col" class="n">Total</th><th scope="col">Status</th></tr></thead><tbody>{rows}</tbody></table></div>'
        return page(request, "My tickets", f'<h1>My tickets</h1>{table if mine else "<p>You have not bought any tickets yet.</p>"}<p><a class="btn" href="/events">Find an event</a></p>')

    def signin_page(request, v, err=None):
        after = local_path(v.get("next"), "")
        return page(request, "Sign in", f'''<h1>Sign in</h1>{f'<div class="alert" role="alert"><p>{err}</p></div>' if err else ""}<form method="post" action="/signin" class="stack"><input type="hidden" name="next" value="{e(after)}">
{field("email", "Email address", v.get("email", ""), kind="email", attrs='autocomplete="username"')}{field("password", "Password", kind="password", attrs='autocomplete="current-password"')}<button>Sign in</button></form>
<p>New here? <a href="/register">Create an account</a>. You can also buy tickets without one.</p><p>Lost your password? <a href="/contact">Ask the box office</a> to reset it.</p>''')

    @app.get("/signin")
    def signin(request: Request):
        return go("/") if me(request) else signin_page(request, {"next": request.query_params.get("next", "")})

    def enter(request, key):
        s = sess(request)
        s["user"], s["_rotate"] = key, True

    @app.post("/signin")
    async def signed(request: Request):
        v = await fields(request)
        for key, u in lab.db["users"].items():
            if u["email"] == v.get("email", "").lower() and u["password"] == v.get("password"):
                enter(request, key)
                return go(local_path(v.get("next"), "/organiser" if u["role"] == "organiser" else "/my/tickets"))
        return signin_page(request, v, "The email address or the password is not correct.")

    @app.post("/signout")
    async def signout(request: Request):
        sess(request).clear()
        return go("/")

    def register_page(request, v, errs=None):
        errs = errs or {}
        return page(request, "Create an account", f'''<h1>Create an account</h1>{problems(errs)}<form method="post" class="stack">{field("name", "Full name", v.get("name", ""), errs.get("name"), attrs='autocomplete="name" maxlength="80"')}
{field("email", "Email address", v.get("email", ""), errs.get("email"), "email", attrs='autocomplete="email" maxlength="120"')}{field("password", "Password", "", errs.get("password"), "password", "At least 10 characters, with a letter and a digit.", 'autocomplete="new-password" minlength="10" maxlength="100"')}
<button>Create account</button></form><p>Already have an account? <a href="/signin">Sign in</a>.</p>''')

    @app.get("/register")
    def register(request: Request):
        return go("/account") if me(request) else register_page(request, {})

    @app.post("/register")
    async def registered(request: Request):
        v, errs = await fields(request), {}
        if not 2 <= len(v.get("name", "")) <= 80:
            errs["name"] = "Enter your full name."
        if not valid_email(v.get("email", "")):
            errs["email"] = "Enter an email address such as name@post.example."
        elif any(u["email"] == v["email"].lower() for u in lab.db["users"].values()):
            errs["email"] = "This email address cannot be used. Sign in if you already have an account."
        if not re.search(r"(?=.*[A-Za-z])(?=.*\d).{10,100}", v.get("password", "")):
            errs["password"] = "Choose a password of at least 10 characters with a letter and a digit."
        if errs:
            return register_page(request, v, errs)
        key = f'u{len(lab.db["users"]) + 1}'
        lab.db["users"][key] = {"name": v["name"], "email": v["email"].lower(), "phone": "", "password": v["password"], "role": "visitor"}
        enter(request, key)
        flash(request, "Your account is ready.")
        return go("/my/tickets")

    def account_page(request, v, errs=None):
        errs = errs or {}
        return page(request, "Account", f'''<h1>Account</h1>{problems(errs)}<form method="post" class="stack"><p>Signed in as <strong>{e(me(request)["email"])}</strong></p>{field("name", "Full name", v["name"], errs.get("name"), attrs='autocomplete="name" maxlength="80"')}
{field("phone", "Phone number", v["phone"], errs.get("phone"), "tel", attrs='autocomplete="tel" maxlength="24"', required=False)}<button>Save changes</button></form>''')

    @app.get("/account")
    def account(request: Request):
        return need(request) or account_page(request, me(request))

    @app.post("/account")
    async def account_saved(request: Request):
        stop = need(request)
        if stop:
            return stop
        v, errs = {"name": "", "phone": "", **await fields(request)}, {}
        if not 2 <= len(v["name"]) <= 80:
            errs["name"] = "Enter your full name."
        if v["phone"] and not re.fullmatch(r"\+?[\d ()-]{7,24}", v["phone"], re.A):
            errs["phone"] = "Enter a phone number using digits and spaces."
        if errs:
            return account_page(request, v, errs)
        me(request).update(name=v["name"], phone=v["phone"])
        flash(request, "Your changes were saved.")
        return go("/account")

    @app.get("/help")
    def help_page(request: Request):
        return page(request, "Help and ticket rules", f'''<h1>Help and ticket rules</h1><h2>Booking fee</h2><p>We add {money(FEE)} for each ticket. The fee is shown in the order before you pay, and the total does not change after that.</p>
<h2>Discount codes</h2><p>A code takes a percentage off the ticket price, not off the booking fee. A code can be used once per order.</p>
<h2>How many tickets can I buy?</h2><p>Up to {LIMIT} tickets in one order, as long as there are enough left.</p>
<h2>Can I cancel?</h2><p>Yes, up to 48 hours before the event starts. Open the order in My tickets and choose Cancel tickets and refund. After that the tickets cannot be refunded.</p>
<h2>What if an event is cancelled?</h2><p>We refund the full amount to every ticket holder within five working days, and no more tickets are sold.</p><h2>Access</h2><p>All four venues have step-free access and a hearing loop. Tell the box office if you need a companion seat.</p>''')

    @app.get("/privacy")
    def privacy(request: Request):
        return page(request, "Privacy", '''<h1>Privacy</h1><p>We keep your name, email address and phone number with your order so that we can send tickets and tell you about changes. The organiser of an event sees the names and email addresses of the people who hold tickets for it.</p>
<h2>How long we keep it</h2><p>Orders are removed two years after the event. You can ask for your data to be removed earlier through the <a href="/contact">contact page</a>.</p><h2>Cookies</h2><p>One cookie keeps you signed in and remembers your order. There is no advertising and no tracking.</p>''')

    def contact_page(request, v, errs=None):
        errs = errs or {}
        return page(request, "Contact", f'''<h1>Contact the box office</h1><p>Open Tuesday to Saturday, 11:00 to 17:00, at 4 Weir Lane, Port Elwin.</p>{problems(errs)}<form method="post" class="stack">{field("name", "Your name", v.get("name", ""), errs.get("name"), attrs='autocomplete="name" maxlength="80"')}
{field("email", "Email address", v.get("email", ""), errs.get("email"), "email", attrs='autocomplete="email" maxlength="120"')}{field("text", "Message", v.get("text", ""), errs.get("text"), "textarea", attrs='maxlength="1500"')}<button>Send message</button></form>''')

    @app.get("/contact")
    def contact(request: Request):
        user = me(request)
        return contact_page(request, {"name": user["name"], "email": user["email"]} if user else {})

    @app.post("/contact")
    async def contacted(request: Request):
        v, errs = await fields(request), {}
        if not v.get("name"):
            errs["name"] = "Enter your name."
        if not valid_email(v.get("email", "")):
            errs["email"] = "Enter an email address such as name@post.example."
        if not 5 <= len(v.get("text", "")) <= 1500:
            errs["text"] = "Write a message of 5 to 1,500 characters."
        if errs:
            return contact_page(request, v, errs)
        lab.db["messages"].append(v)
        flash(request, "Thank you. The box office answers within two working days.")
        return go("/contact")

    def own_events(request):
        return sorted((v for v in lab.db["events"] if v["owner"] == sess(request)["user"]), key=lambda v: v["start"])

    def orders_of(ids):
        return [o for o in lab.db["orders"] if o["event"] in ids]

    def net(orders):
        return sum(o["sub"] - o["off"] for o in orders if not fixed or o["status"] == "paid")

    @app.get("/organiser")
    def organiser(request: Request):
        stop = need(request, "organiser")
        if stop:
            return stop
        evs = own_events(request)
        rows = ""
        for v in evs:
            os = orders_of([v["id"]])
            sold, cap = sum(sum(o["qty"].values()) for o in os if o["status"] == "paid"), sum(t["capacity"] for t in v["tickets"])
            change = f'<a href="/organiser/events/{v["id"]}/edit" aria-label="Edit {e(v["title"])}">Edit</a>' if state(v) in ("on sale", "sold out") else ""
            rows += f'<tr><th scope="row"><a href="/events/{v["slug"]}">{e(v["title"])}</a></th><td>{day(v["start"])}</td><td>{state(v).capitalize()}</td><td class="n">{sold} of {cap}</td><td class="n">{money(net(os))}</td><td><a href="/organiser/events/{v["id"]}/attendees" aria-label="Attendees of {e(v["title"])}">Attendees</a></td><td>{change}</td></tr>'
        every = orders_of([v["id"] for v in evs])
        return page(request, "Organiser area", f'''<h1>Organiser area</h1><p>Elwin Arts Collective</p><ul class="tiles"><li>Events<strong>{len(evs)}</strong></li><li>Tickets sold<strong>{sum(sum(o["qty"].values()) for o in every if o["status"] == "paid")}</strong></li><li>Net income<strong>{money(net(every))}</strong></li></ul>
<p class="hint">Net income is what ticket holders paid after discounts and refunds, without booking fees.</p><p><a class="btn" href="/organiser/events/new">Add an event</a> <a class="btn alt" href="/organiser/orders">All orders</a></p>
<div class="scroll" tabindex="0" role="region" aria-label="Your events"><table><caption>Your events</caption><thead><tr><th scope="col">Event</th><th scope="col">Date</th><th scope="col">Status</th><th scope="col" class="n">Sold</th><th scope="col" class="n">Net income</th><th scope="col">People</th><th scope="col">Change</th></tr></thead><tbody>{rows}</tbody></table></div>''')

    @app.get("/organiser/orders")
    def organiser_orders(request: Request):
        stop = need(request, "organiser")
        if stop:
            return stop
        os = sorted(orders_of([v["id"] for v in own_events(request)]), key=lambda o: o["ref"], reverse=True)
        sums = {s: sum(o["sub"] - o["off"] for o in os if o["status"] == s) for s in ("paid", "refunded")}
        rows = "".join(f'<tr><td>{o["ref"]}</td><td>{day(o["placed"])}</td><td>{e(by_id(o["event"])["title"])}</td><td>{e(o["name"])}</td><td class="n">{sum(o["qty"].values())}</td><td class="n">{money(o["sub"] - o["off"])}</td><td>{o["status"].capitalize()}</td></tr>' for o in os)
        return page(request, "Orders", f'''<p><a href="/organiser">Organiser area</a></p><h1>Orders</h1><div class="scroll" tabindex="0" role="region" aria-label="Orders"><table><thead><tr><th scope="col">Order</th><th scope="col">Placed</th><th scope="col">Event</th><th scope="col">Name</th><th scope="col" class="n">Tickets</th><th scope="col" class="n">Amount</th><th scope="col">Status</th></tr></thead><tbody>{rows}</tbody>
<tfoot><tr><th scope="row" colspan="5">Paid orders</th><td class="n">{money(sums["paid"])}</td><td></td></tr><tr><th scope="row" colspan="5">Refunded orders</th><td class="n">{money(sums["refunded"])}</td><td></td></tr></tfoot></table></div><p class="hint">Amounts are after discounts and without booking fees.</p>''')

    def own_event(request, id):
        ev = by_id(whole(id) or 0)
        return ev if ev and ev["owner"] == sess(request)["user"] else None

    def people(ev):
        return [{"code": f'{o["ref"]}-{i}', "name": o["name"], "email": o["email"], "ticket": n, "arrived": i in o["arrived"]} for o in orders_of([ev["id"]]) if o["status"] == "paid"
                for i, n in enumerate((t["name"] for c, k in o["qty"].items() for t in ev["tickets"] if t["code"] == c for _ in range(k)), 1)]

    @app.get("/organiser/events/{id}/attendees")
    def attendees(id: str, request: Request):
        stop = need(request, "organiser")
        ev = None if stop else own_event(request, id)
        if stop or not ev:
            return stop or missing(request)
        found = people(ev)
        rows = "".join(f'''<tr><td>{p["code"]}</td><td>{e(p["name"])}</td><td>{e(p["email"])}</td><td>{e(p["ticket"])}</td><td>{"Arrived" if p["arrived"] else "Not yet"}</td><td><form method="post" action="/organiser/events/{ev["id"]}/arrive"><input type="hidden" name="code" value="{p["code"]}"><button class="alt" aria-label="{"Undo arrival" if p["arrived"] else "Mark arrived"}: {p["code"]}">{"Undo" if p["arrived"] else "Mark arrived"}</button></form></td></tr>''' for p in found)
        table = f'<div class="scroll" tabindex="0" role="region" aria-label="Attendees"><table><thead><tr><th scope="col">Ticket code</th><th scope="col">Name</th><th scope="col">Email</th><th scope="col">Ticket</th><th scope="col">Door</th><th scope="col">Action</th></tr></thead><tbody>{rows}</tbody></table></div>' if found else "<p>Nobody has bought a ticket yet.</p>"
        return page(request, f'Attendees: {ev["title"]}', f'''<p><a href="/organiser">Organiser area</a></p><h1>Attendees: {e(ev["title"])}</h1><p>{len(found)} ticket{"" if len(found) == 1 else "s"}, {sum(p["arrived"] for p in found)} arrived.</p><p><a class="btn alt" href="/organiser/events/{ev["id"]}/attendees.csv">Download the list (CSV)</a></p>{table}''')

    @app.post("/organiser/events/{id}/arrive")
    async def arrive(id: str, request: Request):
        stop = need(request, "organiser")
        ev = None if stop else own_event(request, id)
        if stop or not ev:
            return stop or missing(request)
        m = re.fullmatch(r"(LF-\d+)-(\d{1,2})", (await fields(request)).get("code", ""), re.A)
        o = next((o for o in orders_of([ev["id"]]) if m and o["ref"] == m[1] and o["status"] == "paid" and 1 <= int(m[2]) <= sum(o["qty"].values())), None)
        if not o:
            return missing(request)
        o["arrived"] ^= {int(m[2])}
        flash(request, f"Ticket {m[0]} was updated.")
        return go(f"/organiser/events/{id}/attendees")

    @app.get("/organiser/events/{id}/attendees.csv")
    def attendees_csv(id: str, request: Request):
        stop = need(request, "organiser")
        ev = None if stop else own_event(request, id)
        if stop or not ev:
            return stop or missing(request)
        rows = [{"Ticket code": p["code"], "Name": p["name"], "Email": p["email"], "Ticket": p["ticket"], "Arrived": "yes" if p["arrived"] else "no"} for p in people(ev)]
        head = ["Ticket code", "Name", "Email", "Ticket", "Arrived"] if fixed else list(rows[0])
        out = io.StringIO()
        w = csv.DictWriter(out, head)
        w.writeheader()
        w.writerows({k: "'" + v if v[:1] in "=+-@" else v for k, v in r.items()} for r in rows)
        return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="attendees-{ev["slug"]}.csv"', "Cache-Control": "no-store"})

    def event_form(request, ev, v, errs=None):
        errs, title = errs or {}, f'Edit: {ev["title"]}' if ev else "Add an event"
        return page(request, title, f'''<p><a href="/organiser">Organiser area</a></p><h1>{e(title)}</h1>{problems(errs)}<form method="post" class="stack">{field("title", "Title", v.get("title", ""), errs.get("title"), attrs='maxlength="80"')}
{choice("category", "Kind", [(c, c) for c in CATEGORIES], v.get("category", ""), errs.get("category"))}{choice("venue", "Venue", [(k, n) for k, (n, _) in VENUES.items()], v.get("venue", ""), errs.get("venue"))}
{field("date", "Date", v.get("date", ""), errs.get("date"), "date")}{field("start", "Start time", v.get("start", ""), errs.get("start"), "time")}{field("end", "End time", v.get("end", ""), errs.get("end"), "time")}
{field("summary", "Description", v.get("summary", ""), errs.get("summary"), "textarea", attrs='maxlength="400"')}''' + ("" if ev else f'''{field("price", "Ticket price in euros", v.get("price", ""), errs.get("price"), hint="For example 12.50", attrs='inputmode="decimal" maxlength="7"')}
{field("capacity", "Number of tickets", v.get("capacity", ""), errs.get("capacity"), "number", attrs='min="1" max="500"')}''') + f'<button>{"Save changes" if ev else "Publish event"}</button> <a class="btn alt" href="/organiser">Cancel</a></form>')

    def check_event(v, new):
        errs = {}
        if not 3 <= len(v.get("title", "")) <= 80:
            errs["title"] = "Enter a title of 3 to 80 characters."
        if v.get("category") not in CATEGORIES:
            errs["category"] = "Choose a kind."
        if v.get("venue") not in VENUES:
            errs["venue"] = "Choose a venue."
        when = a_date(v.get("date"))
        if not when or when <= date.today():
            errs["date"] = "Choose a date after today."
        for k in ("start", "end"):
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v.get(k, ""), re.A):
                errs[k] = f"Enter the {k} time."
        if not {"start", "end"} & set(errs) and v["end"] <= v["start"]:
            errs["end"] = "The end time must be after the start time."
        if not 20 <= len(v.get("summary", "")) <= 400:
            errs["summary"] = "Write a description of 20 to 400 characters."
        if new:
            if not re.fullmatch(r"\d{1,3}([.,]\d{2})?", v.get("price", ""), re.A) or float(v["price"].replace(",", ".")) < 1:
                errs["price"] = "Enter a price from 1.00 to 999.99."
            if not 1 <= (whole(v.get("capacity")) or 0) <= 500:
                errs["capacity"] = "Enter a number from 1 to 500."
        return errs

    @app.get("/organiser/events/new")
    def new_event(request: Request):
        return need(request, "organiser") or event_form(request, None, {})

    @app.post("/organiser/events/new")
    async def add_event(request: Request):
        stop = need(request, "organiser")
        if stop:
            return stop
        v = await fields(request)
        errs = check_event(v, True)
        if errs:
            return event_form(request, None, v, errs)
        id = max(x["id"] for x in lab.db["events"]) + 1
        base = re.sub(r"[^a-z0-9]+", "-", v["title"].lower()).strip("-") or "event"
        d = a_date(v["date"])
        lab.db["events"].append({"id": id, "slug": base if not find(base) else f"{base}-{id}", "title": v["title"], "category": v["category"], "venue": v["venue"], "start": datetime.combine(d, time.fromisoformat(v["start"])),
                                 "end": datetime.combine(d, time.fromisoformat(v["end"])), "summary": v["summary"], "owner": sess(request)["user"], "status": "on sale",
                                 "tickets": [{"code": "std", "name": "Standard", "price": round(float(v["price"].replace(",", ".")) * 100), "capacity": int(v["capacity"]), "held": 0}]})
        flash(request, "The event was published.")
        return go("/organiser")

    @app.get("/organiser/events/{id}/edit")
    def edit_event(id: str, request: Request):
        stop = need(request, "organiser")
        ev = None if stop else own_event(request, id)
        if stop or not ev or state(ev) not in ("on sale", "sold out"):
            return stop or missing(request)
        return event_form(request, ev, {**ev, "date": f'{ev["start"]:%Y-%m-%d}', "start": f'{ev["start"]:%H:%M}', "end": f'{ev["end"]:%H:%M}'})

    @app.post("/organiser/events/{id}/edit")
    async def save_event(id: str, request: Request):
        stop = need(request, "organiser")
        ev = None if stop else own_event(request, id)
        if stop or not ev or state(ev) not in ("on sale", "sold out"):
            return stop or missing(request)
        v = await fields(request)
        errs = check_event(v, False)
        if errs:
            return event_form(request, ev, v, errs)
        d = a_date(v["date"])
        ev.update(title=v["title"], category=v["category"], venue=v["venue"], summary=v["summary"], start=datetime.combine(d, time.fromisoformat(v["start"])), end=datetime.combine(d, time.fromisoformat(v["end"])))
        flash(request, "The event was saved.")
        return go("/organiser")

    return app
