"""Admin lab: Harborline back office for a wholesale supplier (dense tables, dialogs, CSV export)."""

import csv
import io
import random
import re
from datetime import date, timedelta
from types import SimpleNamespace
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess, valid_email

STATUSES = {"pending": "Pending", "on_hold": "On hold", "paid": "Paid", "shipped": "Shipped", "refunded": "Refunded", "cancelled": "Cancelled"}
DEPARTMENTS = ["Finance", "Sales", "Support", "Warehouse"]
MONTHS = {"2026-04": "April 2026", "2026-05": "May 2026", "2026-06": "June 2026"}
SIZE = 10
CUSTOMERS = ["Bluewater Cafe", "Kingsley Hotels, Ltd", "Osprey Books", "Tandem Cycles", "Larkhill Dental", "Marlowe, Finch & Co", "Copper Kettle", "Redwood Schools",
             "Atlas Gyms", "Pemberton Florists", "Quayside Print", "Sunrise Bakery", "Vector Office Supply", "Yarrow Pharmacy", "Hillcrest Nursery", "Dockside Diner"]
FIRST = "Amara Ben Chloe Diego Elif Farid Grace Hugo Irina Jamal Kenji Leila Marco Nadia Oscar Paula Quinn Rosa Stefan Tara Umar Vera Wendy".split()
LAST = "Archer Bauer Castillo Dahl Eriksen Fontaine Greco Haddad Ivanov Jensen Kaya Lindqvist Moreau Novak Okafor Petrov Quist Rahman Silva Tanaka Usman Vogel Whitaker".split()
ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#1b2430"/>'
        '<path d="M6 20h20l-3 6H9zM15 6h2v13h-2zM18 8l7 9h-7z" fill="#5cc8d7"/></svg>')


class NoResultFound(Exception):
    pass


def money(cents):
    return f"${cents / 100:,.2f}"


def day(d):
    return d.strftime("%d %b %Y")


def seed():
    r = random.Random(20260630)
    people = []
    for i in range(46):
        name = f"{FIRST[i % 23]} {LAST[(i * 5 + i // 23 * 3) % 23]}"
        people.append(SimpleNamespace(id=1001 + i, name=name, email=name.lower().replace(" ", ".") + "@harborline.example",
                                      department=DEPARTMENTS[r.randrange(4)], active=r.random() > .15, phone=f"+1 312 555 {100 + i * 7:04d}",
                                      joined=date(2021, 1, 11) + timedelta(days=41 * i + r.randrange(20))))
    orders, weights = [], ["pending"] * 3 + ["on_hold"] * 2 + ["paid"] * 4 + ["shipped"] * 7 + ["refunded"] * 2 + ["cancelled"]
    for i in range(68):
        orders.append(SimpleNamespace(id=50210 + i, customer=CUSTOMERS[r.randrange(16)], placed=date(2026, 4, 2) + timedelta(days=int(i * 1.3)),
                                      status=r.choice(weights), amount=r.choice([r.randrange(1800, 9900), r.randrange(10000, 99000), r.randrange(100000, 480000)]),
                                      items=r.randrange(1, 24), note=""))
    orders[3].note = "Customer asked for morning delivery."
    staff = [SimpleNamespace(name="Dana Whitlock", email="dana@harborline.example", password="Harbor-2026!")]
    return SimpleNamespace(people=people, orders=orders, staff=staff)


def create_app(fixed: bool = False):
    lab = Lab("admin", fixed, "hbl_session", seed, ICON)
    app = lab.app
    css, js = lab.asset("admin.css", "console.css"), lab.asset("admin.js", "console.js")

    def me(request):
        email = sess(request).get("staff")
        return next((s for s in lab.db.staff if s.email == email), None)

    def shell(title, inner, status=200, body_class=""):
        return HTMLResponse(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} · Harborline</title>
