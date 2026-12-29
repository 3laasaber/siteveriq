"""Kettle and Crane: a gym with memberships, classes and attendance, a client-side application on a JSON API."""

import asyncio
import re
from datetime import date, datetime, time, timedelta

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from labs.kit import Lab, sess, valid_email

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#15181d"/><path d="M11 13a5 5 0 0 1 10 0" fill="none" stroke="#c8f24a" stroke-width="3"/><circle cx="16" cy="19" r="7.5" fill="#c8f24a"/></svg>'
PLANS = {"basic": {"name": "Basic", "price": 2900, "classes": 4, "text": "The gym floor at any time and 4 classes in every period."}, "plus": {"name": "Plus", "price": 4700, "classes": None, "text": "The gym floor at any time and as many classes as you like."},
         "complete": {"name": "Complete", "price": 6500, "classes": None, "text": "Everything in Plus, with a towel, a locker and one guest a week."}}
PERIOD, JOINING, HOURS, WAITING, AHEAD, AGE = 30, 1500, 6, 5, 7, 16
KINDS = {"Yoga": ("Slow Flow", "tove", "Studio 2", 60, 10), "Strength": ("Barbell Basics", "maud", "Main floor", 60, 8), "Cycling": ("Hill Ride", "ruben", "Cycle room", 45, 10), "Boxing": ("Bag Work", "maud", "Studio 1", 45, 8)}
STARTS = (time(7), time(12, 15), time(17, 30), time(19))
COACHES = {"maud": "Maud Ellery", "ruben": "Ruben Achebe", "tove": "Tove Lind"}
OTHERS = {"priya": "Priya Nolan", "anders": "Anders Quill", "bea": "Bea Marlow", "cato": "Cato Finch", "dunya": "Dunya Reiss", "eamon": "Eamon Vale", "greta": "Greta Oduya", "hugo": "Hugo Stern", "isla": "Isla Petrov", "jonah": "Jonah Abara", "kaia": "Kaia Winters", "leo": "Leo Santoro"}
VIEWS = r"/|/classes|/classes/\d+|/plans|/join|/signin|/rules|/bookings|/account|/account/plan/(basic|plus|complete)|/visits|/coach|/coach/\d+|/desk"


def seed():
    today, now = date.today(), datetime.now()
    ago = lambda n: today - timedelta(n)  # noqa: E731
    crowd, classes = list(OTHERS), []

    def add(kind, start, name=None):
        title, coach, room, minutes, places = KINDS[kind]
        n = len(classes)
        people = [crowd[(n * 5 + k) % len(crowd)] for k in range(2 + n * 3 % 5)]
        gone = start < now
        classes.append({"id": 1001 + n, "kind": kind, "name": name or title, "coach": coach, "room": room, "start": start, "minutes": minutes, "places": places, "booked": [{"who": p, "on": min(start.date(), today) - timedelta(1)} for p in people] if start.date() < today + timedelta(AHEAD) else [], "waiting": [],
                        "present": [p for k, p in enumerate(people) if (n + k) % 4] if gone and start.date() < ago(1) else []})
        return classes[-1]

    for d in range(-7, 14):
        on = today + timedelta(d)
        for i, at in enumerate(STARTS):
            add(list(KINDS)[(on.toordinal() + i) % 4], datetime.combine(on, at))
    soon = add("Boxing", (now + timedelta(hours=4)).replace(minute=0, second=0, microsecond=0), "Open Circuit")
    soon["booked"] = [{"who": p, "on": ago(1)} for p in ("wren", "hugo", "isla")]

    def one(kind, day):
        return next(c for c in classes if c["kind"] == kind and c["start"].date() == today + timedelta(day))

    full = one("Yoga", 2)
    full["booked"] = [{"who": p, "on": ago(2)} for p in crowd[1:10]] + [{"who": "ossian", "on": ago(1)}]
    full["waiting"] = ["priya", "wren"]
    one("Cycling", -3)["booked"].append({"who": "wren", "on": ago(5)})
    one("Cycling", -3)["present"].append("wren")
    for kind, d in (("Strength", -4), ("Cycling", -2), ("Strength", 4)):
        one(kind, d)["booked"].append({"who": "ossian", "on": ago(6)})
    one("Strength", -4)["present"].append("ossian")
    # the coach has not marked these yet
    for kind in ("Strength", "Boxing", "Cycling"):
        c = one(kind, -1)
        c["booked"], c["present"] = [{"who": p, "on": ago(3)} for p in crowd[:5]], []

    def pays(first, count, plan, extra=None):
        rows = []
        for n in range(count):
            lines = [[f"{PLANS[plan]['name']} membership, 30 days", PLANS[plan]["price"]]]
            if not n:
                lines.append(["Joining fee, once", JOINING])
            if n == extra:
                lines.append(["Towel hire", 300])
            rows.append({"no": f"R-{first + n}", "on": ago(18 + PERIOD * (count - 1 - n)), "lines": lines})
        return rows

    def visit(d, h, m):
        return datetime.combine(ago(d), time(h, m))

    users = {"wren": {"name": "Wren Halloran", "email": "wren@kettlecrane.example", "password": "Kettle-2026!", "role": "member", "plan": "basic", "from": ago(18), "late": [], "next": None, "pays": pays(7120, 4, "basic", 2), "stats": [12, 8], "visits": [visit(1, 18, 5), visit(3, 17, 20), visit(6, 7, 40), visit(6, 18, 55), visit(9, 8, 10), visit(14, 19, 2), visit(20, 18, 30)]},
             "ossian": {"name": "Ossian Drake", "email": "ossian@kettlecrane.example", "password": "Crane-2026!", "role": "member", "plan": "basic", "from": ago(9), "late": [], "next": None, "pays": [{**p, "on": p["on"] + timedelta(9)} for p in pays(7204, 2, "basic")], "stats": [7, 6], "visits": [visit(2, 17, 15), visit(4, 18, 50), visit(8, 6, 45)]},
             "maud": {"name": "Maud Ellery", "email": "maud@kettlecrane.example", "password": "Whistle-2026!", "role": "coach"}, "hollis": {"name": "Hollis Brandvold", "email": "hollis@kettlecrane.example", "password": "Turnstile-2026!", "role": "manager"}}
    for n, (k, name) in enumerate(OTHERS.items()):
        plan = ("plus", "basic", "complete", "plus")[n % 4]
        users[k] = {"name": name, "email": f"{k}@member.example", "password": None, "role": "member", "plan": plan, "from": ago(2 + n * 2), "late": [], "next": None, "pays": [], "stats": [4, 4], "visits": [visit(1 + n % 5, 9 + n % 9, n * 4 % 60)]}
    return {"classes": classes, "users": users, "receipt": 7300, "joined": 0}


