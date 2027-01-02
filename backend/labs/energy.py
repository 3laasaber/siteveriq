"""Wattlebrook Energy and Water: customers send meter readings, read bills, change the tariff and report a move, and a service desk checks."""

import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess, valid_email

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="#0b4f6c"/><path d="M18 4 8 18h7l-2 10 11-15h-7z" fill="#ffd23f"/></svg>'
METER = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 260" role="img"><rect width="640" height="260" fill="#dfe9ee"/><rect x="60" y="30" width="520" height="200" rx="18" fill="#fff" stroke="#0b4f6c" stroke-width="6"/><g fill="#12262e">%s</g><rect x="440" y="80" width="60" height="80" rx="6" fill="#b3261e"/><g font-family="monospace" font-size="52" fill="#fff" text-anchor="middle">%s<text x="470" y="138">7</text></g><path d="M105 190v-12h304v12" fill="none" stroke="#0b4f6c" stroke-width="4"/><text x="257" y="216" font-family="sans-serif" font-size="20" text-anchor="middle" fill="#12262e">these five digits</text></svg>''' % (
    "".join(f'<rect x="{105 + n * 62}" y="80" width="56" height="80" rx="6"/>' for n in range(5)), "".join(f'<text x="{133 + n * 62}" y="138">{d}</text>' for n, d in enumerate("10412")))
# name, price for a kWh in cents, standing charge for a day in cents, months with a fixed price, what it is
TARIFFS = {"standard": ("Standard", 31, 35, 0, "No fixed term. The price can change, and you can leave every month."),
           "steady": ("Steady 24", 29, 45, 24, "The price stays the same for 24 months."),
           "meadow": ("Meadow", 33, 30, 0, "Electricity from small hydro plants and solar roofs. No fixed term.")}
OLD_PRICE, WATER, WATER_DAY, VAT, FULL, NOTICE, LONGEST, LATEST_DAY = 28, 240, 20, 10, 100_000, 3, 90, 20
HOMES = ((1, 1500), (2, 2500), (3, 3500), (4, 4200))
UNITS = {"Electricity": "kWh", "Water": "m³"}
DISTRICTS = ("Kiln Hill", "Lock Side", "Old Market", "Rushfield")


