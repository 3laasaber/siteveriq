"""Mossbridge Deals: contacts, deals, tasks and forecast of a small sales team, a client-side application on a JSON API."""

import asyncio
import csv
import io
import re
from datetime import date, datetime, timedelta

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from labs.kit import Lab, sess, valid_email

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="16" fill="#4b2357"/><path d="M7 20c4-9 14-9 18 0M7 20h18M12 20v-5M20 20v-5" fill="none" stroke="#f7c9b8" stroke-width="2.5"/></svg>'
STAGES = {"Lead": 10, "Qualified": 30, "Proposal": 50, "Negotiation": 80, "Won": 100, "Lost": 0}
OPEN = ("Lead", "Qualified", "Proposal", "Negotiation")
WINDOW, QUIET, LOW, HIGH, PER_PAGE, LIMIT = 90, 14, 5, 8, 10, 9_999_999
VIEWS = r"/|/guide|/signin|/deals|/deals/list|/deals/new|/deals/\d{1,6}|/contacts|/contacts/new|/contacts/\d{1,6}|/contacts/\d{1,6}/edit|/import|/tasks|/report"
SAMPLE = "name,company,email,phone\r\nJorun Halvey,Halvey Boats,jorun@halvey.example,0555 013 801\r\nTomasz Birk,Birk and Sons,tomasz@birk.example,0555 013 802\r\nAmara Lisle,Lisle Interiors,amara@lisle.example,0555 013 803"


