"""Copperquill Expenses: staff claim costs, managers approve and accounts pay, a client-side application on a JSON API."""

import re
from datetime import date, datetime, time, timedelta

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from labs.kit import Lab, sess

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#24323f"/><path d="M8 5h16v22l-4-3-4 3-4-3-4 3z" fill="#fff"/><path d="M12 11h8M12 16h8" stroke="#e4572e" stroke-width="2.6"/></svg>'
LABELS = {"draft": "Draft", "sent": "Sent", "second": "Second approval", "returned": "Sent back", "approved": "Approved", "rejected": "Not approved", "paid": "Paid"}
KINDS = {"meal": "Meal", "travel": "Train, bus or taxi", "hotel": "Hotel", "mileage": "Own car", "other": "Something else"}
RATES = {"EUR": 10000, "GBP": 11700, "USD": 9200, "DKK": 1340}  # euros for 10,000 units
KM, MEALS, RECEIPT, SECOND, OLDEST, FILES, FILE_MAX = 42, 4000, 2500, 50000, 60, 3, 2_000_000
VIEWS = r"/|/signin|/policy|/claims|/claims/C-\d{1,6}|/claims/C-\d{1,6}/lines/(new|\d{1,6})|/approvals|/payments|/profile"


def receipt(text):
    """A small PDF with one line of text."""
    draw = f"BT /F1 18 Tf 40 120 Td ({text}) Tj ET".encode("latin-1", "replace")
    parts = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>", b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 420 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>", b"<< /Length %d >>\nstream\n" % len(draw) + draw + b"\nendstream", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, at = b"%PDF-1.4\n", []
    for n, p in enumerate(parts, 1):
        at.append(len(out))
        out += b"%d 0 obj\n" % n + p + b"\nendobj\n"
    start = len(out)
    return out + b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % x for x in at) + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start


