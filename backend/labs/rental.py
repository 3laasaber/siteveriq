"""Marejada Stays: holiday homes on a map, a booking wizard and a sandbox payment page."""

import re
from datetime import date, timedelta
from urllib.parse import quote, urlencode
from zlib import crc32

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess, valid_email

ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#1d3557"/>'
        '<path d="M4 20q4-5 8 0t8 0 8 0" stroke="#ffb703" stroke-width="3" fill="none"/><path d="M9 14l7-7 7 7" stroke="#fff" stroke-width="3" fill="none"/></svg>')
AREAS = {"harbour": "Old Harbour", "cliffs": "Punta Cliffs", "pines": "Pine Bay"}
EXTRAS = {"linen": ("Beach towels and extra linen", 18), "cot": ("Baby cot and high chair", 12), "late": ("Late check-out until 2 pm", 35), "bikes": ("Two bicycles for the whole stay", 40)}
#        slug, name, area, sleeps, bedrooms, price, cleaning, score, x, y, text, amenities, booked (start, nights)
RAW = [
    ("casa-tamarindo", "Casa Tamarindo", "harbour", 4, 2, 120, 45, 4.8, 22, 62, "A bright corner flat above the fish market, two minutes from the ferry.", "Balcony, Wi-Fi, Washing machine", [(12, 5), (40, 6)]),
    ("mirador-del-faro", "Mirador del Faro", "cliffs", 6, 3, 245, 70, 4.9, 71, 18, "A terraced house beside the lighthouse with sunset views from every room.", "Sea view, Parking, Fireplace", [(20, 7)]),
    ("patio-azul", "Patio Azul", "harbour", 2, 1, 95, 30, 4.6, 34, 71, "A blue-tiled studio around a shared courtyard, quiet at night.", "Courtyard, Wi-Fi", [(9, 4), (33, 5)]),
    ("pinar-alto", "Pinar Alto", "pines", 8, 4, 310, 95, 4.7, 52, 83, "A long wooden house between the pines with its own pool.", "Pool, Parking, Barbecue", [(25, 10)]),
    ("la-buhardilla", "La Buhardilla", "harbour", 2, 1, 78, 25, 4.4, 15, 48, "A small attic with a big skylight, on the third floor without a lift.", "Wi-Fi, Air conditioning", [(15, 3)]),
    ("villa-salitre", "Villa Salitre", "cliffs", 10, 5, 540, 140, 5.0, 84, 34, "A white villa above a private cove, with room for two families.", "Pool, Sea view, Parking", [(18, 14)]),
    ("cala-menta", "Cala Menta", "pines", 5, 2, 164, 55, 4.5, 63, 68, "A garden bungalow, ten minutes on foot from the sandy bay.", "Garden, Pets welcome, Parking", [(30, 7)]),
    ("el-astillero", "El Astillero", "harbour", 4, 2, 135, 45, 4.3, 27, 84, "A converted boat workshop with high ceilings and a long table.", "Workspace, Wi-Fi, Washing machine", [(11, 6)]),
    ("torre-vigia", "Torre Vigía", "cliffs", 3, 1, 210, 50, 4.9, 90, 56, "An old watchtower on three floors, reached by a stone path.", "Sea view, Fireplace", [(22, 4)]),
    ("refugio-duna", "Refugio Duna", "pines", 6, 3, 99, 60, 4.1, 44, 57, "A simple cabin behind the dunes with bunk beds and an outdoor shower.", "Barbecue, Pets welcome", [(14, 5)]),
]
HOMES = {r[0]: dict(zip(("slug", "name", "area", "sleeps", "bedrooms", "price", "cleaning", "score", "x", "y", "text", "amenities", "booked"), r)) for r in RAW}
for n, h in enumerate(HOMES.values()):
    h["access"] = {"door_code": str(4000 + crc32(h["slug"].encode()) % 5999), "host_phone": f"+34 600 000 {310 + n * 7}"}
HELP = [("When do I get the door code?", "We share the door code and the host's phone number 48 hours before you arrive, and only with the person who booked."),
        ("Is there a discount for longer stays?", "Yes. Stay 7 nights or more and we take 10% off the nightly rate. The cleaning fee and extras are not discounted."),
        ("How many people can stay?", "Never more than the number of guests shown on the home's page. This is a fire safety rule and the host can refuse entry."),
        ("When is my booking confirmed?", "As soon as your payment is approved. Until then the trip shows Awaiting payment."),
        ("Can I change the extras?", "Yes, at any point before you pay. Go back to the Extras step and tick or untick what you need.")]
STATES = {"awaiting": "Awaiting payment", "confirmed": "Confirmed", "completed": "Completed", "cancelled": "Cancelled"}


def iso(offset: int) -> str:
    return (date.today() + timedelta(offset)).isoformat()


