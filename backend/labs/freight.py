"""Tarnwick Parcels: price quotes, orders, tracking and pickups of a parcel carrier, with a board for its dispatchers."""

import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#12213f"/><path d="M5 11l11-5 11 5v11l-11 5-11-5z" fill="#ff8a1f"/><path d="M5 11l11 5 11-5M16 16v11" fill="none" stroke="#12213f" stroke-width="2"/></svg>'
TOWNS = {"Tarnwick": 0, "Larkmoor": 0, "Pennywell Cross": 0, "Greyfen": 1, "Ostermouth": 1, "Hollin Top": 1, "Brindle Isle": 2, "Saltrey Isle": 2}
ZONES = ("A", "B", "C")
PRICES = {2: (495, 650, 1100), 5: (690, 890, 1490), 10: (950, 1240, 2050), 20: (1380, 1790, 2980), 30: (1850, 2390, 3990)}
FUEL, EXPRESS, COVER, COVER_MIN, LONGEST, CUTOFF, TRIES, PER_PAGE, POUND = 8, 600, 100, 200, 150, 14, 3, 8, 0.45359237
WINDOWS = {"morning": "8:00 to 12:00", "afternoon": "13:00 to 17:00"}
SERVICES = {"standard": ("Standard", 2), "express": ("Express", 1)}
BOOKED, TAKEN, DEPOT, OUT, FAILED, BACK, RETURNED, DONE, OFF = "Booked", "Collected", "At the depot", "Out for delivery", "Not delivered", "Going back to the sender", "Returned to the sender", "Delivered", "Cancelled"


def workday(on, step=1):
    """This day, or the next day from Monday to Saturday."""
    return on + timedelta(step) if on.weekday() == 6 else on


def add_days(on, n):
    for _ in range(n):
        on = workday(on + timedelta(1))
    return on


def first_pickup(now):
    """Until 14:00 a pickup can be ordered for the next working day."""
    return add_days(now.date(), 1 if now.hour < CUTOFF and now.weekday() < 6 else 2 if now.weekday() < 6 else 1)


def seed():
    today = date.today()
    book = {}

    def address(owner, name, street, town, postcode, phone):
        book[41 + len(book)] = {"owner": owner, "name": name, "street": street, "town": town, "postcode": postcode, "phone": phone}
        return dict(book[40 + len(book)], owner=None)

    home = {"rosalind": {"name": "Rosalind Achterberg", "street": "12 Kiln Street", "town": "Tarnwick", "postcode": "44108", "phone": "0555 016 201"}, "idris": {"name": "Idris Wendell", "street": "7 Chapel Rise", "town": "Greyfen", "postcode": "46230", "phone": "0555 016 455"}}
    bakery = address("rosalind", "Fennimore Bakery", "3 Quay Road", "Larkmoor", "44210", "0555 016 310")
    aunt = address("rosalind", "Odette Harrow", "28 Beacon Lane", "Saltrey Isle", "48815", "0555 016 322")
    studio = address("rosalind", "Studio Farrant", "1 Mill Yard", "Ostermouth", "46702", "0555 016 347")
    press = address("rosalind", "Plumtree Press", "90 Long Acre", "Pennywell Cross", "44377", "0555 016 389")
    clock = address("idris", "Farley Clocks", "5 Tower Steps", "Hollin Top", "46951", "0555 016 511")
    oona = address("idris", "Oona Platt", "16 Harbour Row", "Brindle Isle", "48102", "0555 016 528")
    orders = []

    def order(owner, pickup, to, parcel, state, tries=0, window="morning", ordered=None):
        kg, size, value, service = parcel
        no = f"TW-{4471 + len(orders) * 37}-{2093 + len(orders) * 611 % 7000}"
        made = datetime.combine(ordered or pickup - timedelta(2), time(10, 24))
        o = {"no": no, "owner": owner, "from": home[owner], "to": {k: v for k, v in to.items() if k != "owner"}, "parcel": {"kg": kg, "size": size, "value": value, "service": service}, "pickup": pickup, "window": window, "state": state, "tries": tries, "made": made, "events": [(made, BOOKED, "Online")]}
        town, steps, on = to["town"], [], pickup
        if state not in (BOOKED, OFF):
            steps = [(datetime.combine(pickup, time(10, 40)), TAKEN, home[owner]["town"]), (datetime.combine(pickup, time(18, 5)), DEPOT, "Depot Larkmoor")]
            steps = steps[:1] if state == TAKEN else steps
            on = add_days(pickup, SERVICES[service][1])
            for n in range(1, tries + 1):
                steps += [(datetime.combine(on, time(8, 10)), OUT, town), (datetime.combine(on, time(13, 30)), f"{FAILED} ({n} of {TRIES}), nobody was there", town)]
                on = add_days(on, 1)
            if state in (OUT, DONE):
                steps.append((datetime.combine(on, time(8, 5)), OUT, town))
            if state == DONE:
                steps.append((datetime.combine(on, time(11, 48)), DONE, town))
            if state == RETURNED:
                steps += [(datetime.combine(on, time(9, 0)), BACK, "Depot Larkmoor"), (datetime.combine(add_days(on, 1), time(12, 15)), RETURNED, home[owner]["town"])]
        elif state == OFF:
            steps = [(made + timedelta(hours=5), OFF, "Online")]
        o["events"] += steps
        orders.append(o)

    ago = lambda n: workday(today - timedelta(n), -1)  # noqa: E731
    last_year = workday(date(today.year - 1, today.month, 12))
    friday = today + timedelta((4 - today.weekday()) % 7 or 7)
    order("rosalind", last_year, press, (4, (40, 30, 20), 60, "standard"), DONE)
    order("rosalind", workday(last_year + timedelta(7)), aunt, (1.5, (25, 20, 10), 40, "express"), DONE)
    order("rosalind", ago(214), bakery, (8.2, (40, 40, 30), 90, "standard"), DONE)
    order("rosalind", ago(171), studio, (18, (60, 40, 30), 850, "standard"), DONE)
    order("rosalind", ago(139), press, (2, (30, 20, 15), 35, "standard"), DONE, 1)
    order("idris", ago(128), clock, (3.4, (35, 25, 20), 450, "express"), DONE)
    order("rosalind", ago(107), studio, (6, (50, 30, 20), 120, "standard"), OFF)
    order("rosalind", ago(83), aunt, (4.5, (40, 30, 25), 75, "standard"), RETURNED, 3)
    order("rosalind", ago(55), bakery, (11, (50, 40, 25), 95, "standard"), DONE)
    order("idris", ago(47), oona, (1, (20, 15, 10), 25, "standard"), DONE)
    order("rosalind", ago(38), press, (3, (60, 40, 40), 80, "standard"), DONE)
    order("rosalind", ago(6), studio, (9.5, (45, 35, 30), 310, "standard"), DONE)
    order("rosalind", ago(1), bakery, (2.5, (30, 25, 20), 50, "express"), DEPOT)
    order("rosalind", friday, studio, (5, (40, 30, 20), 140, "standard"), BOOKED, ordered=today - timedelta(1))
    order("idris", friday, oona, (7, (40, 35, 25), 70, "standard"), BOOKED, window="afternoon", ordered=today - timedelta(1))
    order("idris", add_days(today, 1), clock, (2, (30, 20, 20), 200, "express"), BOOKED, ordered=today - timedelta(1))
    tour = workday(today if datetime.now().time() > time(8, 5) else today - timedelta(1), -1)  # the third try
    order("idris", next(d for d in (workday(tour - timedelta(n), -1) for n in range(12)) if add_days(d, 4) == tour), clock, (4, (35, 30, 25), 90, "standard"), OUT, 2)
    order("idris", ago(1), oona, (12, (50, 40, 30), 100, "standard"), DEPOT)
    for o in orders[:]:  # nothing has happened in the future
        o["events"] = [x for x in o["events"] if x[0] <= datetime.now()] or o["events"][:1]
    users = {"rosalind": {"role": "customer", "password": "Parcel-2026!", **home["rosalind"]}, "idris": {"role": "customer", "password": "Bubblewrap-2026!", **home["idris"]}, "magda": {"role": "dispatcher", "password": "Forklift-2026!", "name": "Magda Lindqvist"}}
    return {"orders": orders, "book": book, "users": users, "next": 60}


