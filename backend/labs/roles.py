"""Roles lab: Meridian Records, a portal shared by an accounting firm's staff and its customers."""

import re
from datetime import date
from types import SimpleNamespace
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse

from labs.kit import LOOSE_CSP, STRICT_CSP, Lab, e, fields, go, local_path, sess

STATUS = {"draft": "Draft", "submitted": "Submitted", "approved": "Approved", "returned": "Returned"}
KINDS = ["Engagement letter", "Procedure", "Report", "Tax filing"]
ROLE = {"admin": "Administrator", "manager": "Manager", "member": "Team member", "customer": "Customer"}
STAFF = ("admin", "manager", "member")
ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#14284b"/><circle cx="16" cy="16" r="10" fill="none" stroke="#d9b45b" stroke-width="2"/>'
        '<path d="M16 6c-5 5-5 15 0 20M16 6c5 5 5 15 0 20" fill="none" stroke="#d9b45b" stroke-width="1.6"/></svg>')


def money(cents):
    return f"AED {cents / 100:,.2f}"


def day(d):
    return f"{d.day} {d.strftime('%B %Y')}"


def seed():
    def user(uid, role, name, email, password, phone, title, company=""):
        return SimpleNamespace(id=uid, role=role, name=name, email=email, password=password, phone=phone, title=title, company=company)

    users = [
        user(1, "admin", "Ruth Calloway", "ruth@meridian.example", "Ledger-Admin-26", "0045550101", "Practice administrator"),
        user(2, "manager", "Tomas Berg", "tomas@meridian.example", "Ledger-Manager-26", "0045550102", "Audit manager"),
        user(3, "member", "Aisha Karim", "aisha@meridian.example", "Ledger-Member-26", "0045550103", "Junior accountant"),
        user(4, "member", "Felix Otieno", "felix@meridian.example", "Ledger-Felix-26", "0045550104", "Bookkeeper"),
        user(5, "customer", "Janet Moss", "janet@oakfield.example", "Oakfield-26", "0045550177", "Owner", "Oakfield Interiors"),
        user(6, "customer", "Yousef Al Nakhli", "yousef@nakheel-trading.example", "Nakheel-26", "0045550188", "Finance director", "شركة النخيل للتجارة"),
    ]

    def doc(no, title, kind, author, when, status, text, decided=None, reason=""):
        return SimpleNamespace(no=no, title=title, kind=kind, author=author, updated=date.fromisoformat(when), status=status, text=text, decided=decided, reason=reason, comments=[])

    docs = [
        doc(701, "Year-end checklist 2025", "Procedure", 3, "2026-01-12", "approved", "Steps to close the year for a small company.", 2),
        doc(702, "Oakfield engagement letter", "Engagement letter", 2, "2026-01-29", "approved", "Scope, fees and responsibilities for 2026.", 1),
        doc(703, "Expense claim procedure", "Procedure", 4, "2026-02-16", "returned", "How the team claims travel and meals.", 2, "Please add the limit for hotel nights."),
        doc(704, "First quarter VAT return, Oakfield", "Tax filing", 3, "2026-04-20", "approved", "Return for January to March 2026.", 2),
        doc(705, "Payroll review, Al Nakheel", "Report", 4, "2026-05-06", "submitted", "Findings from the April payroll sample."),
        doc(706, "Client onboarding procedure", "Procedure", 3, "2026-05-18", "submitted", "What we collect before the first meeting."),
        doc(707, "Audit plan, second quarter", "Report", 2, "2026-05-31", "submitted", "Timetable, sample sizes and responsibilities."),
        doc(708, "Second quarter VAT return, Oakfield", "Tax filing", 3, "2026-07-14", "draft", "Working copy. Waiting for June invoices."),
        doc(709, "Cash flow report, Al Nakheel", "Report", 4, "2026-07-22", "submitted", "Thirteen-week cash forecast."),
    ]
    docs[4].comments.append((2, date(2026, 5, 8), "Can you attach the list of sampled employees?"))

    def statement(no, customer, when, lines, paid):
        return SimpleNamespace(no=no, customer=customer, date=date.fromisoformat(when), lines=lines, paid=paid)

    statements = [
        statement(4101, 5, "2026-04-30", [("Bookkeeping, April", 1, 180000), ("VAT return, first quarter", 1, 95000)], [("2026-05-11", 288750)]),
        statement(4102, 6, "2026-04-30", [("Payroll service, 34 employees", 34, 4500), ("Advisory hours", 6, 42000)], [("2026-05-15", 200000)]),
        statement(4103, 5, "2026-06-30", [("Bookkeeping, May and June", 2, 180000), ("Stock count support", 1, 64000)], [("2026-07-09", 150000)]),
        statement(4104, 6, "2026-06-30", [("Payroll service, 36 employees", 36, 4500), ("Cash forecast", 1, 310000)], []),
    ]
    requests = [SimpleNamespace(customer=5, date=date(2026, 7, 2), subject="Copy of the April bank reconciliation", state="Answered"),
                SimpleNamespace(customer=6, date=date(2026, 7, 5), subject="Two employees joined in June", state="Open")]
    log = [(date(2026, 7, 22), "Felix Otieno submitted “Cash flow report, Al Nakheel”"), (date(2026, 7, 14), "Aisha Karim updated “Second quarter VAT return, Oakfield”"),
           (date(2026, 6, 30), "Ruth Calloway issued statements 4103 and 4104")]
    return SimpleNamespace(users=users, docs=docs, statements=statements, requests=requests, log=log)