def euros(cents):
    return f"{cents / 100:.2f}"


def create_app(fixed: bool = False):
    lab = Lab("gym", fixed, "crane_sid", seed, ICON)
    app = lab.app
    css, js = lab.asset("gym.css", "gym.css"), lab.asset("gym.js", "gym.js")
    zoom = "" if fixed else ", maximum-scale=1, user-scalable=no"

    def shell(status=200):
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1{zoom}"><title>Kettle and Crane</title><meta name="description" content="Kettle and Crane, a gym with classes that is open day and night.">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><div id="top"></div><main id="main" tabindex="-1"><h1>Kettle and Crane</h1><p>Loading…</p></main><div id="said" role="status" aria-live="polite"></div><footer><p>Kettle and Crane, 9 Foundry Yard, Eastmere. Telephone 0555 019 300.</p></footer><noscript><p>This site needs JavaScript.</p></noscript></body></html>''', status, headers={"Cache-Control": "no-store"})

    def say(data, status=200):
        return JSONResponse(data, status, headers={"Cache-Control": "no-store"})

    def refuse(text, status=422):
        return say({"error": text}, status)

    lab.not_found = lambda request: refuse("This does not exist.", 404) if request.url.path.startswith(("/api/", "/static/")) else shell(404)
    lab.crash_page = lambda request, error: refuse("The server could not answer.", 500)

    def me(request):
        return lab.db["users"].get(sess(request).get("user"))

    def guard(request, *roles):
        user = me(request)
        if not user:
            return refuse("Please sign in.", 401)
        if roles and user["role"] not in roles:
            return refuse("This page is not part of your account.", 403)

    async def body(request):
        try:
            data = await request.json()
        except ValueError:
            data = None
        return data if isinstance(data, dict) else {}

    def renew(u):
        """Start a new period when the old one is over; a planned change of plan begins with it."""
        while (date.today() - u["from"]).days >= PERIOD:
            u["from"] += timedelta(PERIOD)
            if u["next"]:
                u.update(plan=u["next"], next=None)

    def used(key):
        u = lab.db["users"][key]
        renew(u)
        return sum(b["who"] == key and b["on"] >= u["from"] for c in lab.db["classes"] for b in c["booked"]) + sum(d >= u["from"] for d in u["late"])

    def class_of(id):
        return next((c for c in lab.db["classes"] if str(c["id"]) == id), None)

    def show(c, key=None):
        mine = "booked" if any(b["who"] == key for b in c["booked"]) else "waiting" if key in c["waiting"] else ""
        return {**{k: c[k] for k in ("id", "kind", "name", "room", "minutes", "places")}, "coach": COACHES[c["coach"]], "start": f'{c["start"]:%Y-%m-%dT%H:%M}', "booked": len(c["booked"]), "waiting": len(c["waiting"]), "mine": mine, "place": c["waiting"].index(key) + 1 if mine == "waiting" else 0,
                "opens": f'{c["start"].date() - timedelta(AHEAD - 1)}' if c["start"].date() >= date.today() + timedelta(AHEAD) else "", "over": c["start"] <= datetime.now(), "late": c["start"] - datetime.now() < timedelta(hours=HOURS)}

    @app.get("/api/me")
    def who(request: Request):
        u = me(request)
        return say({"user": {"name": u["name"], "role": u["role"]} if u else None})

    @app.get("/api/now")
    def inside():
        n = datetime.now()
        return say({"inside": 12 + (n.hour * 60 + n.minute) * 7 % 31 + n.second // 20, "at": f"{n:%H:%M}"})

    @app.get("/api/plans")
    def plans():
        return say({"plans": [{"id": k, "name": p["name"], "price": p["price"], "text": p["text"], "first": p["price"] + JOINING} for k, p in PLANS.items()], "joining": JOINING})

    @app.post("/api/session")
    async def signin(request: Request):
        v = await body(request)
        for key, u in lab.db["users"].items():
            if u["password"] and u["email"] == str(v.get("email", "")).strip().lower() and u["password"] == v.get("password"):
                sess(request).update(user=key, _rotate=True)
                return say({"user": {"name": u["name"], "role": u["role"]}})
        return say({"error": "The email address or the password is not correct."})

    @app.delete("/api/session")
    def signout(request: Request):
        sess(request).clear()
        return say({})

    @app.get("/api/classes")
    def classes(request: Request):
        week = 1 if request.query_params.get("week") == "1" else 0
        first = date.today() + timedelta(7 * week)
        key = sess(request).get("user")
        rows = sorted((c for c in lab.db["classes"] if first <= c["start"].date() < first + timedelta(7)), key=lambda c: c["start"])
        return say({"classes": [show(c, key) for c in rows if c["start"] > datetime.now()]})

    @app.get("/api/classes/{id}")
    def one_class(id: str, request: Request):
        c = class_of(id)
        return say({"class": show(c, sess(request).get("user"))}) if c else refuse("This class does not exist.", 404)

    @app.post("/api/classes/{id}/book")
    async def book(id: str, request: Request):
        stop, c, key = guard(request, "member"), class_of(id), sess(request).get("user")
        if stop or not c:
            return stop or refuse("This class does not exist.", 404)
        state = show(c, key)
        if state["over"] or state["opens"]:
            return refuse("This class cannot be booked at the moment.", 409)
        if fixed and state["mine"] or key in c["waiting"]:
            return refuse("You are on the list of this class already.", 409)
        plan = PLANS[me(request)["plan"]]
        if plan["classes"] and used(key) >= plan["classes"]:
            return refuse(f'You have used the {plan["classes"]} classes of this period. With Plus you can book as many as you like.')
        await asyncio.sleep(0.4)  # the door system is told about every booking
        if fixed and show(c, key)["mine"]:
            return refuse("You are on the list of this class already.", 409)
        if len(c["booked"]) < c["places"]:
            c["booked"].append({"who": key, "on": date.today()})
            return say({"state": "booked"})
        if len(c["waiting"]) >= WAITING:
            return refuse("The class and its waiting list are full.")
        c["waiting"].append(key)
        return say({"state": "waiting", "place": len(c["waiting"])})

    @app.post("/api/classes/{id}/cancel")
    def cancel(id: str, request: Request):
        stop, c, key = guard(request, "member"), class_of(id), sess(request).get("user")
        if stop or not c:
            return stop or refuse("This class does not exist.", 404)
        state = show(c, key)
        if not state["mine"] or state["over"]:
            return refuse("You have no booking to cancel.", 409)
        if state["mine"] == "waiting":
            c["waiting"].remove(key)
            return say({"counted": False})
        old = next(b for b in c["booked"] if b["who"] == key)
        c["booked"].remove(old)
        counted = fixed and state["late"]
        if counted:
            me(request)["late"].append(old["on"])
        free = [w for w in c["waiting"] if (n := PLANS[lab.db["users"][w]["plan"]]["classes"]) is None or used(w) < n]
        if free:  # the place goes to somebody on the waiting list
            chosen = free[0 if fixed else -1]
            c["waiting"].remove(chosen)
            c["booked"].append({"who": chosen, "on": date.today()})
        return say({"counted": counted})

    @app.get("/api/bookings")
    def bookings(request: Request):
        stop, key = guard(request, "member"), sess(request).get("user")
        if stop:
            return stop
        rows = []
        for c in sorted(lab.db["classes"], key=lambda c: c["start"]):
            if c["start"] > datetime.now():
                rows += [show(c, key)] * (sum(b["who"] == key for b in c["booked"]) + (key in c["waiting"]))
        plan = PLANS[me(request)["plan"]]
        return say({"classes": rows, "used": used(key), "limit": plan["classes"], "plan": plan["name"]})

    @app.get("/api/account")
    def account(request: Request):
        stop, u, key = guard(request, "member"), me(request), sess(request).get("user")
        if stop:
            return stop
        n = used(key)
        return say({"name": u["name"], "email": u["email"], "plan": u["plan"], "planName": PLANS[u["plan"]]["name"], "price": PLANS[u["plan"]]["price"], "from": str(u["from"]), "until": str(u["from"] + timedelta(PERIOD - 1)), "left": PERIOD - (date.today() - u["from"]).days, "used": n, "limit": PLANS[u["plan"]]["classes"],
                    "next": PLANS[u["next"]]["name"] if u["next"] else "", "payments": [{"no": p["no"], "on": str(p["on"]), "sum": sum(x[1] for x in p["lines"]), "what": ", ".join(x[0] for x in p["lines"])} for p in reversed(u["pays"])]})

    def quote(u, plan):
        """What is due today for a change of plan."""
        renew(u)
        gone = (date.today() - u["from"]).days
        more = PLANS[plan]["price"] - PLANS[u["plan"]]["price"]
        return {"plan": plan, "name": PLANS[plan]["name"], "price": PLANS[plan]["price"], "now": PLANS[u["plan"]]["name"], "left": PERIOD - gone, "more": more, "due": round(more * (PERIOD - gone if fixed else gone) / PERIOD) if more > 0 else 0, "starts": str(date.today() if more > 0 else u["from"] + timedelta(PERIOD))}

    @app.get("/api/account/quote/{plan}")
    def ask(plan: str, request: Request):
        stop = guard(request, "member")
        if stop or plan not in PLANS or plan == me(request)["plan"]:
            return stop or refuse("Choose another plan than the one that you have.", 404)
        return say(quote(me(request), plan))

    @app.post("/api/account/plan")
    async def change(request: Request):
        stop, plan = guard(request, "member"), str((await body(request)).get("plan"))
        if stop or plan not in PLANS or plan == me(request)["plan"]:
            return stop or refuse("Choose another plan than the one that you have.")
        u = me(request)
        q = quote(u, plan)
        if q["more"] > 0:
            lab.db["receipt"] += 1
            u["pays"].append({"no": f'R-{lab.db["receipt"]}', "on": date.today(), "lines": [[f'Change from {q["now"]} to {q["name"]}, {q["left"]} days', q["due"]]]})
            u.update(plan=plan, next=None)
        else:
            u["next"] = plan
        return say(q)

    @app.get("/api/receipts/{no}.txt")
    def receipt(no: str, request: Request):
        stop = guard(request, "member")
        if stop:
            return stop
        p = next((p for p in me(request)["pays"] if p["no"] == no), None)
        if not p:
            return refuse("This receipt does not exist.", 404)
        if not fixed:
            p = me(request)["pays"][-1]
        lines = ["Kettle and Crane", "9 Foundry Yard, Eastmere", "", f"Receipt {p['no']}", f"Date    {p['on'].day} {p['on']:%B %Y}", f"Member  {me(request)['name']}", ""] + [f"{t:<44}{euros(n):>10}" for t, n in p["lines"]] + [f"{'Total EUR':<44}{euros(sum(n for _, n in p['lines'])):>10}", ""]
        return Response("\n".join(lines), media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="receipt-{no}.txt"', "Cache-Control": "no-store"})

    @app.get("/api/visits")
    def visits(request: Request):
        stop, u = guard(request, "member"), me(request)
        if stop:
            return stop
        renew(u)
        rows = sorted(u["visits"], reverse=True)
        return say({"visits": [f"{v:%Y-%m-%dT%H:%M}" for v in rows], "days": len({v.date() for v in rows if v.date() >= u["from"]}), "from": str(u["from"]), "booked": u["stats"][0], "came": u["stats"][1]})

    @app.post("/api/join")
    async def join(request: Request):
        raw = await body(request)
        v = {k: str(raw.get(k, "")).strip() for k in ("name", "email", "born", "plan")}
        errs = {}
        if not 2 <= len(v["name"]) <= 80:
            errs["name"] = "Enter your full name."
        if not valid_email(v["email"]) or len(v["email"]) > 100:
            errs["email"] = "Enter an email address such as name@post.example."
        elif any(u["email"] == v["email"].lower() for u in lab.db["users"].values()):
            errs["email"] = "There is a membership with this email address already."
        try:
            born = date.fromisoformat(v["born"])
        except ValueError:
            born = None
        today = date.today()
        if not born or not date(1900, 1, 1) <= born < today:
            errs["born"] = "Enter your date of birth."
        elif fixed and today.year - born.year - ((today.month, today.day) < (born.month, born.day)) < AGE:
            errs["born"] = f"You have to be at least {AGE} years old to become a member."
        if v["plan"] not in PLANS:
            errs["plan"] = "Choose a plan."
        if errs:
            return say({"errors": errs})
        lab.db["joined"] += 1
        return say({"name": v["name"], "plan": PLANS[v["plan"]]["name"], "first": PLANS[v["plan"]]["price"] + JOINING})

    @app.get("/api/coach/classes")
    def coach_classes(request: Request):
        stop = guard(request, "coach")
        if stop:
            return stop
        key, now = sess(request)["user"], datetime.now()
        rows = sorted((c for c in lab.db["classes"] if date.today() - timedelta(3) <= c["start"].date() <= date.today() + timedelta(3)), key=lambda c: c["start"])
        return say({"classes": [{**show(c), "own": c["coach"] == key, "marked": len(c["present"]), "over": c["start"] <= now} for c in rows]})

    @app.get("/api/coach/classes/{id}")
    def coach_class(id: str, request: Request):
        stop, c = guard(request, "coach"), class_of(id)
        if stop or not c:
            return stop or refuse("This class does not exist.", 404)
        people = [b["who"] for b in c["booked"]]
        return say({"class": show(c), "own": c["coach"] == sess(request)["user"], "mayMark": c["coach"] == sess(request)["user"] or not fixed, "people": [{"id": p, "name": lab.db["users"][p]["name"], "present": p in c["present"]} for p in people], "waiting": [lab.db["users"][p]["name"] for p in c["waiting"]]})

    @app.put("/api/coach/classes/{id}/attendance")
    async def attendance(id: str, request: Request):
        stop, c = guard(request, "coach"), class_of(id)
        if stop or not c:
            return stop or refuse("This class does not exist.", 404)
        if fixed and c["coach"] != sess(request)["user"]:
            return refuse("You can mark the attendance of your own classes only.", 403)
        present = (await body(request)).get("present")
        if c["start"] > datetime.now() or not isinstance(present, list) or any(p not in [b["who"] for b in c["booked"]] for p in present):
            return refuse("The attendance could not be saved.")
        c["present"] = present
        return say({"present": len(present)})

    @app.get("/api/desk")
    def desk(request: Request):
        stop = guard(request, "manager")
        if stop:
            return stop
        rows = [{"id": k, "name": u["name"], "plan": PLANS[u["plan"]]["name"], "until": str(u["from"] + timedelta(PERIOD - 1)), "last": f'{max(u["visits"]):%Y-%m-%dT%H:%M}', "today": sum(v.date() == date.today() for v in u["visits"])} for k, u in lab.db["users"].items() if u["role"] == "member" and (renew(u) or True)]
        return say({"members": sorted(rows, key=lambda r: r["name"])})

    @app.post("/api/desk/{key}/visit")
    def check_in(key: str, request: Request):
        stop, u = guard(request, "manager"), lab.db["users"].get(key)
        if stop or not u or u["role"] != "member":
            return stop or refuse("This member does not exist.", 404)
        u["visits"].append(datetime.now())
        return say({"name": u["name"]})

    @app.get("/{path:path}")
    def view(path: str, request: Request):
        if path.startswith(("api/", "static/")):
            return lab.not_found(request)
        return shell(200 if re.fullmatch(VIEWS, "/" + path) else 404)

    return app
