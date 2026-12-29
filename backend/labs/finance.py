"""Tallybrook: invoices, expenses and approvals for a small joinery company."""

import csv
import io
import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess, valid_email

ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#7a2e1d"/>'
        '<path d="M8 8v16M13 8v16M18 8v16M23 8v16M5 21L27 11" stroke="#fff" stroke-width="2.4"/></svg>')
CATEGORIES = ["Materials", "Tools", "Travel", "Meals", "Office"]
STAFF = ("owner", "accountant")
GOODS = [("Oak worktop, fitted", 42000), ("Sash window repair", 18500), ("Door hanging, per door", 9500), ("Built-in shelving, per metre", 13600), ("Site visit and survey", 6000), ("Staircase spindle set", 24750)]
#        customer, months ago, day, [(item, quantity)], discount %, status
BILLS = [(1, 5, 3, [(0, 2), (4, 1)], 0, "paid"), (2, 5, 9, [(2, 6)], 0, "paid"), (3, 5, 17, [(1, 4)], 10, "paid"), (4, 5, 31, [(3, 8), (4, 1)], 0, "paid"), (5, 4, 4, [(5, 2)], 0, "paid"),
         (1, 4, 12, [(2, 3), (4, 1)], 5, "paid"), (6, 4, 20, [(0, 1)], 0, "void"), (2, 4, 31, [(1, 2)], 0, "paid"), (3, 3, 2, [(3, 5)], 0, "paid"), (4, 3, 11, [(0, 3), (3, 2)], 10, "paid"),
         (5, 3, 19, [(4, 2)], 0, "paid"), (6, 3, 31, [(5, 4), (4, 1)], 0, "paid"), (1, 2, 5, [(1, 3)], 0, "paid"), (2, 2, 14, [(2, 8)], 0, "sent"), (3, 2, 22, [(0, 1), (3, 3)], 0, "paid"),
         (4, 2, 31, [(5, 1), (4, 1)], 0, "sent"), (5, 1, 3, [(3, 12)], 10, "sent"), (6, 1, 8, [(1, 1)], 0, "paid"), (1, 1, 15, [(0, 4)], 5, "sent"), (2, 1, 21, [(4, 3)], 0, "sent"),
         (3, 1, 31, [(2, 4), (4, 1)], 0, "sent"), (4, 0, 2, [(1, 5)], 0, "sent"), (5, 0, 5, [(5, 3)], 10, "draft"), (6, 0, 9, [(3, 6), (4, 1)], 0, "draft")]


def back(months: int, day: int) -> str:
    """The given day, that many months ago, never later than the last day of the month or than today."""
    today = date.today()
    y, m = divmod(today.year * 12 + today.month - 1 - months, 12)
    return min(date(y, m + 1, min(day, monthrange(y, m + 1)[1])), today).isoformat()


def nice(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d.day} {d:%b %Y}"


def gbp(pence: int) -> str:
    return f'{"−" if pence < 0 else ""}£{abs(pence) / 100:,.2f}'


def pence(text: str) -> int | None:
    """Pence from 1200, 1200.5 or 1,200.50; None when it is not an amount."""
    text = text.strip().lstrip("£")
    if not re.fullmatch(r"-?(\d{1,7}|\d{1,3}(,\d{3}){1,2})(\.\d{1,2})?", text):
        return None
    return round(float(text.replace(",", "")) * 100)


def seed():
    people = {1: dict(name="Harriet Colne", email="harriet@tallybrook.example", pw="Dovetail-2026!", role="owner"), 2: dict(name="Priya Raman", email="priya@tallybrook.example", pw="Mortise-2026!", role="accountant"),
              3: dict(name="Owen Tarrant", email="owen@tallybrook.example", pw="Chisel-2026!", role="employee"), 4: dict(name="Bea Lockhart", email="bea@tallybrook.example", pw=None, role="employee")}
    customers = {n: dict(name=a, contact=b, email=c, city=d) for n, (a, b, c, d) in enumerate([
        ("Fennimore Cafés", "Lena Fennimore", "accounts@fennimore.example", "Harrowby"), ("Stagwell Lettings", "Tom Stagwell", "office@stagwell.example", "Millbeck"), ("Ashdown Primary School", "Ruth Amadi", "finance@ashdown.example", "Millbeck"),
        ("Larkfield Hotel", "Marco Bellini", "invoices@larkfield.example", "Easterby"), ("Quillon Books", "Dorothy Quill", "shop@quillon.example", "Harrowby"), ("Penrose Dental", "Dr S. Penrose", "admin@penrose.example", "Easterby")], 1)}
    invoices = {}
    for n, (who, months, day, items, cut, status) in enumerate(BILLS):
        on = back(months, day)
        invoices[2031 + n] = dict(no=2031 + n, customer=who, on=on, due=(date.fromisoformat(on) + timedelta(30)).isoformat(), discount=cut, status=status,
                                  lines=[dict(text=GOODS[g][0], qty=q, unit=GOODS[g][1]) for g, q in items], paid=0)
        if status == "paid":
            invoices[2031 + n]["paid"] = None
    invoices[2047]["paid"] = 50000
    raw = [(3, 3, 6, "Timberline Supplies", "Materials", 38450, "approved"), (4, 3, 18, "Northern Rail", "Travel", 4620, "approved"), (2, 2, 7, "Paperclip & Co", "Office", 2899, "approved"), (3, 2, 16, "Edge Tool Works", "Tools", 12900, "approved"),
           (3, 2, 27, "The Copper Kettle", "Meals", 1845, "rejected"), (4, 1, 4, "Timberline Supplies", "Materials", 21575, "approved"), (3, 1, 13, "Millbeck Parking", "Travel", 850, "approved"), (1, 1, 19, "Easterby Trade Fair", "Travel", 9500, "approved"),
           (3, 1, 26, "Timberline Supplies", "Materials", 16740, "submitted"), (2, 0, 1, "Ledger Books Direct", "Office", 5490, "submitted"), (4, 0, 2, "Edge Tool Works", "Tools", 7325, "submitted")]
    expenses = {501 + n: dict(id=501 + n, who=w, on=back(m, d), supplier=s, category=c, amount=a, status=t, note="", by=1 if t != "submitted" and w != 1 else 2 if t != "submitted" else None) for n, (w, m, d, s, c, a, t) in enumerate(raw)}
    return dict(people=people, customers=customers, invoices=invoices, expenses=expenses, company=dict(name="Brackenfield Joinery Ltd", address="Unit 4, Sawmill Lane, Harrowby", vat="GB 000 1234 56"))