def create_app(fixed: bool = False):
    lab = Lab("roles", fixed, "meridian_id", seed, ICON, STRICT_CSP if fixed else LOOSE_CSP)
    app = lab.app
    css, js = lab.asset("roles.css", "meridian.css"), lab.asset("roles.js", "meridian.js")

    def me(request):
        uid = sess(request).get("uid")
        return next((u for u in lab.db.users if u.id == uid), None)

    def person(uid):
        return next(u for u in lab.db.users if u.id == uid)

    def html(title, inner, status=200, cls=""):
        return HTMLResponse(f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{e(title)} | Meridian Records</title>\n'
                            f'<meta name="description" content="Meridian Records: documents, approvals and statements for staff and customers.">\n<link rel="icon" href="/favicon.ico" type="image/svg+xml">\n<link rel="stylesheet" href="{css}">\n<script src="{js}" defer></script>\n</head>\n<body class="{cls}">\n{inner}\n</body>\n</html>', status)

    def page(request, title, body, status=200):
        u, note = me(request), sess(request).pop("note", None)
        tabs = []
        if u:
            tabs = [("/home", "Overview")]
            if u.role == "customer":
                tabs += [("/statements", "Statements"), ("/requests", "Requests")]
            else:
                tabs += [("/documents", "Documents")]
                if u.role != "member":
                    tabs += [("/approvals", "Approvals")]
                if u.role == "admin":
                    tabs += [("/admin/people", "People"), ("/admin/activity", "Activity")]
            tabs += [("/profile", "Profile")]
        here = request.url.path
        nav = "".join(f'<li><a href="{a}"{" aria-current=page" if here == a or here.startswith(a + "/") else ""}>{b}</a></li>' for a, b in tabs)
        badge = f'<div class="whoami"><strong>{e(u.name)}</strong><span>{ROLE[u.role]}</span><form method="post" action="/sign-out"><button>Sign out</button></form></div>' if u else ""
        bar = f'<nav class="ribbon" aria-label="Sections"><ul>{nav}</ul></nav>' if nav else ""
        flash = f'<p class="flash" role="status">{e(note)}</p>' if note else ""
        return html(title, f"""<header class="crest"><div class="inner"><a class="wordmark" href="/"><img src="/favicon.ico" width="38" height="38" alt=""><span>Meridian Records</span></a>{badge}</div></header>
{bar}<main class="inner">{flash}{body}</main>
<footer class="colophon"><div class="inner"><p>Meridian Accounting LLC, Dubai</p><ul><li><a href="/about/privacy">Privacy</a></li><li><a href="/about/retention">Document retention</a></li></ul></div></footer>""", status)

    def missing(request):
        return page(request, "Not found", '<h1>Record not found</h1><p>We have no record at this address. <a href="/">Return to the overview</a>.</p>', 404)

    def denied(request):
        return page(request, "No access", '<h1>You do not have access</h1><p>Your role does not include this page. Ask the practice administrator if you need it.</p><p><a href="/home">Return to the overview</a></p>', 403)

    lab.not_found = missing
    lab.crash_page = lambda request, error: page(request, "Error", "<h1>Something went wrong</h1><p>Please try again in a few minutes.</p>", 500)

    def only(request, *roles):
        """An early response when the visitor is signed out or has another role."""
        u = me(request)
        if not u:
            here = request.url.path + (f"?{request.url.query}" if request.url.query else "")
            return go("/sign-in?" + urlencode({"next": here if request.method == "GET" else "/home"}))
        return None if u.role in roles else denied(request)

    def record(text):
        lab.db.log.insert(0, (date.today(), text))

    @app.get("/")
    async def root(request: Request):
        return go("/home" if me(request) else "/sign-in")

    def signin_page(request, email="", bad=False):
        nxt = e(local_path(request.query_params.get("next"), "/home"))
        warn = '<p class="problem" role="alert">Email or password not recognised.</p>' if bad else ""
        return page(request, "Sign in", f'<section class="card thin"><h1>Sign in</h1><p>For staff and customers of Meridian Accounting.</p>{warn}<form method="post" action="/sign-in?next={nxt}"><div class="entry"><label for="email">Email address</label><input id="email" name="email" type="email" value="{e(email)}" autocomplete="username" required></div>'
                    '<div class="entry"><label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" required></div><button class="main">Sign in</button></form></section>', 401 if bad else 200)

    @app.get("/sign-in")
    async def signin(request: Request):
        return signin_page(request)

    @app.post("/sign-in")
    async def signin_post(request: Request):
        f = await fields(request)
        u = next((u for u in lab.db.users if u.email == f.get("email", "").lower() and u.password == f.get("password")), None)
        if not u:
            return signin_page(request, f.get("email", ""), True)
        sess(request).update(uid=u.id, _rotate=True)
        return go(local_path(request.query_params.get("next"), "/home"))

    @app.post("/sign-out")
    async def signout(request: Request):
        if fixed:
            sess(request).clear()
        return go("/signed-out")

    @app.get("/signed-out")
    async def signed_out(request: Request):
        return html("Signed out", '<main class="solo"><img src="/favicon.ico" width="54" height="54" alt=""><h1>You are signed out</h1><p>Your session on this device has ended.</p><p><a href="/sign-in">Sign in again</a></p></main>')

    ABOUT = {"privacy": ("Privacy", "<p>We keep the contact details and records that we need to serve you, and we share them with nobody else unless the law requires it.</p><p>Write to records@meridian.example to see or correct your data.</p>"),
             "retention": ("Document retention", "<p>We keep accounting records for seven years after the end of the financial year. Drafts are removed after twelve months without changes.</p>"),
             "naming": ("Document naming", "<p>Start with the subject, then the customer: “First quarter VAT return, Oakfield”. Do not put dates or version numbers in the title.</p>")}

    @app.get("/about/{topic}")
    async def about(topic: str, request: Request):
        if topic not in ABOUT:
            return missing(request)
        return page(request, ABOUT[topic][0], f'<article class="card prose"><h1>{ABOUT[topic][0]}</h1>{ABOUT[topic][1]}</article>')

    def total(s):
        net = sum(q * rate for _, q, rate in s.lines)
        vat = round(net * .05)
        paid = sum(amount for _, amount in s.paid)
        return SimpleNamespace(net=net, vat=vat, gross=net + vat, paid=paid, due=net + vat - paid)

    @app.get("/home")
    async def home(request: Request):
        if stop := only(request, *STAFF, "customer"):
            return stop
        u = me(request)
        if u.role == "customer":
            mine = [s for s in lab.db.statements if s.customer == u.id]
            owed = sum(total(s).due for s in mine)
            return page(request, "Overview", f'<h1>Welcome, {e(u.name)}</h1><p class="lede"><bdi>{e(u.company)}</bdi></p><div class="trio"><section class="card"><h2>Statements</h2><p class="figure">{len(mine)}</p><a href="/statements">See your statements</a></section><section class="card"><h2>Balance due</h2><p class="figure">{money(owed)}</p><span>Across all statements</span></section>'
                        f'<section class="card"><h2>Requests</h2><p class="figure">{sum(r.customer == u.id for r in lab.db.requests)}</p><a href="/requests">Ask us something</a></section></div>')
        waiting = sum(d.status == "submitted" for d in lab.db.docs)
        own = [d for d in lab.db.docs if d.author == u.id]
        rows = "".join(f'<li><a href="/documents/{d.no}">{e(d.title)}</a> <span class="mark {d.status}">{STATUS[d.status]}</span></li>' for d in own) or "<li>You have not written a document yet.</li>"
        third = f'<a href="/approvals">Open approvals</a>' if u.role != "member" else "<span>Decided by managers</span>"
        return page(request, "Overview", f'<h1>Welcome, {e(u.name)}</h1><p class="lede">{e(u.title)}</p><div class="trio"><section class="card"><h2>All documents</h2><p class="figure">{len(lab.db.docs)}</p><a href="/documents">Browse documents</a></section><section class="card"><h2>Waiting for approval</h2><p class="figure">{waiting}</p>{third}</section>'
                    f'<section class="card"><h2>Written by you</h2><p class="figure">{len(own)}</p><a href="/documents/new">Write a document</a></section></div><h2>Your documents</h2><ul class="plainlist">{rows}</ul>')

    def doc_table(rows, caption):
        body = "".join(f'<tr><td>{d.no}</td><td><a href="/documents/{d.no}">{e(d.title)}</a></td><td>{d.kind}</td><td>{e(person(d.author).name)}</td><td>{day(d.updated)}</td><td><span class="mark {d.status}">{STATUS[d.status]}</span></td></tr>' for d in rows)
        return f'<div class="overflow"><table><caption>{caption}</caption><thead><tr><th scope="col">No.</th><th scope="col">Title</th><th scope="col">Type</th><th scope="col">Author</th><th scope="col">Updated</th><th scope="col">Status</th></tr></thead><tbody>{body}</tbody></table></div>'

    def parse(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None

    @app.get("/documents")
    async def documents(request: Request):
        if stop := only(request, *STAFF):
            return stop
        qp = request.query_params
        q, status, a, b = qp.get("q", "").strip(), qp.get("status", ""), parse(qp.get("from", "")), parse(qp.get("to", ""))
        rows = sorted(lab.db.docs, key=lambda d: d.no, reverse=True)
        if q:
            rows = [d for d in rows if q.lower() in f"{d.no} {d.title} {d.kind} {person(d.author).name}".lower()]
        if status in STATUS:
            rows = [d for d in rows if d.status == status]
        if a:
            rows = [d for d in rows if d.updated >= a]
        if b:
            rows = [d for d in rows if (d.updated <= b if fixed else d.updated < b)]
        opts = "".join(f'<option value="{k}"{" selected" if k == status else ""}>{v}</option>' for k, v in STATUS.items())
        table = doc_table(rows, f"{len(rows)} document{'' if len(rows) == 1 else 's'}") if rows else '<p class="card">No documents match. <a href="/documents">Show all documents</a></p>'
        return page(request, "Documents", f"""<div class="headline"><h1>Documents</h1><a class="action" href="/documents/new">New document</a></div>
<form class="sieve" action="/documents"><div class="entry"><label for="q">Words</label><input id="q" type="search" name="q" value="{e(q)}"></div><div class="entry"><label for="status">Status</label><select id="status" name="status"><option value="">Any</option>{opts}</select></div>
<div class="entry"><label for="from">Updated from</label><input id="from" type="date" name="from" value="{a or ""}"></div><div class="entry"><label for="to">Updated up to and including</label><input id="to" type="date" name="to" value="{b or ""}"></div><button>Show</button></form>{table}""")

    def write_page(request, v, errors, status=200):
        policy = "/about/naming" if fixed else "/about/naming-policy"
        bad = f'<p class="problem" id="title-p">{errors["title"]}</p>' if "title" in errors else ""
        bad2 = f'<p class="problem" id="text-p">{errors["text"]}</p>' if "text" in errors else ""
        opts = "".join(f'<option{" selected" if v.get("kind") == k else ""}>{k}</option>' for k in KINDS)
        return page(request, "New document", f'<section class="card prose"><h1>New document</h1><form method="post" action="/documents/new"><div class="entry"><label for="title">Title</label><input id="title" name="title" maxlength="120" value="{e(v.get("title", ""))}">{bad}<p class="aside">See the <a href="{policy}">naming rules</a>.</p></div>'
                    f'<div class="entry"><label for="kind">Type</label><select id="kind" name="kind">{opts}</select></div><div class="entry"><label for="text">Summary</label><textarea id="text" name="text" rows="6" maxlength="4000">{e(v.get("text", ""))}</textarea>{bad2}</div><button class="main">Save draft</button></form></section>', status)

    @app.get("/documents/new")
    async def write(request: Request):
        return only(request, *STAFF) or write_page(request, {}, {})

    @app.post("/documents/new")
    async def write_post(request: Request):
        if stop := only(request, *STAFF):
            return stop
        f, errors = await fields(request), {}
        if not 3 <= len(f.get("title", "")) <= 120:
            errors["title"] = "Enter a title of 3 to 120 characters."
        if not f.get("text"):
            errors["text"] = "Write a short summary."
        if errors:
            return write_page(request, f, errors, 422)
        u, no = me(request), max(d.no for d in lab.db.docs) + 1
        lab.db.docs.append(SimpleNamespace(no=no, title=f["title"], kind=f.get("kind") if f.get("kind") in KINDS else KINDS[0], author=u.id, updated=date.today(), status="draft", text=f["text"][:4000], decided=None, reason="", comments=[]))
        record(f"{u.name} created “{f['title']}”")
        sess(request)["note"] = "Draft saved."
        return go(f"/documents/{no}")

    def find_doc(no):
        return next((d for d in lab.db.docs if str(d.no) == no), None)

    def doc_page(request, d, problem="", status=200):
        u = me(request)
        facts = f'<dt>Type</dt><dd>{d.kind}</dd><dt>Written by</dt><dd>{e(person(d.author).name)}</dd><dt>Updated</dt><dd>{day(d.updated)}</dd>'
        if d.decided:
            facts += f'<dt>{STATUS[d.status]} by</dt><dd>{e(person(d.decided if fixed else d.author).name)}</dd>'
        if d.reason:
            facts += f"<dt>Reason</dt><dd>{e(d.reason)}</dd>"
        action = ""
        if d.author == u.id and d.status in ("draft", "returned"):
            action = f'<section class="card"><h2>Ready?</h2><p>A manager will read the document and decide.</p><form method="post" action="/documents/{d.no}/submit"><button class="main">Submit for approval</button></form></section>'
        elif d.status == "submitted" and u.role in ("manager", "admin"):
            if fixed and d.author == u.id:
                action = '<section class="card"><h2>Decision</h2><p>You wrote this document, so another manager or the administrator must decide.</p></section>'
            else:
                bad = f'<p class="problem" role="alert">{problem}</p>' if problem else ""
                action = f'<section class="card"><h2>Decision</h2><form method="post" action="/documents/{d.no}/decide"><button class="main" name="verdict" value="approved">Approve</button><div class="entry gap"><label for="reason">Reason for returning (required to return)</label><textarea id="reason" name="reason" rows="3" maxlength="500"></textarea>{bad}</div><button name="verdict" value="returned">Return to author</button></form></section>'
        talk = "".join(f'<li><p class="aside">{e(person(who).name)}, {day(when)}</p><div>{e(text) if fixed else text}</div></li>' for who, when, text in d.comments) or "<li>No comments yet.</li>"
        return page(request, d.title, f"""<p><a href="/documents">All documents</a></p><div class="headline"><h1>{e(d.title)}</h1><span class="mark {d.status}">{STATUS[d.status]}</span></div>
<div class="duo"><section class="card"><dl>{facts}</dl><h2>Summary</h2><p class="pre">{e(d.text)}</p></section>{action}</div>
<section><h2>Comments</h2><ul class="talk">{talk}</ul><form method="post" action="/documents/{d.no}/comments" class="card prose"><div class="entry"><label for="comment">Add a comment</label><textarea id="comment" name="comment" rows="3" maxlength="1000" required></textarea></div><button>Post comment</button></form></section>""", status)

    @app.get("/documents/{no}")
    async def document(no: str, request: Request):
        if stop := only(request, *STAFF):
            return stop
        d = find_doc(no)
        return doc_page(request, d) if d else missing(request)

    @app.post("/documents/{no}/submit")
    async def submit(no: str, request: Request):
        if stop := only(request, *STAFF):
            return stop
        d, u = find_doc(no), me(request)
        if not d:
            return missing(request)
        if d.author != u.id or d.status not in ("draft", "returned"):
            return denied(request)
        d.status, d.updated, d.decided, d.reason = "submitted", date.today(), None, ""
        record(f"{u.name} submitted “{d.title}”")
        sess(request)["note"] = "The document is waiting for approval."
        return go(f"/documents/{no}")

    @app.post("/documents/{no}/decide")
    async def decide(no: str, request: Request):
        if stop := only(request, "manager", "admin"):
            return stop
        d, u, f = find_doc(no), me(request), await fields(request)
        if not d:
            return missing(request)
        if d.status != "submitted" or f.get("verdict") not in ("approved", "returned") or (fixed and d.author == u.id):
            return denied(request)
        if fixed and f["verdict"] == "returned" and not f.get("reason"):
            return doc_page(request, d, "Write a reason so that the author knows what to change.", 422)
        d.status, d.decided, d.updated = f["verdict"], u.id, date.today()
        d.reason = f.get("reason", "") if f["verdict"] == "returned" else ""
        record(f"{u.name} {f['verdict']} “{d.title}”")
        sess(request)["note"] = f"The document was {f['verdict']}."
        return go(f"/documents/{no}")

    @app.post("/documents/{no}/comments")
    async def comment(no: str, request: Request):
        if stop := only(request, *STAFF):
            return stop
        d, text = find_doc(no), (await fields(request)).get("comment", "")[:1000]
        if not d:
            return missing(request)
        if text:
            d.comments.append((me(request).id, date.today(), text))
            sess(request)["note"] = "Comment posted."
        return go(f"/documents/{no}")

    @app.get("/approvals")
    async def approvals(request: Request):
        if stop := only(request, "manager", "admin"):
            return stop
        rows = [d for d in lab.db.docs if d.status == "submitted"]
        table = doc_table(rows, f"{len(rows)} waiting") if rows else '<p class="card">Nothing is waiting for a decision.</p>'
        return page(request, "Approvals", f'<h1>Approvals</h1><p>Open a document to approve it or return it with a reason. Nobody may approve a document they wrote themselves.</p>{table}')

    @app.get("/admin/people")
    async def people(request: Request):
        if stop := only(request, *(("admin",) if fixed else STAFF)):
            return stop

        def row(u):
            if u.role in ("manager", "member"):
                opts = "".join(f'<option value="{r}"{" selected" if r == u.role else ""}>{ROLE[r]}</option>' for r in ("manager", "member"))
                cell = f'<form method="post" action="/admin/people/{u.id}" class="inlineform"><select name="role" aria-label="Role of {e(u.name)}">{opts}</select><button>Save</button></form>'
            else:
                cell = ROLE[u.role]
            return f'<tr><td>{e(u.name)}</td><td>{e(u.email)}</td><td>{e(u.phone)}</td><td><bdi>{e(u.company or "Meridian")}</bdi></td><td>{cell}</td></tr>'
        return page(request, "People", f'<h1>People</h1><div class="overflow"><table><caption>{len(lab.db.users)} accounts</caption><thead><tr><th scope="col">Name</th><th scope="col">Email</th><th scope="col">Phone</th><th scope="col">Company</th><th scope="col">Role</th></tr></thead><tbody>{"".join(row(u) for u in lab.db.users)}</tbody></table></div>')

    @app.post("/admin/people/{uid}")
    async def set_role(uid: str, request: Request):
        if stop := only(request, "admin"):
            return stop
        u, role = next((u for u in lab.db.users if str(u.id) == uid), None), (await fields(request)).get("role")
        if not u or u.role not in ("manager", "member") or role not in ("manager", "member"):
            return missing(request)
        u.role = role
        record(f"{me(request).name} made {u.name} a {ROLE[role].lower()}")
        sess(request)["note"] = f"{u.name} is now a {ROLE[role].lower()}."
        return go("/admin/people")

    @app.get("/admin/activity")
    async def activity(request: Request):
        if stop := only(request, "admin"):
            return stop
        rows = "".join(f"<tr><td>{day(d)}</td><td>{e(t)}</td></tr>" for d, t in lab.db.log)
        return page(request, "Activity", f'<h1>Activity</h1><div class="overflow"><table><caption>Latest first</caption><thead><tr><th scope="col">Date</th><th scope="col">What happened</th></tr></thead><tbody>{rows}</tbody></table></div>')

    @app.get("/statements")
    async def statements(request: Request):
        if stop := only(request, "customer"):
            return stop
        u = me(request)
        rows = "".join(f'<tr><td><a href="/statements/{s.no}">Statement {s.no}</a></td><td>{day(s.date)}</td><td class="num">{money(total(s).gross)}</td><td class="num">{money(total(s).paid)}</td></tr>' for s in sorted(lab.db.statements, key=lambda s: s.no, reverse=True) if s.customer == u.id)
        return page(request, "Statements", f'<h1>Statements</h1><div class="overflow"><table><caption>Amounts include 5% VAT</caption><thead><tr><th scope="col">Number</th><th scope="col">Date</th><th scope="col" class="num">Amount</th><th scope="col" class="num">Paid</th></tr></thead><tbody>{rows}</tbody></table></div>')

    def statement_body(s):
        t = total(s)
        lines = "".join(f'<tr><td>{e(name)}</td><td class="num">{q}</td><td class="num">{money(rate)}</td><td class="num">{money(q * rate)}</td></tr>' for name, q, rate in s.lines)
        paid = "".join(f"<div><dt>Payment received, {day(date.fromisoformat(d))}</dt><dd>-{money(x)}</dd></div>" for d, x in s.paid) or "<div><dt>Payments received</dt><dd>None</dd></div>"
        return f'<div class="overflow"><table><thead><tr><th scope="col">Service</th><th scope="col" class="num">Quantity</th><th scope="col" class="num">Rate</th><th scope="col" class="num">Amount</th></tr></thead><tbody>{lines}</tbody></table></div><dl class="reckon"><div><dt>Subtotal</dt><dd>{money(t.net)}</dd></div><div><dt>VAT 5%</dt><dd>{money(t.vat)}</dd></div>{paid}<div class="last"><dt>Balance due</dt><dd>{money(t.due if fixed else t.gross)}</dd></div></dl>'

    def find_statement(no, u, strict):
        return next((s for s in lab.db.statements if str(s.no) == no and (not strict or s.customer == u.id)), None)

    @app.get("/statements/{no}")
    async def statement(no: str, request: Request):
        if stop := only(request, "customer"):
            return stop
        s = find_statement(no, me(request), fixed)
        if not s:
            return missing(request)
        who = person(s.customer)
        return page(request, f"Statement {no}", f'<p><a href="/statements">All statements</a></p><div class="headline"><h1>Statement {no}</h1><a class="action" href="/statements/{no}/print">Printable version</a></div><section class="card"><p><strong><bdi>{e(who.company)}</bdi></strong><br>{e(who.name)}<br>{e(who.email)}</p><p>Issued {day(s.date)}</p>{statement_body(s)}</section>')

    @app.get("/statements/{no}/print")
    async def statement_print(no: str, request: Request):
        if stop := only(request, "customer"):
            return stop
        s = find_statement(no, me(request), True)
        if not s:
            return missing(request)
        who = person(s.customer)
        company = who.company if fixed else who.company.encode("utf-8").decode("cp1252", "replace")
        return html(f"Statement {no}", f'<main class="sheet"><header><div><h1>Statement {no}</h1><p>Issued {day(s.date)}</p></div><img src="/favicon.ico" width="54" height="54" alt=""></header><p>Meridian Accounting LLC<br>Dubai</p><p>To: <strong><bdi>{e(company)}</bdi></strong><br>{e(who.name)}</p>{statement_body(s)}<p class="noprint"><button type="button" data-print>Print</button> <a href="/statements/{no}">Back to the statement</a></p></main>')

    @app.get("/requests")
    async def requests(request: Request):
        return only(request, "customer") or requests_page(request)

    def requests_page(request, problem="", status=200):
        u = me(request)
        rows = "".join(f'<tr><td>{day(r.date)}</td><td>{e(r.subject)}</td><td>{r.state}</td></tr>' for r in reversed(lab.db.requests) if r.customer == u.id)
        table = f'<div class="overflow"><table><caption>Your requests</caption><thead><tr><th scope="col">Date</th><th scope="col">Subject</th><th scope="col">State</th></tr></thead><tbody>{rows}</tbody></table></div>' if rows else "<p>No requests yet.</p>"
        bad = f'<p class="problem" role="alert">{problem}</p>' if problem else ""
        return page(request, "Requests", f'<h1>Requests</h1>{table}<form method="post" action="/requests" class="card prose"><div class="entry"><label for="subject">What do you need?</label><input id="subject" name="subject" maxlength="200">{bad}</div><button class="main">Send request</button></form>', status)

    @app.post("/requests")
    async def requests_post(request: Request):
        if stop := only(request, "customer"):
            return stop
        text = (await fields(request)).get("subject", "")[:200]
        if len(text) < 5:
            return requests_page(request, "Write at least 5 characters.", 422)
        lab.db.requests.append(SimpleNamespace(customer=me(request).id, date=date.today(), subject=text, state="Open"))
        sess(request)["note"] = "We have your request and will answer within two working days."
        return go("/requests")

    def profile_page(request, v, errors, status=200):
        u = me(request)

        def entry(key, label, kind, auto):
            bad = f'<p class="problem" id="{key}-p">{errors[key]}</p>' if key in errors else ""
            return f'<div class="entry"><label for="{key}">{label}</label><input id="{key}" name="{key}" type="{kind}" value="{e(v.get(key, ""))}" autocomplete="{auto}"{f" aria-describedby={key}-p" if bad else ""}>{bad}</div>'
        company = f"<dt>Company</dt><dd><bdi>{e(u.company)}</bdi></dd>" if u.company else ""
        return page(request, "Profile", f'<h1>Profile</h1><div class="duo"><section class="card"><h2>Contact details</h2><form method="post" action="/profile">{entry("name", "Full name", "text", "name")}{entry("phone", "Phone", "tel", "tel")}{entry("title", "Job title", "text", "organization-title")}<button class="main">Save profile</button></form></section>'
                    f'<section class="card"><h2>Account</h2><dl><dt>Email</dt><dd>{e(u.email)}</dd><dt>Role</dt><dd>{ROLE[u.role]}</dd>{company}</dl></section></div>', status)

    @app.get("/profile")
    async def profile(request: Request):
        return only(request, *STAFF, "customer") or profile_page(request, vars(me(request)), {})

    @app.post("/profile")
    async def profile_post(request: Request):
        if stop := only(request, *STAFF, "customer"):
            return stop
        u, f, errors = me(request), await fields(request), {}
        if not f.get("name"):
            errors["name"] = "Enter your full name."
        phone = f.get("phone", "")
        if fixed:
            if phone and not re.fullmatch(r"\+?[\d\s()-]{7,20}", phone):
                errors["phone"] = "Enter a phone number, for example +971 4 555 0103."
        elif phone and not re.fullmatch(r"\d{10}", phone):
            errors["phone"] = "Enter your full name."
        if errors:
            return profile_page(request, f, errors, 422)
        u.name, u.phone, u.title = f["name"], phone, f.get("title", "")
        sess(request)["note"] = "Profile saved."
        return go("/profile")

    app.state.lab = lab
    return app