def nice(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d.day} {d:%b %Y}"


def seed():
    trips = {
        "MS-1041": dict(ref="MS-1041", who=1, home="cala-menta", checkin=iso(-70), checkout=iso(-66), guests=4, extras=["linen"], name="Elena Prats", phone="+34 600 000 111", total=729, status="completed"),
        "MS-1042": dict(ref="MS-1042", who=2, home="patio-azul", checkin=iso(27), checkout=iso(30), guests=2, extras=[], name="Jonas Weidel", phone="+49 151 000 0222", total=315, status="confirmed"),
        "MS-1043": dict(ref="MS-1043", who=1, home="torre-vigia", checkin=iso(44), checkout=iso(47), guests=2, extras=["late"], name="Elena Prats", phone="+34 600 000 111", total=715, status="confirmed"),
    }
    return dict(people={1: dict(name="Elena Prats", email="elena@marejada.example", pw="Oleaje-2026!", phone="+34 600 000 111"),
                        2: dict(name="Jonas Weidel", email="jonas@marejada.example", pw="Brisa-2026!", phone="+49 151 000 0222")}, trips=trips)


def picture(slug: str) -> str:
    n = crc32(slug.encode())
    sky, wall, roof = ("#bfe0ee", "#ffd9a8", "#f6c6b8", "#c9e4d3")[n % 4], ("#fff7ea", "#f3e3cf", "#e4edf2")[n // 7 % 3], ("#b5483a", "#2f5d73", "#7a5a3a")[n // 11 % 3]
    w = 120 + n % 90
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 240"><rect width="400" height="240" fill="{sky}"/><circle cx="{60 + n % 280}" cy="52" r="24" fill="#fff3b8"/>'
            f'<path d="M0 176q50-16 100 0t100 0 100 0 100 0v64H0z" fill="#3b7ea1"/><rect x="{200 - w // 2}" y="100" width="{w}" height="86" fill="{wall}"/>'
            f'<path d="M{190 - w // 2} 102L200 {48 + n % 20}L{210 + w // 2} 102z" fill="{roof}"/><rect x="190" y="142" width="22" height="44" fill="{roof}"/><path d="M0 190q100-14 400 6v44H0z" fill="#d9c48f"/></svg>')


def create_app(fixed: bool = False):
    lab = Lab("rental", fixed, "marejada_s", seed, ICON)
    app = lab.app
    app.state.lab = lab
    css, js = lab.asset("rental.css", "site.css"), lab.asset("rental.js", "site.js")

    def me(request):
        return lab.db["people"].get(sess(request).get("uid"))

    def money(n):
        return f"€{n:,}"

    def page(request, title, body, code=200, kind="page", script=False):
        s, user, path = sess(request), me(request), request.url.path
        links = [("/stays", "Map and list"), ("/saved", "Saved"), ("/help", "Help")]
        if user:
            links.insert(2, ("/trips", "Trips"))
        rail = "".join(f'<a href="{h}"{" aria-current=page" if path == h else ""}>{x}</a>' for h, x in links)
        who = (f'<a href="/account"{" aria-current=page" if path == "/account" else ""}>{e(user["name"])}</a><form method="post" action="/signout"><button>Sign out</button></form>' if user
               else f'<a href="/signin"{" aria-current=page" if path == "/signin" else ""}>Sign in</a>')
        flash = s.pop("flash", None)
        note = f'<p class="flash" role="status">{e(flash)}</p>' if flash else ""
        return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)} – Marejada Stays</title>