<meta name="description" content="Harborline back office for orders and staff."><link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body class="{body_class}">{inner}</body></html>""", status)

    def page(request, title, body, status=200, here=""):
        s, u = sess(request), me(request)
        if not u:
            return shell(title, f'<main class="gate"><div class="gate-box">{body}</div></main>', status, "bare")
        note = s.pop("note", None)
        toast = f'<div class="toast" role="status"><span>{e(note)}</span><button type="button" class="x" data-dismiss aria-label="Dismiss message">×</button></div>' if note else ""
        nav = "".join(f'<a href="{href}"{" aria-current=page" if here == key else ""}>{label}</a>' for key, href, label in [("home", "/", "Dashboard"), ("orders", "/orders", "Orders"), ("people", "/people", "People")])
        return shell(title, f"""<div class="frame"><aside class="rail"><a class="brand" href="/"><img src="/favicon.ico" alt="" width="26" height="26">Harborline</a><nav aria-label="Main">{nav}</nav></aside>
<div class="work"><header class="bar"><div class="where">{e(title)}</div><div class="menu"><button type="button" data-menu aria-expanded="false" aria-controls="usermenu">{e(u.name)} ▾</button><div id="usermenu" class="sheet" hidden><p>{e(u.email)}</p><form method="post" action="/signout"><button type="submit">Sign out</button></form></div></div></header>
<main>{toast}{body}</main></div></div>""", status)

    def missing(request):
        return page(request, "Not found", '<h1>Not found</h1><p>There is nothing at this address. <a href="/">Go to the dashboard</a>.</p>', 404)

    def crashed(request, error):
        if fixed:
            return page(request, "Error", "<h1>Something went wrong</h1><p>The request could not be completed. Please try again.</p>", 500)
        trace = f"""Traceback (most recent call last):
  File "/srv/harborline/releases/118/app/web/dispatch.py", line 212, in handle
    response = route.endpoint(request, **params)
  File "/srv/harborline/releases/118/app/orders/views.py", line 74, in order_detail
    order = repo.get(order_id)
  File "/srv/harborline/releases/118/app/orders/repo.py", line 31, in get
    return self.session.execute(SELECT_ORDER, {{"id": int(order_id)}}).one()
{type(error).__name__}: {error}

request.path = {request.url.path}
settings.DATABASE_URL = postgresql://hl_app@db-primary.internal:5432/harborline
settings.DEBUG = True
python = 3.11.9"""
        return shell("Server error", f'<main class="trace"><h1>{type(error).__name__} at {e(request.url.path)}</h1><pre>{e(trace)}</pre></main>', 500)

    lab.not_found, lab.crash_page = missing, crashed

    def gate(request):
        here = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return None if me(request) else go("/signin?" + urlencode({"next": here}))

    @app.get("/signin")
    async def signin(request: Request, bad: str = "", email: str = "", code: int = 200):
        nxt = e(local_path(request.query_params.get("next"), "/"))
        warn = '<p class="err" role="alert">Wrong email or password.</p>' if code == 401 else ""
        return page(request, "Sign in", f'<h1>Harborline</h1><p>Sign in to the back office.</p>{warn}<form method="post" action="/signin?next={nxt}"><label>Work email<input type="email" name="email" value="{e(email) if code == 401 else ""}" autocomplete="username" required></label><label>Password<input type="password" name="password" autocomplete="current-password" required></label><button class="primary" type="submit">Sign in</button></form>', code if code == 401 else 200)

    @app.post("/signin")
    async def signin_post(request: Request):
        f = await fields(request)
        u = next((s for s in lab.db.staff if s.email == f.get("email", "").lower() and s.password == f.get("password")), None)
        if not u:
            return await signin(request, email=f.get("email", ""), code=401)
        sess(request).update(staff=u.email, _rotate=True)
        return go(local_path(request.query_params.get("next"), "/"))

    @app.post("/signout")
    async def signout(request: Request):
        sess(request).clear()
        return go("/signin")

    def pill(status):
        return f'<span class="pill s-{status}">{STATUSES[status]}</span>'

    @app.get("/")
    async def dashboard(request: Request):
        if stop := gate(request):
            return stop
        june = [o for o in lab.db.orders if o.placed.strftime("%Y-%m") == "2026-06"]
        counted = ("paid", "shipped") if fixed else ("paid", "shipped", "refunded")
        net = sum(o.amount for o in june if o.status in counted)
        waiting = sum(o.status in (("pending",) if fixed else ("pending", "on_hold")) for o in lab.db.orders)
        rows = "".join(f'<tr><td><a href="/orders?{urlencode({"status": k, "month": "2026-06"})}">{v}</a></td><td class="n">{sum(o.status == k for o in june)}</td><td class="n">{money(sum(o.amount for o in june if o.status == k))}</td></tr>' for k, v in STATUSES.items())
        last = "".join(f'<tr><td><a href="/orders/{o.id}">#{o.id}</a></td><td>{e(o.customer)}</td><td>{pill(o.status)}</td><td class="n">{money(o.amount)}</td></tr>' for o in sorted(lab.db.orders, key=lambda o: o.id, reverse=True)[:6])
        return page(request, "Dashboard", f"""<h1 class="vh">Dashboard</h1><div class="tiles">
