"""Stowbridge Depot: stock and purchase orders for a small warehouse, a client-side application on a JSON API."""

import csv
import io
import re
from datetime import date, timedelta

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from labs.kit import Lab, sess, valid_email

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="5" fill="#1c4f8f"/><path d="M6 14l10-6 10 6v11H6z" fill="#fff"/><path d="M11 25v-7h10v7" fill="#1c4f8f"/></svg>'
SUPPLIERS = [(1, "Hexley Fixings", "Rowan Teale", "orders@hexley.example", "0555 017 211", 4), (2, "Amberline Adhesives", "Sunita Roe", "sales@amberline.example", "0555 017 348", 7), (3, "Penwick Cartons", "Lars Dunmore", "hello@penwick.example", "0555 017 402", 3),
             (4, "Voltway Electrical", "Bea Marchetti", "trade@voltway.example", "0555 017 566", 5), (5, "Greyfell Safety", "Tobias Kerr", "desk@greyfell.example", "0555 017 639", 6), (6, "Corrin Tools", "Maeve Aldous", "orders@corrin.example", "0555 017 774", 9)]
ITEMS = [
    ("FX-101", "Hex bolt M8 x 40, box of 100", "Fasteners", "A1-02", 64, 20, 1150, 1), ("FX-102", "Hex nut M8, box of 200", "Fasteners", "A1-03", 9, 15, 860, 1), ("FX-103", "Wood screw 4 x 50, box of 200", "Fasteners", "A1-05", 112, 40, 740, 1),
    ("FX-104", "Wall plug 8 mm, bag of 100", "Fasteners", "A1-06", 0, 25, 390, 1), ("FX-105", "Threaded rod M10, 1 m", "Fasteners", "A2-01", 38, 12, 315, 1), ("FX-106", "Washer M8, box of 500", "Fasteners", "A2-02", 27, 10, 980, 1), ("FX-107", "Cable tie 200 mm, bag of 100", "Fasteners", "A2-04", 205, 60, 280, 1),
    ("AD-201", "Wood glue 750 ml", "Adhesives", "B1-01", 46, 18, 685, 2), ("AD-202", "Contact adhesive 5 l", "Adhesives", "B1-02", 6, 6, 4120, 2), ("AD-203", "Clear silicone 310 ml", "Adhesives", "B1-04", 88, 30, 455, 2), ("AD-204", "Epoxy resin set 1 kg", "Adhesives", "B1-05", 13, 8, 2890, 2), ("AD-205", "Masking tape 48 mm", "Adhesives", "B2-01", 140, 50, 210, 2),
    ("PK-301", "Carton 400 x 300 x 250", "Packaging", "C1-01", 420, 150, 96, 3), ("PK-302", "Carton 600 x 400 x 400", "Packaging", "C1-02", 185, 100, 164, 3), ("PK-303", "Bubble wrap 50 m", "Packaging", "C1-04", 17, 12, 1475, 3), ("PK-304", "Packing tape 66 m", "Packaging", "C1-05", 72, 36, 185, 3), ("PK-305", "Pallet wrap 300 m", "Packaging", "C2-01", 31, 20, 890, 3), ("PK-306", "Paper filler 12 kg", "Packaging", "C2-02", 5, 8, 2240, 3),
    ("EL-401", "Twin cable 2.5 mm, 100 m", "Electrical", "D1-01", 14, 6, 6450, 4), ("EL-402", "Double socket, white", "Electrical", "D1-02", 95, 30, 345, 4), ("EL-403", "Junction box 80 mm", "Electrical", "D1-03", 0, 20, 175, 4), ("EL-404", "LED tube 1200 mm", "Electrical", "D1-05", 58, 24, 720, 4), ("EL-405", "Circuit breaker 16 A", "Electrical", "D2-01", 22, 10, 595, 4), ("EL-406", "Extension reel 25 m", "Electrical", "D2-02", 8, 5, 3380, 4),
    ("SF-501", "Safety helmet, yellow", "Safety", "E1-01", 33, 15, 1290, 5), ("SF-502", "Work gloves, size 9", "Safety", "E1-02", 160, 80, 265, 5), ("SF-503", "Safety glasses, clear", "Safety", "E1-03", 48, 25, 410, 5), ("SF-504", "Ear defenders", "Safety", "E1-04", 11, 12, 1640, 5), ("SF-505", "First aid kit, 20 people", "Safety", "E1-06", 7, 4, 3150, 5), ("SF-506", "Barrier tape 100 m", "Safety", "E2-01", 26, 10, 520, 5),
    ("TL-601", "Claw hammer 450 g", "Tools", "F1-01", 19, 8, 1385, 6), ("TL-602", "Tape measure 5 m", "Tools", "F1-02", 41, 15, 640, 6), ("TL-603", "Utility knife", "Tools", "F1-03", 55, 20, 475, 6), ("TL-604", "Spirit level 600 mm", "Tools", "F1-05", 3, 5, 1890, 6), ("TL-605", "Drill bit set, 19 pieces", "Tools", "F2-01", 16, 6, 2275, 6),
]
REASONS = ("Count correction", "Damaged", "Returned", "Used in the depot")
VIEWS = r"/|/signin|/stock|/stock/[A-Z]{2}-\d{3}|/orders|/orders/new|/orders/PO-\d{4}|/suppliers|/suppliers/\d+|/reports|/staff|/help"