<meta name="description" content="Holiday homes in Old Harbour, Punta Cliffs and Pine Bay. Compare them on the map and book by the night."><link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}">{f'<script src="{js}" defer></script>' if script else ""}</head>
<body class="{kind}"><a class="skip" href="#content">Skip to content</a><header class="rail"><a class="logo" href="/">Marejada<span>Stays</span></a><nav aria-label="Main">{rail}</nav><div class="who">{who}</div></header>
<div class="stage"><main id="content">{note}{body}</main><footer>Marejada Stays, a small team in Old Harbour. <a href="/terms">Booking terms</a> <a href="/help">Help</a></footer></div></body></html>""", code, headers={"Cache-Control": "no-store"} if user else None)

    def missing(request):
        return page(request, "Not found", '<h1>There is nothing at this address</h1><p>The home may have been removed. <a href="/stays">See all homes</a></p>', 404)

    lab.not_found = missing
    lab.crash_page = lambda request, error: page(request, "Problem", "<h1>That did not work</h1><p>The problem is on our side. Please try again later.</p>", 500)

    def need(request):
        if me(request):
            return None
        url = request.url
        return go("/signin?next=" + quote(url.path + (f"?{url.query}" if url.query else "") if request.method == "GET" else "/", safe=""))

    def alert(errs):
        return f'<div class="alert" role="alert">{"".join(f"<p>{e(x)}</p>" for x in errs)}</div>' if errs else ""

    def box(name, label, value="", kind="text", extra=""):
        return f'<div class="box"><label for="{name}">{label}</label><input id="{name}" name="{name}" type="{kind}" value="{e(value)}" {extra}></div>'

    def date_boxes(a="", b=""):
        limits = f'min="{iso(0)}" max="{iso(365)}"'
        return box("checkin", "Check-in", a, "date", limits) + box("checkout", "Check-out", b, "date", limits)

    # --- rules

    def date_problem(a, b):
        try:
            first, last = date.fromisoformat(a), date.fromisoformat(b)
        except ValueError:
            first = None
        if not first or not (len(a) == len(b) == 10 and "W" not in a + b):
            return "Choose both a check-in and a check-out date."
        if first < date.today():
            return "The check-in date is in the past."
        if last <= first:
            return "The check-out date must be after the check-in date."
        if (last - first).days > 30:
            return "Homes can be booked for up to 30 nights."
        if last > date.today() + timedelta(365):
            return "Homes can be booked up to one year ahead."
        return None

    def periods(slug):
        held = [(iso(a), iso(a + n)) for a, n in HOMES[slug]["booked"]]
        return sorted(held + [(t["checkin"], t["checkout"]) for t in lab.db["trips"].values() if t["home"] == slug and t["status"] in ("awaiting", "confirmed") and t["checkout"] > iso(0)])

    def free(slug, a, b):
        if fixed:
            return not any(a < end and start < b for start, end in periods(slug))
        return not any(start <= a < end for start, end in periods(slug))

    def price(home, a, b, extras=()):
        nights = (date.fromisoformat(b) - date.fromisoformat(a)).days
        rent = nights * home["price"]
        lines = [(f'{nights} night{"s" if nights != 1 else ""} × {money(home["price"])}', rent)]
        if nights >= 7 if fixed else nights > 7:
            lines.append(("Weekly discount, 10%", -round(rent * 0.1)))
        lines.append(("Cleaning fee", home["cleaning"]))
        lines += [EXTRAS[x] for x in extras]
        return lines, sum(n for _, n in lines)

    def bill(lines, total, sign="€"):
        rows = "".join(f'<div><span>{e(a)}</span><span>{"−" if n < 0 else ""}{sign}{abs(n):,}</span></div>' for a, n in lines)
        return f'<div class="bill">{rows}<div class="sum"><span>Total</span><span>{sign}{total:,}</span></div></div>'

    # --- search

    @app.get("/")
    def home(request: Request):
        areas = "".join(f'<option value="{k}">{x}</option>' for k, x in AREAS.items())
        picks = "".join(f'<a class="tile" href="/stays/{k}"><img src="/img/{k}.svg" alt="Illustration of {e(HOMES[k]["name"])}" width="400" height="240"><span>{e(HOMES[k]["name"])}</span><small>{AREAS[HOMES[k]["area"]]}, {money(HOMES[k]["price"])} a night</small></a>' for k in ("mirador-del-faro", "patio-azul", "cala-menta"))
        return page(request, "Homes by the sea", f"""<section class="cover"><h1>Ten homes, one stretch of coast</h1><form class="finder" action="/stays">{date_boxes()}{box("guests", "Guests", 2, "number", 'min="1" max="16"')}
<div class="box"><label for="area">Area</label><select id="area" name="area"><option value="">Anywhere</option>{areas}</select></div><button class="go">Show homes</button></form></section>
<h2>Picked by the team</h2><div class="tiles">{picks}</div><p class="aside">Stay 7 nights or more and save 10% on the nightly rate.</p>""", kind="front")

    @app.get("/stays")
    def stays(request: Request):
        q = request.query_params
        areas = "".join(f'<option value="{k}"{" selected" if q.get("area") == k else ""}>{x}</option>' for k, x in AREAS.items())
        sorts = "".join(f'<option value="{k}"{" selected" if q.get("sort") == k else ""}>{x}</option>' for k, x in (("", "Recommended"), ("price", "Price, low to high"), ("price_down", "Price, high to low"), ("score", "Guest score")))
        body = f"""<div class="split"><section class="list" aria-labelledby="t"><div class="head"><h1 id="t">Homes to stay in</h1><button id="open-filters" class="line" type="button">Filters and sorting</button></div>