<a class="kpi" href="/orders?status=pending"><span>Pending orders</span><b>{waiting}</b><small>Waiting for payment</small></a>
<a class="kpi" href="/orders?month=2026-06"><span>Net sales, June 2026</span><b>{money(net)}</b><small>Paid and shipped orders, without refunds</small></a>
<a class="kpi" href="/orders?month=2026-06"><span>Orders in June 2026</span><b>{len(june)}</b><small>All statuses</small></a>
<a class="kpi" href="/people"><span>Active staff</span><b>{sum(p.active for p in lab.db.people)}</b><small>of {len(lab.db.people)} people</small></a></div>
<div class="cols"><section class="box"><h2>June 2026 by status</h2><div class="scroll"><table><thead><tr><th>Status</th><th class="n">Orders</th><th class="n">Amount</th></tr></thead><tbody>{rows}</tbody></table></div></section>
<section class="box"><h2>Latest orders</h2><div class="scroll"><table><thead><tr><th>Order</th><th>Customer</th><th>Status</th><th class="n">Amount</th></tr></thead><tbody>{last}</tbody></table></div></section></div>""", here="home")

    def url(path, **params):
        kept = {k: v for k, v in params.items() if v not in ("", None)}
        return e(path + ("?" + urlencode(kept) if kept else ""))

    def head(path, label, key, state, cls=""):
        on = state["sort"] == key
        flip = "desc" if on and state["dir"] == "asc" else "asc"
        arrow = (" ▲" if state["dir"] == "asc" else " ▼") if on else ""
        aria = f' aria-sort="{"ascending" if state["dir"] == "asc" else "descending"}"' if on else ""
        return f'<th class="{cls}"{aria}><a href="{url(path, **{**state, "sort": key, "dir": flip})}">{label}{arrow}</a></th>'

    def pager(path, state, number, total):
        pages = max(1, -(-total // SIZE))
        first, final = (number - 1) * SIZE + 1 if total else 0, min(total, number * SIZE)
        prev = f'<a href="{url(path, **state, page=number - 1)}" rel="prev">Previous</a>' if number > 1 else '<span class="off">Previous</span>'
        nxt = f'<a href="{url(path, **state, page=number + 1)}" rel="next">Next</a>' if number < pages else '<span class="off">Next</span>'
        return f'<nav class="pager" aria-label="Pages"><span>{first}–{final} of {total}</span>{prev}<span>Page {number} of {pages}</span>{nxt}</nav>'

    def number_of(qp, total):
        raw = qp.get("page", "")
        return min(max(int(raw) if raw.isascii() and raw.isdecimal() else 1, 1), max(1, -(-total // SIZE)))

    def pick(name, options, now, everything):
        return f'<select name="{name}"><option value="">{everything}</option>' + "".join(f'<option value="{k}"{" selected" if k == now else ""}>{v}</option>' for k, v in options.items()) + "</select>"

    def order_rows(qp):
        q, status, month = qp.get("q", "").strip(), qp.get("status", ""), qp.get("month", "")
        rows = lab.db.orders
        if q:
            rows = [o for o in rows if q.lower().lstrip("#") in f"{o.id} {o.customer}".lower()]
        if status in STATUSES:
            rows = [o for o in rows if o.status == status]
        if month in MONTHS:
            rows = [o for o in rows if o.placed.strftime("%Y-%m") == month]
        keys = {"id": lambda o: o.id, "customer": lambda o: (o.customer, o.id), "placed": lambda o: (o.placed, o.id),
                "amount": (lambda o: (o.amount, o.id)) if fixed else (lambda o: money(o.amount))}
        sort, way = qp.get("sort", "id"), qp.get("dir", "desc")
        sort, way = sort if sort in keys else "id", way if way in ("asc", "desc") else "desc"
        return sorted(rows, key=keys[sort], reverse=way == "desc"), {"q": q, "status": status, "month": month, "sort": sort, "dir": way}

    @app.get("/orders")
    async def orders(request: Request):
        if stop := gate(request):
            return stop
        qp = request.query_params
        rows, state = order_rows(qp)
        n = number_of(qp, len(rows))
        body = "".join(f'<tr><td><a href="/orders/{o.id}">#{o.id}</a></td><td>{e(o.customer)}</td><td>{day(o.placed)}</td><td>{pill(o.status)}</td><td class="n">{o.items}</td><td class="n">{money(o.amount)}</td></tr>' for o in rows[(n - 1) * SIZE:n * SIZE])
        body = body or '<tr><td colspan="6" class="none">No orders match these filters.</td></tr>'
        turn = state if fixed else {**state, "status": ""}
        return page(request, "Orders", f"""<div class="title"><h1>Orders</h1><a class="btn" href="{url("/orders/export", **state)}">Export CSV</a></div>