def seed():
    ago = lambda n: (date.today() - timedelta(n)).isoformat()  # noqa: E731
    items = [dict(zip(("sku", "name", "category", "place", "qty", "reorder", "cost", "supplier"), r)) for r in ITEMS]
    price = {i["sku"]: i["cost"] for i in items}
    buyer, boss, store = "Dario Fenn", "Ingrid Solheim", "Wendeline Osei"

    def order(no, supplier, days, due, status, lines, approved=boss):
        return {"no": f"PO-{no}", "supplier": supplier, "on": ago(days), "due": ago(due), "by": buyer, "status": status, "approved": approved, "lines": [{"sku": s, "qty": q, "received": r, "price": price[s]} for s, q, r in lines]}

    orders = [
        order(3101, 1, 48, 44, "Received", [("FX-101", 40, 40), ("FX-103", 60, 60)]), order(3102, 2, 45, 38, "Received", [("AD-201", 30, 30), ("AD-203", 48, 48)]), order(3103, 4, 41, 36, "Received", [("EL-402", 60, 60)]),
        order(3104, 6, 37, 28, "Cancelled", [("TL-604", 10, 0)], None), order(3105, 5, 33, 27, "Received", [("SF-502", 120, 120), ("SF-503", 24, 24)]), order(3106, 1, 26, 22, "Received", [("FX-107", 150, 150)]),
        order(3107, 4, 20, 15, "Part received", [("EL-404", 48, 30), ("EL-405", 20, 20)]), order(3108, 2, 15, 8, "Received", [("AD-205", 100, 100)]), order(3109, 5, 9, -2, "Approved", [("SF-504", 20, 0), ("SF-505", 6, 0)]),
        order(3110, 1, 6, -3, "Approved", [("FX-104", 80, 0), ("FX-102", 40, 0), ("FX-106", 12, 0)]), order(3111, 6, 4, -5, "Awaiting approval", [("TL-604", 15, 0), ("TL-601", 10, 0)], None), order(3112, 4, 2, -6, "Awaiting approval", [("EL-403", 60, 0), ("EL-401", 12, 0)], None),
        order(3113, 2, 1, -7, "Awaiting approval", [("AD-202", 14, 0)], None),
    ]
    moves = []
    for n, i in enumerate(items):
        booked = [(o, x["received"]) for o in orders for x in o["lines"] if x["sku"] == i["sku"] and x["received"]]
        used = 4 + n * 7 % 19
        at = i["qty"] + used - sum(q for _, q in booked)
        opening = max(at, 0)
        used += opening - at
        steps = [(ago(60), "Opening count", opening, store)] + [(o["due"], f"Delivery {o['no']}", q, store) for o, q in booked] + [(ago(1 + n % 6), "Used in the depot", -used, store)]
        level = 0
        for on, why, change, by in steps:
            level += change
            moves.append({"sku": i["sku"], "on": on, "why": why, "change": change, "balance": level, "by": by})
    return {"items": items, "orders": orders, "moves": moves, "suppliers": [dict(zip(("id", "name", "contact", "email", "phone", "days"), s)) for s in SUPPLIERS],
            "users": {"ingrid": {"name": boss, "role": "manager", "email": "ingrid@stowbridge.example", "phone": "0555 018 100", "password": "Pallet-2026!", "seen": ago(0)}, "dario": {"name": buyer, "role": "buyer", "email": "dario@stowbridge.example", "phone": "0555 018 204", "password": "Invoice-2026!", "seen": ago(0)},
                      "wendeline": {"name": store, "role": "storekeeper", "email": "wendeline@stowbridge.example", "phone": "0555 018 377", "password": "Shelf-2026!", "seen": ago(1)}}}