def create_app(fixed: bool = False):
    lab = Lab("finance", fixed, "tally", seed, ICON)
    app = lab.app
    app.state.lab = lab
    css, js = lab.asset("finance.css", "ledger.css"), lab.asset("finance.js", "ledger.js")
    LABEL = {"draft": "Draft", "sent": "Sent", "paid": "Paid", "void": "Void", "overdue": "Overdue", "submitted": "Submitted", "approved": "Approved", "rejected": "Rejected"}

    def me(request):
        return lab.db["people"].get(sess(request).get("uid"))

    def sums(inv):
        """Net, discount, VAT, total and balance of an invoice, in pence."""
        net = sum(x["qty"] * x["unit"] for x in inv["lines"])
        cut = round(net * inv["discount"] / 100)
        vat = round((net - cut if fixed else net) * 0.2)
        total = net - cut + vat
        paid = total if inv["paid"] is None else inv["paid"]
        return dict(net=net, cut=cut, vat=vat, total=total, paid=paid, balance=0 if inv["status"] == "void" else total - paid)

    def state(inv):
        return "overdue" if inv["status"] == "sent" and inv["due"] < date.today().isoformat() else inv["status"]

    def tag(key):
        return f'<span class="tag {key}">{LABEL[key]}</span>'

    def page(request, title, body, code=200):
        user, s, path = me(request), sess(request), request.url.path
        flash = s.pop("flash", None)
        note = f'<p class="flash" role="status">{e(flash)}</p>' if flash else ""
        top = ""
        if user:
            tabs = [("/", "Overview"), ("/expenses", "Expenses")]
            if user["role"] in STAFF:
                tabs = [("/", "Overview"), ("/invoices", "Invoices"), ("/customers", "Customers"), ("/expenses", "Expenses"), ("/approvals", "Approvals"), ("/reports", "Reports")]
            if user["role"] == "owner":
                tabs += [("/team", "Team"), ("/settings", "Company")]
            top = f'<nav aria-label="Sections">{"".join(f"""<a href="{h}"{" aria-current=page" if h == path or h != "/" and path.startswith(h) else ""}>{x}</a>""" for h, x in tabs)}</nav><div class="user"><span>{e(user["name"])}, {user["role"]}</span><form method="post" action="/signout"><button class="text">Sign out</button></form></div>'
        return HTMLResponse(f"""<!DOCTYPE html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} - Tallybrook</title><meta name="description" content="Invoices, expenses and approvals for small companies.">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head><body><a class="skip" href="#main">Skip to content</a>
<header><a class="mark" href="/">Tallybrook</a>{top}</header><main id="main">{note}{body}</main><footer>{e(lab.db["company"]["name"])} · All amounts in pounds sterling</footer></body></html>""", code, headers={"Cache-Control": "no-store"} if user else None)

    def missing(request):
        return page(request, "Not found", '<h1>Page not found</h1><p>Nothing is stored at this address. <a href="/">Back to the overview</a></p>', 404)

    lab.not_found = missing
    lab.crash_page = lambda request, error: page(request, "Error", "<h1>Something went wrong</h1><p>We could not complete this. Please try again or tell your administrator.</p>", 500)

    def gate(request, *roles):
        user = me(request)
        if not user:
            url = request.url
            return go("/signin?next=" + quote(url.path + (f"?{url.query}" if url.query else "") if request.method == "GET" else "/", safe=""))
        if roles and user["role"] not in roles:
            return page(request, "No access", "<h1>Your role cannot open this page</h1><p>Ask the owner of the company if you need access.</p>", 403)
        return None

    def number(text, default=-1):
        return int(text) if re.fullmatch(r"\d{1,7}", text or "") else default

    def is_day(text):
        try:
            return 2000 <= date.fromisoformat(text).year < 2100 and bool(re.fullmatch(r"\d{4}-\d\d-\d\d", text))
        except ValueError:
            return False

    def alert(errs):
        return f'<div class="alert" role="alert"><ul>{"".join(f"<li>{e(x)}</li>" for x in errs)}</ul></div>' if errs else ""

    def inp(name, label, value="", kind="text", extra=""):
        return f'<div class="f"><label for="{name}">{label}</label><input id="{name}" name="{name}" type="{kind}" value="{e(value)}" {extra}></div>'

    def pick(name, label, options, value="", first=None):
        head = f'<option value="">{first}</option>' if first else ""
        return f'<div class="f"><label for="{name}">{label}</label><select id="{name}" name="{name}">{head}{"".join(f"""<option value="{k}"{" selected" if str(k) == str(value) else ""}>{e(x)}</option>""" for k, x in options)}</select></div>'

    def table(heads, rows, foot="", caption=""):
        cells = "".join(f'<th scope="col"{" class=num" if h.startswith("#") else ""}>{h.lstrip("#")}</th>' for h in heads)
        return f'<div class="sheet"><table>{f"<caption>{caption}</caption>" if caption else ""}<thead><tr>{cells}</tr></thead><tbody>{rows}</tbody>{f"<tfoot>{foot}</tfoot>" if foot else ""}</table></div>'

    def pager(path, query, now, last):
        if last < 2:
            return ""
        kept = {k: x for k, x in query.items() if k != "page" and x} if fixed else {}
        links = "".join(f'<a href="{path}?{e(urlencode({**kept, "page": n}))}" aria-label="Page {n}"{" aria-current=page" if n == now else ""}>{n}</a>' for n in range(1, last + 1))
        return f'<nav class="pages" aria-label="Pages">{links}</nav>'

    # --- overview

    @app.get("/")
    def overview(request: Request):
        stop = gate(request)
        if stop:
            return stop
        user, db = me(request), lab.db
        mine = [x for x in db["expenses"].values() if x["who"] == sess(request)["uid"]]
        tiles = [("My submitted expenses", gbp(sum(x["amount"] for x in mine if x["status"] == "submitted")), "/expenses?status=submitted"), ("My approved expenses", gbp(sum(x["amount"] for x in mine if x["status"] == "approved")), "/expenses?status=approved")]
        chart = ""
        if user["role"] in STAFF:
            live = [x for x in db["invoices"].values() if x["status"] == "sent"]
            late = [x for x in live if state(x) == "overdue"]
            waiting = sum(x["status"] == "submitted" for x in db["expenses"].values())
            tiles = [("Waiting for payment", gbp(sum(sums(x)["balance"] for x in live)), "/invoices?status=open"), ("Of which overdue", gbp(sum(sums(x)["balance"] for x in late)), "/invoices?status=overdue"), ("Expenses to approve", str(waiting), "/approvals")]
            months = [back(n, 1)[:7] for n in range(5, -1, -1)]
            totals = [sum(sums(x)["total"] for x in db["invoices"].values() if x["on"][:7] == m and x["status"] not in ("draft", "void")) for m in months]
            top = max(totals) or 1
            bars = "".join(f'<rect x="{20 + n * 95}" y="{170 - 140 * v // top}" width="60" height="{140 * v // top}" fill="#a4492f"/><text x="{50 + n * 95}" y="190" text-anchor="middle">{date.fromisoformat(m + "-01"):%b}</text><text x="{50 + n * 95}" y="{162 - 140 * v // top}" text-anchor="middle">£{v // 100:,}</text>' for n, (m, v) in enumerate(zip(months, totals)))
            chart = f'<h2>Invoiced per month, VAT included</h2><svg class="chart" viewBox="0 0 590 200" role="img" aria-label="Invoiced per month: {", ".join(f"""{date.fromisoformat(m + "-01"):%B} {gbp(v)}""" for m, v in zip(months, totals))}">{bars}</svg>'
        cards = "".join(f'<a class="tile" href="{h}"><span>{a}</span><b>{b}</b></a>' for a, b, h in tiles)
        return page(request, "Overview", f'<h1>Good to see you, {e(user["name"].split(" ")[0])}</h1><div class="tiles">{cards}</div>{chart}<p><a class="btn" href="/expenses/new">Add an expense</a></p>')

    # --- invoices

    def chosen(q):
        """Invoices that match the filters of the list, newest first."""
        rows = sorted(lab.db["invoices"].values(), key=lambda x: -x["no"])
        want = q.get("status", "")
        if want == "open":
            rows = [x for x in rows if x["status"] == "sent"]
        elif want:
            rows = [x for x in rows if state(x) == want]
        if q.get("customer"):
            rows = [x for x in rows if str(x["customer"]) == q["customer"]]
        if is_day(q.get("from", "")):
            rows = [x for x in rows if x["on"] >= q["from"]]
        if is_day(q.get("to", "")):
            rows = [x for x in rows if x["on"] < q["to"] or fixed and x["on"] == q["to"]]
        return rows

    @app.get("/invoices")
    def invoices(request: Request):
        stop = gate(request, *STAFF)
        if stop:
            return stop
        q = dict(request.query_params)
        rows, size, wrong = chosen(q), 10, []
        if is_day(q.get("from", "")) and is_day(q.get("to", "")) and q["from"] > q["to"]:
            wrong = ["The first date is later than the last date."]
        last = max(1, -(-len(rows) // size))
        now = min(max(number(q.get("page"), 1), 1), last)
        names = lab.db["customers"]
        body = "".join(f'<tr><th scope="row"><a href="/invoices/{x["no"]}">INV-{x["no"]}</a></th><td>{e(names[x["customer"]]["name"])}</td><td>{nice(x["on"])}</td><td>{nice(x["due"])}</td><td>{tag(state(x))}</td><td class="num">{gbp(sums(x)["total"])}</td><td class="num">{gbp(sums(x)["balance"])}</td></tr>' for x in rows[(now - 1) * size:now * size])
        counted = [sums(x) for x in (rows if fixed else lab.db["invoices"].values())]
        foot = f'<tr><th scope="row" colspan="5">Total of the {len(rows)} selected invoice{"" if len(rows) == 1 else "s"}</th><td class="num">{gbp(sum(x["total"] for x in counted))}</td><td class="num">{gbp(sum(x["balance"] for x in counted))}</td></tr>'
        kept = {k: x for k, x in q.items() if x and k in ("status", "customer", "from", "to")}
        states = [("open", "Waiting for payment"), *((k, LABEL[k]) for k in ("overdue", "draft", "paid", "void"))]
        return page(request, "Invoices", f"""<div class="head"><h1>Invoices</h1><a class="btn" href="/invoices/new">New invoice</a></div>{alert(wrong)}<form class="filters" action="/invoices">{pick("status", "Status", states, q.get("status"), "All")}{pick("customer", "Customer", [(k, c["name"]) for k, c in names.items()], q.get("customer"), "All")}
{inp("from", "Issued from", q.get("from", ""), "date")}{inp("to", "Issued up to and including", q.get("to", ""), "date")}<button class="btn">Apply</button> <a href="/invoices">Reset</a></form>
{table(["Number", "Customer", "Issued", "Due", "Status", "#Total", "#Balance"], body, foot) if rows else "<p>No invoices match these filters.</p>"}{pager("/invoices", q, now, last)}<p><a href="/invoices/export.csv{e("?" + urlencode(kept)) if kept else ""}">Download as CSV</a></p>""")

    def download(name, heads, rows):
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(heads)
        writer.writerows([[f"'{x}" if str(x)[:1] in ("=", "@", "+", "-", "\t") and not re.fullmatch(r"-?[\d.]+", str(x)) else x for x in r] for r in rows])
        return Response(out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})

    @app.get("/invoices/export.csv")
    def invoices_csv(request: Request):
        stop = gate(request, *(STAFF if fixed else ()))
        if stop:
            return stop
        heads = ["number", "customer", "issued", "due", "status", "net", "vat", "total", "balance"]
        rows = []
        for x in chosen(dict(request.query_params)):
            s = sums(x)
            rows.append([f'INV-{x["no"]}', lab.db["customers"][x["customer"]]["name"], x["on"], x["due"], state(x), s["net"] - s["cut"], s["vat"], s["total"], s["balance"]])
        if fixed:
            return download("invoices.csv", heads, [[*r[:5], *(f"{v / 100:.2f}" for v in r[5:])] for r in rows])
        text = "\r\n".join(",".join(r) for r in [heads, *([*r[:5], *(f"{v / 100:,.2f}" for v in r[5:])] for r in rows)]) + "\r\n"
        return Response(text, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="invoices.csv"', "Cache-Control": "no-store"})

    def invoice_form(request, f, errs=(), code=200):
        lines = "".join(f'<div class="line">{inp(f"text{n}", f"Description, line {n}", f.get(f"text{n}", ""), extra="maxlength=100")}{inp(f"qty{n}", f"Quantity, line {n}", f.get(f"qty{n}", ""), extra="inputmode=numeric")}{inp(f"unit{n}", f"Unit price (£), line {n}", f.get(f"unit{n}", ""), extra="inputmode=decimal")}</div>' for n in range(1, 4))
        return page(request, "New invoice", f"""<p><a href="/invoices">All invoices</a></p><h1>New invoice</h1>{alert(errs)}<form method="post" action="/invoices/new" class="card" novalidate>{pick("customer", "Customer", [(k, c["name"]) for k, c in lab.db["customers"].items()], f.get("customer"), "Choose a customer")}{inp("on", "Issue date", f.get("on", date.today().isoformat()), "date")}
<fieldset><legend>Lines</legend>{lines}</fieldset>{inp("discount", "Discount (%)", f.get("discount", "0"), extra='inputmode="numeric"')}<p class="tip">VAT of 20% is charged on the amount after the discount. Payment is due 30 days after the issue date.</p><button class="btn">Save as draft</button></form>""", code)

    @app.get("/invoices/new")
    def invoice_new(request: Request, customer: str = ""):
        return gate(request, *STAFF) or invoice_form(request, {"customer": customer})

    @app.post("/invoices/new")
    async def invoice_create(request: Request):
        stop = gate(request, *STAFF)
        if stop:
            return stop
        f, errs, lines = await fields(request), [], []
        if number(f.get("customer")) not in lab.db["customers"]:
            errs.append("Choose a customer.")
        if not is_day(f.get("on", "")):
            errs.append("Enter a valid issue date.")
        for n in range(1, 4):
            text, qty, unit = (f.get(f"{k}{n}", "") for k in ("text", "qty", "unit"))
            if not (text or qty or unit):
                continue
            cost, many = pence(unit), number(qty)
            if not text or many < 1 or many > 9999 or cost is None or cost <= 0:
                errs.append(f"Line {n} needs a description, a whole quantity and a price above zero.")
            else:
                lines.append(dict(text=text[:100], qty=many, unit=cost))
        if not lines and not errs:
            errs.append("Add at least one line.")
        cut = number(f.get("discount") or "0")
        if not 0 <= cut <= 100:
            errs.append("The discount is a whole number from 0 to 100.")
        if errs:
            return invoice_form(request, f, errs, 422)
        no = max(lab.db["invoices"]) + 1
        lab.db["invoices"][no] = dict(no=no, customer=int(f["customer"]), on=f["on"], due=(date.fromisoformat(f["on"]) + timedelta(30)).isoformat(), discount=cut, status="draft", lines=lines, paid=0)
        sess(request)["flash"] = f"INV-{no} is saved as a draft."
        return go(f"/invoices/{no}")

    def invoice_page(request, x, errs=(), typed="", code=200):
        s, c, co = sums(x), lab.db["customers"][x["customer"]], lab.db["company"]
        rows = "".join(f'<tr><th scope="row">{e(y["text"])}</th><td class="num">{y["qty"]}</td><td class="num">{gbp(y["unit"])}</td><td class="num">{gbp(y["qty"] * y["unit"])}</td></tr>' for y in x["lines"])
        cut = f'<tr><th scope="row" colspan="3">Discount, {x["discount"]}%</th><td class="num">{gbp(-s["cut"])}</td></tr>' if x["discount"] else ""
        foot = f'<tr><th scope="row" colspan="3">Subtotal</th><td class="num">{gbp(s["net"])}</td></tr>{cut}<tr><th scope="row" colspan="3">VAT, 20%{" of the amount after discount" if x["discount"] else ""}</th><td class="num">{gbp(s["vat"])}</td></tr><tr class="grand"><th scope="row" colspan="3">Total</th><td class="num">{gbp(s["total"])}</td></tr><tr><th scope="row" colspan="3">Paid</th><td class="num">{gbp(s["paid"] if x["status"] != "void" else 0)}</td></tr><tr class="grand"><th scope="row" colspan="3">Balance</th><td class="num">{gbp(s["balance"])}</td></tr>'
        act = lambda what, label, style="btn": f'<form method="post" action="/invoices/{x["no"]}/{what}"><button class="{style}">{label}</button></form>'  # noqa: E731
        tools = act("send", "Mark as sent") + act("void", "Void this invoice", "text") if x["status"] == "draft" else ""
        if x["status"] == "sent":
            tools = f'<form method="post" action="/invoices/{x["no"]}/payment" class="card" novalidate><h2>Record a payment</h2>{alert(errs)}{inp("amount", "Amount received (£)", typed, extra="inputmode=decimal")}<button class="btn">Record payment</button></form>' + (act("void", "Void this invoice", "text") if not x["paid"] else "")
        return page(request, f'INV-{x["no"]}', f"""<p><a href="/invoices">All invoices</a></p><h1>INV-{x["no"]} {tag(state(x))}</h1><div class="cols"><div><h2>From</h2><p>{e(co["name"])}<br>{e(co["address"])}<br>VAT {e(co["vat"])}</p></div><div><h2>To</h2><p><a href="/customers/{x["customer"]}">{e(c["name"])}</a><br>{e(c["contact"])}<br>{e(c["city"])}</p></div><div><h2>Dates</h2><p>Issued {nice(x["on"])}<br>Due {nice(x["due"])}</p></div></div>
{table(["Description", "#Quantity", "#Unit price", "#Amount"], rows, foot)}<div class="tools">{tools}</div>""", code)

    @app.get("/invoices/{no}")
    def invoice(no: str, request: Request):
        stop = gate(request, *STAFF)
        if stop:
            return stop
        x = lab.db["invoices"].get(number(no))
        return invoice_page(request, x) if x else missing(request)

    @app.post("/invoices/{no}/{what}")
    async def invoice_act(no: str, what: str, request: Request):
        stop = gate(request, *STAFF)
        if stop:
            return stop
        x, f, s = lab.db["invoices"].get(number(no)), await fields(request), sess(request)
        if not x or what not in ("send", "void", "payment"):
            return missing(request)
        if what == "send" and x["status"] == "draft":
            x["status"], s["flash"] = "sent", "The invoice is marked as sent."
        elif what == "void" and (x["status"] == "draft" or x["status"] == "sent" and not x["paid"]):
            x["status"], s["flash"] = "void", "The invoice is void."
        elif what == "payment" and x["status"] == "sent":
            amount, left = pence(f.get("amount", "")), sums(x)["balance"]
            if amount is None or amount <= 0:
                return invoice_page(request, x, ["Enter an amount above zero, for example 250.00."], f.get("amount", ""), 422)
            if fixed and amount > left:
                return invoice_page(request, x, [f"The payment is higher than the balance of {gbp(left)}."], f.get("amount", ""), 422)
            x["paid"] += amount
            x["status"], s["flash"] = "paid" if amount >= left else "sent", f"Payment of {gbp(amount)} recorded."
        return go(f"/invoices/{no}")

    @app.get("/customers")
    def customers(request: Request):
        stop = gate(request, *STAFF)
        if stop:
            return stop
        owed = lambda k: sum(sums(x)["balance"] for x in lab.db["invoices"].values() if x["customer"] == k and x["status"] == "sent")  # noqa: E731
        rows = "".join(f'<tr><th scope="row"><a href="/customers/{k}">{e(c["name"])}</a></th><td>{e(c["contact"])}</td><td>{e(c["city"])}</td><td class="num">{gbp(owed(k))}</td></tr>' for k, c in lab.db["customers"].items())
        return page(request, "Customers", "<h1>Customers</h1>" + table(["Name", "Contact", "Town", "#Waiting for payment"], rows))

    @app.get("/customers/{key}")
    def customer(key: str, request: Request):
        stop = gate(request, *STAFF)
        if stop:
            return stop
        c = lab.db["customers"].get(number(key))
        if not c:
            return missing(request)
        rows = "".join(f'<tr><th scope="row"><a href="/invoices/{x["no"]}">INV-{x["no"]}</a></th><td>{nice(x["on"])}</td><td>{tag(state(x))}</td><td class="num">{gbp(sums(x)["total"])}</td></tr>' for x in sorted(lab.db["invoices"].values(), key=lambda x: -x["no"]) if x["customer"] == int(key))
        return page(request, c["name"], f'<p><a href="/customers">All customers</a></p><h1>{e(c["name"])}</h1><p>{e(c["contact"])}, <a href="mailto:{e(c["email"])}">{e(c["email"])}</a>, {e(c["city"])}</p><p><a class="btn" href="/invoices/new?customer={key}">New invoice for this customer</a></p><h2>Invoices</h2>{table(["Number", "Issued", "Status", "#Total"], rows)}')

    # --- expenses

    def visible(request):
        user, uid = me(request), sess(request)["uid"]
        return [x for x in lab.db["expenses"].values() if user["role"] in STAFF or x["who"] == uid]

    @app.get("/expenses")
    def expenses(request: Request, status: str = "", category: str = ""):
        stop = gate(request)
        if stop:
            return stop
        rows = sorted((x for x in visible(request) if (not status or x["status"] == status) and (not category or x["category"] == category)), key=lambda x: (x["on"], x["id"]), reverse=True)
        people = lab.db["people"]
        light = (lambda k: f'<span class="dot {k}" aria-hidden="true"></span>{LABEL[k]}') if fixed else (lambda k: f'<span class="dot {k}"></span>')
        body = "".join(f'<tr><th scope="row"><a href="/expenses/{x["id"]}">{e(x["supplier"])}</a></th><td>{nice(x["on"])}</td><td>{x["category"]}</td><td>{e(people[x["who"]]["name"])}</td><td>{light(x["status"])}</td><td class="num">{gbp(x["amount"])}</td></tr>' for x in rows)
        foot = f'<tr><th scope="row" colspan="5">Total of {len(rows)} expense{"" if len(rows) == 1 else "s"}</th><td class="num">{gbp(sum(x["amount"] for x in rows))}</td></tr>'
        return page(request, "Expenses", f"""<div class="head"><h1>Expenses</h1><span><a class="btn" href="/expenses/new">Add an expense</a> <a class="btn pale" href="/import">Import</a></span></div><form class="filters" action="/expenses">{pick("status", "Status", [(k, LABEL[k]) for k in ("submitted", "approved", "rejected")], status, "All")}{pick("category", "Category", [(k, k) for k in CATEGORIES], category, "All")}<button class="btn">Apply</button> <a href="/expenses">Reset</a></form>
{table(["Supplier", "Date", "Category", "Paid by", "Status", "#Amount"], body, foot) if rows else "<p>No expenses match.</p>"}<p><a href="/expenses/export.csv">Download as CSV</a></p>""")

    @app.get("/expenses/export.csv")
    def expenses_csv(request: Request):
        return gate(request) or download("expenses.csv", ["date", "supplier", "category", "paid by", "status", "amount"], [[x["on"], x["supplier"], x["category"], lab.db["people"][x["who"]]["name"], x["status"], f'{x["amount"] / 100:.2f}'] for x in visible(request)])

    def expense_form(request, f, errs=(), code=200):
        return page(request, "Add an expense", f"""<p><a href="/expenses">All expenses</a></p><h1>Add an expense</h1>{alert(errs)}<form method="post" action="/expenses/new" class="card" novalidate>{inp("supplier", "Supplier", f.get("supplier", ""), extra='maxlength="80"')}{inp("on", "Date on the receipt", f.get("on", ""), "date", f'max="{date.today().isoformat()}"')}{pick("category", "Category", [(k, k) for k in CATEGORIES], f.get("category"), "Choose a category")}
{inp("amount", "Amount, VAT included (£)", f.get("amount", ""), extra='inputmode="decimal"')}<div class="f"><label for="note">Note (optional)</label><textarea id="note" name="note" rows="3" maxlength="300">{e(f.get("note", ""))}</textarea></div><p class="tip">Every expense is approved by someone other than the person who paid it.</p><button class="btn">Submit expense</button></form>""", code)

    @app.get("/expenses/new")
    def expense_new(request: Request):
        return gate(request) or expense_form(request, {})

    def add_expense(request, on, supplier, category, amount, note=""):
        key = max(lab.db["expenses"]) + 1
        lab.db["expenses"][key] = dict(id=key, who=sess(request)["uid"], on=on, supplier=supplier[:80], category=category, amount=amount, status="submitted", note=note[:300], by=None)
        return key

    @app.post("/expenses/new")
    async def expense_create(request: Request):
        stop = gate(request)
        if stop:
            return stop
        f, errs = await fields(request), []
        if len(f.get("supplier", "")) < 2:
            errs.append("Enter the supplier.")
        if not is_day(f.get("on", "")) or f["on"] > date.today().isoformat():
            errs.append("Enter the date on the receipt. It cannot be in the future.")
        if f.get("category") not in CATEGORIES:
            errs.append("Choose a category.")
        raw = f.get("amount", "")
        if fixed:
            amount = pence(raw)
            if amount is None or amount <= 0:
                errs.append("Enter an amount above zero, for example 48.20.")
        elif re.fullmatch(r"-?[\d.,]*\d[\d.,]*", raw):
            amount = round(float(raw) * 100)
        else:
            amount = 0
        if not fixed and not amount:
            errs.append("Enter an amount, for example 48.20.")
        if errs:
            return expense_form(request, f, errs, 422)
        key = add_expense(request, f["on"], f["supplier"], f["category"], amount, f.get("note", ""))
        sess(request)["flash"] = "The expense is submitted for approval."
        return go(f"/expenses/{key}")

    @app.get("/expenses/{key}")
    def expense(key: str, request: Request):
        stop = gate(request)
        if stop:
            return stop
        x = next((x for x in visible(request) if x["id"] == number(key)), None)
        if not x:
            return missing(request)
        by = f'<div><dt>{LABEL[x["status"]]} by</dt><dd>{e(lab.db["people"][x["by"]]["name"])}</dd></div>' if x["by"] else ""
        return page(request, x["supplier"], f"""<p><a href="/expenses">All expenses</a></p><h1>{e(x["supplier"])}</h1><dl class="facts"><div><dt>Status</dt><dd>{tag(x["status"])}</dd></div><div><dt>Amount</dt><dd>{gbp(x["amount"])}</dd></div><div><dt>Date</dt><dd>{nice(x["on"])}</dd></div><div><dt>Category</dt><dd>{x["category"]}</dd></div><div><dt>Paid by</dt><dd>{e(lab.db["people"][x["who"]]["name"])}</dd></div>{by}</dl>{f'<p>{e(x["note"])}</p>' if x["note"] else ""}""")

    @app.get("/approvals")
    def approvals(request: Request):
        stop = gate(request, *STAFF)
        if stop:
            return stop
        uid = sess(request)["uid"]

        def row(x):
            name = f'<span class="sr"> {e(x["supplier"])}, {gbp(x["amount"])}</span>'
            act = f'<form method="post" action="/approvals/{x["id"]}" class="pairs"><button class="btn" name="answer" value="approved">Approve{name}</button><button class="btn pale" name="answer" value="rejected">Reject{name}</button></form>'
            return f'<tr><th scope="row"><a href="/expenses/{x["id"]}">{e(x["supplier"])}</a></th><td>{nice(x["on"])}</td><td>{e(lab.db["people"][x["who"]]["name"])}</td><td class="num">{gbp(x["amount"])}</td><td>{"Waiting for a colleague" if fixed and x["who"] == uid else act}</td></tr>'
        rows = "".join(row(x) for x in lab.db["expenses"].values() if x["status"] == "submitted")
        return page(request, "Approvals", "<h1>Expenses to approve</h1><p>Company rule: nobody approves an expense they paid themselves.</p>" + (table(["Supplier", "Date", "Paid by", "#Amount", "Decision"], rows) if rows else "<p>Nothing is waiting for a decision.</p>"))

    @app.post("/approvals/{key}")
    async def approve(key: str, request: Request):
        stop = gate(request, *STAFF)
        if stop:
            return stop
        x, answer, uid = lab.db["expenses"].get(number(key)), (await fields(request)).get("answer"), sess(request)["uid"]
        if not x or x["status"] != "submitted" or answer not in ("approved", "rejected"):
            return missing(request)
        if fixed and x["who"] == uid:
            return page(request, "No access", "<h1>You paid this expense yourself</h1><p>Someone else has to decide on it.</p>", 403)
        x.update(status=answer, by=uid)
        sess(request)["flash"] = f'{x["supplier"]}, {gbp(x["amount"])}: {answer}.'
        return go("/approvals")

    # --- import

    def read_day(text):
        for shape in ("%d/%m/%Y",) if fixed else ("%m/%d/%Y", "%d/%m/%Y"):
            try:
                return datetime.strptime(text, shape).date().isoformat()
            except ValueError:
                pass
        return None

    def read_rows(text):
        rows, errs = [], []
        lines = [r for r in csv.reader(io.StringIO(text.replace("\r\n", "\n").replace("\r", "\n"))) if any(x.strip() for x in r)]
        if lines and [x.strip().lower() for x in lines[0]] == ["date", "supplier", "category", "amount"]:
            lines = lines[1:]
        if not lines:
            errs.append("There are no rows to import.")
        if len(lines) > 200:
            errs.append("Import at most 200 rows at a time.")
        for n, r in enumerate(lines[:200], 1):
            r = [x.strip() for x in r]
            on, amount = read_day(r[0]), pence(r[3]) if len(r) == 4 else None
            if len(r) != 4:
                errs.append(f"Row {n} has {len(r)} columns instead of 4.")
            elif not on or on > date.today().isoformat():
                errs.append(f"Row {n}: the date must be in the form DD/MM/YYYY and not in the future.")
            elif len(r[1]) < 2 or r[2].capitalize() not in CATEGORIES:
                errs.append(f"Row {n}: enter a supplier and one of these categories: {', '.join(CATEGORIES)}.")
            elif amount is None or amount <= 0:
                errs.append(f"Row {n}: the amount must be above zero.")
            else:
                rows.append((on, r[1], r[2].capitalize(), amount))
        return rows, errs

    def import_page(request, text="", errs=(), code=200):
        return page(request, "Import expenses", f"""<p><a href="/expenses">All expenses</a></p><h1>Import expenses</h1><p>Use four columns: date, supplier, category, amount. Dates are written as DD/MM/YYYY. <a href="/import/example.csv">Download an example file</a></p>{alert(errs)}
<form method="post" action="/import" class="card" novalidate><div class="f"><label for="file">CSV file</label><input id="file" type="file" accept=".csv,text/csv"></div><div class="f"><label for="rows">Or paste the rows here</label><textarea id="rows" name="rows" rows="8" class="mono">{e(text)}</textarea></div><button class="btn">Check the rows</button></form>""", code)

    @app.get("/import")
    def import_start(request: Request):
        return gate(request) or import_page(request)

    @app.get("/import/example.csv")
    def import_example(request: Request):
        day = lambda n: "/".join(reversed(back(1, n).split("-")))  # noqa: E731
        return gate(request) or download("example.csv", ["date", "supplier", "category", "amount"], [[day(4), "Timberline Supplies", "Materials", "148.60"], [day(9), "Northern Rail", "Travel", "23.40"], [day(20), "Edge Tool Works", "Tools", "1,075.00"]])

    @app.post("/import")
    async def import_check(request: Request):
        stop = gate(request)
        if stop:
            return stop
        f = await fields(request)
        text = f.get("rows", "")[:40000]
        rows, errs = read_rows(text)
        if errs:
            return import_page(request, text, errs, 422)
        if f.get("confirm") == "1":
            for on, supplier, category, amount in rows:
                add_expense(request, on, supplier, category, amount)
            sess(request)["flash"] = f'{len(rows)} expense{" was" if len(rows) == 1 else "s were"} imported and submitted for approval.'
            return go("/expenses")
        body = "".join(f'<tr><td>{nice(on)}</td><th scope="row">{e(s)}</th><td>{c}</td><td class="num">{gbp(a)}</td></tr>' for on, s, c, a in rows)
        return page(request, "Check the import", f'<h1>Check the import</h1><p>{len(rows)} row{"" if len(rows) == 1 else "s"} found. Nothing is saved until you confirm.</p>{table(["Date", "Supplier", "Category", "#Amount"], body, f"""<tr><th scope="row" colspan="3">Total</th><td class="num">{gbp(sum(r[3] for r in rows))}</td></tr>""")}<form method="post" action="/import" class="pairs"><input type="hidden" name="confirm" value="1"><textarea name="rows" hidden aria-label="Rows">{e(text)}</textarea><button class="btn">Import {len(rows)} expense{"" if len(rows) == 1 else "s"}</button> <a href="/import">Start again</a></form>')

    # --- reports, team, company

    @app.get("/reports")
    def reports(request: Request):
        stop = gate(request, *STAFF)
        if stop:
            return stop
        lines, grand = "", [0, 0, 0]
        for n in range(6):
            m = back(n, 1)[:7]
            bills = [sums(x) for x in lab.db["invoices"].values() if x["on"][:7] == m and x["status"] not in ("draft", "void")]
            spent = sum(x["amount"] for x in lab.db["expenses"].values() if x["on"][:7] == m and x["status"] == "approved")
            vals = [sum(b["net"] - b["cut"] for b in bills), sum(b["vat"] for b in bills), spent]
            grand = [a + b for a, b in zip(grand, vals)]
            lines += f'<tr><th scope="row">{date.fromisoformat(m + "-01"):%B %Y}</th>{"".join(f"""<td class="num">{gbp(v)}</td>""" for v in vals)}</tr>'
        foot = f'<tr class="grand"><th scope="row">Six months</th>{"".join(f"""<td class="num">{gbp(v)}</td>""" for v in grand)}</tr>'
        return page(request, "Reports", "<h1>Reports</h1><p>Drafts and void invoices are left out. Only approved expenses are counted.</p>" + table(["Month", "#Invoiced, without VAT", "#VAT to pay", "#Approved expenses"], lines, foot, "Last six months"))

    @app.get("/team")
    def team(request: Request):
        stop = gate(request, "owner")
        if stop:
            return stop
        rows = "".join(f'<tr><th scope="row">{e(p["name"])}</th><td>{e(p["email"])}</td><td>{p["role"].title()}</td></tr>' for p in lab.db["people"].values())
        return page(request, "Team", "<h1>Team</h1>" + table(["Name", "Email", "Role"], rows) + "<h2>What each role can do</h2><ul><li>Employees add expenses and see their own.</li><li>The accountant also handles invoices, customers, approvals and reports.</li><li>The owner can do everything.</li></ul>")

    def settings_page(request, f, errs=(), code=200):
        return page(request, "Company", f'<h1>Company details</h1><p>These appear on every invoice.</p>{alert(errs)}<form method="post" action="/settings" class="card" novalidate>{inp("name", "Company name", f.get("name", ""), extra="maxlength=80")}{inp("address", "Address", f.get("address", ""), extra="maxlength=160")}{inp("vat", "VAT number", f.get("vat", ""), extra="maxlength=20")}<button class="btn">Save</button></form>', code)

    @app.get("/settings")
    def settings(request: Request):
        return gate(request, "owner") or settings_page(request, lab.db["company"])

    @app.post("/settings")
    async def settings_save(request: Request):
        stop = gate(request, "owner")
        if stop:
            return stop
        f = await fields(request)
        errs = [f"Enter the {x}." for k, x in (("name", "company name"), ("address", "address"), ("vat", "VAT number")) if len(f.get(k, "")) < 3]
        if errs:
            return settings_page(request, f, errs, 422)
        lab.db["company"].update(name=f["name"][:80], address=f["address"][:160], vat=f["vat"][:20])
        sess(request)["flash"] = "The company details are saved."
        return go("/settings")

    def signin_page(request, f, errs=(), code=200):
        return page(request, "Sign in", f"""<h1>Sign in to Tallybrook</h1>{alert(errs)}<form method="post" action="/signin" class="card"><input type="hidden" name="next" value="{e(f.get("next", ""))}">{inp("email", "Work email", f.get("email", ""), "email", 'required autocomplete="username"')}{inp("password", "Password", "", "password", 'required autocomplete="current-password"')}<button class="btn">Sign in</button></form><p>No account? The owner of your company can add you.</p>""", code)

    @app.get("/signin")
    def signin(request: Request, next: str = ""):
        return go("/") if me(request) else signin_page(request, {"next": next})

    @app.post("/signin")
    async def signin_send(request: Request):
        f = await fields(request)
        if not valid_email(f.get("email", "")):
            return signin_page(request, f, ["Enter your work email address."], 422)
        uid = next((k for k, p in lab.db["people"].items() if p["pw"] and p["email"] == f["email"].lower() and p["pw"] == f.get("password")), None)
        if uid is None:
            return signin_page(request, f, ["The email or password is incorrect."], 401)
        sess(request).update(uid=uid, _rotate=True)
        return go(local_path(f.get("next"), "/"))

    @app.post("/signout")
    def signout(request: Request):
        sess(request).clear()
        return go("/signin")

    return app