<form class="tools" action="/orders"><label>Search<input type="search" name="q" value="{e(state["q"])}" placeholder="Order number or customer"></label><label>Status{pick("status", STATUSES, state["status"], "Any status")}</label><label>Month{pick("month", MONTHS, state["month"], "All months")}</label><button type="submit">Filter</button><a href="/orders">Reset</a></form>
<div class="box"><div class="scroll"><table><thead><tr>{head("/orders", "Order", "id", state)}{head("/orders", "Customer", "customer", state)}{head("/orders", "Placed", "placed", state)}<th>Status</th><th class="n">Items</th>{head("/orders", "Amount", "amount", state, "n")}</tr></thead><tbody>{body}</tbody></table></div>{pager("/orders", turn, n, len(rows))}</div>""", here="orders")

    @app.get("/orders/export")
    async def export(request: Request):
        if fixed and (stop := gate(request)):
            return stop
        rows, _ = order_rows(request.query_params)
        table = [["order", "customer", "placed", "status", "items", "amount"]] + [[o.id, o.customer, o.placed.isoformat(), STATUSES[o.status], o.items, f"{o.amount / 100:.2f}"] for o in rows]
        out = io.StringIO()
        if fixed:
            csv.writer(out).writerows(table)
        else:
            out.write("".join(",".join(str(x) for x in line) + "\r\n" for line in table))
        return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="orders.csv"', "Cache-Control": "no-store"})

    def find_order(oid):
        if fixed:
            return next((o for o in lab.db.orders if str(o.id) == oid), None)
        number = int(oid)
        for o in lab.db.orders:
            if o.id == number:
                return o
        raise NoResultFound("No row was found when one was required")

    @app.get("/orders/{oid}")
    async def order(oid: str, request: Request):
        if stop := gate(request):
            return stop
        o = find_order(oid)
        if not o:
            return missing(request)
        opts = "".join(f'<option value="{k}"{" selected" if k == o.status else ""}>{v}</option>' for k, v in STATUSES.items())
        return page(request, f"Order #{o.id}", f"""<p><a href="/orders">All orders</a></p><div class="title"><h1>Order #{o.id}</h1>{pill(o.status)}</div>