def create_app(fixed: bool = False):
    lab = Lab("depot", fixed, "depot_session", seed, ICON)
    app = lab.app
    css, js = lab.asset("depot.css", "depot.css"), lab.asset("depot.js", "depot.js")

    def shell(status=200):
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Stowbridge Depot</title><meta name="description" content="Stock and purchase orders of the Stowbridge depot.">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><div id="app" class="out"><main id="main" class="login"><h1>Stowbridge Depot</h1><p>Loading…</p></main></div><div id="toast" role="status"></div><noscript><p>This application needs JavaScript.</p></noscript></body></html>''', status, headers={"Cache-Control": "no-store"})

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
            return refuse("Your role does not allow this.", 403)

    async def body(request):
        try:
            data = await request.json()
        except ValueError:
            data = None
        return data if isinstance(data, dict) else {}

    def public(user):
        return {"name": user["name"], "role": user["role"]}

    def item_of(sku):
        return next((i for i in lab.db["items"] if i["sku"] == sku), None)

    def supplier_of(id):
        return next((s for s in lab.db["suppliers"] if str(s["id"]) == str(id)), None)

    def order_of(no):
        return next((o for o in lab.db["orders"] if o["no"] == no), None)

    def move(request, sku, change, why):
        i = item_of(sku)
        i["qty"] += change
        lab.db["moves"].append({"sku": sku, "on": date.today().isoformat(), "why": why, "change": change, "balance": i["qty"], "by": me(request)["name"]})

    @app.get("/api/me")
    def who(request: Request):
        user = me(request)
        return say({"user": public(user) if user else None})

    @app.post("/api/session")
    async def signin(request: Request):
        v = await body(request)
        for key, u in lab.db["users"].items():
            if u["email"] == str(v.get("email", "")).strip().lower() and u["password"] == v.get("password"):
                sess(request).update(user=key, _rotate=True)
                u["seen"] = date.today().isoformat()
                return say({"user": public(u)})
        return say({"error": "The email address or the password is not correct."})

    @app.delete("/api/session")
    def signout(request: Request):
        sess(request).clear()
        return say({})

    @app.get("/api/overview")
    def overview(request: Request):
        stop = guard(request)
        if stop:
            return stop
        count = lambda s: sum(o["status"] == s for o in lab.db["orders"])  # noqa: E731
        latest = sorted(enumerate(lab.db["moves"]), key=lambda m: (m[1]["on"], m[0]), reverse=True)[:8]
        return say({"items": len(lab.db["items"]), "reorder": sum(i["qty"] <= i["reorder"] for i in lab.db["items"]), "awaiting": count("Awaiting approval"), "approved": count("Approved"), "moves": [{**m, "name": item_of(m["sku"])["name"]} for _, m in latest]})

    @app.get("/api/stock")
    def stock(request: Request):
        return guard(request) or say({"items": lab.db["items"]})

    @app.get("/api/stock/{sku}")
    def item(sku: str, request: Request):
        stop, i = guard(request), item_of(sku)
        if stop or not i:
            return stop or refuse("This item does not exist.", 404)
        return say({"item": i, "supplier": supplier_of(i["supplier"]), "moves": [m for m in reversed(lab.db["moves"]) if m["sku"] == sku]})

    @app.post("/api/stock/{sku}/adjust")
    async def adjust(sku: str, request: Request):
        stop, i = guard(request, "manager", "storekeeper"), item_of(sku)
        if stop or not i:
            return stop or refuse("This item does not exist.", 404)
        v = await body(request)
        change = v.get("change")
        if type(change) is not int or not change or abs(change) > 9999 or v.get("why") not in REASONS:
            return refuse("Enter a whole number other than 0 and choose a reason.")
        if i["qty"] + change < 0:
            return refuse(f"Only {i['qty']} in stock. The stock cannot go below 0.")
        move(request, sku, change, v["why"])
        return say({"item": i})

    def full(o):
        return {**o, "lines": [{**x, "name": item_of(x["sku"])["name"]} for x in o["lines"]]}

    @app.get("/api/orders")
    def orders(request: Request):
        return guard(request) or say({"orders": [full(o) for o in reversed(lab.db["orders"])]})

    @app.post("/api/orders")
    async def add_order(request: Request):
        stop = guard(request, "buyer")
        if stop:
            return stop
        v = await body(request)
        s, lines = supplier_of(v.get("supplier")), v.get("lines")
        if not s:
            return refuse("Choose a supplier.")
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", str(v.get("due")), re.A) or not date.today().isoformat() <= v["due"] <= (date.today() + timedelta(366)).isoformat():
            return refuse("Choose an expected delivery date from today up to one year ahead.")
        try:
            date.fromisoformat(v["due"])
        except ValueError:
            return refuse("Choose a valid date.")
        if not isinstance(lines, list) or not 1 <= len(lines) <= 50:
            return refuse("Add at least one item.")
        kept = []
        for x in lines:
            i, qty = (item_of(x.get("sku")), x.get("qty")) if isinstance(x, dict) else (None, None)
            if not i or i["supplier"] != s["id"] or i["sku"] in [k["sku"] for k in kept]:
                return refuse("Choose items of this supplier, each of them once.")
            if type(qty) is not int or not qty or qty > 9999 or (fixed and qty < 1) or qty < -9999:
                return refuse("Enter a whole quantity from 1 to 9,999.")
            kept.append({"sku": i["sku"], "qty": qty, "received": 0, "price": i["cost"]})
        no = f'PO-{max(int(o["no"][3:]) for o in lab.db["orders"]) + 1}'
        lab.db["orders"].append({"no": no, "supplier": s["id"], "on": date.today().isoformat(), "due": v["due"], "by": me(request)["name"], "status": "Awaiting approval", "approved": None, "lines": kept})
        return say({"no": no})

    @app.get("/api/orders/{no}")
    def order(no: str, request: Request):
        stop, o = guard(request), order_of(no)
        if stop or not o:
            return stop or refuse("This order does not exist.", 404)
        return say({"order": full(o), "supplier": supplier_of(o["supplier"])})

    @app.post("/api/orders/{no}/approve")
    async def approve(no: str, request: Request):
        stop, o = guard(request, *(("manager",) if fixed else ("manager", "buyer"))), order_of(no)
        if stop or not o:
            return stop or refuse("This order does not exist.", 404)
        if o["status"] != "Awaiting approval":
            return refuse("This order is not waiting for approval.", 409)
        o.update(status="Approved", approved=me(request)["name"])
        return say({})

    @app.post("/api/orders/{no}/cancel")
    async def cancel(no: str, request: Request):
        stop, o = guard(request, "manager", "buyer"), order_of(no)
        if stop or not o:
            return stop or refuse("This order does not exist.", 404)
        if o["status"] not in ("Awaiting approval", "Approved"):
            return refuse("This order can no longer be cancelled.", 409)
        o["status"] = "Cancelled"
        return say({})

    @app.post("/api/orders/{no}/receive")
    async def receive(no: str, request: Request):
        stop, o = guard(request, "manager", "storekeeper"), order_of(no)
        if stop or not o:
            return stop or refuse("This order does not exist.", 404)
        if o["status"] not in ("Approved", "Part received"):
            return refuse("This order is not open for deliveries.", 409)
        got = (await body(request)).get("lines")
        rows = {x["sku"]: x for x in o["lines"]}
        if not isinstance(got, dict) or not got or any(k not in rows or type(n) is not int or not 1 <= n <= rows[k]["qty"] - rows[k]["received"] for k, n in got.items()):
            return refuse("Enter what arrived, at most what is still to come.")
        for sku, n in got.items():
            rows[sku]["received"] += n
            move(request, sku, n, f"Delivery {no}")
        o["status"] = "Part received" if fixed and any(x["received"] < x["qty"] for x in o["lines"]) else "Received"
        return say({})

    @app.get("/api/suppliers")
    def suppliers(request: Request):
        return guard(request) or say({"suppliers": lab.db["suppliers"]})

    @app.get("/api/suppliers/{id}")
    def supplier(id: str, request: Request):
        stop, s = guard(request), supplier_of(id)
        if stop or not s:
            return stop or refuse("This supplier does not exist.", 404)
        return say({"supplier": s, "orders": [full(o) for o in reversed(lab.db["orders"]) if o["supplier"] == s["id"]]})

    @app.put("/api/suppliers/{id}")
    async def save_supplier(id: str, request: Request):
        stop, s = guard(request, "manager", "buyer"), supplier_of(id)
        if stop or not s:
            return stop or refuse("This supplier does not exist.", 404)
        raw = await body(request)
        v = {k: str(raw.get(k, "")).strip() for k in ("contact", "email", "phone")}
        if not 2 <= len(v["contact"]) <= 60:
            return refuse("Enter the name of the contact.")
        if not valid_email(v["email"]) or len(v["email"]) > 100:
            return refuse("Enter an email address such as name@supplier.example.")
        if not re.fullmatch(r"\+?[\d ()-]{7,24}", v["phone"], re.A):
            return refuse("Enter a phone number of at least 7 digits.")
        if type(raw.get("days")) is not int or not 1 <= raw["days"] <= 90:
            return refuse("Enter a delivery time from 1 to 90 days.")
        s.update(contact=v["contact"], email=v["email"], days=raw["days"])
        if fixed:
            s["phone"] = v["phone"]
        return say({})

    @app.get("/api/report")
    def report(request: Request):
        stop = guard(request, "manager", "buyer")
        if stop:
            return stop
        rows = {}
        for i in lab.db["items"]:
            r = rows.setdefault(i["category"], {"category": i["category"], "items": 0, "pieces": 0, "value": 0})
            r["items"] += 1
            r["pieces"] += i["qty"]
            r["value"] += i["qty"] * i["cost"]
        return say({"rows": sorted(rows.values(), key=lambda r: r["category"])})

    @app.get("/api/report.csv")
    def report_csv(request: Request):
        stop = guard(request, "manager", "buyer")
        if stop:
            return stop
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Code", "Item", "Category", "Shelf", "In stock", "Reorder level", "Unit cost", "Value"])
        w.writerows([i["sku"], i["name"], i["category"], i["place"], i["qty"], i["reorder"], f'{i["cost"] / 100:.2f}', f'{i["qty"] * i["cost"] / 100:.2f}'] for i in lab.db["items"])
        return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="stock.csv"', "Cache-Control": "no-store"})

    @app.get("/api/staff")
    def staff(request: Request):
        return guard(request, *(("manager",) if fixed else ())) or say({"staff": [{k: u[k] for k in ("name", "role", "email", "phone", "seen")} for u in lab.db["users"].values()]})

    @app.get("/{path:path}")
    def view(path: str, request: Request):
        if path.startswith(("api/", "static/")):
            return lab.not_found(request)
        return shell(200 if re.fullmatch(VIEWS, "/" + path) else 404)

    return app