<p id="summary" role="status">Loading homes…</p><ul id="homes"></ul></section><section class="map" id="map" aria-label="Map of the homes"><span class="land l1">Old Harbour</span><span class="land l2">Punta Cliffs</span><span class="land l3">Pine Bay</span></section></div>
<dialog id="filters" class="drawer" aria-labelledby="ft"><form action="/stays"><div class="head"><h2 id="ft">Filters</h2><button type="button" class="line" data-close>Close</button></div>
{date_boxes(q.get("checkin", ""), q.get("checkout", ""))}{box("guests", "Guests", q.get("guests", ""), "number", 'min="1" max="16"')}{box("max", "Highest price per night (€)", q.get("max", ""), "number", 'min="1" max="2000"')}
<div class="box"><label for="area">Area</label><select id="area" name="area"><option value="">Anywhere</option>{areas}</select></div><div class="box"><label for="sort">Sort by</label><select id="sort" name="sort">{sorts}</select></div><button class="go">Show homes</button> <a href="/stays">Clear all</a></form></dialog>
<dialog id="preview" class="drawer" aria-labelledby="pt"><div class="head"><h2 id="pt">Home</h2><button type="button" class="line" data-close>Close</button></div><div id="preview-body"></div></dialog>"""
        return page(request, "Map and list", body, kind="mapped", script=True)

    @app.get("/api/homes")
    def api_homes(request: Request, checkin: str = "", checkout: str = "", guests: str = "", max: str = "", area: str = "", sort: str = ""):
        rows = list(HOMES.values())
        if checkin or checkout:
            wrong = date_problem(checkin, checkout)
            if wrong:
                return JSONResponse({"error": wrong}, 422)
            rows = [h for h in rows if free(h["slug"], checkin, checkout)]
        for value, keep in ((guests, lambda h, n: h["sleeps"] >= n), (max, lambda h, n: h["price"] <= n)):
            if value:
                if not re.fullmatch(r"\d{1,5}", value):
                    return JSONResponse({"error": "Use whole numbers for guests and price."}, 422)
                rows = [h for h in rows if keep(h, int(value))]
        if area:
            rows = [h for h in rows if h["area"] == area]
        if sort in ("price", "price_down"):
            rows.sort(key=lambda h: h["price"] if fixed else str(h["price"]), reverse=sort == "price_down")
        elif sort == "score":
            rows.sort(key=lambda h: -h["score"])
        saved = sess(request).get("saved", [])
        query = f"?checkin={checkin}&checkout={checkout}" + (f"&guests={guests}" if guests else "") if checkin else ""
        public = ("slug", "name", "sleeps", "bedrooms", "price", "score", "x", "y", "text")
        found = [{**{k: h[k] for k in public}, "area": AREAS[h["area"]], "url": f'/stays/{h["slug"]}{query}', "saved": h["slug"] in saved, **({} if fixed else h["access"])} for h in rows]
        return JSONResponse({"homes": found}, headers={"Cache-Control": "no-store"})

    @app.post("/api/saved/{slug}")
    def save(slug: str, request: Request):
        if slug not in HOMES:
            return JSONResponse({"error": "Unknown home"}, 404)
        s = sess(request)
        saved = s.setdefault("saved", [])
        saved.remove(slug) if slug in saved else saved.append(slug)
        return JSONResponse({"saved": slug in saved})

    @app.get("/img/{name}.svg")
    def image(name: str, request: Request):
        return Response(picture(name), media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"}) if name in HOMES else missing(request)

    @app.get("/saved")
    def saved_page(request: Request):
        tiles = "".join(f'<a class="tile" href="/stays/{k}"><img src="/img/{k}.svg" alt="Illustration of {e(HOMES[k]["name"])}" width="400" height="240"><span>{e(HOMES[k]["name"])}</span><small>{money(HOMES[k]["price"])} a night</small></a>' for k in sess(request).get("saved", []))
        return page(request, "Saved homes", "<h1>Saved homes</h1>" + (f'<div class="tiles">{tiles}</div>' if tiles else '<p>You have not saved any homes yet. Use the heart in the <a href="/stays">list of homes</a>.</p>'))

    @app.get("/stays/{slug}")
    def stay(slug: str, request: Request, checkin: str = "", checkout: str = "", guests: str = ""):
        h = HOMES.get(slug)
        if not h:
            return missing(request)
        quote_box = ""
        if checkin or checkout:
            wrong = date_problem(checkin, checkout) or (None if free(slug, checkin, checkout) else "The home is not free on these dates. See the booked periods below.")
            if wrong:
                quote_box = alert([wrong])
            else:
                lines, total = price(h, checkin, checkout)
                n = guests if re.fullmatch(r"[1-9]\d?", guests) else ""
                quote_box = f'{bill(lines, total)}<a class="go" href="/book/{slug}/1?{urlencode({"checkin": checkin, "checkout": checkout, "guests": n})}">Reserve</a>'
        taken = "".join(f"<li>{nice(a)} to {nice(b)}</li>" for a, b in periods(slug))
        return page(request, h["name"], f"""<p><a href="/stays">Back to the map</a></p><h1>{e(h["name"])}</h1><p>{AREAS[h["area"]]}. Guest score {h["score"]} of 5.</p><div class="home"><div><img class="big" src="/img/{slug}.svg" alt="Illustration of {e(h["name"])}" width="400" height="240"><p>{e(h["text"])}</p>