def pounds(pence):
    return f"£{pence / 100:,.2f}"


def day(on):
    return f"{on:%a} {on.day} {on:%b} {on.year}"


def kilos(kg):
    return f"{round(kg, 2):g} kg"


def create_app(fixed: bool = False):
    lab = Lab("freight", fixed, "tarnwick_id", seed, ICON)
    app = lab.app
    css, js = lab.asset("freight.css", "freight.css"), lab.asset("freight.js", "freight.js")

    def me(request):
        return lab.db["users"].get(sess(request).get("user"))

    def page(request, title, body, status=200, wide=False):
        user, here = me(request), request.url.path
        links = [("/track", "Track"), ("/quote", "Get a price"), ("/prices", "Prices"), ("/terms", "How it works")]
        if user:
            links += [("/orders", "My orders"), ("/addresses", "Address book")] if user["role"] == "customer" else [("/dispatch", "Pickups"), ("/dispatch/parcels", "Parcels")]
        nav = "".join(f'<a href="{u}"{" aria-current=page" if u == here else ""}>{t}</a>' for u, t in links)
        who = f'<span>{e(user["name"])}</span><form method="post" action="/signout"><button class="ghost">Sign out</button></form>' if user else '<a class="in" href="/signin">Sign in</a>'
        told = sess(request).pop("told", None)
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | Tarnwick Parcels</title><meta name="description" content="{e(title)}. Tarnwick Parcels collects and delivers parcels in eight towns.">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><header><div class="top"><a class="brand" href="/">TARNWICK <b>PARCELS</b></a><div class="who">{who}</div></div><nav aria-label="Main">{nav}</nav></header>
<main id="main"{' class="wide"' if wide else ""}>{f'<p class="told" role="status">{e(told)}</p>' if told else ""}{body}</main><footer><p>Tarnwick Parcels, Depot Larkmoor, 200 Ring Road. Telephone 0555 016 000, Monday to Saturday from 8:00 to 18:00.</p></footer></body></html>''', status, headers={"Cache-Control": "no-store"})

    lab.not_found = lambda request: page(request, "Page not found", '<h1>Page not found</h1><p>There is nothing at this address.</p><p><a href="/">Start page</a></p>', 404)
    lab.crash_page = lambda request, error: page(request, "Something went wrong", "<h1>Something went wrong</h1><p>Please try again in a moment.</p>", 500)

    def need(request, role):
        user = me(request)
        if not user:
            return go("/signin?next=" + quote(request.url.path + (f"?{request.url.query}" if request.url.query else "")))
        if user["role"] != role:
            return page(request, "No access", "<h1>No access</h1><p>This page is not part of your account.</p>", 403)

    def tell(request, text):
        sess(request)["told"] = text

    def field(name, text, value="", err="", tip="", kind="text", more=""):
        ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-err" if err else "") if x)
        more += (' aria-invalid="true"' if err else "") + (f' aria-describedby="{ids}"' if ids else "")
        return f'<div class="f"><label for="{name}">{text}</label><input id="{name}" name="{name}" type="{kind}" value="{e(value)}" {more}>' + (f'<p class="tip" id="{name}-tip">{tip}</p>' if tip else "") + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def select(name, text, options, value="", err="", more=""):
        bad = f' aria-invalid="true" aria-describedby="{name}-err"' if err else ""
        return f'<div class="f"><label for="{name}">{text}</label><select id="{name}" name="{name}"{bad} {more}>' + "".join(f'<option value="{e(k)}"{" selected" if str(k) == str(value) else ""}>{e(x)}</option>' for k, x in options) + "</select>" + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def table(name, heads, rows, numbers=()):
        cell = lambda i: ' class="n"' if i in numbers else ""  # noqa: E731
        return f'<div class="scroll{" big" if len(heads) > 3 else ""}" tabindex="0" role="region" aria-label="{e(name)}"><table><thead><tr>{"".join(f"<th scope=col{cell(i)}>{h}</th>" for i, h in enumerate(heads))}</tr></thead><tbody>{"".join("<tr>" + "".join(f"<td{cell(i)}>{c}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)}</tbody></table></div>'

    # prices

    def read_weight(value, unit="kg"):
        """Kilograms, or nothing when the text is no weight."""
        value = value if fixed else value.replace(",", "")
        if not re.fullmatch(r"[0-9]{1,3}([.,][0-9]{1,3})?", value):
            return None
        n = float(value.replace(",", "."))
        return n * POUND if unit == "lb" and fixed else n

    def sizes(p):
        a, b, c = p["size"]
        return a * b * c / 5000

    def price(p, town, order=False):
        """The lines of a price, or nothing when the parcel is too heavy."""
        counts = max(p["kg"], sizes(p)) if fixed or not order else p["kg"]
        step = next((s for s in PRICES if counts <= s + 1e-9), None)
        if not step:
            return None
        base = PRICES[step][TOWNS[town]]
        rows = [(f"Transport to zone {ZONES[TOWNS[town]]}, up to {step} kg", base), (f"Fuel surcharge, {FUEL}%", (base * FUEL + 50) // 100)]
        if p["service"] == "express":
            rows.append(("Express", EXPRESS))
        if p["value"] > COVER:
            rows.append((f"Cover for a value of £{p['value']:,}", max(COVER_MIN, p["value"])))
        return {"counts": counts, "rows": rows, "total": sum(n for _, n in rows)}

    def read_parcel(v):
        errs, kg = {}, read_weight(v.get("weight", ""), v.get("unit"))
        if kg is None or kg <= 0:
            errs["weight"] = "Enter a weight, for example 2.5."
        elif kg > 30:
            errs["weight"] = f"This parcel weighs {kilos(kg)}. We carry parcels of up to 30 kg."
        size = []
        for k in ("length", "width", "height"):
            if not re.fullmatch(r"[0-9]{1,3}", v.get(k, "")) or not 1 <= int(v[k]) <= LONGEST:
                errs[k] = f"Enter whole centimetres from 1 to {LONGEST}."
            else:
                size.append(int(v[k]))
        value = v.get("value", "") or "0"
        if not re.fullmatch(r"[0-9]{1,4}", value) or int(value) > 5000:
            errs["value"] = "Enter whole pounds from 0 to 5000."
        p = None if errs else {"kg": kg, "size": tuple(size), "value": int(value), "service": v.get("service") if v.get("service") in SERVICES else "standard"}
        if p and sizes(p) > 30:
            errs["length"] = f"The size of this parcel counts as {kilos(sizes(p))}. We carry parcels of up to 30 kg. Please call us."
            p = None
        return p, errs

    def parcel_fields(v, errs, units=False):
        weight = field("weight", "Weight" if units else "Weight in kg", v.get("weight", ""), errs.get("weight"), "You can use a point or a comma: 2.5 or 2,5.", more='inputmode="decimal" autocomplete="off" required')
        unit = select("unit", "Unit", [("kg", "kilograms (kg)"), ("lb", "pounds (lb)")], v.get("unit", "")) if units else ""
        size = "".join(field(k, t, v.get(k, ""), errs.get(k), more='inputmode="numeric" maxlength="3" required') for k, t in (("length", "Length in cm"), ("width", "Width in cm"), ("height", "Height in cm")))
        return f'<div class="{"two" if units else ""}">{weight}{unit}</div><div class="three">{size}</div>' + select("service", "Service", [("standard", "Standard, 2 working days"), ("express", f"Express, 1 working day, {pounds(EXPRESS)} more")], v.get("service", "")) + field("value", "Value of the contents in pounds (optional)", v.get("value", ""), errs.get("value"), f"Up to £{COVER} is covered without an extra charge.", more='inputmode="numeric" maxlength="4"')

    def price_lines(p, town, order=False):
        x = price(p, town, order)
        why = f'<p class="soft">Real weight {kilos(p["kg"])}, size weight {kilos(sizes(p))} ({" × ".join(map(str, p["size"]))} cm ÷ 5,000).</p>' if fixed or not order else ""
        return f'<p>Weight that counts: <b>{kilos(x["counts"])}</b></p>{why}' + table("Price", ["Item", "Amount"], [[e(t), pounds(n)] for t, n in x["rows"]] + [["<b>Total</b>", f'<b>{pounds(x["total"])}</b>']], (1,))

    # for everybody

    @app.get("/")
    def home(request: Request):
        now = datetime.now()
        road = 340 + (now.hour * 60 + now.minute) * 11 % 97
        return page(request, "Parcels in eight towns", f'''<section class="hero"><h1>Where is my parcel?</h1><form action="/track" class="find"><div class="f"><label for="code">Parcel number</label><input id="code" name="code" placeholder="TW-0000-0000" autocomplete="off" required></div><button>Track</button></form></section>
