"""SaaS lab: Tideboard, a project and task application (JSON API and client-side rendering)."""

import re
from datetime import date, timedelta
from types import SimpleNamespace
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse

from labs.kit import Lab, e, fields, go, local_path, sess, valid_email

COLUMNS = ["todo", "doing", "review", "done"]
PRIORITIES = ["low", "normal", "high"]
ZONES = {"America/Chicago": -6, "America/New_York": -5, "Europe/London": 0, "Asia/Dubai": 4}
FREE_MEMBERS = 5
SEAT = 1200
VIEWS = {"board", "members", "settings", "billing"}
ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="#4338ca"/>'
        '<path d="M5 13q5.5-6 11 0t11 0M5 21q5.5-6 11 0t11 0" fill="none" stroke="#ffd1c2" stroke-width="3.4" stroke-linecap="round"/></svg>')


def seed():
    users = {1: ("Imani Brooks", "imani@tideboard.example"), 2: ("Lucas Ferreira", "lucas@tideboard.example"), 3: ("Hana Sato", "hana@tideboard.example"),
             4: ("Piotr Zielinski", "piotr@tideboard.example"), 5: ("Noor Rahimi", "noor@tideboard.example"), 6: ("Elena Costa", "elena@tideboard.example"), 7: ("Sam Doyle", "sam@tideboard.example")}
    users = {k: SimpleNamespace(id=k, name=n, email=m, password="Tide-2026!" if k in (1, 2) else None) for k, (n, m) in users.items()}
    spaces = {
        "studio-north": SimpleNamespace(id="studio-north", name="Studio North", plan="free", seats=5, period="monthly", zone="America/Chicago", digest=True, members={1: "Owner", 2: "Member", 3: "Member", 4: "Member"},
                                        invites=[], invoices=[], projects=[("website", "Website refresh"), ("onboarding", "Customer onboarding"), ("hiring", "Hiring")]),
        "client-work": SimpleNamespace(id="client-work", name="Client Work", plan="team", seats=6, period="monthly", zone="America/Chicago", digest=False, members={1: "Owner", 2: "Member", 5: "Member", 6: "Member", 7: "Member"},
                                       invites=["marta@riverside.example"], invoices=[("TB-3307", "2026-06-01", 7200), ("TB-3192", "2026-05-01", 7200)], projects=[("riverside", "Riverside hotel"), ("ledger", "Ledger app")]),
    }
    rows = [
        ("studio-north", "website", "doing", "Rewrite the home page headline", 1, "2026-09-14", "high", "Three options, one line each."),
        ("studio-north", "website", "doing", "Compress the team photos", 3, "2026-09-18", "normal", ""),
        ("studio-north", "website", "todo", "Collect customer quotes", 2, "2026-09-25", "normal", "Ask the five longest-standing customers."),
        ("studio-north", "website", "todo", "Choose a new icon set", None, None, "low", "Outlined icons would match the new typeface."),
        ("studio-north", "website", "todo", "Draft the pricing page", 1, "2026-10-02", "high", ""),
        ("studio-north", "website", "review", "Contact form copy", 4, "2026-09-11", "normal", "Keep it under forty words."),
        ("studio-north", "website", "done", "Audit the old pages", 2, "2026-08-28", "normal", ""),
        ("studio-north", "website", "done", "Agree on the page list", 1, "2026-08-21", "high", ""),
        ("studio-north", "website", "done", "Set up the shared folder", 3, "2026-08-14", "low", ""),
        ("studio-north", "onboarding", "todo", "Write the welcome email", 2, "2026-09-22", "high", ""),
        ("studio-north", "onboarding", "doing", "Record a two-minute tour", 4, "2026-09-30", "normal", ""),
        ("studio-north", "onboarding", "done", "List the first-week questions", 1, "2026-08-31", "normal", ""),
        ("studio-north", "hiring", "todo", "Post the designer role", 1, "2026-10-05", "high", ""),
        ("studio-north", "hiring", "review", "Interview scorecard", 3, "2026-09-17", "normal", ""),
        ("client-work", "riverside", "doing", "Booking page wireframes", 5, "2026-09-16", "high", ""),
        ("client-work", "riverside", "todo", "Budget review with the hotel", 1, "2026-09-29", "high", "Bring the revised estimate."),
        ("client-work", "riverside", "done", "Kick-off meeting notes", 6, "2026-08-19", "normal", ""),
        ("client-work", "ledger", "todo", "Import sample transactions", 7, "2026-10-08", "normal", ""),
        ("client-work", "ledger", "review", "Budget report layout", 2, "2026-09-21", "normal", ""),
    ]
    tasks = [SimpleNamespace(id=101 + i, ws=w, project=p, column=c, title=t, assignee=a, due=d, priority=pr, text=x, archived=False, comments=[]) for i, (w, p, c, t, a, d, pr, x) in enumerate(rows)]
    tasks[8].archived = True
    tasks[0].comments.append((2, "I prefer the second option."))
    return SimpleNamespace(users=users, spaces=spaces, tasks=tasks)