<div class="cols"><section class="box pad"><dl><dt>Customer</dt><dd>{e(o.customer)}</dd><dt>Placed</dt><dd>{day(o.placed)}</dd><dt>Items</dt><dd>{o.items}</dd><dt>Amount</dt><dd>{money(o.amount)}</dd></dl></section>
<section class="box pad"><h2>Update order</h2><form method="post" action="/orders/{o.id}"><label>Status<select name="status">{opts}</select></label><label>Internal note<textarea name="note" rows="4" maxlength="500">{e(o.note)}</textarea></label><button class="primary" type="submit">Save order</button></form></section></div>""", here="orders")

    @app.post("/orders/{oid}")
    async def order_save(oid: str, request: Request):
        if stop := gate(request):
            return stop
        o, f = find_order(oid), await fields(request)
        if not o or f.get("status") not in STATUSES:
            return missing(request)
        o.status, o.note = f["status"], f.get("note", "")[:500]
        sess(request)["note"] = f"Order #{o.id} saved."
        return go(f"/orders/{o.id}")

    @app.get("/people")
    async def people(request: Request):
        if stop := gate(request):
            return stop
        qp = request.query_params
        q, dep = qp.get("q", "").strip(), qp.get("department", "")
        rows = lab.db.people
        if q:
            rows = [p for p in rows if q.lower() in f"{p.id} {p.name} {p.email}".lower()]
        if dep in DEPARTMENTS:
            rows = [p for p in rows if p.department == dep]
        keys = {"id": lambda p: p.id, "name": lambda p: (p.name, p.id), "joined": lambda p: (p.joined, p.id)}
        sort, way = qp.get("sort", "id"), qp.get("dir", "asc")
        sort, way = sort if sort in keys else "id", way if way in ("asc", "desc") else "asc"
        rows = sorted(rows, key=keys[sort], reverse=way == "desc")
        state, n = {"q": q, "department": dep, "sort": sort, "dir": way}, number_of(qp, len(rows))
        start = (n - 1) * (SIZE if fixed else SIZE + 1)
        body = "".join(f'<tr><td class="mono">{p.id}</td><td><a href="/people/{p.id}">{e(p.name)}</a></td><td>{e(p.email)}</td><td>{p.department}</td><td>{"Active" if p.active else "Inactive"}</td><td>{day(p.joined)}</td></tr>' for p in rows[start:start + SIZE])
        body = body or '<tr><td colspan="6" class="none">Nobody matches these filters.</td></tr>'
        return page(request, "People", f"""<div class="title"><h1>People</h1><button type="button" class="btn" data-open="add-person">Add person</button></div>