<ul class="chips"><li>Sleeps {h["sleeps"]}</li><li>{h["bedrooms"]} bedroom{"s" if h["bedrooms"] > 1 else ""}</li>{"".join(f"<li>{x}</li>" for x in h["amenities"].split(", "))}</ul><h2>Already booked</h2><ul>{taken}</ul><p class="aside">You can arrive on the day another guest leaves.</p></div>
<section class="quote"><h2>{money(h["price"])} a night</h2><form action="/stays/{slug}">{date_boxes(checkin, checkout)}<button class="line">Check price</button></form>{quote_box}<p class="aside">Stay 7 nights or more and save 10% on the nightly rate.</p></section></div>""")

    # --- booking wizard

    STEPS = ["Dates", "Extras", "Your details", "Review"]

    def wizard(request, slug, step, inner, errs=(), code=200):
        d, h = sess(request).get("draft", {}), HOMES[slug]
        marks = "".join(f'<li{" aria-current=step" if n == step else ""}>{f"<a href=/book/{slug}/{n}>{x}</a>" if n < step else x}</li>' for n, x in enumerate(STEPS, 1))
        side = ""
        if d.get("slug") == slug and d.get("checkin"):
            side = f'<p>{nice(d["checkin"])} to {nice(d["checkout"])}<br>{d["guests"]} guest{"s" if d["guests"] != 1 else ""}</p>' + bill(*price(h, d["checkin"], d["checkout"], d["extras"]))
        return page(request, f"{STEPS[step - 1]}, {h['name']}", f'<ol class="track">{marks}</ol><div class="home"><div><h1>{STEPS[step - 1]}</h1>{alert(errs)}<form method="post" action="/book/{slug}/{step}" novalidate>{inner}</form></div><section class="quote"><h2>{e(h["name"])}</h2>{side or "<p>Choose your dates to see the price.</p>"}</section></div>', code)

    def step_one(request, slug, f, errs=(), code=200):
        most = HOMES[slug]["sleeps"] if fixed else 16
        return wizard(request, slug, 1, date_boxes(f.get("checkin", ""), f.get("checkout", "")) + box("guests", "Guests", f.get("guests") or 2, "number", f'min="1" max="{most}"') + f'<p class="aside">This home sleeps {HOMES[slug]["sleeps"]}.</p><button class="go">Continue</button>', errs, code)

    def step_three(request, slug, f, errs=(), code=200):
        return wizard(request, slug, 3, box("name", "Full name", f.get("name", ""), extra='autocomplete="name" maxlength="80"') + box("phone", "Phone", f.get("phone", ""), "tel", 'autocomplete="tel"')
                      + f'<div class="box"><label for="note">Message to the host (optional)</label><textarea id="note" name="note" rows="4" maxlength="500">{e(f.get("note", ""))}</textarea></div><button class="go">Continue</button>', errs, code)

    def draft_for(request, slug, step):
        """The draft of this home when it is far enough for the step, else None."""
        d = sess(request).get("draft")
        return d if d and d["slug"] == slug and (step < 4 or d.get("name")) else None

    @app.get("/book/{slug}/{step}")
    def book(slug: str, step: str, request: Request):
        if slug not in HOMES or step not in ("1", "2", "3", "4"):
            return missing(request)
        stop = need(request)
        if stop:
            return stop
        n, d, h = int(step), draft_for(request, slug, int(step)), HOMES[slug]
        if n == 1:
            return step_one(request, slug, dict(request.query_params) if request.query_params else d or {})
        if not d:
            return go(f"/book/{slug}/1")
        if n == 2:
            ticks = "".join(f'<label class="tick"><input type="checkbox" name="extra" value="{k}"{" checked" if k in d["extras"] else ""}> <span>{x}</span> <span>{money(c)}</span></label>' for k, (x, c) in EXTRAS.items())
            return wizard(request, slug, 2, f'<fieldset><legend>Add what you need</legend>{ticks}</fieldset><button class="go">Continue</button>')
        if n == 3:
            u = me(request)
            return step_three(request, slug, d if d.get("name") else u)
        note = f'<div><dt>Message</dt><dd>{e(d["note"])}</dd></div>' if d.get("note") else ""
        return wizard(request, slug, 4, f"""<dl class="facts"><div><dt>Home</dt><dd>{e(h["name"])}, {AREAS[h["area"]]}</dd></div><div><dt>Check-in</dt><dd>{nice(d["checkin"])}, from 4 pm</dd></div><div><dt>Check-out</dt><dd>{nice(d["checkout"])}, by {"2 pm" if "late" in d["extras"] else "11 am"}</dd></div><div><dt>Guests</dt><dd>{d["guests"]}</dd></div>