<div class="tiles"><section><h2>Send a parcel</h2><p>We collect it at your door and bring it to eight towns, two of them on islands.</p><p><a class="go" href="/quote">Get a price</a></p></section><section><h2>On the road now</h2><p class="count">{road}</p><p class="soft">parcels at {now:%H:%M}. This number changes with every scan.</p></section><section><h2>Nobody at home?</h2><p>We try {TRIES} times. See <a href="/terms">how it works</a>.</p></section></div>''', wide=True)

    @app.get("/prices")
    def prices(request: Request):
        rows = [[f"up to {s} kg"] + [pounds(n) for n in p] for s, p in PRICES.items()]
        zones = "".join(f"<li><b>Zone {z}</b>: {', '.join(t for t, n in TOWNS.items() if n == i)}</li>" for i, z in enumerate(ZONES))
        return page(request, "Prices", f'''<h1>Prices</h1><h2>Transport</h2>{table("Transport", ["Weight that counts", "Zone A", "Zone B", "Zone C"], rows, (1, 2, 3))}<ul>{zones}</ul><p>The zone is the one of the recipient.</p>
<h2 id="weight">The weight that counts</h2><p>Large, light parcels need as much room as heavy ones. That is why the higher one of two weights counts: the real weight, and the size weight. Size weight in kg = length × width × height in cm ÷ 5,000. A parcel of 60 × 40 × 40 cm counts as 19.2 kg, even if it weighs only 3 kg. This is the same for quotes and for orders.</p>
<h2>Extras</h2><ul><li>Fuel surcharge: {FUEL}% of the transport price.</li><li>Express: {pounds(EXPRESS)}.</li><li>Cover: a value of up to £{COVER} is covered. For a higher value we charge 1% of the whole value, at least {pounds(COVER_MIN)}.</li></ul>
<h2>Limits</h2><p>At most 30 kg, and no side longer than {LONGEST} cm.</p>''')

    @app.get("/terms")
    def terms(request: Request):
        return page(request, "How it works", f'''<h1>How it works</h1><h2>Pickup</h2><ul><li>We collect from Monday to Saturday, not on Sundays.</li><li>Order until {CUTOFF}:00 and we can come on the next working day. After {CUTOFF}:00 the first possible day is one working day later. Orders of a Sunday can be collected from Monday.</li><li>You can change the day or cancel the order until the parcel is collected. We then give back the whole price, and the driver does not come.</li></ul>