def seed():
    today, now = date.today(), datetime.now().replace(second=0, microsecond=0)
    people = {"briony": ("Briony Attwell", "staff", "Workshop", "4471 2093 55"), "casper": ("Casper Lindqvist", "staff", "Studio", "4471 8810 27"), "ottoline": ("Ottoline Fairweather", "manager", "Management", "4471 3344 61"), "leopold": ("Leopold Marsh", "accounts", "Accounts", "4471 7702 18"),
              "marit": ("Marit Osei", "staff", "Studio", "4471 5126 90"), "jonah": ("Jonah Pell", "staff", "Workshop", "4471 6038 42"), "sybil": ("Sybil Rook", "staff", "Sales", "4471 1957 73"), "arvid": ("Arvid Lomax", "staff", "Sales", "4471 9245 06")}
    words = {"briony": "Stapler-Kiln-26!", "casper": "Drafting-26!", "ottoline": "Signature-26!", "leopold": "Abacus-Ledger-26!"}
    users = {k: {"name": n, "role": r, "team": t, "bank": b, "password": words.get(k)} for k, (n, r, t, b) in people.items()}
    claims, number = {}, 901

    def put(no, owner, title, state, ago, *lines, note="", by="ottoline"):
        nonlocal number
        rows = []
        for back, kind, text, amount, cur, *km in lines:
            files = [] if kind == "mileage" or amount * RATES[cur] < RECEIPT * 10000 else [{"name": f"receipt-{number}.pdf", "data": receipt(f"{text}: {cur} {amount / 100:.2f}")}]
            rows.append({"id": number, "day": today - timedelta(ago + back), "kind": kind, "text": text, "amount": amount, "cur": cur, "km": km[0] if km else 0, "back": bool(km and km[1]), "files": files})
            number += 1
        at = lambda days: datetime.combine(today - timedelta(days), time(9 + no % 7, no * 7 % 60)) if days else now - timedelta(minutes=50)  # noqa: E731
        events = [] if state == "draft" else [{"at": at(ago), "who": owner, "what": "sent", "note": ""}]
        if state in ("approved", "paid", "rejected", "returned", "second"):
            events.append({"at": at(max(ago - 2, 0)), "who": by, "what": {"paid": "approved", "second": "approved first"}.get(state, state), "note": note})
        if state == "paid":
            events.append({"at": at(max(ago - 5, 0)), "who": "leopold", "what": "paid", "note": ""})
        claims[f"C-{no}"] = {"owner": owner, "title": title, "state": state, "lines": rows, "events": events}

    put(2031, "briony", "Paint and screws", "paid", 48, (2, "other", "White paint, 10 litres", 6480, "EUR"), (2, "other", "Box of screws", 1190, "EUR"))
    put(2033, "casper", "Museum visit with the apprentices", "paid", 41, (1, "travel", "Bus tickets", 2240, "EUR"), (1, "other", "Entrance", 4800, "EUR"))
    put(2034, "marit", "Paper samples", "approved", 12, (3, "other", "Samples of coloured paper", 8420, "EUR"))
    put(2035, "jonah", "Saw blades", "approved", 11, (2, "other", "Two saw blades", 13100, "EUR"))
    put(2036, "briony", "Furniture fair in Denmark", "approved", 9, (4, "travel", "Train there and back", 89000, "DKK"), (4, "hotel", "One night near the fair", 124000, "DKK"), (4, "meal", "Lunch at the fair", 2800, "EUR"), (4, "meal", "Dinner", 2450, "EUR"))
    put(2038, "briony", "Headphones", "rejected", 21, (3, "other", "Headphones for the workshop", 7990, "EUR"), note="Please use the ones from the shared cupboard.")
    put(2039, "sybil", "Visits in the north", "approved", 8, (3, "hotel", "Two nights", 18600, "EUR"), (2, "meal", "Dinner with a customer", 2640, "EUR"))
    put(2040, "briony", "Visit to the quarry", "returned", 6, (1, "mileage", "To the quarry", 0, "EUR", 38, True), (1, "meal", "Lunch", 1420, "EUR"), note="Is this the day of the visit? The quarry wrote that you came one day later.")
    put(2041, "casper", "Two train tickets", "approved", 7, (2, "travel", "Train to the client", 1860, "EUR"), (2, "travel", "Train back", 1860, "EUR"))
    put(2042, "arvid", "Parking and a taxi", "approved", 6, (2, "travel", "Taxi to the station", 3450, "EUR"), (1, "other", "Parking", 2440, "EUR"))
    put(2043, "briony", "Tools from England", "sent", 3, (2, "other", "Set of chisels", 14500, "GBP"))
    put(2044, "casper", "Large screen for the studio", "sent", 2, (1, "other", "Screen, 32 inches", 64000, "EUR"))
    put(2045, "sybil", "Stand at the trade fair", "second", 5, (3, "other", "Rent for the stand", 118000, "EUR"))
    put(2046, "ottoline", "Lunch with the landlord", "sent", 1, (1, "meal", "Lunch", 3680, "EUR"))
    put(2047, "briony", "Spring tour", "draft", 0, (2, "travel", "Ferry", 1250, "EUR"))
    return {"users": users, "claims": claims, "next": 2048, "line": number}


def next_friday(on):
    return on + timedelta((4 - on.weekday() - 1) % 7 + 1)