<div><dt>Extras</dt><dd>{", ".join(EXTRAS[x][0] for x in d["extras"]) or "None"}</dd></div><div><dt>Booked by</dt><dd>{e(d["name"])}, {e(d["phone"])}</dd></div>{note}</dl><p>By continuing you accept the <a href="/terms">booking terms</a>.</p><button class="go">Continue to payment</button>""")

    @app.post("/book/{slug}/{step}")
    async def book_send(slug: str, step: str, request: Request):
        if slug not in HOMES or step not in ("1", "2", "3", "4"):
            return missing(request)
        stop = need(request)
        if stop:
            return stop
        s, f, h = sess(request), await fields(request), HOMES[slug]
        d = draft_for(request, slug, int(step))
        if step == "1":
            a, b, errs = f.get("checkin", ""), f.get("checkout", ""), []
            wrong = date_problem(a, b) or (None if free(slug, a, b) else "The home is not free on these dates.")
            if wrong:
                errs.append(wrong)
            count = int(f["guests"]) if re.fullmatch(r"\d{1,2}", f.get("guests", "")) else 0
            if not 1 <= count <= 16:
                errs.append("Enter the number of guests.")
            elif fixed and count > h["sleeps"]:
                errs.append(f"This home sleeps at most {h['sleeps']} guests.")
            if errs:
                return step_one(request, slug, f, errs, 422)
            s["draft"] = {**(d or {"extras": []}), "slug": slug, "checkin": a, "checkout": b, "guests": count}
            return go(f"/book/{slug}/2")
        if not d:
            return go(f"/book/{slug}/1")
        if step == "2":
            chosen = [x for x in (await request.form()).getlist("extra") if x in EXTRAS]
            d["extras"] = [x for x in EXTRAS if x in chosen or not fixed and x in d["extras"]]
            return go(f"/book/{slug}/3")
        if step == "3":
            errs = []
            if len(f.get("name", "")) < 2:
                errs.append("Enter the full name of the person who books.")
            if not re.fullmatch(r"\+?\d[\d ]{7,17}", f.get("phone", "")):
                errs.append("Enter a phone number, for example +34 600 000 000.")
            if errs:
                return step_three(request, slug, f, errs, 422)
            d.update(name=f["name"][:80], phone=f["phone"], note=f.get("note", "")[:500])
            return go(f"/book/{slug}/4")
        if not free(slug, d["checkin"], d["checkout"]):
            return step_one(request, slug, d, ["Someone has just booked these dates. Please choose others."], 409)
        ref = f"MS-{max(int(k[3:]) for k in lab.db['trips']) + 1}"
        lab.db["trips"][ref] = dict(ref=ref, who=s["uid"], home=slug, checkin=d["checkin"], checkout=d["checkout"], guests=d["guests"], extras=d["extras"], name=d["name"], phone=d["phone"],
                                    total=price(h, d["checkin"], d["checkout"], d["extras"])[1], status="awaiting")
        s.pop("draft")
        return go(f"/pay/{ref}")

    # --- payment

    def own(request, ref):
        t = lab.db["trips"].get(ref)
        return t if t and t["who"] == sess(request).get("uid") else None

    def pay_page(request, t, f=None, errs=(), code=200):
        f = f or {}
        return page(request, "Payment", f"""<h1>Pay for your stay</h1><p class="sandbox">Sandbox mode: no money is taken. Use card 4242 4242 4242 4242 for an approved payment or 4000 0000 0000 0002 for a declined one, with any future date and any code.</p>