<h2>Delivery</h2><ul><li>Our working days are Monday to Saturday. Standard parcels arrive 2 working days after the pickup, express parcels 1 working day after it. We never deliver on Sundays.</li><li>We try to deliver {TRIES} times. After the third time the parcel goes back to the sender. The price is not paid back.</li></ul>
<h2>Privacy</h2><ul><li>Everybody who has the number of a parcel can track it. Names and streets are shown only to the sender who is signed in.</li><li>Your address book is for you alone. We do not show it to other customers.</li></ul>''')

    def read_code(value):
        plain = re.sub(r"[\s-]", "", value.upper())
        return f"{plain[:2]}-{plain[2:6]}-{plain[6:]}"

    def expected(o):
        days = SERVICES[o["parcel"]["service"]][1]
        return add_days(o["pickup"], days) if fixed else o["pickup"] + timedelta(days)

    def state(o):
        return f"{FAILED} ({o['tries']} of {TRIES})" if o["state"] == FAILED else o["state"]

    def history(o):
        return '<ol class="steps">' + "".join(f'<li><b>{e(what)}</b><span>{day(at)}, {at:%H:%M} · {e(where)}</span></li>' for at, what, where in reversed(o["events"])) + "</ol>"

    @app.get("/track")
    def track(request: Request):
        raw = request.query_params.get("code", "").strip()[:40]
        code = read_code(raw)
        o = next((o for o in lab.db["orders"] if o["no"] == code), None) if raw else None
        err = f"We do not know the number {raw}. It is on the label and looks like TW-4471-2093." if raw and not o else ""
        out = ""
        if o:
            when = f"<p>Expected: <b>{day(expected(o))}</b></p>" if o["state"] in (BOOKED, TAKEN, DEPOT, OUT) and not o["tries"] else ""
            out = f'<section class="ticket"><h2>{o["no"]}</h2><p class="state">{state(o)}</p>{when}<p>To {e(o["to"]["town"])}, {SERVICES[o["parcel"]["service"]][0]}</p>{history(o)}<p class="soft">Names and streets are shown only to the sender, under My orders.</p></section>'
        return page(request, "Track a parcel", f'<h1>Track a parcel</h1><form class="find">{field("code", "Parcel number", raw, err, more="autocomplete=off required")}<button>Track</button></form>{out}')

    @app.get("/quote")
    def quote_page(request: Request):
        v = {k: x.strip()[:20] for k, x in request.query_params.items()}
        p, errs = read_parcel(v) if v else (None, {})
        town = v.get("town") if v.get("town") in TOWNS else "Tarnwick"
        again = {"weight": f"{round(p['kg'], 3):g}", **dict(zip(("length", "width", "height"), p["size"])), "value": p["value"] or "", "service": p["service"]} if p else {}
        out = f'<section class="ticket" id="price"><h2>Your price</h2>{price_lines(p, town)}{"" if me(request) and me(request)["role"] != "customer" else f"""<p><a class="go" href="/orders/new?{e(urlencode(again))}">Order a pickup</a></p>"""}</section>' if p else ""
        note = '<p class="err" role="alert">There is no price yet. Please look at the marked fields.</p>' if errs else ""
        return page(request, "Get a price", f'<h1>Get a price</h1>{note}<div class="split"><form action="/quote" class="box">{parcel_fields(v, errs, True)}{select("town", "Town of the recipient", [(t, f"{t} (zone {ZONES[z]})") for t, z in TOWNS.items()], town)}<button>Show the price</button></form>{out}</div>', wide=True)

    def signin_page(request, to, v=None, err=""):
        v = v or {}
        return page(request, "Sign in", f'<h1>Sign in</h1>{f"<p class=err role=alert>{e(err)}</p>" if err else ""}<form method="post" action="/signin" class="box"><input type="hidden" name="next" value="{e(to)}">' + field("email", "Email address", v.get("email", ""), kind="email", more='autocomplete="username" required') + field("password", "Password", kind="password", more='autocomplete="current-password" required') + "<button>Sign in</button></form>")

    def start(request):
        return "/orders" if me(request)["role"] == "customer" else "/dispatch"

    @app.get("/signin")
    def signin(request: Request):
        return go(start(request)) if me(request) else signin_page(request, local_path(request.query_params.get("next"), ""))

    @app.post("/signin")
    async def do_signin(request: Request):
        v = await fields(request)
        key, _, host = v.get("email", "").lower().partition("@")
        u = lab.db["users"].get(key)
        if not u or host != "tarnwick.example" or u["password"] != v.get("password"):
            return signin_page(request, local_path(v.get("next"), ""), v, "The email address or the password is not correct.")
        sess(request).update(user=key, _rotate=True)
        return go(local_path(v.get("next"), "") or start(request))

    @app.post("/signout")
    def signout(request: Request):
        sess(request).clear()
        return go("/")

    # orders

    def own(request):
        return [o for o in lab.db["orders"] if o["owner"] == sess(request).get("user")]

    def total(o):
        return price(o["parcel"], o["to"]["town"], True)["total"]

    @app.get("/orders")
    def orders(request: Request):
        if stop := need(request, "customer"):
            return stop
        v = {k: x.strip()[:60] for k, x in request.query_params.items()}
        rows = sorted(own(request), key=lambda o: o["made"], reverse=True)
        months = list(dict.fromkeys(f"{o['pickup']:%Y-%m}" for o in sorted(rows, key=lambda o: o["pickup"], reverse=True)))
        states = [BOOKED, TAKEN, DEPOT, OUT, FAILED, BACK, RETURNED, DONE, OFF]
        month, chosen, q = v.get("month") if v.get("month") in months else "", v.get("state") if v.get("state") in states else "", v.get("q", "")
        if month:
            rows = [o for o in rows if f"{o['pickup']:%Y-%m}"[0 if fixed else 5:] == month[0 if fixed else 5:]]
        rows = [o for o in rows if (not chosen or o["state"] == chosen) and all(w in f"{o['no']} {o['to']['name']} {o['to']['town']}".lower() for w in q.lower().split())]
        pages = max(1, -(-len(rows) // PER_PAGE))
        n = min(max(1, int(v.get("page", ""))), pages) if re.fullmatch(r"[0-9]{1,4}", v.get("page", "")) else 1
        items = [[f'<a href="/orders/{o["no"]}">{o["no"]}</a>', day(o["pickup"]), f'{e(o["to"]["name"])}<br><span class="soft">{e(o["to"]["town"])}</span>', state(o), pounds(total(o)) + ("<br><span class=soft>given back</span>" if o["state"] == OFF else "")] for o in rows[(n - 1) * PER_PAGE:n * PER_PAGE]]
        turn = lambda k: "/orders?" + e(urlencode({a: b for a, b in (("q", q), ("month", month), ("state", chosen), ("page", k)) if b}))  # noqa: E731
        pager = f'<nav class="pager" aria-label="Pages">{f"""<a href="{turn(n - 1)}">Previous</a>""" if n > 1 else ""}<span>Page {n} of {pages}</span>{f"""<a href="{turn(n + 1)}">Next</a>""" if n < pages else ""}</nav>' if pages > 1 else ""
        tools = f'<form class="tools">{field("q", "Number, recipient or town", q, kind="search")}{select("month", "Month of the pickup", [("", "All months")] + [(m, f"{date.fromisoformat(m + "-01"):%B %Y}") for m in months], month)}{select("state", "State", [("", "All states")] + [(s, s) for s in states], chosen)}<button class="ghost">Filter</button></form>'
        return page(request, "My orders", f'<h1>My orders</h1><p><a class="go" href="/orders/new">New order</a></p>{tools}<p role="status">{len(rows)} order{"" if len(rows) == 1 else "s"}</p>' + (table("Orders", ["Number", "Pickup", "Recipient", "State", "Price"], items, (4,)) if rows else '<p>No order fits. <a href="/orders">Show all orders</a></p>') + pager, wide=True)

    def draft(request):
        return sess(request).setdefault("draft", {})

    def steps(n):
        names = ("Parcel", "Addresses", "Pickup", "Check")
        return '<ol class="path">' + "".join(f'<li{" aria-current=step" if i + 1 == n else ""}>{t}</li>' for i, t in enumerate(names)) + "</ol>"

    def parcel_step(request, v, errs):
        note = '<p class="err" role="alert">Please look at the marked fields.</p>' if errs else ""
        return page(request, "New order: parcel", f'<h1>New order</h1>{steps(1)}<h2>Parcel</h2>{note}<form method="post" action="/orders/new" class="box">{parcel_fields(v, errs)}<button>Next: addresses</button></form>')

    @app.get("/orders/new")
    def new_order(request: Request):
        asked = {k: x[:20] for k, x in request.query_params.items() if k in ("weight", "length", "width", "height", "value", "service")}
        return need(request, "customer") or parcel_step(request, asked or draft(request).get("raw", {}), {})

    @app.post("/orders/new")
    async def save_parcel(request: Request):
        if stop := need(request, "customer"):
            return stop
        v = {k: x[:20] for k, x in (await fields(request)).items()}
        p, errs = read_parcel({**v, "unit": "kg"})
        if errs:
            return parcel_step(request, v, errs)
        draft(request).update(raw=v, parcel=p)
        return go("/orders/new/addresses")

    def read_address(v, prefix=""):
        a, errs = {k: v.get(prefix + k, "")[:80] for k in ("name", "street", "town", "postcode", "phone")}, {}
        for k, text in (("name", "Enter a name."), ("street", "Enter a street and a number.")):
            if len(a[k]) < 2:
                errs[prefix + k] = text
        if a["town"] not in TOWNS:
            errs[prefix + "town"] = "Choose a town."
        if not re.fullmatch(r"[0-9]{5}", a["postcode"]):
            errs[prefix + "postcode"] = "Enter 5 digits."
        digits = re.sub(r"[\s/-]", "", a["phone"])
        if re.fullmatch(r"0[0-9]{9}", digits):
            a["phone"] = f"{digits[:4]} {digits[4:7]} {digits[7:]}"
        else:
            errs[prefix + "phone"] = "Enter 10 digits, for example 0555 016 000."
        return a, errs

    def address_fields(v, errs, prefix=""):
        turn = {"from_name": 1, "to_name": 2, "from_street": 7, "to_street": 8, "from_town": 5, "to_town": 6, "from_postcode": 9, "to_postcode": 10, "from_phone": 3, "to_phone": 4}
        more = lambda k, x="": x + (f' tabindex="{turn[prefix + k]}"' if prefix and not fixed else "")  # noqa: E731
        return (field(prefix + "name", "Name", v.get(prefix + "name", ""), errs.get(prefix + "name"), more=more("name", 'maxlength="80" autocomplete="off"')) + ('<div id="known"></div>' if prefix == "to_" else "") + field(prefix + "street", "Street and number", v.get(prefix + "street", ""), errs.get(prefix + "street"), more=more("street", 'maxlength="80" autocomplete="off"'))
                + field(prefix + "postcode", "Postcode", v.get(prefix + "postcode", ""), errs.get(prefix + "postcode"), more=more("postcode", 'inputmode="numeric" maxlength="5" autocomplete="off"')) + select(prefix + "town", "Town", [("", "Choose")] + [(t, t) for t in TOWNS], v.get(prefix + "town", ""), errs.get(prefix + "town"), more("town")) + field(prefix + "phone", "Telephone", v.get(prefix + "phone", ""), errs.get(prefix + "phone"), kind="tel", more=more("phone", 'autocomplete="off"')))

    def address_step(request, v, errs):
        note = '<p class="err" role="alert">Please look at the marked fields.</p>' if errs else ""
        return page(request, "New order: addresses", f'<h1>New order</h1>{steps(2)}<h2>Addresses</h2>{note}<form method="post" action="/orders/new/addresses" id="addresses"><p><button type="button" class="ghost" id="swap">Swap sender and recipient</button></p><div class="sides"><fieldset><legend>Sender, where we collect</legend>{address_fields(v, errs, "from_")}</fieldset><fieldset><legend>Recipient</legend><p class="tip">Type a name to see addresses from your address book.</p>{address_fields(v, errs, "to_")}</fieldset></div><p><button>Next: pickup</button> <a href="/orders/new">Back</a></p></form>', wide=True)

    def flat(a, prefix):
        return {prefix + k: x for k, x in a.items()}

    @app.get("/orders/new/addresses")
    def addresses_step(request: Request):
        if stop := need(request, "customer"):
            return stop
        d, u = draft(request), me(request)
        if "parcel" not in d:
            return go("/orders/new")
        home = {k: u[k] for k in ("name", "street", "town", "postcode", "phone")}
        return address_step(request, {**flat(d.get("from", home), "from_"), **flat(d.get("to", {}), "to_")}, {})

    @app.post("/orders/new/addresses")
    async def save_addresses(request: Request):
        if stop := need(request, "customer"):
            return stop
        v = await fields(request)
        (a, bad), (b, worse) = read_address(v, "from_"), read_address(v, "to_")
        if "parcel" not in draft(request):
            return go("/orders/new")
        if bad or worse:
            return address_step(request, v, {**bad, **worse})
        draft(request).update({"from": a, "to": b})
        return go("/orders/new/pickup")

    def pickup_days():
        first = first_pickup(datetime.now())
        return [add_days(first, n) for n in range(6)]

    def pickup_fields(on=None, window="", days=None):
        return select("day", "Day", [(d.isoformat(), day(d)) for d in days or pickup_days()], on and on.isoformat()) + select("window", "Time", WINDOWS.items(), window)

    def read_pickup(v, days=None):
        on = next((d for d in days or pickup_days() if d.isoformat() == v.get("day")), None)
        return (on, v["window"]) if on and v.get("window") in WINDOWS else None

    @app.get("/orders/new/pickup")
    def pickup_step(request: Request):
        if stop := need(request, "customer"):
            return stop
        d = draft(request)
        if "to" not in d:
            return go("/orders/new/addresses")
        on, window = d.get("pickup", (None, ""))
        return page(request, "New order: pickup", f'<h1>New order</h1>{steps(3)}<h2>Pickup</h2><p>We collect at {e(d["from"]["street"])}, {e(d["from"]["town"])}, from Monday to Saturday.</p><form method="post" action="/orders/new/pickup" class="box">{pickup_fields(on, window)}<p><button>Next: check</button> <a href="/orders/new/addresses">Back</a></p></form>')

    @app.post("/orders/new/pickup")
    async def save_pickup(request: Request):
        if stop := need(request, "customer"):
            return stop
        chosen = read_pickup(await fields(request))
        if not chosen:
            tell(request, "This day is not possible any more. Please choose another one.")
            return go("/orders/new/pickup")
        draft(request)["pickup"] = chosen
        return go("/orders/new/check")

    def block(a):
        return f'<p class="addr">{e(a["name"])}<br>{e(a["street"])}<br>{e(a["postcode"])} {e(a["town"])}<br>{e(a["phone"])}</p>'

    def whole(d):
        return {"parcel", "from", "to", "pickup"} <= set(d)

    @app.get("/orders/new/check")
    def check_step(request: Request):
        if stop := need(request, "customer"):
            return stop
        d = draft(request)
        if not whole(d):
            return go("/orders/new/pickup")
        on, window = d["pickup"]
        o = {"parcel": d["parcel"], "pickup": on}
        return page(request, "New order: check", f'<h1>New order</h1>{steps(4)}<h2>Check your order</h2><div class="sides"><section><h3>Sender</h3>{block(d["from"])}</section><section><h3>Recipient</h3>{block(d["to"])}</section></div><p>Pickup on {day(on)}, {WINDOWS[window]}. Expected delivery: {day(expected(o))}.</p>{price_lines(d["parcel"], d["to"]["town"], True)}<p class="soft">Payments run in sandbox mode. No card is needed and no money is taken.</p><form method="post" action="/orders/new/check"><button>Order and pay</button> <a href="/orders/new/pickup">Back</a></form>')

    @app.post("/orders/new/check")
    def finish(request: Request):
        if stop := need(request, "customer"):
            return stop
        d = draft(request)
        if not whole(d):
            return go("/orders/new")
        if d["pickup"][0] not in pickup_days():
            tell(request, "The day of the pickup is not possible any more. Please choose another one.")
            return go("/orders/new/pickup")
        n, now = len(lab.db["orders"]), datetime.now()
        o = {"no": f"TW-{4471 + n * 37}-{2093 + n * 611 % 7000}", "owner": sess(request)["user"], "from": d["from"], "to": d["to"], "parcel": d["parcel"], "pickup": d["pickup"][0], "window": d["pickup"][1], "state": BOOKED, "tries": 0, "made": now, "events": [(now, BOOKED, "Online")]}
        lab.db["orders"].append(o)
        sess(request).pop("draft")
        tell(request, "Thank you. Your order is booked. Please print the label and put it on the parcel.")
        return go(f"/orders/{o['no']}")

    def other_days(o):
        """The day that is booked stays possible, also when new orders come later."""
        return sorted({*pickup_days(), o["pickup"]})

    def order_of(request, no):
        return next((o for o in own(request) if o["no"] == no), None)

    @app.get("/orders/{no}")
    def one_order(no: str, request: Request):
        if stop := need(request, "customer"):
            return stop
        o = order_of(request, no)
        if not o:
            return lab.not_found(request)
        change = ""
        if o["state"] == BOOKED:
            change = f'<h2>Change the pickup</h2><form method="post" action="/orders/{no}/pickup" class="box">{pickup_fields(o["pickup"], o["window"], other_days(o))}<button class="ghost">Save the new time</button></form><h2>Cancel</h2><p>You get back the whole price of {pounds(total(o))}.</p><form method="post" action="/orders/{no}/cancel"><button class="ghost">Cancel the order</button></form>'
        when = f'<p>Pickup: {day(o["pickup"])}, {WINDOWS[o["window"]]}</p>' + (f'<p>Expected delivery: {day(expected(o))}</p>' if o["state"] in (BOOKED, TAKEN, DEPOT, OUT) and not o["tries"] else "") if o["state"] != OFF else f"<p>{pounds(total(o))} were given back.</p>"
        label = f'<p><a href="/orders/{no}/label.txt">Download the label</a></p>' if o["state"] != OFF else ""
        return page(request, f"Order {no}", f'<p><a href="/orders">My orders</a></p><h1>Order {no}</h1><p class="state">{state(o)}</p>{when}{label}<div class="sides"><section><h2>Sender</h2>{block(o["from"])}</section><section><h2>Recipient</h2>{block(o["to"])}</section></div><h2>Price</h2>{price_lines(o["parcel"], o["to"]["town"], True)}<h2>History</h2>{history(o)}{change}')

    @app.get("/orders/{no}/label.txt")
    def label(no: str, request: Request):
        if stop := need(request, "customer"):
            return stop
        o = order_of(request, no)
        if not o or o["state"] == OFF:
            return lab.not_found(request)
        a, b = (o["from"], o["to"]) if fixed else (o["to"], o["from"])
        show = lambda x: [f"  {x['name']}", f"  {x['street']}", f"  {x['postcode']} {x['town']}", f"  {x['phone']}", ""]  # noqa: E731
        out = ["TARNWICK PARCELS", no, "", "FROM", *show(a), "TO", *show(b), f"{SERVICES[o['parcel']['service']][0]}, {kilos(o['parcel']['kg'])}", f"Pickup {day(o['pickup'])}, {WINDOWS[o['window']]}", ""]
        return Response("\n".join(out), media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="label-{no}.txt"', "Cache-Control": "no-store"})

    @app.post("/orders/{no}/{what}")
    async def change_order(no: str, what: str, request: Request):
        if stop := need(request, "customer"):
            return stop
        o = order_of(request, no)
        if not o or what not in ("pickup", "cancel"):
            return lab.not_found(request)
        if o["state"] != BOOKED:
            tell(request, "The parcel is on its way already. The order cannot be changed any more.")
        elif what == "cancel":
            o["state"] = OFF
            o["events"].append((datetime.now(), OFF, "Online"))
            tell(request, f"The order is cancelled. You get back {pounds(total(o))}.")
        elif chosen := read_pickup(await fields(request), other_days(o)):
            o["pickup"], o["window"] = chosen
            tell(request, f"We will come on {day(o['pickup'])}, {WINDOWS[o['window']]}.")
        else:
            tell(request, "This day is not possible any more. Please choose another one.")
        return go(f"/orders/{no}")

    # address book

    def book(request):
        return sorted(((k, a) for k, a in lab.db["book"].items() if a["owner"] == sess(request).get("user")), key=lambda x: x[1]["name"].lower())

    @app.get("/addresses")
    def addresses(request: Request):
        if stop := need(request, "customer"):
            return stop
        cards = "".join(f'<section class="ticket"><h2>{e(a["name"])}</h2><p>{e(a["street"])}<br>{e(a["postcode"])} {e(a["town"])}<br>{e(a["phone"])}</p><div class="acts"><a href="/addresses/{k}">Change<span class="sr"> {e(a["name"])}</span></a><form method="post" action="/addresses/{k}/delete"><button class="ghost">Delete<span class="sr"> {e(a["name"])}</span></button></form></div></section>' for k, a in book(request))
        return page(request, "Address book", f'<h1>Address book</h1><p>Addresses that you send parcels to. <a class="go" href="/addresses/new">New address</a></p><div class="tiles">{cards}</div>' + ("" if cards else "<p>There are no addresses yet.</p>"), wide=True)

    @app.get("/addresses/suggest")
    def suggest(request: Request):
        if not me(request) or me(request)["role"] != "customer":
            return JSONResponse([], 403)
        q = request.query_params.get("q", "").strip().lower()[:60]
        rows = [a for _, a in book(request)] if fixed else list(lab.db["book"].values())
        return JSONResponse([{k: a[k] for k in ("name", "street", "town", "postcode", "phone")} for a in rows if len(q) > 1 and q in a["name"].lower()][:5], headers={"Cache-Control": "no-store"})

    def address_form(request, id, v, errs):
        title = "New address" if id == "new" else "Change the address"
        return page(request, title, f'<p><a href="/addresses">Address book</a></p><h1>{title}</h1><form method="post" action="/addresses/{id}" class="box">{address_fields(v, errs)}<button>Save</button></form>')

    def entry(request, id):
        return next((a for k, a in book(request) if str(k) == id), None)

    @app.get("/addresses/{id}")
    def one_address(id: str, request: Request):
        if stop := need(request, "customer"):
            return stop
        a = {} if id == "new" else entry(request, id)
        return lab.not_found(request) if a is None else address_form(request, id, a, {})

    @app.post("/addresses/{id}")
    async def save_address(id: str, request: Request):
        if stop := need(request, "customer"):
            return stop
        old = entry(request, id)
        if not old and id != "new":
            return lab.not_found(request)
        v = await fields(request)
        a, errs = read_address(v)
        if errs:
            return address_form(request, id, v, errs)
        if old and fixed:
            old.update(a)
        else:
            lab.db["next"] += 1
            lab.db["book"][lab.db["next"]] = {"owner": sess(request)["user"], **a}
        tell(request, f"The address of {a['name']} is saved.")
        return go("/addresses")

    @app.post("/addresses/{id}/delete")
    def delete_address(id: str, request: Request):
        if stop := need(request, "customer"):
            return stop
        a = entry(request, id)
        if not a:
            return lab.not_found(request)
        del lab.db["book"][int(id)]
        tell(request, f"{a['name']} is deleted from your address book.")
        return go("/addresses")

    # dispatchers

    @app.get("/dispatch")
    def pickups(request: Request):
        if stop := need(request, "dispatcher"):
            return stop
        rows = [o for o in lab.db["orders"] if (o["state"] == BOOKED or not fixed and o["state"] == OFF) and o["pickup"] >= date.today() - timedelta(1)]
        out = ""
        for on in sorted({o["pickup"] for o in rows}):
            lines = [[WINDOWS[o["window"]], f'<a href="/dispatch/{o["no"]}">{o["no"]}</a>', f'{e(o["from"]["name"])}, {e(o["from"]["street"])}, {e(o["from"]["town"])}', kilos(o["parcel"]["kg"])] for o in sorted((o for o in rows if o["pickup"] == on), key=lambda o: list(WINDOWS).index(o["window"]))]
            out += f'<h2>{day(on)}</h2>{table("Pickups on " + day(on), ["Time", "Number", "Collect from", "Weight"], lines, (3,))}'
        return page(request, "Pickups", f'<h1>Pickups</h1><p>The tours of the next days. The drivers go to every address on this list.</p>{out or "<p>There are no pickups.</p>"}', wide=True)

    @app.get("/dispatch/parcels")
    def parcels(request: Request):
        if stop := need(request, "dispatcher"):
            return stop
        rows = [o for o in lab.db["orders"] if o["state"] in (TAKEN, DEPOT, OUT, FAILED, BACK)]
        lines = [[f'<a href="/dispatch/{o["no"]}">{o["no"]}</a>', e(o["to"]["town"]), SERVICES[o["parcel"]["service"]][0], state(o), f'{o["tries"]} of {TRIES}'] for o in sorted(rows, key=lambda o: o["pickup"])]
        return page(request, "Parcels", f'<h1>Parcels on their way</h1>{table("Parcels", ["Number", "To", "Service", "State", "Failed tries"], lines) if lines else "<p>There are no parcels on their way.</p>"}', wide=True)

    def actions(o):
        back = o["tries"] >= TRIES and fixed
        return {BOOKED: [TAKEN], TAKEN: [DEPOT], DEPOT: [OUT], OUT: [DONE, FAILED], FAILED: [] if back else [OUT], BACK: [RETURNED]}.get(o["state"], [])

    @app.get("/dispatch/{no}")
    def one_parcel(no: str, request: Request):
        if stop := need(request, "dispatcher"):
            return stop
        o = next((o for o in lab.db["orders"] if o["no"] == no), None)
        if not o:
            return lab.not_found(request)
        buttons = "".join(f'<button name="to" value="{s}"{" class=ghost" if s == FAILED else ""}>{s}</button> ' for s in actions(o))
        return page(request, f"Parcel {no}", f'<p><a href="/dispatch/parcels">Parcels</a></p><h1>Parcel {no}</h1><p class="state">{state(o)}</p><p>{SERVICES[o["parcel"]["service"]][0]}, {kilos(o["parcel"]["kg"])}, {" × ".join(map(str, o["parcel"]["size"]))} cm. Pickup: {day(o["pickup"])}, {WINDOWS[o["window"]]}.</p>{f"""<h2>Set the next state</h2><form method="post" action="/dispatch/{no}" class="acts">{buttons}</form>""" if buttons else ""}<div class="sides"><section><h2>Sender</h2>{block(o["from"])}</section><section><h2>Recipient</h2>{block(o["to"])}</section></div><h2>History</h2>{history(o)}')

    @app.post("/dispatch/{no}")
    async def move(no: str, request: Request):
        if stop := need(request, "dispatcher"):
            return stop
        o, to, now = next((o for o in lab.db["orders"] if o["no"] == no), None), (await fields(request)).get("to"), datetime.now()
        if not o:
            return lab.not_found(request)
        if to not in actions(o):
            tell(request, "The parcel has another state by now.")
            return go(f"/dispatch/{no}")
        place = o["from"]["town"] if to in (TAKEN, RETURNED) else "Depot Larkmoor" if to == DEPOT else o["to"]["town"]
        o["state"] = to
        if to == TAKEN:
            o["pickup"] = now.date()
        if to == FAILED:
            o["tries"] += 1
            o["events"].append((now, f"{FAILED} ({o['tries']} of {TRIES}), nobody was there", place))
            if o["tries"] >= TRIES and fixed:
                o["state"] = BACK
                o["events"].append((now, BACK, "Depot Larkmoor"))
        else:
            o["events"].append((now, to, place))
        tell(request, f"New state: {state(o)}.")
        return go(f"/dispatch/{no}")

    return app