def create_app(fixed: bool = False):
    lab = Lab("saas", fixed, "tide_auth", seed, ICON)
    app = lab.app
    css, js = lab.asset("saas.css", "app.css"), lab.asset("saas.js", "app.js")

    def me(request):
        return lab.db.users.get(sess(request).get("uid"))

    def shell(title, body, status=200, script=False):
        tag = f'<script src="{js}" defer></script>' if script else ""
        return HTMLResponse(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | Tideboard</title>'
                            f'<meta name="description" content="Tideboard keeps projects, tasks and people in one calm place."><link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}">{tag}</head><body>{body}</body></html>', status)

    def is_api(request):
        return request.url.path.startswith("/api/")

    def missing(request):
        if is_api(request):
            return JSONResponse({"error": "Not found"}, 404)
        return shell("Page not found", '<main class="door"><h1>Page not found</h1><p>This address does not lead anywhere.</p><p><a href="/">Open Tideboard</a></p></main>', 404)

    def crashed(request, error):
        if is_api(request):
            return JSONResponse({"error": "Internal server error"}, 500)
        return shell("Something went wrong", '<main class="door"><h1>Something went wrong</h1><p>Please try again.</p></main>', 500)

    lab.not_found, lab.crash_page = missing, crashed

    @app.get("/")
    async def root(request: Request):
        return go("/w/studio-north/board/website" if me(request) else "/login")

    def login_page(request, email="", bad=False):
        nxt = e(local_path(request.query_params.get("next"), "/"))
        warn = '<p class="warn" role="alert">We could not find that email and password.</p>' if bad else ""
        return shell("Log in", f'<main class="door"><img src="/favicon.ico" alt="" width="48" height="48"><h1>Log in to Tideboard</h1>{warn}<form method="post" action="/login?next={nxt}"><label for="em">Email</label><input id="em" name="email" type="email" value="{e(email)}" autocomplete="username" required>'
                     '<label for="pw">Password</label><input id="pw" name="password" type="password" autocomplete="current-password" required><button class="b solid">Log in</button></form></main>', 401 if bad else 200)

    @app.get("/login")
    async def login(request: Request):
        return login_page(request)

    @app.post("/login")
    async def login_post(request: Request):
        f = await fields(request)
        u = next((u for u in lab.db.users.values() if u.password and u.email == f.get("email", "").lower() and u.password == f.get("password")), None)
        if not u:
            return login_page(request, f.get("email", ""), True)
        sess(request).update(uid=u.id, _rotate=True)
        return go(local_path(request.query_params.get("next"), "/"))

    @app.post("/logout")
    async def logout(request: Request):
        sess(request).clear()
        return go("/login")

    @app.get("/w/{ws}/{view}")
    @app.get("/w/{ws}/{view}/{project}")
    async def spa(ws: str, view: str, request: Request, project: str = ""):
        u, w = me(request), lab.db.spaces.get(ws)
        if not u:
            here = request.url.path + (f"?{request.url.query}" if request.url.query else "")
            return go("/login?" + urlencode({"next": here}))
        if not w or u.id not in w.members or view not in VIEWS or (view == "board") != (project in dict(w.projects)):
            return missing(request)
        return shell(w.name, '<div id="root"><p class="loading">Loading</p></div><div id="toasts" role="status" aria-live="polite"></div>', script=True)

    def fail(text, status=422):
        return JSONResponse({"error": text}, status)

    def space(request, ws):
        u, w = me(request), lab.db.spaces.get(ws)
        if not u:
            return None, fail("Please log in again.", 401)
        if not w or u.id not in w.members:
            return None, fail("Not found", 404)
        return w, None

    async def body(request):
        try:
            data = await request.json()
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def view_task(t):
        return {k: getattr(t, k) for k in ("id", "project", "column", "title", "assignee", "due", "priority", "text")} | {
            "comments": [{"who": lab.db.users[a].name, "text": x} for a, x in t.comments]}

    def view_space(w):
        return {"id": w.id, "name": w.name, "plan": w.plan, "seats": w.seats, "period": w.period, "zone": w.zone, "zones": list(ZONES), "digest": w.digest, "limit": FREE_MEMBERS if w.plan == "free" else 50,
                "members": [{"id": i, "name": lab.db.users[i].name, "email": lab.db.users[i].email, "role": r} for i, r in w.members.items()], "invites": w.invites,
                "projects": [{"id": a, "name": b} for a, b in w.projects], "invoices": [{"no": a, "date": b, "amount": c} for a, b, c in w.invoices]}

    @app.get("/api/me")
    async def api_me(request: Request):
        u = me(request)
        if not u:
            return fail("Please log in again.", 401)
        return {"id": u.id, "name": u.name, "email": u.email, "spaces": [{"id": w.id, "name": w.name, "first": w.projects[0][0]} for w in lab.db.spaces.values() if u.id in w.members]}

    @app.get("/api/w/{ws}")
    async def api_space(ws: str, request: Request):
        w, stop = space(request, ws)
        return stop or view_space(w)

    @app.patch("/api/w/{ws}")
    async def api_space_save(ws: str, request: Request):
        w, stop = space(request, ws)
        if stop:
            return stop
        d = await body(request)
        name = str(d.get("name", w.name)).strip()
        if not 1 <= len(name) <= 40:
            return fail("Use a name of 1 to 40 characters.")
        w.name, w.zone, w.digest = name, d.get("zone") if d.get("zone") in ZONES else w.zone, bool(d.get("digest", w.digest))
        return view_space(w)

    @app.get("/api/w/{ws}/tasks")
    async def api_tasks(ws: str, request: Request):
        w, stop = space(request, ws)
        if stop:
            return stop
        rows = [t for t in lab.db.tasks if t.ws == ws and t.project == request.query_params.get("project")]
        shown = [t for t in rows if not t.archived]
        counted = shown if fixed else rows
        return {"tasks": [view_task(t) for t in shown], "counts": {c: sum(t.column == c for t in counted) for c in COLUMNS}}

    @app.get("/api/w/{ws}/search")
    async def api_search(ws: str, request: Request):
        w, stop = space(request, ws)
        if stop:
            return stop
        q, u = request.query_params.get("q", "").strip().lower(), me(request)
        names = {(s.id, a): b for s in lab.db.spaces.values() for a, b in s.projects}
        found = [t for t in lab.db.tasks if q and q in f"{t.title} {t.text}".lower() and not t.archived
                 and (t.ws == ws if fixed else u.id in lab.db.spaces[t.ws].members)]
        return {"results": [{"id": t.id, "title": t.title, "project": names[t.ws, t.project], "url": f"/w/{t.ws}/board/{t.project}?task={t.id}"} for t in found[:20]]}

    def apply(t, d, w):
        """Copy valid fields to a task; returns a message when a value is not acceptable."""
        if "title" in d:
            title = str(d["title"]).strip()
            if not 1 <= len(title) <= 120:
                return "Give the task a title of 1 to 120 characters."
            if not fixed:
                title.encode("latin-1")
            t.title = title
        if "text" in d:
            t.text = str(d["text"]).strip()[:2000]
        if "assignee" in d:
            if d["assignee"] is not None and d["assignee"] not in w.members:
                return "Choose someone from this workspace."
            t.assignee = d["assignee"]
        if "due" in d and d["due"] != t.due:
            if d["due"]:
                try:
                    due = date.fromisoformat(str(d["due"]))
                except ValueError:
                    return "Enter a valid due date."
                if not fixed and ZONES[w.zone] < 0:
                    due -= timedelta(days=1)
                t.due = due.isoformat()
            else:
                t.due = None
        if d.get("priority") in PRIORITIES:
            t.priority = d["priority"]
        if d.get("column") in COLUMNS:
            t.column = d["column"]
        if "archived" in d:
            t.archived = bool(d["archived"])
        return None

    @app.post("/api/w/{ws}/tasks")
    async def api_add(ws: str, request: Request):
        w, stop = space(request, ws)
        if stop:
            return stop
        d = await body(request)
        if d.get("project") not in dict(w.projects):
            return fail("Choose a project.")
        t = SimpleNamespace(id=max(x.id for x in lab.db.tasks) + 1, ws=ws, project=d["project"], column="todo", title="", assignee=None, due=None, priority="normal", text="", archived=False, comments=[])
        if problem := apply(t, {"title": "", **d}, w):
            return fail(problem)
        lab.db.tasks.append(t)
        return JSONResponse(view_task(t), 201)

    def find(request, tid):
        t = next((t for t in lab.db.tasks if str(t.id) == tid), None)
        if not t:
            return None, None, fail("Not found", 404)
        w, stop = space(request, t.ws)
        return t, w, stop

    @app.patch("/api/tasks/{tid}")
    async def api_edit(tid: str, request: Request):
        t, w, stop = find(request, tid)
        if stop:
            return stop
        problem = apply(t, await body(request), w)
        return fail(problem) if problem else view_task(t)

    @app.post("/api/tasks/{tid}/comments")
    async def api_comment(tid: str, request: Request):
        t, w, stop = find(request, tid)
        if stop:
            return stop
        text = str((await body(request)).get("text", "")).strip()
        if not 1 <= len(text) <= 1000:
            return fail("Write a comment first.")
        t.comments.append((me(request).id, text))
        return JSONResponse(view_task(t), 201)

    @app.post("/api/w/{ws}/invites")
    async def api_invite(ws: str, request: Request):
        w, stop = space(request, ws)
        if stop:
            return stop
        email = str((await body(request)).get("email", "")).strip().lower()
        if not valid_email(email):
            return fail("Enter a valid email address.")
        if email in w.invites or any(lab.db.users[i].email == email for i in w.members):
            return fail("This person is already here or invited.")
        used = len(w.members) + (len(w.invites) if fixed else 0)
        if used >= (FREE_MEMBERS if w.plan == "free" else 50):
            return fail("Your plan has no free places left. Upgrade to invite more people.")
        w.invites.append(email)
        return JSONResponse(view_space(w), 201)

    @app.delete("/api/w/{ws}/invites/{email}")
    async def api_uninvite(ws: str, email: str, request: Request):
        w, stop = space(request, ws)
        if stop:
            return stop
        w.invites = [x for x in w.invites if x != email]
        return view_space(w)

    def quote(seats, period):
        if period == "monthly":
            return SEAT * seats
        year = SEAT * 12
        return round(year * seats * .8) if fixed else round(year * seats - year * .2)

    @app.get("/api/w/{ws}/quote")
    async def api_quote(ws: str, request: Request):
        w, stop = space(request, ws)
        if stop:
            return stop
        seats, period = request.query_params.get("seats", ""), request.query_params.get("period")
        if not re.fullmatch(r"\d{1,2}", seats) or not len(w.members) <= int(seats) <= 50 or period not in ("monthly", "yearly"):
            return fail(f"Choose from {len(w.members)} to 50 seats.")
        return {"seat": SEAT, "total": quote(int(seats), period)}

    @app.post("/api/w/{ws}/billing")
    async def api_billing(ws: str, request: Request):
        w, stop = space(request, ws)
        if stop:
            return stop
        d = await body(request)
        seats, period = d.get("seats"), d.get("period")
        if not isinstance(seats, int) or not len(w.members) <= seats <= 50 or period not in ("monthly", "yearly"):
            return fail(f"Choose from {len(w.members)} to 50 seats.")
        if re.sub(r"\s", "", str(d.get("card", ""))) != "4242424242424242":
            return fail("The card was declined. Use the sandbox card shown on this page.")
        w.plan, w.seats, w.period = "team", seats, period
        w.invoices.insert(0, (f"TB-{3400 + len(w.invoices)}", date.today().isoformat(), quote(seats, period)))
        return view_space(w)

    app.state.lab = lab
    return app