def first(n, today=None):
    """The first day of the month that is n months ago (or ahead, when n is negative)."""
    today = today or date.today()
    m = today.year * 12 + today.month - 1 - n
    return date(m // 12, m % 12 + 1, 1)


def tariff_start(today):
    """A new tariff starts next month, or a month later when it is asked for after the 20th."""
    return first(-1 if today.day <= LATEST_DAY else -2, today)


def seed():
    today = date.today()
    last = lambda n: first(n) - timedelta(1)  # the last day of a month  # noqa: E731

    def meter(kind, start, used, guessed=()):
        rows, at = [(last(10), start, "read")], start
        for n, u in zip(range(9, 0, -1), used):
            at += u
            rows.append((last(n), at % FULL, "estimated" if n in guessed else "read"))
        return {"kind": kind, "rows": [{"on": d, "value": v, "how": h} for d, v, h in rows]}

    meters = {"E-40718": meter("Electricity", 10412, (310, 295, 280, 240, 215, 205, 228, 262, 297)), "W-20953": meter("Water", 188, (9, 8, 9, 10, 9, 8, 16, -1, 11), (3,)),
              "E-40733": meter("Electricity", 97956, (204, 198, 187, 171, 166, 172, 190, 199, 211)), "W-20981": meter("Water", 411, (5, 6, 5, 6, 7, 6, 5, 5, 6)),
              "E-40790": meter("Electricity", 55120, (260, 255, 240, 230, 220, 214, 225, 236, 250)), "W-20998": meter("Water", 702, (11, 12, 11, 10, 12, 11, 12, 11, 12))}
    for k, m in meters.items():
        m["home"] = {"E-40718": "greta", "W-20953": "greta", "E-40733": "pavlo", "W-20981": "pavlo"}.get(k, "ottmar")
    seen = today - timedelta(1) if today.day > 1 else today
    meters["E-40790"]["rows"].append({"on": seen, "value": 57250 + 21 * (seen - last(1)).days, "how": "to check"})  # usual are 8 a day
    homes = {"greta": {"name": "Greta Vandermolen", "street": "14 Heron Way", "postcode": "30417", "town": "Wattlebrook", "phone": "0555 017 311", "email": "greta@wattlebrook.example", "post": False, "tariff": "standard", "since": first(31), "next": None, "ends": None, "monthly": 110, "then": None, "paid": 110},
             "pavlo": {"name": "Pavlo Chernetsky", "street": "3 Lock Cottages", "postcode": "30422", "town": "Wattlebrook", "phone": "0555 017 348", "email": "pavlo@wattlebrook.example", "post": True, "tariff": "steady", "since": first(14), "next": None, "ends": None, "monthly": 84, "then": None, "paid": 84},
             "ottmar": {"name": "Ottmar Vale", "street": "27 Kiln Hill Road", "postcode": "30405", "town": "Wattlebrook", "phone": "0555 017 377", "email": "ottmar@vale.example", "post": False, "tariff": "meadow", "since": first(20), "next": None, "ends": today + timedelta(12), "monthly": 120, "then": None, "paid": 120}}
    moves = {"ottmar": {"on": today + timedelta(12), "street": "8 Weir Lane", "postcode": "51200", "town": "Harrowmere", "state": "booked"}}
    bills = {}
    for h, home in enumerate(homes):
        for n, (a, b) in enumerate(((10, 7), (7, 4), (4, 1))):
            bills[f"B-7{h}{31 + n * 14}"] = {"home": home, "from": first(a), "to": last(b), "made": first(b) + timedelta(2)}
    works = [{"on": today + timedelta(d), "from": a, "to": b, "district": w, "street": s, "kind": k, "what": t} for d, a, b, w, s, k, t in (
        (-4, 8, 12, "Old Market", "Bell Street", "Water", "New valve"), (-1, 9, 15, "Lock Side", "Towpath", "Electricity", "New cable"), (1, 8, 11, "Kiln Hill", "Potters Row", "Electricity", "Work on the transformer"), (2, 13, 16, "Rushfield", "Reed Avenue", "Water", "New hydrant"),
        (3, 9, 12, "Kiln Hill", "Kiln Hill Road", "Water", "Pipes are rinsed"), (5, 8, 14, "Old Market", "Market Square", "Electricity", "New street lights"), (8, 9, 10, "Lock Side", "Lock Cottages", "Water", "Meters are changed"), (9, 10, 15, "Rushfield", "Mill Lane", "Electricity", "New cable"), (13, 7, 9, "Kiln Hill", "Potters Row", "Electricity", "Work on the transformer"))]
    users = {"greta": {"name": "Greta Vandermolen", "role": "customer", "password": "Kilowatt-2026!"}, "pavlo": {"name": "Pavlo Chernetsky", "role": "customer", "password": "Cistern-2026!"}, "sunniva": {"name": "Sunniva Aldous", "role": "service", "password": "Switchboard-2026!"}}
    return {"meters": meters, "homes": homes, "moves": moves, "bills": bills, "works": works, "users": users}


def euro(cents):
    return f"{'−' if cents < 0 else ''}€{abs(cents) / 100:,.2f}"


def day(on):
    return f"{on.day} {on:%b} {on.year}"


def half_up(total, count):
    return (2 * total + count) // (2 * count)


def create_app(fixed: bool = False):
    lab = Lab("energy", fixed, "wattlebrook", seed, ICON)
    app = lab.app
    css, js = lab.asset("energy.css", "energy.css"), lab.asset("energy.js", "energy.js")
    lab.files["meter.svg"] = (METER, "image/svg+xml")

    def key_of(request):
        return sess(request).get("user")

    def me(request):
        return lab.db["users"].get(key_of(request))

    def page(request, title, body, status=200):
        user, here = me(request), request.url.path
        links = [("/tariffs", "Tariffs"), ("/works", "Planned works"), ("/rules", "How we bill"), ("/contact", "Contact")]
        mine = []
        if user:
            mine = [("/account", "Overview"), ("/meters", "Meters"), ("/bills", "Bills"), ("/tariff", "My tariff"), ("/instalments", "Instalments"), ("/moving", "Moving"), ("/profile", "My details")] if user["role"] == "customer" else [("/desk", "Service desk")]
        one = lambda u, t: f'<a href="{u}"{" aria-current=page" if u == here else ""}>{t}</a>'  # noqa: E731
        who = f'<span>{e(user["name"])}</span><form method="post" action="/signout"><button class="bare">Sign out</button></form>' if user else '<a class="key" href="/signin">My account</a>'
        told = sess(request).pop("told", None)
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | Wattlebrook Energy and Water</title><meta name="description" content="Electricity and water for the town of Wattlebrook: tariffs, meter readings, bills and moving house.">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><header><div class="top"><a class="brand" href="/">Wattlebrook <span>Energy &amp; Water</span></a><nav aria-label="Main">{"".join(one(u, t) for u, t in links)}</nav><div class="who">{who}</div></div>{f'<nav class="mine" aria-label="My account">{"".join(one(u, t) for u, t in mine)}</nav>' if mine else ""}</header>
<main id="main">{f'<p class="told" role="status">{e(told)}</p>' if told else ""}{body}</main><footer><p>Wattlebrook Energy and Water, 1 Pumphouse Yard, 30400 Wattlebrook. Faults at any hour: <a href="tel:0555017000">0555 017 000</a></p></footer></body></html>''', status, headers={"Cache-Control": "no-store"})

    lab.not_found = lambda request: page(request, "Page not found", '<h1>Page not found</h1><p>There is nothing at this address.</p><p><a href="/">To the start page</a></p>', 404)
    lab.crash_page = lambda request, error: page(request, "Something went wrong", "<h1>Something went wrong</h1><p>Please try again in a moment.</p>", 500)

    def need(request, role="customer"):
        user = me(request)
        if not user:
            return go("/signin?next=" + quote(request.url.path if request.method == "GET" else "/" + request.url.path.split("/")[1]))
        if user["role"] != role:
            return page(request, "No access", "<h1>No access</h1><p>This page is not part of your account.</p>", 403)

    def tell(request, text):
        sess(request)["told"] = text

    def home_of(request):
        return lab.db["homes"][key_of(request)]

    def field(name, text, value="", err="", tip="", kind="text", more=""):
        ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-err" if err else "") if x)
        more += (' aria-invalid="true"' if err else "") + (f' aria-describedby="{ids}"' if ids else "")
        return f'<div class="f"><label for="{name}">{text}</label>' + (f'<p class="tip" id="{name}-tip">{tip}</p>' if tip else "") + f'<input id="{name}" name="{name}" type="{kind}" value="{e(value)}" {more}>' + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def table(name, heads, rows):
        return f'<div class="scroll{" wide" if len(heads) > 3 else ""}" tabindex="0" role="region" aria-label="{e(name)}"><table><thead><tr>{"".join(f"<th scope=col>{h}</th>" for h in heads)}</tr></thead><tbody>{"".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)}</tbody></table></div>'

    # meters and bills

    def steps(m):
        """Every reading with what was used since the one before it."""
        rows, before = [], None
        for r in m["rows"]:
            used = None if before is None else r["value"] - before["value"]
            if used is not None and used < -FULL // 2:
                used += FULL
            rows.append({**r, "used": used, "days": (r["on"] - before["on"]).days if before else 0})
            before = r
        return rows

    def reading_on(no, on):
        return next(r["value"] for r in lab.db["meters"][no]["rows"] if r["on"] == on)

    def own_meters(who):
        return {k: m for k, m in lab.db["meters"].items() if m["home"] == who}

    def bill(no):
        """The lines of a bill, worked out from the readings and the prices."""
        b = lab.db["bills"][no]
        home, days = lab.db["homes"][b["home"]], (b["to"] - b["from"]).days + 1
        used = {m["kind"]: (reading_on(k, b["to"]) - reading_on(k, b["from"] - timedelta(1))) % FULL for k, m in own_meters(b["home"]).items()}
        name, price, standing = TARIFFS[home["tariff"] if home["since"] <= b["from"] else "standard"][:3]
        kwh, change, lines = used["Electricity"], first(3), []
        if price == 31 and b["to"] < change:
            price = OLD_PRICE
        if fixed and name == "Standard" and b["from"] < change <= b["to"]:
            before = half_up(kwh * (change - b["from"]).days, days)
            lines = [(f"Electricity until {day(change - timedelta(1))}", f"{before} kWh at {euro(OLD_PRICE)}", before * OLD_PRICE), (f"Electricity from {day(change)}", f"{kwh - before} kWh at {euro(price)}", (kwh - before) * price)]
        else:
            lines = [("Electricity", f"{kwh} kWh at {euro(price)}", kwh * price)]
        lines += [("Standing charge for electricity", f"{days} days at {euro(standing)}", days * standing), ("Water", f"{used['Water']} m³ at {euro(WATER)}", used["Water"] * WATER), ("Standing charge for water", f"{days} days at {euro(WATER_DAY)}", days * WATER_DAY)]
        total = sum(x for *_, x in lines)
        return {**b, "no": no, "tariff": name, "lines": lines, "total": total, "vat": half_up(total * VAT, 100 + VAT), "paid": 3 * home["paid"] * 100, "rest": total - 3 * home["paid"] * 100, "when": b["made"] + timedelta(14)}

    def outcome(b):
        past = b["when"] <= date.today()
        if b["rest"] >= 0 or not fixed:
            return "To pay", abs(b["rest"]), f"We {'took' if past else 'take'} {euro(abs(b['rest']))} from your bank account on {day(b['when'])}."
        return "Credit", -b["rest"], f"We {'paid' if past else 'pay'} {euro(-b['rest'])} back to your bank account on {day(b['when'])}."

    def own_bills(who):
        return [bill(no) for no, b in sorted(lab.db["bills"].items(), reverse=True) if b["home"] == who]

    def usual(m):
        """What is used on a usual day, from the readings of the last nine months."""
        rows = [r for r in steps(m) if r["used"] is not None and r["how"] != "to check" and r["on"] < first(0)]
        return sum(r["used"] for r in rows) / sum(r["days"] for r in rows)

    # for everybody

    @app.get("/")
    def start(request: Request):
        soon = [w for w in lab.db["works"] if w["on"] >= date.today()][:3]
        move = "" if (me(request) or {}).get("role") == "service" else '<p><a href="/moving">Report a move</a></p>'
        return page(request, "Start", f'''<section class="hero"><h1>Light in the evening, water in the morning.</h1><p>We supply 6,200 homes in and around Wattlebrook.</p><p><a class="go" href="/reading">Send a meter reading</a> <a class="go second" href="/tariffs">Compare our tariffs</a></p></section>
<div class="duo"><section><h2>Planned works</h2><ul class="plain">{"".join(f"<li><b>{day(w['on'])}</b>, {w['from']}:00 to {w['to']}:00: {e(w['street'])}, {e(w['kind'].lower())}</li>" for w in soon)}</ul><p><a href="/works">All planned works</a></p></section>
<section><h2>Moving house?</h2><p>Tell us at least {NOTICE} days before. It takes two minutes in your account.</p>{move}</section>
<section><h2>Where are the five digits?</h2><p>We show you which digits of the meter we need.</p><p><a href="/how-to-read">How to read the meter</a></p></section></div>''')

    @app.get("/contact")
    def contact(request: Request):
        return page(request, "Contact", '<h1>Contact</h1><p>No light or no water? Call <a href="tel:0555017000">0555 017 000</a> at any hour.</p><p>Questions about bills and contracts: <a href="tel:0555017100">0555 017 100</a>, Monday to Friday, 8:00 to 17:00.</p><p>Our counter at 1 Pumphouse Yard is open on Mondays and Thursdays, 9:00 to 12:00.</p>')

    @app.get("/rules")
    def rules(request: Request):
        change = first(3)
        return page(request, "How we bill", f'''<h1>How we bill</h1>
<h2>Meter readings</h2><ul><li>Enter the five black digits. Leave out the red one.</li><li>One reading a day is enough: a second one on the same day is not accepted.</li><li>An electricity meter starts again at 00000 after 99999. Simply enter what you see, and we count on.</li><li>When the usage is more than double the usual, we ask you before we store the reading. Nothing is stored until you say that it is right.</li><li>When the reading at the end of a month is missing, we add an estimate before we make the bill. The next real reading corrects the estimate, so the usage of a month can be very low or even below zero.</li><li>You can send a reading without signing in. We need the number of the meter and the postcode of the home, and both have to belong together.</li></ul>
<h2>Bills</h2><ul><li>You get a bill every three months. It is made from the readings at the beginning and at the end.</li><li>All prices include {VAT}% VAT.</li><li>When a price changes within the three months, we divide the usage by days and round to whole kWh. Every part is charged with the price of its days. The price of Standard changed on {day(change)}, from {euro(OLD_PRICE)} to {euro(31)} for a kWh.</li><li>The instalments that you have paid are taken off. We take what is missing from your bank account 14 days after the bill. What you have paid too much is a credit, and we pay it back on the same day.</li></ul>
<h2>Tariffs</h2><ul><li>A new tariff starts on the first day of the next month. When you choose it after the {LATEST_DAY}th, it starts one month later.</li><li>Steady 24 has a fixed price for 24 months. In this time you cannot change to another tariff.</li></ul>
<h2>Instalments</h2><ul><li>You can choose an instalment from 80% to 150% of our suggestion, in whole euros. It is valid from the first day of the next month.</li></ul>
<h2>Moving</h2><ul><li>Tell us {NOTICE} to {LONGEST} days before you move. Your contracts end on the day of the move, also those with a fixed price.</li><li>We supply the postcodes 30400 to 30499. If you move within this area, your contracts go on at the new address.</li><li>You can cancel a move until we have confirmed it. Your contracts then go on as before.</li></ul>''')

    def cost(tariff, kwh):
        return half_up(kwh * TARIFFS[tariff][1] + 365 * TARIFFS[tariff][2], 100)

    @app.get("/tariffs")
    def tariffs(request: Request):
        own = "" if (me(request) or {}).get("role") == "service" else 'To change your tariff, open <a href="/tariff">My tariff</a>. '
        rows = "".join(f'<section class="tariff"><h2>{t}</h2><p>{x}</p><p><b>{euro(p)}</b> for a kWh and <b>{euro(s)}</b> a day</p><p class="sum" data-price="{p}" data-day="{s}"><b>€{cost(k, 2500):,}</b> a year</p></section>' for k, (t, p, s, _, x) in TARIFFS.items())
        return page(request, "Tariffs", f'''<h1>Our tariffs</h1><section class="calc" id="calc"><h2>What would I pay?</h2><p>How many people live in your home?</p><div class="people">{"".join(f'<button type="button" class="pill" data-kwh="{k}">{n}{" or more" if n == 4 else ""}</button>' for n, k in HOMES)}</div>{field("kwh", "Or enter your usage in kWh a year", "2500", kind="number", more='min="100" max="30000" step="1" inputmode="numeric"')}<p role="status" id="for">For 2,500 kWh a year, in whole euros:</p></section>
<div class="tariffs">{rows}</div><p>All prices include {VAT}% VAT. Water costs {euro(WATER)} for a m³ and {euro(WATER_DAY)} a day in every tariff.</p><p>{own}The rules are under <a href="/rules">How we bill</a>.</p>''')

    @app.get("/how-to-read")
    def how(request: Request):
        alt = "A meter with the black digits 1, 0, 4, 1, 2 and a red digit 7. Only the five black digits are needed." if fixed else "IMG_4471_final2.png"
        return page(request, "How to read the meter", f'<h1>How to read the meter</h1><p>The picture shows which part we need.</p><p><img class="photo" src="/static/meter.svg" width="640" height="260" alt="{alt}"></p><p>The number of the meter is on the small plate below. It begins with E for electricity and W for water.</p><p><a class="go" href="/reading">Send a meter reading</a></p>')

    @app.get("/works")
    def works(request: Request):
        q = request.query_params
        where, kind = (q.get(k) if q.get(k) in all_ else "" for k, all_ in (("district", DISTRICTS), ("kind", UNITS)))

        def hit(w):
            a, b = w["district"] == where, w["kind"] == kind
            if fixed or not (where and kind):
                return (a or not where) and (b or not kind)
            return a or b

        rows, now = [w for w in lab.db["works"] if hit(w)], datetime.now()

        def state(w):
            a, b = (datetime.combine(w["on"], time(h)) for h in (w["from"], w["to"]))
            return "Planned" if now < a else "Now" if now < b else "Finished"

        pick = lambda name, text, options, value: f'<div class="f"><label for="{name}">{text}</label><select id="{name}" name="{name}"><option value="">All</option>' + "".join(f"<option{' selected' if x == value else ''}>{x}</option>" for x in options) + "</select></div>"  # noqa: E731
        return page(request, "Planned works", f'<h1>Planned works</h1><p>In this time there is no electricity or no water in the street. What is finished stays on the list for a week.</p><form class="tools" action="/works">{pick("district", "District", DISTRICTS, where)}{pick("kind", "Supply", UNITS, kind)}<button>Show</button></form><p role="status">{len(rows)} {"entry" if len(rows) == 1 else "entries"}</p>'
                    + (table("Planned works", ["Day", "Time", "Supply", "District", "Street", "Reason", "State"], [[day(w["on"]), f"{w['from']}:00 to {w['to']}:00", w["kind"], w["district"], e(w["street"]), e(w["what"]), state(w)] for w in rows]) if rows else '<p>There are no works like this. <a href="/works">Show all</a></p>'))

    def signin_page(request, to, v=None, err=""):
        v = v or {}
        return page(request, "Sign in", f'<h1>My account</h1>{f"<p class=err role=alert>{e(err)}</p>" if err else ""}<form method="post" action="/signin" class="box"><input type="hidden" name="next" value="{e(to)}">' + field("email", "Email address", v.get("email", ""), kind="email", more='autocomplete="username" required') + field("password", "Password", kind="password", more='autocomplete="current-password" required') + "<button>Sign in</button></form><p>You get your account together with the first bill.</p>")

    @app.get("/signin")
    def signin(request: Request):
        return go("/account") if me(request) else signin_page(request, local_path(request.query_params.get("next"), "/account"))

    @app.post("/signin")
    async def do_signin(request: Request):
        v = await fields(request)
        to = local_path(v.get("next"), "/account")
        key, _, host = v.get("email", "").lower().partition("@")
        user = lab.db["users"].get(key)
        if not user or host != "wattlebrook.example" or user["password"] != v.get("password"):
            return signin_page(request, to, v, "The email address or the password is not correct.")
        sess(request).update(user=key, _rotate=True)
        return go("/desk" if user["role"] == "service" else to)

    @app.post("/signout")
    def signout(request: Request):
        sess(request).clear()
        return go("/")

    # readings

    def check_reading(no, text, sure):
        """Returns the number, what was used since the last reading, a message for the field, and whether to ask first."""
        m = lab.db["meters"][no]
        before = m["rows"][-1]
        if not re.fullmatch(r"[0-9]{1,5}", text):
            return None, 0, "Enter the black digits only, for example 12408.", False
        value = int(text)
        if before["on"] >= date.today():
            return None, 0, "There is a reading for today already. Please come back tomorrow.", False
        used = value - before["value"]
        if fixed and used < 0 and used + FULL <= 10_000:
            used += FULL
        if used < 0:
            return None, 0, f"The reading cannot be lower than the last one, {before['value']:05}.", False
        return value, used, "", used > 2 * usual(m) * (date.today() - before["on"]).days and not sure

    def keep_reading(no, value, check):
        lab.db["meters"][no]["rows"].append({"on": date.today(), "value": value, "how": "to check" if check else "read"})

    def take_reading(request, no, v, form, url, done):
        m = lab.db["meters"][no]
        sure = v.get("sure") == "yes" if fixed else False
        if not fixed and v.get("sure") == "yes":
            return done()
        value, used, err, ask = check_reading(no, v.get("value", ""), sure)
        if err:
            return form(err)
        unit, days = UNITS[m["kind"]], (date.today() - m["rows"][-1]["on"]).days
        if not ask or not fixed:
            keep_reading(no, value, ask or sure)
        if not ask:
            return done()
        again = "".join(f'<input type="hidden" name="{k}" value="{e(v.get(k, ""))}">' for k in ("meter", "postcode", "value") if k in v)
        return page(request, "Is this right?", f'<h1>Is this right?</h1><p class="warn">With {value:05} you have used {used:,} {unit} in {days} days. About {usual(m) * days:,.0f} {unit} are usual.</p><p>Is every digit right? Have you left out the red digit?</p><form method="post" action="{url}" class="acts">{again}<input type="hidden" name="sure" value="yes"><button>Yes, store {value:05}</button><a class="go second" href="{url}">Change the number</a></form>')

    def quick_page(request, v=None, errs=None):
        v, errs = v or {}, errs or {}
        return page(request, "Send a meter reading", '<h1>Send a meter reading</h1><p>You do not have to sign in for this. The reading is stored with the date of today.</p><form method="post" action="/reading" class="box">' + field("meter", "Number of the meter", v.get("meter", ""), errs.get("meter"), "On the small plate, for example E-40001", more='required maxlength="10"') + field("postcode", "Postcode of the home", v.get("postcode", ""), errs.get("postcode"), more='required inputmode="numeric" autocomplete="postal-code" maxlength="5"')
                    + field("value", "Reading", v.get("value", ""), errs.get("value"), 'The five black digits. <a href="/how-to-read">Show me</a>', more='required inputmode="numeric" maxlength="5"') + "<button>Send</button></form>")

    @app.get("/reading")
    def quick(request: Request):
        return quick_page(request)

    @app.post("/reading")
    async def do_quick(request: Request):
        v, errs = await fields(request), {}
        no = v.get("meter", "").upper().replace(" ", "")
        no = no if "-" in no else f"{no[:1]}-{no[1:]}"
        m = lab.db["meters"].get(no)
        if not re.fullmatch(r"[0-9]{5}", v.get("postcode", "")):
            errs["postcode"] = "Enter 5 digits."
        elif not m or fixed and lab.db["homes"][m["home"]]["postcode"] != v["postcode"]:
            errs["meter"] = "We cannot find a meter with this number at this postcode."
        if errs:
            return quick_page(request, v, errs)

        def done():
            tell(request, f"Thank you. The reading {int(v['value']):05} of the meter {no} is stored.")
            return go("/reading")
        return take_reading(request, no, v, lambda err: quick_page(request, v, {"value": err}), "/reading", done)

    def own(request, no):
        m = lab.db["meters"].get(no)
        return m if m and m["home"] == key_of(request) else None

    def digits(m):
        value = f"{m['rows'][-1]['value']:05}"
        return f'<p class="digits" role="img" aria-label="Last reading {value}">' + "".join(f"<b>{d}</b>" for d in value) + "</p>"

    def meter_page(request, no, v=None, err=""):
        m, v = own(request, no), v or {}
        rows, unit = steps(m), UNITS[m["kind"]]
        shown = unit if fixed else "kWh"
        last, peak = m["rows"][-1], max([r["used"] or 0 for r in rows] + [1])
        bars = "".join(f'<rect x="{n * 62 + 8}" y="{120 - max(1, h)}" width="46" height="{max(1, h)}" rx="4"/><text x="{n * 62 + 31}" y="140">{r["on"].day} {r["on"]:%b}</text><text x="{n * 62 + 31}" y="{114 - max(1, h)}">{r["used"]}</text>' for n, (r, h) in enumerate((r, round(95 * max(0, r["used"]) / peak)) for r in rows[-9:] if r["used"] is not None))
        how = {"read": "Read by you", "estimated": "Estimated by us", "to check": "Read by you, we check it"}
        note = lambda r: " (corrects the estimate)" if (r["used"] or 0) < 0 else ""  # noqa: E731
        today = last["on"] >= date.today()
        form = "<p>There is a reading for today. The next one can be sent tomorrow.</p>" if today and not err else f'<form method="post" action="/meters/{no}" class="box">' + field("value", "Reading today", v.get("value", ""), err, 'The five black digits. <a href="/how-to-read">Show me</a>', more='required inputmode="numeric" maxlength="5"') + "<button>Store the reading</button></form>"
        return page(request, f"{m['kind']} meter {no}", f'''<p><a href="/meters">All meters</a></p><h1>{m["kind"]} meter {no}</h1>{digits(m)}<p>Last reading on {day(last["on"])}. On a usual day you use {usual(m):.1f} {shown}.</p>
<h2>New reading</h2>{form}<h2>Usage</h2><div class="scroll" tabindex="0" role="region" aria-label="Chart of the usage"><svg class="bars" viewBox="0 0 566 150" role="img" aria-label="Usage between the readings in {shown}. The numbers are in the table below.">{bars}</svg></div>
{table("Readings", ["Day", "Reading", f"Used since the last reading, in {shown}", "How"], [[day(r["on"]), f"{r['value']:05}", "" if r["used"] is None else f"{r['used']:,}".replace("-", "−") + note(r), how[r["how"]]] for r in reversed(rows)])}<p>After an estimate the next real reading corrects the usage. See <a href="/rules">How we bill</a>.</p>''')

    @app.get("/meters")
    def meters(request: Request):
        if stop := need(request):
            return stop
        return page(request, "Meters", "<h1>My meters</h1><div class='duo'>" + "".join(f'<section><h2><a href="/meters/{k}">{m["kind"]} meter {k}</a></h2>{digits(m)}<p>{day(m["rows"][-1]["on"])}</p></section>' for k, m in own_meters(key_of(request)).items()) + "</div>")

    @app.get("/meters/{no}")
    def one_meter(no: str, request: Request):
        if stop := need(request):
            return stop
        return meter_page(request, no) if own(request, no) else lab.not_found(request)

    @app.post("/meters/{no}")
    async def add_reading(no: str, request: Request):
        if stop := need(request):
            return stop
        if not own(request, no):
            return lab.not_found(request)
        v = await fields(request)

        def done():
            tell(request, f"Thank you. The reading {int(v['value']):05} is stored.")
            return go(f"/meters/{no}")
        return take_reading(request, no, v, lambda err: meter_page(request, no, v, err), f"/meters/{no}", done)

    # bills

    @app.get("/bills")
    def bills(request: Request):
        if stop := need(request):
            return stop
        rows = [[f'<a href="/bills/{b["no"]}">{b["no"]}</a>', f"{day(b['from'])} to {day(b['to'])}", euro(b["total"]), euro(b["paid"]), "{0} {1}".format(outcome(b)[0], euro(outcome(b)[1]))] for b in own_bills(key_of(request))]
        return page(request, "Bills", f'<h1>My bills</h1>{table("Bills", ["Number", "Period", "Total", "Instalments paid", "Result"], rows)}<p>The next bill covers the time from {day(first(1))} to {day(first(-2) - timedelta(1))}.</p>')

    def own_bill(request, no):
        b = lab.db["bills"].get(no)
        return bill(no) if b and b["home"] == key_of(request) else None

    @app.get("/bills/{no}")
    def one_bill(no: str, request: Request):
        if stop := need(request):
            return stop
        if no.endswith(".txt"):
            return bill_file(no[:-4], request)
        b = own_bill(request, no)
        if not b:
            return lab.not_found(request)
        word, amount, text = outcome(b)
        rows = [[a, c, euro(x)] for a, c, x in b["lines"]] + [["<b>Total</b>", f"includes {VAT}% VAT, {euro(b['vat'])}", f"<b>{euro(b['total'])}</b>"], ["Instalments paid", "3 months", euro(-b["paid"])], [f"<b>{word}</b>", "", f"<b>{euro(amount)}</b>"]]
        return page(request, f"Bill {no}", f'<p><a href="/bills">All bills</a></p><h1>Bill {no}</h1><dl><dt>Period</dt><dd>{day(b["from"])} to {day(b["to"])}</dd><dt>Made on</dt><dd>{day(b["made"])}</dd><dt>Tariff</dt><dd>{b["tariff"]}</dd></dl>{table("Lines of the bill", ["What", "How much", "Amount"], rows)}<p class="warn">{text}</p><p><a class="go second" href="/bills/{no}.txt" download>Download the bill (text file)</a></p>')

    def bill_file(no, request):
        b = own_bill(request, no)
        if not b:
            return lab.not_found(request)
        home, (word, amount, text) = home_of(request), outcome(b)
        total = b["total"] if fixed else b["total"] - b["vat"]
        lines = ["WATTLEBROOK ENERGY AND WATER", f"Bill {no} of {day(b['made'])}", "", home["name"], home["street"], f"{home['postcode']} {home['town']}", "", f"Period: {day(b['from'])} to {day(b['to'])}", f"Tariff: {b['tariff']}", ""]
        lines += [f"{a}: {c} = {euro(x)}" for a, c, x in b["lines"]] + [f"Total: {euro(total)}" + (f" (includes {VAT}% VAT, {euro(b['vat'])})" if fixed else ""), f"Instalments paid: {euro(b['paid'])}", f"{word}: {euro(amount)}", "", text]
        return Response("\r\n".join(lines) + "\r\n", media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="bill-{no}.txt"', "Cache-Control": "no-store"})

    # contracts

    def until(home):
        """The last day of a fixed price, or None."""
        months = TARIFFS[home["tariff"]][3]
        last = first(-months, home["since"]) - timedelta(1) if months else None
        return last if last and last >= date.today() else None

    def contract(home):
        if home["ends"]:
            return f"Ends on {day(home['ends'])}, because you move"
        return f"Fixed price until {day(until(home))}" if until(home) else "Runs without a fixed term"

    @app.get("/account")
    def account(request: Request):
        if stop := need(request):
            return stop
        h, b = home_of(request), own_bills(key_of(request))[0]
        then = f'<p>From {day(h["next"][1])}: {TARIFFS[h["next"][0]][0]}</p>' if h["next"] and not h["ends"] else ""
        word, amount, _ = outcome(b)
        return page(request, "Overview", f'''<h1>Hello {e(h["name"].split()[0])}</h1><p>{e(h["street"])}, {h["postcode"]} {e(h["town"])}</p><div class="duo"><section><h2>Electricity</h2><p class="big">{TARIFFS[h["tariff"]][0]}</p><p>{contract(h)}</p>{then}<p><a href="/tariff">My tariff</a></p></section>
<section><h2>Water</h2><p class="big">{euro(WATER)} for a m³</p><p>{f"Ends on {day(h['ends'])}, because you move" if h["ends"] else "Runs without a fixed term"}</p></section>
<section><h2>Latest bill</h2><p class="big">{euro(b["total"])}</p><p>{word} {euro(amount)} after the instalments</p><p><a href="/bills/{b["no"]}">Bill {b["no"]}</a></p></section>
<section><h2>Next instalment</h2><p class="big">€{h["then"] or h["monthly"]}</p><p>on {day(first(-1))}</p><p><a href="/instalments">Instalments</a></p></section></div>''')

    def tariff_page(request, err=""):
        h = home_of(request)
        now, lock = TARIFFS[h["tariff"]], until(h)
        body = f'<h1>My tariff</h1><dl><dt>Now</dt><dd>{now[0]}, {euro(now[1])} for a kWh and {euro(now[2])} a day</dd><dt>Since</dt><dd>{day(h["since"])}</dd><dt>Contract</dt><dd>{contract(h)}</dd></dl>'
        if h["ends"]:
            return page(request, "My tariff", body + f'<p class="warn">Your contract ends on {day(h["ends"])}. Until then the tariff cannot be changed.</p>')
        if h["next"]:
            return page(request, "My tariff", body + f'<p class="warn">You change to {TARIFFS[h["next"][0]][0]} on {day(h["next"][1])}.</p><form method="post" action="/tariff/keep"><button class="second">Keep {now[0]}</button></form>')
        if lock and fixed:
            return page(request, "My tariff", body + f'<p class="warn">The price of {now[0]} is fixed until {day(lock)}. You can choose another tariff when this time is over.</p><p><a href="/rules">How we bill</a></p>')
        others = "".join(f'<label class="pick"><input type="radio" name="tariff" value="{k}" required> <b>{t}</b> {euro(p)} for a kWh and {euro(s)} a day. {x}</label>' for k, (t, p, s, _, x) in TARIFFS.items() if k != h["tariff"])
        return page(request, "My tariff", body + f'<h2>Change the tariff</h2><p>The new tariff starts on {day(tariff_start(date.today()))}.</p><form method="post" action="/tariff" class="box wide"><fieldset><legend>New tariff</legend>{others}{f"<p class=err role=alert>{e(err)}</p>" if err else ""}</fieldset><button>Change the tariff</button></form><p><a href="/tariffs">Compare our tariffs</a></p>')

    @app.get("/tariff")
    def tariff(request: Request):
        return need(request) or tariff_page(request)

    @app.post("/tariff")
    async def change_tariff(request: Request):
        if stop := need(request):
            return stop
        h, to = home_of(request), (await fields(request)).get("tariff")
        if h["ends"] or h["next"] or until(h) and fixed:
            return tariff_page(request)
        if to not in TARIFFS or to == h["tariff"]:
            return tariff_page(request, "Choose a tariff.")
        h["next"] = (to, tariff_start(date.today()))
        tell(request, f"Your new tariff is {TARIFFS[to][0]}. It starts on {day(h['next'][1])}.")
        return go("/tariff")

    @app.post("/tariff/keep")
    def keep_tariff(request: Request):
        if stop := need(request):
            return stop
        h = home_of(request)
        if h["next"]:
            h["next"] = None
            tell(request, f"You keep {TARIFFS[h['tariff']][0]}.")
        return go("/tariff")

    def suggestion(who):
        rows = own_bills(who)
        return -(-sum(b["total"] for b in rows) // (100 * 3 * len(rows)))

    def instalment_page(request, v=None, err=""):
        h, s = home_of(request), suggestion(key_of(request))
        low, high = -(-s * 80 // 100), s * 150 // 100
        return page(request, "Instalments", f'''<h1>Instalments</h1><p>We take the instalment from your bank account on the first day of every month.</p><dl><dt>Now</dt><dd>€{h["monthly"]} a month</dd>{f"<dt>From {day(first(-1))}</dt><dd>€{h['then']} a month</dd>" if h["then"] else ""}<dt>Our suggestion</dt><dd>€{s} a month</dd></dl><p class="tip">The suggestion is the average cost of a month in your last three bills, rounded up to whole euros.</p>
<h2>Change the instalment</h2><form method="post" action="/instalments" class="box">{field("amount", "New instalment in euros", (v or {}).get("amount", ""), err, f"Whole euros, from {low} to {high}", more='required inputmode="numeric" maxlength="4"')}<button>Save</button></form>''')

    @app.get("/instalments")
    def instalments(request: Request):
        return need(request) or instalment_page(request)

    @app.post("/instalments")
    async def change_instalment(request: Request):
        if stop := need(request):
            return stop
        v, s = await fields(request), suggestion(key_of(request))
        low, high = -(-s * 80 // 100), s * 150 // 100
        if not re.fullmatch(r"[0-9]{1,4}", v.get("amount", "")) or not low <= int(v["amount"]) <= high:
            return instalment_page(request, v, f"Enter whole euros from {low} to {high}.")
        h, new = home_of(request), int(v["amount"])
        h["then"] = new if new != h["monthly"] else None
        tell(request, f"From {day(first(-1))} the instalment is €{new} a month." if h["then"] else f"The instalment stays at €{new} a month.")
        return go("/instalments")

    # moving

    def moving_form(request, v=None, errs=None):
        v, errs, today = v or {}, errs or {}, date.today()
        a, b = today + timedelta(NOTICE), today + timedelta(LONGEST)
        return page(request, "Moving", f'<h1>Moving house</h1><p>Tell us when you move and where to. Step 1 of 2.</p><form method="post" action="/moving" class="box">' + field("on", "Day of the move", v.get("on", ""), errs.get("on"), f"From {day(a)} to {day(b)}", "date", f'required min="{a}" max="{b}"') + "<h2>New address</h2>" + field("street", "Street and number", v.get("street", ""), errs.get("street"), more='required autocomplete="off" maxlength="80"') + field("postcode", "Postcode", v.get("postcode", ""), errs.get("postcode"), "We supply 30400 to 30499.", more='required inputmode="numeric" maxlength="5"') + field("town", "Town", v.get("town", ""), errs.get("town"), more='required maxlength="60"') + '<button name="do" value="check">Continue</button></form>')

    def inside(postcode):
        return postcode.startswith("304")

    def about_move(m):
        after = "We supply you at the new address from this day on, with the same tariff." if inside(m["postcode"]) else "We do not supply the new address. Please look for a supplier there."
        return f'<dl><dt>Old address</dt><dd>{e(m["old"])}</dd><dt>Day of the move</dt><dd>{day(m["on"])}</dd><dt>New address</dt><dd>{e(m["street"])}, {e(m["postcode"])} {e(m["town"])}</dd></dl><p>Your contracts at the old address end on {day(m["on"])}. {after}</p>'

    def old(h):
        return f"{h['street']}, {h['postcode']} {h['town']}"

    @app.get("/moving")
    def moving(request: Request):
        if stop := need(request):
            return stop
        m, h = lab.db["moves"].get(key_of(request)), home_of(request)
        if not m:
            return moving_form(request)
        end = '<p>We have confirmed the move. For changes please call 0555 017 100.</p>' if m["state"] == "confirmed" else '<p>You can cancel the move until we have confirmed it.</p><form method="post" action="/moving/cancel"><button class="second">Cancel the move</button></form>'
        return page(request, "Moving", f'<h1>Your move</h1><p><span class="state">{m["state"].capitalize()}</span></p>{about_move({**m, "old": old(h)})}<p>Please send us the last readings of both meters on the day of the move.</p>{end}')

    @app.post("/moving")
    async def do_moving(request: Request):
        if stop := need(request):
            return stop
        if lab.db["moves"].get(key_of(request)):
            return go("/moving")
        v, errs, today = await fields(request), {}, date.today()
        try:
            on = date.fromisoformat(v.get("on", ""))
        except ValueError:
            on = None
        if not on or not today + timedelta(NOTICE) <= on <= today + timedelta(LONGEST):
            errs["on"] = f"Enter a day from {day(today + timedelta(NOTICE))} to {day(today + timedelta(LONGEST))}."
        for k, n, text in (("street", 80, "Enter the street and the number."), ("town", 60, "Enter the town.")):
            if not 2 <= len(v.get(k, "")) <= n:
                errs[k] = text
        if not re.fullmatch(r"[0-9]{5}", v.get("postcode", "")):
            errs["postcode"] = "Enter 5 digits."
        if errs or v.get("do") not in ("check", "book"):
            return moving_form(request, v, errs)
        h, m = home_of(request), {"on": on, **{k: v[k] for k in ("street", "postcode", "town")}}
        if v["do"] == "check":
            again = "".join(f'<input type="hidden" name="{k}" value="{e(v[k])}">' for k in ("on", "street", "postcode", "town"))
            return page(request, "Check your move", f'<h1>Check your move</h1><p>Step 2 of 2.</p>{about_move({**m, "old": old(h)})}<form method="post" action="/moving" class="acts">{again}<button name="do" value="book">Book the move</button><button name="do" value="edit" class="second">Change something</button></form>')
        lab.db["moves"][key_of(request)] = {**m, "state": "booked"}
        h["ends"] = on
        tell(request, "Your move is booked. We confirm it within two working days.")
        return go("/moving")

    @app.post("/moving/cancel")
    def cancel_move(request: Request):
        if stop := need(request):
            return stop
        m = lab.db["moves"].get(key_of(request))
        if m and m["state"] == "booked":
            del lab.db["moves"][key_of(request)]
            if fixed:
                home_of(request)["ends"] = None
            tell(request, "The move is cancelled. Your contracts go on as before.")
        return go("/moving")

    # personal details

    def profile_page(request, v, errs=None):
        errs, h = errs or {}, home_of(request)
        return page(request, "My details", f'<h1>My details</h1><dl><dt>Name</dt><dd>{e(h["name"])}</dd><dt>Address</dt><dd>{e(old(h))}</dd></dl><form method="post" action="/profile" class="box">' + field("phone", "Telephone", v["phone"], errs.get("phone"), kind="tel", more='autocomplete="tel" maxlength="25"') + field("mail", "Email address for bills", v["email"], errs.get("mail"), "You still sign in with the address that we gave you.", kind="email", more='required autocomplete="email" maxlength="100"')
                    + f'<div class="f"><label class="tick"><input type="checkbox" name="post" value="yes"{" checked" if v["post"] else ""}> Send me every bill by post as well</label></div><button>Save</button></form>')

    @app.get("/profile")
    def profile(request: Request):
        return need(request) or profile_page(request, home_of(request))

    @app.post("/profile")
    async def save_profile(request: Request):
        if stop := need(request):
            return stop
        v, errs = await fields(request), {}
        new = {"phone": v.get("phone", ""), "email": v.get("mail", ""), "post": v.get("post") == "yes"}
        if new["phone"] and not (re.fullmatch(r"\+?[0-9 ()/-]{5,25}", new["phone"]) and sum(c.isdigit() for c in new["phone"]) >= 6):
            errs["phone"] = "Enter a telephone number, or leave the field empty."
        if not valid_email(new["email"]) or len(new["email"]) > 100:
            errs["mail"] = "Enter an email address such as name@home.example."
        if errs:
            return profile_page(request, new, errs)
        home_of(request).update(new)
        tell(request, "Your details are saved.")
        return go("/profile")

    # service desk

    @app.get("/desk")
    def desk(request: Request):
        if stop := need(request, "service"):
            return stop
        homes = lab.db["homes"]
        button = lambda url, text: f'<form method="post" action="{url}"><button class="small">{text}</button></form>'  # noqa: E731
        moves = [[e(homes[k]["name"]), day(m["on"]), e(old(homes[k])), f"{e(m['street'])}, {m['postcode']} {e(m['town'])}", m["state"].capitalize(), button(f"/desk/moves/{k}", "Confirm") if m["state"] == "booked" else ""] for k, m in sorted(lab.db["moves"].items(), key=lambda x: x[1]["on"])]
        odd = [[e(homes[m["home"]]["name"]), k, day(m["rows"][-1]["on"]), f"{m['rows'][-2]['value']:05}", f"{m['rows'][-1]['value']:05}", f"{steps(m)[-1]['used']:,} {UNITS[m['kind']]}", button(f"/desk/readings/{k}/accept", "Accept") + button(f"/desk/readings/{k}/remove", "Remove")] for k, m in lab.db["meters"].items() if m["rows"][-1]["how"] == "to check"]
        return page(request, "Service desk", "<h1>Service desk</h1><h2>Moves</h2>" + table("Moves", ["Customer", "Day", "From", "To", "State", "Action"], moves) + "<h2>Readings to check</h2><p>The usage was more than double the usual, and the customer said that the reading is right.</p>" + (table("Readings to check", ["Customer", "Meter", "Day", "Before", "New", "Used", "Action"], odd) if odd else "<p>There is nothing to check.</p>"))

    @app.post("/desk/moves/{who}")
    def confirm_move(who: str, request: Request):
        if stop := need(request, "service"):
            return stop
        m = lab.db["moves"].get(who)
        if not m:
            return lab.not_found(request)
        m["state"] = "confirmed"
        tell(request, f"The move of {lab.db['homes'][who]['name']} is confirmed.")
        return go("/desk")

    @app.post("/desk/readings/{no}/{do}")
    def settle(no: str, do: str, request: Request):
        if stop := need(request, "service"):
            return stop
        m = lab.db["meters"].get(no)
        if not m or do not in ("accept", "remove"):
            return lab.not_found(request)
        if m["rows"][-1]["how"] == "to check":
            if do == "accept":
                m["rows"][-1]["how"] = "read"
            else:
                m["rows"].pop()
            tell(request, f"The reading of the meter {no} is {'accepted' if do == 'accept' else 'removed'}.")
        return go("/desk")

    return app