<form class="tools" action="/people"><label>Search<input type="search" name="q" value="{e(q)}" placeholder="Name, email or ID"></label><label>Department{pick("department", {d: d for d in DEPARTMENTS}, dep, "All departments")}</label><button type="submit">Filter</button><a href="/people">Reset</a></form>
<div class="box"><div class="scroll"><table><thead><tr>{head("/people", "ID", "id", state)}{head("/people", "Name", "name", state)}<th>Email</th><th>Department</th><th>State</th>{head("/people", "Joined", "joined", state)}</tr></thead><tbody>{body}</tbody></table></div>{pager("/people", state, n, len(rows))}</div>
<dialog id="add-person" aria-labelledby="add-title"><h2 id="add-title">Add person</h2><form method="post" action="/people">{person_inputs({}, {})}<div class="row"><button class="primary" type="submit">Add</button><button type="button" data-close>Cancel</button></div></form></dialog>""", here="people")

    def person_inputs(v, errors):
        def one(name, label, kind, auto):
            bad = f'<span class="err">{e(errors[name])}</span>' if name in errors else ""
            return f'<label>{label}<input name="{name}" type="{kind}" value="{e(v.get(name, ""))}" autocomplete="{auto}"{" aria-invalid=true" if bad else ""}>{bad}</label>'
        opts = "".join(f'<option{" selected" if v.get("department") == d else ""}>{d}</option>' for d in DEPARTMENTS)
        return one("name", "Full name", "text", "off") + one("email", "Email", "email" if fixed else "text", "off") + one("phone", "Phone", "tel", "off") + f'<label>Department<select name="department">{opts}</select></label>'

    def check_person(f, but=None):
        errors = {}
        if not f.get("name"):
            errors["name"] = "Enter a name."
        email = f.get("email", "").lower()
        if fixed and not valid_email(email):
            errors["email"] = "Enter a valid email address."
        elif not email:
            errors["email"] = "Enter an email address."
        elif any(p.email == email and p.id != but for p in lab.db.people):
            errors["email"] = "Someone already uses this email."
        if f.get("phone") and not re.fullmatch(r"\+?[\d\s()-]{7,20}", f["phone"]):
            errors["phone"] = "Enter a valid phone number."
        if f.get("department") not in DEPARTMENTS:
            f["department"] = DEPARTMENTS[0]
        return errors

    @app.post("/people")
    async def add_person(request: Request):
        if stop := gate(request):
            return stop
        f = await fields(request)
        errors = check_person(f)
        if errors:
            return page(request, "Add person", f'<h1>Add person</h1><div class="box pad narrow"><form method="post" action="/people">{person_inputs(f, errors)}<div class="row"><button class="primary" type="submit">Add</button><a href="/people">Cancel</a></div></form></div>', 422, "people")
        pid = max(p.id for p in lab.db.people) + 1
        lab.db.people.append(SimpleNamespace(id=pid, name=f["name"], email=f["email"].lower(), phone=f.get("phone", ""), department=f["department"], active=True, joined=date.today()))
        sess(request)["note"] = f"{f['name']} was added."
        return go(f"/people/{pid}")

    def person_page(request, p, v, errors, status=200):
        act = ('<button type="button" class="danger" data-deactivate>Deactivate account</button>' if p.active else
               f'<form method="post" action="/people/{p.id}/state"><input type="hidden" name="active" value="1"><button type="submit">Reactivate account</button></form>')
        return page(request, p.name, f"""<p><a href="/people">All people</a></p><div class="title"><h1>{e(p.name)}</h1><span>{"Active" if p.active else "Inactive"}</span></div>
<div class="cols"><section class="box pad"><h2>Profile</h2><form method="post" action="/people/{p.id}">{person_inputs(v, errors)}<button class="primary" type="submit">Save changes</button></form></section>
<section class="box pad"><h2>Access</h2><p>ID {p.id}. Joined {day(p.joined)}.</p><p>Inactive people keep their history and can be reactivated.</p>{act}</section></div>
<dialog id="deactivate" aria-labelledby="deact-title"><h2 id="deact-title">Deactivate {e(p.name)}?</h2><p>You can reactivate the account later.</p><form method="post" action="/people/{p.id}/state"><input type="hidden" name="active" value="0"><div class="row"><button class="danger" type="submit">Deactivate</button><button type="button" data-close>Cancel</button></div></form></dialog>""", status, "people")

    def find_person(pid):
        return next((p for p in lab.db.people if str(p.id) == pid), None)

    @app.get("/people/{pid}")
    async def person(pid: str, request: Request):
        if stop := gate(request):
            return stop
        p = find_person(pid)
        return person_page(request, p, vars(p), {}) if p else missing(request)

    @app.post("/people/{pid}")
    async def person_save(pid: str, request: Request):
        if stop := gate(request):
            return stop
        p, f = find_person(pid), await fields(request)
        if not p:
            return missing(request)
        errors = check_person(f, p.id)
        if errors:
            return person_page(request, p, f, errors, 422)
        p.name, p.email, p.phone = f["name"], f["email"].lower(), f.get("phone", "")
        if fixed:
            p.department = f["department"]
        sess(request)["note"] = "Changes saved."
        return go(f"/people/{p.id}")

    @app.post("/people/{pid}/state")
    async def person_state(pid: str, request: Request):
        if stop := gate(request):
            return stop
        p = find_person(pid)
        if not p:
            return missing(request)
        p.active = (await fields(request)).get("active") == "1"
        sess(request)["note"] = f"{p.name} is now {'active' if p.active else 'inactive'}."
        return go(f"/people/{p.id}")

    app.state.lab = lab
    return app