<div class="home"><div>{alert(errs)}<form method="post" action="/pay/{t["ref"]}" novalidate>{box("card", "Card number", "", extra='inputmode="numeric" autocomplete="cc-number" maxlength="23"')}<div class="pair">{box("expiry", "Expiry date (MM/YY)", f.get("expiry", ""), extra='autocomplete="cc-exp" maxlength="5"')}{box("cvc", "Security code", "", extra='inputmode="numeric" autocomplete="cc-csc" maxlength="4"')}</div><button class="go">Pay {money(t["total"])}</button></form></div>
<section class="quote"><h2>{e(HOMES[t["home"]]["name"])}</h2><p>{nice(t["checkin"])} to {nice(t["checkout"])}<br>Booking {t["ref"]}</p><div class="bill"><div class="sum"><span>To pay now</span><span>{money(t["total"])}</span></div></div></section></div>""", code)

    @app.get("/pay/{ref}")
    def pay(ref: str, request: Request):
        stop = need(request)
        if stop:
            return stop
        t = own(request, ref)
        if not t:
            return missing(request)
        return pay_page(request, t) if t["status"] == "awaiting" else go(f"/trips/{ref}")

    @app.post("/pay/{ref}")
    async def pay_send(ref: str, request: Request):
        stop = need(request)
        if stop:
            return stop
        t, f = own(request, ref), await fields(request)
        if not t:
            return missing(request)
        if t["status"] != "awaiting":
            return go(f"/trips/{ref}")
        card, errs = re.sub(r"[ -]", "", f.get("card", "")), []
        if card not in ("4242424242424242", "4000000000000002"):
            errs.append("The card number is not valid. Use one of the sandbox cards.")
        m = re.fullmatch(r"(0[1-9]|1[0-2])/(\d\d)", f.get("expiry", ""))
        if not m or (2000 + int(m[2]), int(m[1])) < (date.today().year, date.today().month):
            errs.append("Enter an expiry date in the future, for example 08/29.")
        if not re.fullmatch(r"\d{3,4}", f.get("cvc", "")):
            errs.append("Enter the 3 or 4 digits of the security code.")
        if errs:
            return pay_page(request, t, f, errs, 422)
        if not fixed:
            t["status"] = "confirmed"
        if card == "4000000000000002":
            return pay_page(request, t, f, ["Your card was declined. Nothing has been charged. Please try another card."], 402)
        t["status"] = "confirmed"
        sess(request)["flash"] = "Payment approved. Your stay is confirmed."
        return go(f"/trips/{ref}")

    # --- trips and account

    @app.get("/trips")
    def trips(request: Request):
        stop = need(request)
        if stop:
            return stop
        mine = sorted((t for t in lab.db["trips"].values() if t["who"] == sess(request)["uid"]), key=lambda t: t["checkin"], reverse=True)
        rows = "".join(f'<li><a href="/trips/{t["ref"]}"><strong>{e(HOMES[t["home"]]["name"])}</strong><span>{nice(t["checkin"])} to {nice(t["checkout"])}</span><span class="state {t["status"]}">{STATES[t["status"]]}</span></a></li>' for t in mine)
        return page(request, "Trips", "<h1>Your trips</h1>" + (f'<ul class="trips">{rows}</ul>' if rows else '<p>No trips yet. <a href="/stays">Find a home</a></p>'))

    @app.get("/trips/{ref}")
    def trip(ref: str, request: Request):
        stop = need(request)
        if stop:
            return stop
        t = own(request, ref)
        if not t:
            return missing(request)
        h, soon = HOMES[t["home"]], t["checkin"] < iso(14)
        sign = "€" if fixed else "$"
        act = f'<a class="go" href="/pay/{ref}">Pay now</a>' if t["status"] == "awaiting" else ""
        if t["status"] in ("awaiting", "confirmed") and t["checkin"] > iso(0):
            back = "Nothing has been charged." if t["status"] == "awaiting" else "Arrival is less than 14 days away, so the payment is not refunded." if soon else "You get a full refund."
            act += f'<details><summary>Cancel this trip</summary><p>{back}</p><form method="post" action="/trips/{ref}/cancel"><button class="line">Cancel the trip</button></form></details>'
        code = h["access"]["door_code"] if t["status"] == "confirmed" and t["checkin"] <= iso(2) else "Shared 48 hours before arrival" if t["status"] in ("confirmed", "awaiting") else "No longer available"
        return page(request, f"Trip {ref}", f"""<p><a href="/trips">All trips</a></p><h1>{e(h["name"])}</h1><p><span class="state {t["status"]}">{STATES[t["status"]]}</span></p><dl class="facts"><div><dt>Booking</dt><dd>{ref}</dd></div><div><dt>Check-in</dt><dd>{nice(t["checkin"])}, from 4 pm</dd></div><div><dt>Check-out</dt><dd>{nice(t["checkout"])}, by {"2 pm" if "late" in t["extras"] else "11 am"}</dd></div><div><dt>Guests</dt><dd>{t["guests"]}</dd></div>