def create_app(fixed: bool = False):
    lab = Lab("expenses", fixed, "copperquill", seed, ICON)
    app = lab.app
    css, js = lab.asset("expenses.css", "expenses.css"), lab.asset("expenses.js", "expenses.js")

    def shell(status=200):
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Copperquill Expenses</title><meta name="description" content="Copperquill Expenses: claim your costs, approve claims and pay them.">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><div id="side"></div><main id="main" tabindex="-1"><h1>Copperquill Expenses</h1><p>Loading…</p></main><div id="note" role="status" aria-live="polite"></div><noscript><p>This application needs JavaScript.</p></noscript></body></html>''', status, headers={"Cache-Control": "no-store"})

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
            return refuse("This is not part of your account.", 403)

    async def body(request):
        try:
            data = await request.json()
        except ValueError:
            data = None
        return data if isinstance(data, dict) else {}

    def texts(data):
        return {k: v.strip() for k, v in data.items() if isinstance(v, str)}

    # amounts

    def euros(x):
        """The value of an expense in cents of a euro."""
        if x["kind"] == "mileage":
            return x["km"] * (2 if x["back"] else 1) * KM
        return (x["amount"] * RATES[x["cur"]] + 5000) // 10000

    def work_out(c):
        """What counts: the meals above the daily limit, and the total."""
        cuts, by_day = [], {}
        for x in c["lines"]:
            if x["kind"] == "meal":
                by_day.setdefault(x["day"] if fixed else x["id"], []).append(x)
        for rows in by_day.values():
            spent = sum(euros(x) for x in rows)
            if spent > MEALS:
                cuts.append({"day": str(rows[0]["day"]), "spent": spent, "counts": MEALS})
        full = sum(euros(x) if fixed or x["kind"] == "mileage" else x["amount"] for x in c["lines"])
        return sorted(cuts, key=lambda x: x["day"]), full - sum(x["spent"] - x["counts"] for x in cuts)

    # who may do what

    def may_see(request, c):
        role = me(request)["role"]
        return c["owner"] == key_of(request) or role != "staff" and c["state"] != "draft"

    def may_change(request, c):
        return c["owner"] == key_of(request) and c["state"] in (("draft", "returned") if fixed else ("draft", "returned", "approved"))

    def may_decide(request, c):
        """Managers decide first. Accounts decides second, and alone about the claims of managers."""
        role, owner = me(request)["role"], lab.db["users"][c["owner"]]["role"]
        if c["owner"] == key_of(request):
            return False
        if role == "manager":
            return c["state"] == "sent" and owner != "manager"
        return role == "accounts" and (c["state"] == "second" or c["state"] == "sent" and owner == "manager")

    def waiting(request):
        return sum(may_decide(request, c) for c in lab.db["claims"].values())

    def brief(no, c):
        u = lab.db["users"][c["owner"]]
        days = [x["day"] for x in c["lines"]]
        sent = next((ev["at"] for ev in reversed(c["events"]) if ev["what"] == "sent"), None)
        return {"id": no, "title": c["title"], "person": u["name"], "team": u["team"], "state": c["state"], "label": LABELS[c["state"]], "total": work_out(c)[1], "lines": len(c["lines"]), "first": str(min(days)) if days else "", "last": str(max(days)) if days else "", "sent": str(sent.date()) if sent else ""}

    @app.get("/api/me")
    def who(request: Request):
        u = me(request)
        rules = {"rates": RATES, "km": KM, "meals": MEALS, "receipt": RECEIPT, "second": SECOND, "oldest": OLDEST, "files": FILES}
        return say({"user": {"id": key_of(request), "name": u["name"], "role": u["role"]} if u else None, "waiting": waiting(request) if u else 0, "rules": rules})

    @app.post("/api/session")
    async def signin(request: Request):
        v = texts(await body(request))
        key, _, host = v.get("email", "").lower().partition("@")
        u = lab.db["users"].get(key)
        if not u or not u["password"] or host != "copperquill.example" or u["password"] != v.get("password"):
            return say({"error": "The email address or the password is not correct."})
        sess(request).update(user=key, _rotate=True)
        return say({"user": {"id": key, "name": u["name"], "role": u["role"]}})

    @app.delete("/api/session")
    def signout(request: Request):
        sess(request).clear()
        return say({})

    # claims

    @app.get("/api/claims")
    def claims(request: Request):
        if stop := guard(request):
            return stop
        p = request.query_params
        q, state, mine = p.get("q", "").strip().lower()[:60], p.get("state", ""), p.get("mine") == "yes"
        rows = []
        for no, c in lab.db["claims"].items():
            if not may_see(request, c) or mine and c["owner"] != key_of(request):
                continue
            if state in LABELS and (c["state"] != state if fixed else LABELS[state].lower() not in LABELS[c["state"]].lower()):
                continue
            row = brief(no, c)
            if all(w in f"{no} {c['title']} {row['person']} {' '.join(x['text'] for x in c['lines'])}".lower() for w in q.split()):
                rows.append(row)
        return say({"claims": rows[::-1]})

    @app.post("/api/claims")
    async def add_claim(request: Request):
        if stop := guard(request):
            return stop
        title = texts(await body(request)).get("title", "")
        if not 3 <= len(title) <= 80:
            return say({"errors": {"title": "Enter a title of 3 to 80 characters."}})
        no = f"C-{lab.db['next']}"
        lab.db["next"] += 1
        lab.db["claims"][no] = {"owner": key_of(request), "title": title, "state": "draft", "lines": [], "events": []}
        return say({"id": no})

    def find(request, no, change=False):
        """The claim, or the answer that explains why not."""
        if stop := guard(request):
            return None, stop
        c = lab.db["claims"].get(no)
        if not c or not may_see(request, c):
            return None, refuse("This claim does not exist.", 404)
        if change and not may_change(request, c):
            return None, refuse("A claim that was sent cannot be changed any more.", 403)
        return c, None

    @app.get("/api/claims/{no}")
    def one_claim(no: str, request: Request):
        c, stop = find(request, no)
        if stop:
            return stop
        own, role, u = c["owner"] == key_of(request), me(request)["role"], lab.db["users"][c["owner"]]
        cuts, total = work_out(c)
        lines = [{**{k: x[k] for k in ("id", "kind", "text", "amount", "cur", "km", "back")}, "day": str(x["day"]), "kindName": KINDS[x["kind"]], "euro": euros(x), "files": [f["name"] for f in x["files"]]} for x in sorted(c["lines"], key=lambda x: (x["day"], x["id"]))]
        paid = next((ev["at"] for ev in c["events"] if ev["what"] == "paid"), None)
        out = {**brief(no, c), "lines": lines, "cuts": cuts, "total": total, "own": own, "change": may_change(request, c), "decide": may_decide(request, c), "payday": str(next_friday(paid.date())) if paid else "", "events": [{"at": ev["at"].isoformat(), "who": lab.db["users"][ev["who"]]["name"], "what": ev["what"], "note": ev["note"]} for ev in c["events"]]}
        if own or role == "accounts" or not fixed:
            out["bank"] = u["bank"]
        return say({"claim": out})

    @app.put("/api/claims/{no}")
    async def rename(no: str, request: Request):
        c, stop = find(request, no, True)
        if stop:
            return stop
        title = texts(await body(request)).get("title", "")
        if not 3 <= len(title) <= 80:
            return say({"errors": {"title": "Enter a title of 3 to 80 characters."}})
        c["title"] = title
        return say({})

    @app.delete("/api/claims/{no}")
    def delete_claim(no: str, request: Request):
        c, stop = find(request, no, True)
        if stop:
            return stop
        if c["state"] != "draft":
            return refuse("Only a draft can be deleted.", 403)
        del lab.db["claims"][no]
        return say({})

    def read_line(data, c, old=None):
        v, errs, today = texts(data), {}, date.today()
        out = {"kind": v.get("kind") if v.get("kind") in KINDS else "", "text": v.get("text", ""), "amount": 0, "cur": "EUR", "km": 0, "back": False}
        if not out["kind"]:
            errs["kind"] = "Choose what it was for."
        if not 2 <= len(out["text"]) <= 100:
            errs["text"] = "Enter 2 to 100 characters."
        try:
            out["day"] = date.fromisoformat(v.get("day", ""))
        except ValueError:
            errs["day"] = "Enter the day."
        else:
            if out["day"] > today:
                errs["day"] = "The day cannot be in the future."
            elif fixed and out["day"] < today - timedelta(OLDEST) and not (old and old["day"] == out["day"]):
                errs["day"] = f"The day is more than {OLDEST} days ago. Such costs cannot be claimed any more."
            elif out["kind"] == "meal":
                other = next((no for no, x in lab.db["claims"].items() if x is not c and x["owner"] == c["owner"] and x["state"] != "rejected" and any(y["kind"] == "meal" and y["day"] == out["day"] for y in x["lines"])), None)
                if other:
                    errs["day"] = f"The meals of this day are in {other}. All meals of one day belong in one claim."
        if out["kind"] == "mileage":
            if re.fullmatch(r"[0-9]{1,4}", v.get("km", "")) and int(v["km"]):
                out.update(km=int(v["km"]), back=data.get("back") is True and fixed)
            else:
                errs["km"] = "Enter whole kilometres, for example 38."
        else:
            out["cur"] = v.get("cur") if v.get("cur") in RATES else "EUR"
            m = re.fullmatch(r"([0-9]{1,6})(?:[.,]([0-9]{1,2}))?", v.get("amount", ""))
            out["amount"] = int(m[1]) * 100 + int((m[2] or "0").ljust(2, "0")) if m else 0
            if not out["amount"]:
                errs["amount"] = "Enter an amount such as 12.50."
        return out, errs

    @app.post("/api/claims/{no}/lines")
    async def add_line(no: str, request: Request):
        c, stop = find(request, no, True)
        if stop:
            return stop
        out, errs = read_line(await body(request), c)
        if errs:
            return say({"errors": errs})
        id = lab.db["line"]
        lab.db["line"] += 1
        c["lines"].append({"id": id, "files": [], **out})
        return say({"id": id})

    def line_of(c, id):
        return next((x for x in c["lines"] if str(x["id"]) == id), None)

    @app.put("/api/claims/{no}/lines/{id}")
    async def change_line(no: str, id: str, request: Request):
        c, stop = find(request, no, True)
        if stop:
            return stop
        x = line_of(c, id)
        if not x:
            return refuse("This expense does not exist.", 404)
        out, errs = read_line(await body(request), c, x)
        if errs:
            return say({"errors": errs})
        x.update(out)
        return say({"id": x["id"]})

    @app.delete("/api/claims/{no}/lines/{id}")
    def delete_line(no: str, id: str, request: Request):
        c, stop = find(request, no, True)
        if stop:
            return stop
        x = line_of(c, id)
        if not x:
            return refuse("This expense does not exist.", 404)
        c["lines"].remove(x)
        return say({})

    @app.post("/api/claims/{no}/lines/{id}/files")
    async def add_file(no: str, id: str, request: Request):
        c, stop = find(request, no, True)
        if stop:
            return stop
        x = line_of(c, id)
        if not x:
            return refuse("This expense does not exist.", 404)
        name = re.sub(r"[^\w. ()-]", "_", request.query_params.get("name", ""))[-80:]
        if not re.search(r"\.(pdf|png|jpe?g)$", name, re.I):
            return say({"error": "Choose a PDF, PNG or JPG file."})
        data = await request.body()
        if not 0 < len(data) <= FILE_MAX:
            return say({"error": "The file is empty." if not data else "The file is larger than 2 MB."})
        if fixed and len(x["files"]) >= FILES:
            return say({"error": f"There are {FILES} files already. Remove one first."})
        x["files"] = (x["files"] if fixed else []) + [{"name": name, "data": data}]
        return say({"files": [f["name"] for f in x["files"]]})

    @app.get("/api/claims/{no}/lines/{id}/files/{n}")
    def one_file(no: str, id: str, n: str, request: Request):
        c, stop = find(request, no)
        if stop:
            return stop
        x = line_of(c, id)
        if not x or not re.fullmatch("[0-9]", n) or int(n) >= len(x["files"]):
            return refuse("This file does not exist.", 404)
        f = x["files"][int(n)]
        kind = {"pdf": "application/pdf", "png": "image/png"}.get(f["name"].rsplit(".", 1)[1].lower(), "image/jpeg")
        safe = f["name"].encode("ascii", "replace").decode().replace("?", "_")
        return Response(f["data"], media_type=kind, headers={"Content-Disposition": f'attachment; filename="{safe}"', "Cache-Control": "no-store"})

    @app.delete("/api/claims/{no}/lines/{id}/files/{n}")
    def remove_file(no: str, id: str, n: str, request: Request):
        c, stop = find(request, no, True)
        if stop:
            return stop
        x = line_of(c, id)
        if not x or not re.fullmatch("[0-9]", n) or int(n) >= len(x["files"]):
            return refuse("This file does not exist.", 404)
        x["files"].pop(int(n))
        return say({})

    def record(request, c, what, note=""):
        c["events"].append({"at": datetime.now().replace(microsecond=0), "who": key_of(request), "what": what, "note": note})

    @app.post("/api/claims/{no}/do")
    async def act(no: str, request: Request):
        c, stop = find(request, no)
        if stop:
            return stop
        v = texts(await body(request))
        what, note, own = v.get("what"), v.get("note", "")[:500], c["owner"] == key_of(request)
        if what == "send" and own and c["state"] in ("draft", "returned"):
            if not c["lines"]:
                return say({"error": "Add an expense first."})
            bare = [x["text"] for x in c["lines"] if x["kind"] != "mileage" and euros(x) >= RECEIPT and not x["files"]]
            if bare:
                return say({"error": f"A receipt is missing for: {', '.join(bare)}."})
            old = [x["text"] for x in c["lines"] if x["day"] < date.today() - timedelta(OLDEST)] if fixed and not any(ev["what"] == "sent" for ev in c["events"]) else []
            if old:
                return say({"error": f"These costs are more than {OLDEST} days old: {', '.join(old)}."})
            c["state"] = "sent"
            record(request, c, "sent")
        elif what == "withdraw" and own and c["state"] == "sent":
            c["state"] = "draft"
            record(request, c, "withdrawn")
        elif what in ("approve", "return", "reject") and may_decide(request, c):
            if what == "approve":
                staff = lab.db["users"][c["owner"]]["role"] == "staff"
                first = fixed and c["state"] == "sent" and staff and work_out(c)[1] > SECOND
                c["state"] = "second" if first else "approved"
                record(request, c, "approved first" if first else "approved", note)
            elif len(note) < 3:
                return say({"errors": {"note": "Please write the reason."}})
            else:
                c["state"] = "returned" if what == "return" else "rejected"
                record(request, c, c["state"], note)
        else:
            return refuse("This is not possible at the moment. Please load the page again.", 403)
        return say({"state": c["state"], "label": LABELS[c["state"]], "waiting": waiting(request)})

    @app.get("/api/approvals")
    def approvals(request: Request):
        return guard(request, "manager", "accounts") or say({"claims": [brief(no, c) for no, c in lab.db["claims"].items() if may_decide(request, c)]})

    # payments

    @app.get("/api/payments")
    def payments(request: Request):
        return guard(request, "accounts") or say({"claims": [{**brief(no, c), "bank": lab.db["users"][c["owner"]]["bank"]} for no, c in lab.db["claims"].items() if c["state"] == "approved"], "friday": str(next_friday(date.today()))})

    @app.post("/api/payments")
    async def pay(request: Request):
        if stop := guard(request, "accounts"):
            return stop
        ids = (await body(request)).get("ids")
        ids = [i for i in dict.fromkeys(x for x in ids if isinstance(x, str)) if i in lab.db["claims"] and lab.db["claims"][i]["state"] == "approved"] if isinstance(ids, list) else []
        if not ids:
            return say({"error": "Select a claim first."})
        for i in ids:
            lab.db["claims"][i]["state"] = "paid"
            record(request, lab.db["claims"][i], "paid")
        return say({"paid": len(ids), "sum": sum(work_out(lab.db["claims"][i])[1] for i in ids)})

    # profile

    @app.get("/api/profile")
    def profile(request: Request):
        return guard(request) or say({k: me(request)[k] for k in ("name", "team", "bank")})

    @app.put("/api/profile")
    async def save_profile(request: Request):
        if stop := guard(request):
            return stop
        bank = re.sub(r"[\s-]", "", texts(await body(request)).get("bank", ""))
        if not re.fullmatch(r"[0-9]{10}", bank):
            return say({"errors": {"bank": "Enter the 10 digits of your account."}})
        me(request)["bank"] = f"{bank[:4]} {bank[4:8]} {bank[8:]}"
        return say({"bank": me(request)["bank"]})

    @app.get("/{path:path}")
    def view(path: str, request: Request):
        if path.startswith(("api/", "static/")):
            return lab.not_found(request)
        return shell(200 if re.fullmatch(VIEWS, "/" + path) else 404)

    return app