def seed():
    today = date.today()
    ago = lambda n: today - timedelta(n)  # noqa: E731
    names = (("Adela Quist", "Quist Ceramics"), ("Anders Holt", "Holt Printing"), ("Ansel Brook", "Brook and Fern"), ("Bram Ostrander", "Ostrander Bikes"), ("Brigitta Hale", "Hale Optics"), ("Calla Winslow", "Winslow Tea"), ("Cedric Amaro", "Amaro Lighting"), ("Dorthe Finn", "Finn Textiles"), ("Edda Moran", "Moran Clinics"), ("Emre Tolga", "Tolga Foods"), ("Fiona Marsh", "Marsh Hotels"), ("Gareth Lunn", "Lunn Gardens"), ("Hilde Rask", "Rask Furniture"), ("Ines Calder", "Calder Studio"), ("Jonas Petri", "Petri Tools"), ("Jonas Petri", "Ravenna Glass"),
             ("Katya Orlen", "Orlen Travel"), ("Lucan Shaw", "Shaw Audio"), ("ليلى حداد", "Haddad Spices"), ("Mirela Stoyan", "Stoyan Books"), ("Nils Aker", "Aker Marine"), ("Odile Renner", "Renner Paper"), ("Pavel Dusek", "Dusek Toys"), ("Rhona Blythe", "Blythe Farms"), ("Sefa Aydin", "Aydin Ceilings"), ("Una Kessel", "Kessel Labels"))
    contacts = {}
    for n, (name, company) in enumerate(names):
        mail = "laila" if n == 18 else name.split()[0].lower()
        contacts[201 + n] = {"name": name, "company": company, "email": f"{mail}@{company.split()[0].lower()}.example", "phone": f"0555 013 {501 + n * 7}", "note": ""}
    contacts[204]["note"] = "Prefers calls in the morning."
    rows = (("Showroom lamps", 207, "yara", "Negotiation", 24000, 12, 2), ("Spring catalogue", 202, "emil", "Negotiation", 8600, 20, 4), ("Hotel reception desk", 211, "corin", "Negotiation", 31000, 31, 6),
            ("Workshop shelves", 215, "yara", "Proposal", 14200, 25, 3), ("Window displays", 216, "emil", "Proposal", 9800, 34, 19), ("Tea room fittings", 206, "yara", "Proposal", 17500, 40, 5), ("Waiting room chairs", 209, "corin", "Proposal", 12600, 22, 1),
            ("Bike stands", 204, "yara", "Qualified", 7400, 45, 8), ("Market stall set", 219, "emil", "Qualified", 5200, 38, 2), ("Reading corner", 220, "yara", "Qualified", 6900, 52, 16), ("Garden benches", 212, "emil", "Qualified", 11300, 60, 7), ("Shop counter", 214, "corin", "Qualified", 8800, 48, 9), ("Packing tables", 222, "yara", "Qualified", 4700, 41, 3), ("Toy shelves", 223, "emil", "Qualified", 9100, 57, 11), ("Farm shop signs", 224, "yara", "Qualified", 3600, 36, 4),
            ("Boat cabin panels", 221, "yara", "Lead", 15800, 75, 1), ("Listening booth", 218, "emil", "Lead", 13400, 80, 21), ("Travel desk", 217, "corin", "Lead", 7200, 66, 5), ("Sample cabinet", 225, "emil", "Lead", 2900, 70, 6),
            ("Kiln room racks", 201, "yara", "Won", 18000, -20, 20), ("Optician's counter", 205, "yara", "Won", 21500, -41, 41), ("Cutting tables", 208, "yara", "Won", 12500, -63, 63), ("Canteen tables", 210, "corin", "Won", 9800, -33, 33), ("Dining set", 213, "emil", "Won", 16400, -140, 140), ("Studio partition", 214, "yara", "Won", 10200, -126, 126),
            ("Label archive", 226, "yara", "Lost", 5600, -15, 15, "Too expensive"), ("Flower stand", 203, "yara", "Lost", 3900, -52, 52, "Bought elsewhere"), ("Tool wall", 215, "corin", "Lost", 6100, -47, 47, "Project cancelled"), ("Hat rack", 208, "emil", "Lost", 2400, -101, 101, "Too expensive"))
    deals = {}
    for n, (title, contact, owner, stage, value, close, quiet, *reason) in enumerate(rows):
        deals[401 + n] = {"title": title, "contact": contact, "owner": owner, "stage": stage, "chance": STAGES[stage], "value": value, "close": today + timedelta(close), "changed": ago(quiet), "closed": ago(quiet) if stage in ("Won", "Lost") else None, "reason": reason[0] if reason else "", "notes": []}
    deals[401]["notes"] = [{"by": "yara", "on": ago(9), "text": "Cedric wants 40 lamps & a dimmer for each room."}, {"by": "yara", "on": ago(2), "text": "He asked for <matt> black. Price is agreed."}]
    tasks = [{"id": 801 + n, "who": who, "text": text, "due": today + timedelta(due), "done": done} for n, (who, text, due, done) in enumerate((("yara", "Call Bram about the bike stands", 0, False), ("yara", "Send the drawing of the shelves", -3, False), ("yara", "Prepare samples for Winslow Tea", 4, False), ("yara", "Book a room for the visit of Cedric", -6, True), ("emil", "Measure the market stall", 0, False), ("emil", "Ask Odile for the paper sizes", 2, False), ("corin", "Look at the quotas", -1, False), ("corin", "Plan the team lunch", 0, False)))]
    users = {"corin": {"name": "Corin Hathersage", "role": "lead", "password": "Anchor-2026!", "quota": 25000}, "yara": {"name": "Yara Benning", "role": "rep", "password": "Harvest-2026!", "quota": 40000}, "emil": {"name": "Emil Sandoval", "role": "rep", "password": "Lantern-2026!", "quota": 30000}, "ottilie": {"name": "Ottilie Graff", "role": "assistant", "password": "Stapler-2026!", "quota": 0}}
    return {"contacts": contacts, "deals": deals, "tasks": tasks, "users": users, "next": 901}