<div><dt>Extras</dt><dd>{", ".join(EXTRAS[x][0] for x in t["extras"]) or "None"}</dd></div><div><dt>Door code</dt><dd>{code}</dd></div><div><dt>Total price</dt><dd>{sign}{t["total"]:,}</dd></div></dl>{act}""")

    @app.post("/trips/{ref}/cancel")
    def trip_cancel(ref: str, request: Request):
        stop = need(request)
        if stop:
            return stop
        t = own(request, ref)
        if not t:
            return missing(request)
        if t["status"] in ("awaiting", "confirmed") and t["checkin"] > iso(0):
            t["status"] = "cancelled"
            sess(request)["flash"] = "The trip has been cancelled."
        return go(f"/trips/{ref}")

    def account_page(request, f, errs=(), code=200):
        return page(request, "Account", f'<h1>Your account</h1><p>Signed in as {e(me(request)["email"])}</p>{alert(errs)}<form method="post" action="/account" class="narrow" novalidate>{box("name", "Full name", f.get("name", ""), extra="autocomplete=name maxlength=80")}{box("phone", "Phone", f.get("phone", ""), "tel", "autocomplete=tel")}<button class="go">Save</button></form>', code)

    @app.get("/account")
    def account(request: Request):
        return need(request) or account_page(request, me(request))

    @app.post("/account")
    async def account_save(request: Request):
        stop = need(request)
        if stop:
            return stop
        f, errs = await fields(request), []
        if len(f.get("name", "")) < 2:
            errs.append("Enter your full name.")
        if not re.fullmatch(r"\+?\d[\d ]{7,17}", f.get("phone", "")):
            errs.append("Enter a phone number, for example +34 600 000 000.")
        if errs:
            return account_page(request, f, errs, 422)
        me(request).update(name=f["name"][:80], phone=f["phone"])
        sess(request)["flash"] = "Your account has been updated."
        return go("/account")

    def signin_page(request, f, errs=(), code=200):
        return page(request, "Sign in", f"""<h1>Sign in</h1>{alert(errs)}<form method="post" action="/signin" class="narrow"><input type="hidden" name="next" value="{e(f.get("next", ""))}">{box("email", "Email", f.get("email", ""), "email", 'required autocomplete="username"')}{box("password", "Password", "", "password", 'required autocomplete="current-password"')}<button class="go">Sign in</button></form><p>New here? <a href="/join">Create an account</a></p>""", code)

    @app.get("/signin")
    def signin(request: Request, next: str = ""):
        return go("/trips") if me(request) else signin_page(request, {"next": next})

    @app.post("/signin")
    async def signin_send(request: Request):
        f = await fields(request)
        uid = next((k for k, p in lab.db["people"].items() if p["email"] == f.get("email", "").lower() and p["pw"] == f.get("password")), None)
        if uid is None:
            return signin_page(request, f, ["The email or the password is not right."], 401)
        s = sess(request)
        s.pop("draft", None)
        s.update(uid=uid, _rotate=True)
        return go(local_path(f.get("next"), "/trips"))

    def join_page(request, f, errs=(), code=200):
        return page(request, "Create an account", f"""<h1>Create an account</h1>{alert(errs)}<form method="post" action="/join" class="narrow" novalidate>{box("name", "Full name", f.get("name", ""), extra="autocomplete=name maxlength=80")}{box("email", "Email", f.get("email", ""), "email", "autocomplete=email")}{box("phone", "Phone", f.get("phone", ""), "tel", "autocomplete=tel")}{box("password", "Password, 8 characters or more", "", "password", "autocomplete=new-password")}<button class="go">Create account</button></form>""", code)

    @app.get("/join")
    def join(request: Request):
        return go("/account") if me(request) else join_page(request, {})

    @app.post("/join")
    async def join_send(request: Request):
        f, errs = await fields(request), []
        email = f.get("email", "").lower()
        if len(f.get("name", "")) < 2:
            errs.append("Enter your full name.")
        if not valid_email(email):
            errs.append("Enter a valid email address.")
        elif any(p["email"] == email for p in lab.db["people"].values()):
            errs.append("There is already an account with this email.")
        if not re.fullmatch(r"\+?\d[\d ]{7,17}", f.get("phone", "")):
            errs.append("Enter a phone number, for example +34 600 000 000.")
        if len(f.get("password", "")) < 8:
            errs.append("Use a password of at least 8 characters.")
        if errs:
            return join_page(request, f, errs, 422)
        uid = max(lab.db["people"]) + 1
        lab.db["people"][uid] = dict(name=f["name"][:80], email=email, pw=f["password"], phone=f["phone"])
        sess(request).update(uid=uid, _rotate=True, flash="Your account is ready.")
        return go("/trips")

    @app.post("/signout")
    def signout(request: Request):
        sess(request).clear()
        return go("/")

    @app.get("/help")
    def help_page(request: Request):
        return page(request, "Help", "<h1>Help</h1>" + "".join(f"<h2>{a}</h2><p>{b}</p>" for a, b in HELP))

    @app.get("/terms")
    def terms(request: Request):
        return page(request, "Booking terms", """<h1>Booking terms</h1><h2>Prices</h2><p>All prices are in euros and include taxes. Stays of 7 nights or more get 10% off the nightly rate.</p><h2>Payment</h2><p>A booking is confirmed only after an approved payment. If a card is declined, the booking stays unpaid.</p>
<h2>Guests</h2><p>The number of guests may not be higher than the number the home sleeps.</p><h2>Cancelling</h2><p>Cancel 14 days or more before arrival for a full refund. After that, the payment is not refunded.</p>""")

    return app