def create_app(fixed: bool = False):
    lab = Lab("pipeline", fixed, "mossbridge", seed, ICON)
    app = lab.app
    css, js = lab.asset("pipeline.css", "pipeline.css"), lab.asset("pipeline.js", "pipeline.js")

    def shell(status=200):
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Mossbridge Deals</title><meta name="description" content="Mossbridge Deals keeps the contacts, deals and tasks of a small sales team.">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><div id="head"></div><main id="main" tabindex="-1"><h1>Mossbridge Deals</h1><p>Loading…</p></main><div id="note" role="status" aria-live="polite"></div><noscript><p>This application needs JavaScript.</p></noscript></body></html>''', status, headers={"Cache-Control": "no-store"})

    def say(data, status=200):
        return JSONResponse(data, status, headers={"Cache-Control": "no-store"})

    def refuse(text, status=422):
        return say({"error": text}, status)

    lab.not_found = lambda request: refuse("This does not exist.", 404) if request.url.path.startswith(("/api/", "/static/")) else shell(404)
    lab.crash_page = lambda request, error: refuse("The server could not answer.", 500)

    def key_of(request):
        return sess(request).get("user")

    def me(request):
        return lab.db["users"].get(key_of(request))

    def guard(request, *roles):
        user = me(request)
        if not user:
            return refuse("Please sign in.", 401)
        if roles and user["role"] not in roles:
            return refuse("Your account can read this, but not change it.", 403)

    async def body(request):
        try:
            data = await request.json()
        except ValueError:
            data = None
        return {k: v.strip() for k, v in data.items() if isinstance(v, str)} if isinstance(data, dict) else {}

    def get(table, id):
        return lab.db[table].get(int(id)) if re.fullmatch(r"[0-9]{1,6}", id) else None

    def day_of(value):
        try:
            return date.fromisoformat(value)
        except (TypeError, ValueError):
            return None

    def weight(d):
        """What an open deal counts in the forecast."""
        return (d["value"] * d["chance"] + 50) // 100 if d["stage"] in OPEN else 0

    def may_change(request, d):
        user = me(request)
        if user["role"] == "rep":
            return d["stage"] in OPEN and (d["owner"] == key_of(request) or not fixed)
        return user["role"] == "lead"

    def show(id, d):
        c = lab.db["contacts"].get(d["contact"], {"name": "Deleted contact", "company": ""})
        return {"id": id, "title": d["title"], "contact": d["contact"], "person": c["name"], "company": c["company"], "owner": d["owner"], "ownerName": lab.db["users"][d["owner"]]["name"], "stage": d["stage"], "chance": d["chance"], "value": d["value"], "weight": weight(d), "close": str(d["close"]), "closed": str(d["closed"] or ""), "recent": bool(d["closed"]) and (date.today() - d["closed"]).days < WINDOW,
                "reason": d["reason"], "quiet": (date.today() - d["changed"]).days if d["stage"] in OPEN and (date.today() - d["changed"]).days >= QUIET else 0}

    @app.get("/api/me")
    def who(request: Request):
        u = me(request)
        return say({"user": {"id": key_of(request), "name": u["name"], "role": u["role"]} if u else None})

    @app.post("/api/session")
    async def signin(request: Request):
        v = await body(request)
        key, _, host = v.get("email", "").lower().partition("@")
        u = lab.db["users"].get(key)
        if not u or host != "mossbridge.example" or u["password"] != v.get("password"):
            return say({"error": "The email address or the password is not correct."})
        sess(request).update(user=key, _rotate=True)
        return say({"user": {"id": key, "name": u["name"], "role": u["role"]}})

    @app.delete("/api/session")
    def signout(request: Request):
        sess(request).clear()
        return say({})

    def task(t):
        late = t["due"] < date.today() or not fixed and t["due"] == date.today()
        return {"id": t["id"], "text": t["text"], "due": str(t["due"]), "done": t["done"], "overdue": not t["done"] and late}

    def my_tasks(request):
        return [task(t) for t in sorted(lab.db["tasks"], key=lambda t: (t["done"], t["due"], t["id"])) if t["who"] == key_of(request)]

    @app.get("/api/home")
    def home(request: Request):
        if stop := guard(request):
            return stop
        all_ = me(request)["role"] != "rep"
        rows = [show(k, d) for k, d in lab.db["deals"].items() if d["stage"] in OPEN and (all_ or d["owner"] == key_of(request))]
        return say({"team": all_, "open": len(rows), "sum": sum(d["value"] for d in rows), "forecast": sum(d["weight"] for d in rows), "quiet": [d for d in rows if d["quiet"]], "tasks": [t for t in my_tasks(request) if not t["done"]]})

    # deals

    @app.get("/api/people")
    def people(request: Request):
        return guard(request) or say({"people": [{"id": k, "name": u["name"]} for k, u in lab.db["users"].items() if u["role"] != "assistant"], "contacts": sorted(({"id": k, "name": c["name"], "company": c["company"]} for k, c in lab.db["contacts"].items()), key=lambda c: (c["name"].lower(), c["company"]))})

    @app.get("/api/deals")
    def deals(request: Request):
        return guard(request) or say({"deals": [show(k, d) for k, d in lab.db["deals"].items()]})

    def read_value(v, errs):
        if re.fullmatch(r"[0-9]{1,7}", v.get("value", "")) and 1 <= int(v["value"]) <= LIMIT:
            return int(v["value"])
        errs["value"] = "Enter whole dollars, for example 12500."

    @app.post("/api/deals")
    async def add_deal(request: Request):
        if stop := guard(request, "lead", "rep"):
            return stop
        v, errs = await body(request), {}
        value, close, c = read_value(v, errs), day_of(v.get("close")), get("contacts", v.get("contact", ""))
        if not 2 <= len(v.get("title", "")) <= 80:
            errs["title"] = "Enter a title of 2 to 80 characters."
        if not c:
            errs["contact"] = "Choose a contact."
        if not close or not date.today() <= close <= date.today() + timedelta(1000):
            errs["close"] = "Enter a day from today on."
        if errs:
            return say({"errors": errs})
        id = lab.db["next"]
        lab.db["next"] += 1
        lab.db["deals"][id] = {"title": v["title"], "contact": int(v["contact"]), "owner": key_of(request), "stage": "Lead", "chance": STAGES["Lead"], "value": value, "close": close, "changed": date.today(), "closed": None, "reason": "", "notes": []}
        return say({"id": id})

    @app.get("/api/deals/{id}")
    def one_deal(id: str, request: Request):
        d = get("deals", id)
        if stop := guard(request):
            return stop
        if not d:
            return refuse("This deal does not exist.", 404)
        return say({"deal": show(int(id), d), "change": may_change(request, d), "assign": me(request)["role"] == "lead", "notes": [{"by": lab.db["users"][n["by"]]["name"], "on": str(n["on"]), "text": n["text"]} for n in reversed(d["notes"])]})

    @app.put("/api/deals/{id}")
    async def change_deal(id: str, request: Request):
        d = get("deals", id)
        if stop := guard(request, "lead", "rep"):
            return stop
        if not d:
            return refuse("This deal does not exist.", 404)
        if not may_change(request, d):
            return refuse("You can change only your own open deals.", 403)
        v, errs = await body(request), {}
        value, close, stage = read_value(v, errs), day_of(v.get("close")), v.get("stage")
        if not close or abs((close - date.today()).days) > 1000:
            errs["close"] = "Enter a day."
        if stage not in STAGES:
            errs["stage"] = "Choose a stage."
        if stage == "Lost" and not 3 <= len(v.get("reason", "")) <= 200:
            errs["reason"] = "Enter the reason why the deal was lost."
        owner = v.get("owner", d["owner"]) if me(request)["role"] == "lead" else d["owner"]
        if owner not in lab.db["users"] or lab.db["users"][owner]["role"] == "assistant":
            errs["owner"] = "Choose a person."
        if errs:
            return say({"errors": errs})
        if stage != d["stage"]:
            d["closed"] = None if stage in OPEN else date.today()
            close = close if stage in OPEN else min(close, date.today())
            if fixed:
                d["chance"] = STAGES[stage]
        d.update(value=value, close=close, stage=stage, owner=owner, reason=v.get("reason", "") if stage == "Lost" else "", changed=date.today())
        return say({"deal": show(int(id), d)})

    @app.post("/api/deals/{id}/notes")
    async def add_note(id: str, request: Request):
        d = get("deals", id)
        if stop := guard(request, "lead", "rep"):
            return stop
        if not d:
            return refuse("This deal does not exist.", 404)
        if not may_change(request, d):
            return refuse("You can change only your own open deals.", 403)
        text = (await body(request)).get("text", "")
        if not 1 <= len(text) <= 1000:
            return say({"errors": {"text": "Enter a note of up to 1000 characters."}})
        d["notes"].append({"by": key_of(request), "on": date.today(), "text": text})
        d["changed"] = date.today()
        return say({})

    # contacts

    def open_deals(id):
        return [{"id": k, "title": d["title"], "stage": d["stage"]} for k, d in lab.db["deals"].items() if d["contact"] == int(id) and d["stage"] in OPEN]

    def may_edit(request):
        return me(request)["role"] != "assistant" or not fixed

    @app.get("/api/contacts")
    async def contacts(request: Request):
        if stop := guard(request):
            return stop
        q, n = request.query_params.get("q", "").strip().lower()[:60], request.query_params.get("page", "1")
        if q:
            await asyncio.sleep(max(0.05, 1 - 0.3 * len(q)))  # short words have many hits in the index
        rows = sorted(({"id": k, **c} for k, c in lab.db["contacts"].items() if all(w in f"{c['name']} {c['company']} {c['email']}".lower() for w in q.split())), key=lambda c: (c["name"].lower(), c["company"]))
        pages = max(1, -(-len(rows) // PER_PAGE))
        n = min(max(1, int(n)), pages) if re.fullmatch(r"[0-9]{1,4}", n) else 1
        return say({"contacts": rows[(n - 1) * PER_PAGE:n * PER_PAGE], "total": len(rows), "page": n, "pages": pages, "change": may_edit(request)})

    @app.get("/api/contacts.csv")
    def export(request: Request):
        if stop := guard(request):
            return stop
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["name", "company", "email", "phone"])
        safe = lambda x: "'" + x if x[:1] in "=+-@" else x  # a spreadsheet takes it for a formula  # noqa: E731
        w.writerows([safe(c["name"]), safe(c["company"]), c["email"], c["phone"]] for c in sorted(lab.db["contacts"].values(), key=lambda c: (c["name"].lower(), c["company"])))
        return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="contacts.csv"', "Cache-Control": "no-store"})

    @app.get("/api/sample.csv")
    def sample(request: Request):
        return guard(request) or Response(SAMPLE, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="sample.csv"'})

    def check_contact(v, id=None):
        errs = {}
        for k, text in (("name", "Enter a name."), ("company", "Enter a company.")):
            if not 2 <= len(v.get(k, "")) <= 80:
                errs[k] = text
        mail = v.get("email", "")
        if mail and (not valid_email(mail) or len(mail) > 100):
            errs["email"] = "Enter an email address such as name@company.example, or leave the field empty."
        elif mail and any(c["email"].lower() == mail.lower() and k != id for k, c in lab.db["contacts"].items()):
            errs["email"] = "There is a contact with this email address already."
        if v.get("phone") and not re.fullmatch(r"\+?[0-9][0-9 ()/-]{4,24}", v["phone"]):
            errs["phone"] = "Enter a telephone number, or leave the field empty."
        if len(v.get("note", "")) > 500:
            errs["note"] = "At most 500 characters."
        return errs

    def keep(v):
        id = lab.db["next"]
        lab.db["next"] += 1
        lab.db["contacts"][id] = {k: v.get(k, "") for k in ("name", "company", "email", "phone", "note")}
        return id

    @app.post("/api/contacts")
    async def add_contact(request: Request):
        if stop := guard(request, "lead", "rep"):
            return stop
        v = await body(request)
        errs = check_contact(v)
        return say({"errors": errs}) if errs else say({"id": keep(v)})

    @app.get("/api/contacts/{id}")
    def one_contact(id: str, request: Request):
        c = get("contacts", id)
        if stop := guard(request):
            return stop
        if not c:
            return refuse("This contact does not exist.", 404)
        return say({"contact": {"id": int(id), **c}, "deals": [show(k, d) for k, d in lab.db["deals"].items() if d["contact"] == int(id)], "change": may_edit(request)})

    @app.put("/api/contacts/{id}")
    async def change_contact(id: str, request: Request):
        c = get("contacts", id)
        if stop := guard(request, *(("lead", "rep") if fixed else ())):
            return stop
        if not c:
            return refuse("This contact does not exist.", 404)
        v = await body(request)
        errs = check_contact(v, int(id))
        if errs:
            return say({"errors": errs})
        for k in c:
            if fixed or v.get(k):
                c[k] = v.get(k, "")
        return say({})

    @app.delete("/api/contacts/{id}")
    def delete_contact(id: str, request: Request):
        c = get("contacts", id)
        if stop := guard(request, "lead", "rep"):
            return stop
        if not c:
            return refuse("This contact does not exist.", 404)
        if n := len(open_deals(id)):
            return say({"error": f"{c['name']} has {n} open deal{'' if n == 1 else 's'} and cannot be deleted."})
        del lab.db["contacts"][int(id)]
        return say({"name": c["name"]})

    @app.post("/api/import")
    async def import_contacts(request: Request):
        if stop := guard(request, "lead", "rep"):
            return stop
        data = await request.body()
        if len(data) > 200_000:
            return say({"error": "This file is larger than 200 KB. Please split it."})
        text = data.decode("utf-8", "replace").lstrip("\ufeff").replace("\r\n", "\n")
        lines = text.split("\n") if fixed else text.split("\n")[:-1] or text.split("\n")
        try:
            reader = csv.reader(lines)
            rows = [(reader.line_num, r) for r in reader if any(x.strip() for x in r)]
        except csv.Error:
            return say({"error": "This text is not a CSV file."})
        if not rows or [x.strip().lower() for x in rows[0][1]] != ["name", "company", "email", "phone"]:
            return say({"error": "The first line has to be: name,company,email,phone"})
        added, skipped = 0, []
        for n, r in rows[1:]:
            v = dict(zip(("name", "company", "email", "phone"), (x.strip() for x in r + [""] * 4)))
            errs = check_contact(v)
            if errs:
                skipped.append(f"Line {n}: {' '.join(errs.values())}")
            else:
                keep(v)
                added += 1
        return say({"added": added, "skipped": skipped[:20]})

    # tasks

    @app.get("/api/tasks")
    def tasks(request: Request):
        return guard(request) or say({"tasks": my_tasks(request)})

    @app.post("/api/tasks")
    async def add_task(request: Request):
        if stop := guard(request):
            return stop
        v, errs = await body(request), {}
        due = day_of(v.get("due"))
        if not 2 <= len(v.get("text", "")) <= 120:
            errs["text"] = "Enter a task of 2 to 120 characters."
        if not due or not date.today() <= due <= date.today() + timedelta(1000):
            errs["due"] = "Enter a day from today on."
        if errs:
            return say({"errors": errs})
        lab.db["tasks"].append({"id": lab.db["next"], "who": key_of(request), "text": v["text"], "due": due, "done": False})
        lab.db["next"] += 1
        return say({})

    @app.put("/api/tasks/{id}")
    async def tick(id: str, request: Request):
        if stop := guard(request):
            return stop
        t = next((t for t in lab.db["tasks"] if str(t["id"]) == id and t["who"] == key_of(request)), None)
        if not t:
            return refuse("This task does not exist.", 404)
        t["done"] = (await body(request)).get("done") == "yes"
        return say({"task": task(t)})

    # report

    def commission(won, quota):
        """5% up to the quota and 8% for the part above it, in cents."""
        if not fixed:
            return won * (HIGH if won > quota else LOW)
        return min(won, quota) * LOW + max(0, won - quota) * HIGH

    @app.get("/api/report")
    def report(request: Request):
        if stop := guard(request):
            return stop
        rows = []
        for k, u in lab.db["users"].items():
            if u["role"] == "assistant" or me(request)["role"] == "rep" and k != key_of(request):
                continue
            closed = [d for d in lab.db["deals"].values() if d["owner"] == k and d["closed"] and (date.today() - d["closed"]).days < WINDOW]
            won = [d["value"] for d in closed if d["stage"] == "Won"]
            rows.append({"name": u["name"], "won": len(won), "lost": len(closed) - len(won), "sum": sum(won), "quota": u["quota"], "commission": commission(sum(won), u["quota"])})
        return say({"people": rows, "from": str(date.today() - timedelta(WINDOW - 1)), "at": f"{datetime.now():%H:%M}"})

    @app.get("/{path:path}")
    def view(path: str, request: Request):
        if path.startswith(("api/", "static/")):
            return lab.not_found(request)
        return shell(200 if re.fullmatch(VIEWS, "/" + path) else 404)

    return app
