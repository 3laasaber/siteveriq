"""Fernhill Jobs: a regional recruitment board for candidates and employers."""

import re
from datetime import date, timedelta
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse

from labs.kit import LOOSE_CSP, Lab, e, fields, go, local_path, sess, valid_email

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#0b5a4a"/><path d="M8 13h16v11H8zM13 13v-3h6v3" fill="none" stroke="#fff" stroke-width="2.5"/></svg>'
CATEGORIES = ("Healthcare", "Hospitality", "Engineering", "Office", "Logistics", "Education")
TOWNS = ("Fernhill", "Marlbeck", "Overton Quay", "Thornley")
TYPES = ("Full time", "Part time", "Temporary")
STAGES = ("Received", "In review", "Interview", "Offer", "Not selected")
STARTS = ("Straight away", "Within a month", "Within three months")
COMPANIES = {
    "brindle": ("Brindle and Moss Bakery", "Fernhill", "A family bakery with four shops and one very large oven. We bake through the night and are proud of our apprentices."),
    "kestrel": ("Kestrel Dental Group", "Marlbeck", "Five practices that share one training programme and one set of values: calm rooms, clear prices, no rushing."),
    "ferrow": ("Ferrow Engineering", "Overton Quay", "Pumps, valves and the people who look after them. We design, build and repair for water companies in the region."),
    "tamsin": ("Tamsin Court Care Home", "Thornley", "Home to 48 residents. Small teams, fixed rotas and paid training from the first week."),
    "upland": ("Upland Freight", "Overton Quay", "Overnight parcels and pallets between the coast and the hills, with a fleet of thirty vehicles."),
    "larkrise": ("Larkrise Primary School", "Fernhill", "A two-form entry school beside the river with a large garden and an open kitchen."),
}
VACANCIES = [
    ("Night baker", "brindle", "Hospitality", "Fernhill", "Full time", 25500, 28000, 4, 21, "Mix, shape and bake for the morning deliveries. Five nights a week, every weekend off."),
    ("Shop supervisor", "brindle", "Hospitality", "Marlbeck", "Full time", 26000, 29500, 9, 12, "Lead a team of six, order stock and keep the queue smiling on Saturday mornings."),
    ("Accounts assistant", "brindle", "Office", "Fernhill", "Part time", 14000, 16500, 2, 26, "Match supplier invoices, prepare the weekly payment list and help with month end."),
    ("Dental nurse", "kestrel", "Healthcare", "Marlbeck", "Full time", 24500, 28500, 6, 18, "Support two dentists in a modern practice. We pay for your registration and your training days."),
    ("Practice receptionist", "kestrel", "Office", "Thornley", "Part time", 13500, 15000, 11, 9, "Welcome patients, plan the diary and answer the phone with patience."),
    ("Dental hygienist", "kestrel", "Healthcare", "Overton Quay", "Part time", 22000, 27000, 3, 30, "Three days a week with your own room and forty minutes for every patient."),
    ("Maintenance engineer", "ferrow", "Engineering", "Overton Quay", "Full time", 33000, 39000, 5, 24, "Planned and emergency repairs to pumps on customer sites. Company van and tools."),
    ("CAD technician", "ferrow", "Engineering", "Overton Quay", "Full time", 29000, 34000, 13, 6, "Turn site surveys into clear drawings for the workshop."),
    ("Workshop apprentice", "ferrow", "Engineering", "Overton Quay", "Full time", 17500, 19000, 8, 33, "Four days in the workshop and one at college. No experience needed, only curiosity."),
    ("Purchasing officer", "ferrow", "Office", "Overton Quay", "Full time", 28500, 32500, 1, 28, "Compare quotes, place orders and keep suppliers to their dates."),
    ("Care assistant", "tamsin", "Healthcare", "Thornley", "Full time", 23800, 25600, 7, 20, "Help residents with meals, washing and good conversation. Fixed rota, paid breaks."),
    ("Senior carer, nights", "tamsin", "Healthcare", "Thornley", "Full time", 27200, 29900, 10, 15, "Lead the night team of three and keep the care records up to date."),
    ("Activities coordinator", "tamsin", "Healthcare", "Thornley", "Part time", 13000, 14800, 12, 11, "Plan music, gardening and outings for residents with very different interests."),
    ("Delivery driver", "upland", "Logistics", "Overton Quay", "Full time", 25000, 28400, 2, 19, "Parcel rounds in the hill villages. Start at six, home by three."),
    ("Warehouse operative", "upland", "Logistics", "Overton Quay", "Temporary", 22500, 24000, 5, 8, "Load, scan and stack for the winter season. Twelve weeks with a chance to stay."),
    ("Transport planner", "upland", "Logistics", "Overton Quay", "Full time", 29500, 34500, 14, 23, "Plan thirty vehicles a night and find another way when the pass is closed."),
    ("Teaching assistant", "larkrise", "Education", "Fernhill", "Part time", 13800, 15900, 6, 14, "Work with small reading groups in years one and two. Term time only."),
    ("School cook", "larkrise", "Hospitality", "Fernhill", "Part time", 14200, 16000, 3, 17, "Cook for 180 children with vegetables from our own garden."),
    ("Staff nurse", "tamsin", "Healthcare", "Thornley", "Full time", 31000, 35500, 40, -5, "Lead clinical care on the ground floor."),
    ("Orthodontic nurse", "kestrel", "Healthcare", "Marlbeck", "Full time", 26000, 29000, 45, -9, "Support the orthodontist two days a week and train new nurses."),
    ("Forklift driver", "upland", "Logistics", "Overton Quay", "Temporary", 23000, 24500, 38, -3, "Move pallets in and out of the cold store."),
    ("Class teacher, year four", "larkrise", "Education", "Fernhill", "Full time", 32000, 41000, 50, -12, "Teach a class of 26 with a full-time assistant."),
]
ADVICE = {
    "writing-a-cover-letter": ("Writing a cover letter", "Keep it to half a page. Say why this job, why this employer and what you can start doing in the first month. Name one thing you have done that shows it. Read it aloud before you send it: the places where you stumble are the places to cut."),
    "preparing-for-an-interview": ("Preparing for an interview", "Read the vacancy again the evening before and write down one example for every point in it. Prepare two questions of your own. Plan the journey with twenty minutes to spare, and bring the name of the person you are meeting."),
    "changing-career": ("Changing career", "Start with the parts of your work that you would miss. Many skills travel well: planning, calming people down, finishing things. Ask an employer for a trial day before you pay for a course."),
}


def seed():
    today = date.today()
    ago = lambda n: today - timedelta(n)  # noqa: E731
    jobs = [{"id": 100 + i, "title": t, "company": c, "category": k, "town": w, "type": y, "low": lo, "high": hi, "posted": ago(p), "closes": today + timedelta(x), "text": d}
            for i, (t, c, k, w, y, lo, hi, p, x, d) in enumerate(VACANCIES, 1)]

    def sent(id, job, user, name, email, phone, town, years, letter, days, stage="Received", more=()):
        log = [{"on": ago(days), "text": "Application received", "internal": False}] + [{"on": ago(d), "text": t, "internal": i} for d, t, i in more]
        return {"id": id, "job": job, "user": user, "name": name, "email": email, "phone": phone, "town": town, "years": years, "start": "Within a month", "letter": letter, "sent": ago(days), "stage": stage, "log": log}

    lena, tariq = ("lena", "Lena Brandt", "lena@fernhill.example"), ("tariq", "Tariq Haddad", "tariq@fernhill.example")
    apps = [
        sent(501, 104, *lena, "0555 014 220", "Marlbeck", 4, "I have worked as a dental nurse for four years in a busy practice and would like to move to a team with room for training.\n\nI hold a radiography certificate and enjoy calming nervous patients.", 5, "Interview",
             [(4, "Moved to In review", False), (3, "Asks for more than we budgeted. Keep as second choice behind J. Pike.", True), (2, "Moved to Interview", False)]),
        sent(502, 107, *lena, "0555 014 220", "Marlbeck", 1, "Before I became a nurse I mended bicycles for three summers, and I would like to find out how far that takes me with pumps and valves.", 4),
        sent(503, 101, *tariq, "0555 014 387", "Fernhill", 6, "I have baked bread at night for six years, most of it sourdough and rye. I know what a good oven day looks like and what to do on a bad one.", 3, "In review",
             [(2, "Moved to In review", False), (2, "Good reference from his last bakery. Call on Monday.", True)]),
        sent(504, 104, None, "Joanna Pike", "joanna.pike@post.example", "0555 014 561", "Overton Quay", 7, "Seven years beside the chair, the last two as a lead nurse. I am looking for a permanent post closer to home.", 5, "Interview", [(3, "Moved to Interview", False)]),
        sent(505, 104, None, "Emeka Sund", "emeka@sund.example", "0555 014 702", "Marlbeck", 2, "I finished my training last year and have been working as a holiday replacement in three practices since then.", 2),
        sent(506, 105, None, "Philippa Grew", "philippa@grew.example", "0555 014 815", "Thornley", 9, "I ran the front desk of a veterinary surgery for nine years. Patients who speak will be a pleasant change.", 6),
        sent(507, 101, None, "Matteo Lind", "matteo@lind.example", "0555 014 933", "Thornley", 3, "I bake at home every day and professionally on Saturdays. I would like to turn that ratio around.", 2),
        sent(508, 102, None, "Ada Fenwick", "ada.fenwick@post.example", "0555 014 048", "Marlbeck", 5, "I have supervised a garden centre cafe for five years, with a team of eight and very long Saturday queues.", 7, "Not selected", [(4, "Moved to Not selected", False)]),
    ]
    return {"users": {"lena": {"name": "Lena Brandt", "email": "lena@fernhill.example", "password": "Willow-2026!", "role": "candidate", "phone": "", "town": "", "headline": "Dental nurse", "saved": [106]},
                      "tariq": {"name": "Tariq Haddad", "email": "tariq@fernhill.example", "password": "Alder-2026!", "role": "candidate", "phone": "0555 014 387", "town": "Fernhill", "headline": "Baker", "saved": []},
                      "odile": {"name": "Odile Moss", "email": "odile@brindle-moss.example", "password": "Rye-Crust-2026!", "role": "employer", "company": "brindle"},
                      "grant": {"name": "Grant Achterberg", "email": "grant@kestrel-dental.example", "password": "Enamel-2026!", "role": "employer", "company": "kestrel"}},
            "jobs": jobs, "apps": apps, "next_app": 509}


def day(d):
    return f"{d.day} {d:%B %Y}"


def pay(job):
    return f"€{job['low']:,} to €{job['high']:,} a year"


def number(text):
    return int(text) if re.fullmatch(r"\d{1,7}", text or "", re.A) else None


def a_date(text):
    try:
        return date.fromisoformat(text or "")
    except ValueError:
        return None


def box(name, label, value="", err=None, kind="text", tip="", more="", required=True, options=None):
    ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-bad" if err else "") if x)
    extra = (f' aria-describedby="{ids}"' if ids else "") + (' aria-invalid="true"' if err else "") + (" required" if required else "") + (" " + more if more else "")
    if options is not None:
        ctl = f'<select id="{name}" name="{name}"{extra}>' + "".join(f'<option value="{e(k)}"{" selected" if str(k) == str(value) else ""}>{e(t)}</option>' for k, t in options) + "</select>"
    elif kind == "area":
        ctl = f'<textarea id="{name}" name="{name}" rows="8"{extra}>{e(value)}</textarea>'
    else:
        ctl = f'<input id="{name}" name="{name}" type="{kind}" value="{e(value)}"{extra}>'
    note = " (optional)" if required is False else ""
    return f'<div class="box"><label for="{name}">{label}{note}</label>' + (f'<div class="tip" id="{name}-tip">{tip}</div>' if tip else "") + ctl + (f'<div class="bad" id="{name}-bad">{e(err)}</div>' if err else "") + "</div>"


def wrong(errs):
    return '<div class="msg bad" role="alert"><b>Please check your entries.</b><ul>' + "".join(f'<li><a href="#{k}">{e(t)}</a></li>' for k, t in errs.items()) + "</ul></div>" if errs else ""


def create_app(fixed: bool = False):
    lab = Lab("jobs", fixed, "fernhill_sid", seed, ICON, LOOSE_CSP)
    app = lab.app
    css, js = lab.asset("jobs.css", "app.css"), lab.asset("jobs.js", "app.js")

    def me(request):
        return lab.db["users"].get(sess(request).get("user"))

    def page(request, title, body, status=200, script=False):
        user, path = me(request), request.url.path
        items = [("/jobs", "Vacancies"), ("/companies", "Companies"), ("/advice", "Advice")]
        if user:
            items += [("/employer", "My vacancies")] if user["role"] == "employer" else [("/applications", "My applications"), ("/saved", "Saved"), ("/profile", "Profile")]
        nav = "".join(f'<a class="item{" on" if u == path else ""}" href="{u}"{" aria-current=page" if u == path else ""}>{t}</a>' for u, t in items)
        end = '<form method="post" action="/signout"><button class="plain">Sign out</button></form>' if user else '<a class="item" href="/signin">Sign in</a>'
        said = sess(request).pop("said", None)
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} - Fernhill Jobs</title>
<meta name="description" content="{e(title)}. Fernhill Jobs lists work with local employers in Fernhill, Marlbeck, Overton Quay and Thornley.">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}">{f'<script src="{js}" defer></script>' if script else ""}</head><body>
<a class="jump" href="#content">Skip to content</a><div class="bar" role="banner"><div class="bar-in"><a class="logo" href="/">Fernhill Jobs</a><div role="navigation" aria-label="Main" class="menu">{nav}</div>{end}</div></div>
<div class="shell" id="content" role="main" tabindex="-1">{f'<div class="msg" role="status">{e(said)}</div>' if said else ""}{body}</div>
<div class="foot" role="contentinfo"><div><span>Fernhill Jobs, work close to home</span><a href="/about">About us</a><a href="/advice">Advice</a><a href="/privacy">Privacy</a></div></div></body></html>''', status, headers={"Cache-Control": "no-store"})

    def missing(request):
        return page(request, "Page not found", '<h1 class="h1">Page not found</h1><div class="panel"><p>This page does not exist, or it is no longer available.</p><p><a class="go" href="/jobs">See all vacancies</a></p></div>', 404)

    lab.not_found = missing
    lab.crash_page = lambda request, error: page(request, "Something went wrong", '<h1 class="h1">Something went wrong</h1><div class="panel"><p>Please try again in a moment.</p></div>', 500)

    def need(request, role):
        user = me(request)
        if not user:
            return go("/signin?next=" + quote(request.url.path))
        if user["role"] != role:
            return page(request, "No access", f'<h1 class="h1">No access</h1><div class="panel"><p>This part of the site is for {role}s.</p></div>', 403)

    def say(request, text):
        sess(request)["said"] = text

    def job_of(id):
        n = number(id)
        return next((j for j in lab.db["jobs"] if j["id"] == n), None)

    def is_open(j):
        return j["closes"] >= date.today()

    def open_jobs():
        return sorted((j for j in lab.db["jobs"] if is_open(j)), key=lambda j: (j["posted"], j["id"]), reverse=True)

    def heart(request, j):
        user = me(request)
        if user and user["role"] == "employer":
            return ""
        if not user:
            return f'<a class="save" href="/signin?next={quote("/jobs/" + str(j["id"]))}" aria-label="Sign in to save {e(j["title"])}">♡</a>'
        on = j["id"] in user["saved"]
        if fixed:
            return f'<button type="button" class="save{" on" if on else ""}" data-save="{j["id"]}" aria-pressed="{str(on).lower()}" aria-label="Save {e(j["title"])}">♡</button>'
        return f'<div class="save{" on" if on else ""}" data-save="{j["id"]}">♡</div>'

    def ago(j):
        n = (date.today() - j["posted"]).days
        return "Posted today" if n == 0 else f'Posted {n} day{"" if n == 1 else "s"} ago'

    def card(request, j, level="h2"):
        return f'''<div class="panel job"><div><{level} class="h3"><a href="/jobs/{j["id"]}">{e(j["title"])}</a></{level}><p><a href="/companies/{j["company"]}">{e(COMPANIES[j["company"]][0])}</a>, {j["town"]}</p>
<div class="chips"><span class="chip">{j["category"]}</span><span class="chip">{j["type"]}</span></div><p>{pay(j)}</p><p class="muted small">{ago(j)}, closes {day(j["closes"])}</p></div>{heart(request, j)}</div>'''

    LIVE = '<div id="live" class="muted" role="status"></div>'

    @app.get("/")
    def home(request: Request):
        tiles = ""
        for c in CATEGORIES:
            n = sum(j["category"] == c for j in (open_jobs() if fixed else lab.db["jobs"]))
            tiles += f'<li><a href="/jobs?{urlencode({"category": c})}"><b>{c}</b>{n} open vacanc{"y" if n == 1 else "ies"}</a></li>'
        return page(request, "Work close to home", f'''<h1 class="h1">Work close to home</h1><div class="panel"><form method="get" action="/jobs" class="search" role="search">{box("q", "Job title or keyword", required=None)}{box("town", "Town", required=None, options=[("", "All towns")] + [(t, t) for t in TOWNS])}<button class="go">Find vacancies</button></form></div>
<h2 class="h2">By field of work</h2><ul class="tiles">{tiles}</ul><h2 class="h2">Newest vacancies</h2>{LIVE}{"".join(card(request, j, "h3") for j in open_jobs()[:4])}<p><a class="go" href="/jobs">See all vacancies</a></p>''', script=True)

    @app.get("/jobs")
    def jobs(request: Request):
        q = {k: request.query_params.get(k, "").strip()[:60] for k in ("q", "category", "town", "type", "pay")}
        found = open_jobs()
        if q["q"]:
            found = [j for j in found if q["q"].lower() in f'{j["title"]} {j["text"]} {COMPANIES[j["company"]][0]}'.lower()]
        for k in ("category", "town", "type"):
            if q[k]:
                found = [j for j in found if j[k] == q[k]]
        if number(q["pay"]):
            found = [j for j in found if j["high"] >= number(q["pay"])]
        pages = max(1, -(-len(found) // 5))
        n = min(max(number(request.query_params.get("page", "1")) or 1, 1), pages)
        kept = {k: v for k, v in q.items() if v} if fixed else {}
        link = lambda to, text: f'<a href="/jobs?{e(urlencode({**kept, "page": to}))}">{text}</a>'  # noqa: E731
        pager = f'<div class="pages" role="navigation" aria-label="Pages">{link(n - 1, "Previous") if n > 1 else ""}<span>Page {n} of {pages}</span>{link(n + 1, "Next") if n < pages else ""}</div>' if pages > 1 else ""
        pick = lambda k, label, every, opts: box(k, label, q[k], required=None, options=[("", every)] + [(o, o) for o in opts])  # noqa: E731
        return page(request, "Vacancies", f'''<h1 class="h1">Vacancies</h1><div class="panel"><form method="get" class="search" role="search">{box("q", "Job title or keyword", q["q"], required=None)}{pick("category", "Field", "All fields", CATEGORIES)}{pick("town", "Town", "All towns", TOWNS)}{pick("type", "Hours", "All hours", TYPES)}
{box("pay", "Pays at least", q["pay"], required=None, options=[("", "Any salary"), (20000, "€20,000 a year"), (25000, "€25,000 a year"), (30000, "€30,000 a year")])}<button class="go">Search</button></form></div>
<p role="status">{len(found)} vacanc{"y" if len(found) == 1 else "ies"} found</p>{LIVE}{"".join(card(request, j) for j in found[(n - 1) * 5:n * 5]) or '<div class="panel"><p>No vacancy matches your search. <a href="/jobs">Clear the search</a></p></div>'}{pager}''', script=True)

    def standing(request, j):
        """The candidate's running application for this vacancy."""
        return next((a for a in reversed(lab.db["apps"]) if a["job"] == j["id"] and a["user"] and a["user"] == sess(request).get("user") and a["stage"] != "Withdrawn"), None)

    @app.get("/jobs/{id}")
    def job(id: str, request: Request):
        j = job_of(id)
        if not j:
            return missing(request)
        user, had = me(request), standing(request, j)
        if not is_open(j):
            act = f'<div class="msg bad">This vacancy closed on {day(j["closes"])}.</div>'
        elif user and user["role"] == "employer":
            act = '<p class="muted">You are signed in as an employer. Only candidates can apply.</p>'
        elif had and fixed:
            act = f'<div class="msg">You applied for this vacancy on {day(had["sent"])}. <a href="/applications/{had["id"]}">See your application</a></div>'
        else:
            act = f'<p><a class="go" href="/jobs/{j["id"]}/apply">Apply for this job</a></p>'
        name, _, about = COMPANIES[j["company"]]
        return page(request, f'{j["title"]} at {name}', f'''<p><a href="/jobs">All vacancies</a></p><div class="job"><h1 class="h1">{e(j["title"])}</h1>{heart(request, j) if is_open(j) else ""}</div>{LIVE}
<div class="cols"><div class="panel"><p>{e(j["text"])}</p><h2 class="h2">What we offer</h2><p>{pay(j)}, paid monthly. Holidays and pension as required by law, and a contract from the first day.</p>{act}</div>
<div class="panel"><h2 class="h3">Key facts</h2><dl class="pair"><dt>Town</dt><dd>{j["town"]}</dd><dt>Hours</dt><dd>{j["type"]}</dd><dt>Field</dt><dd>{j["category"]}</dd><dt>{"Closes" if is_open(j) else "Closed"}</dt><dd>{day(j["closes"])}</dd></dl><h2 class="h2">{e(name)}</h2><p>{e(about)}</p><p><a href="/companies/{j["company"]}">More about this employer</a></p></div></div>''', script=True)

    @app.post("/jobs/{id}/save")
    async def save(id: str, request: Request):
        j, user = job_of(id), me(request)
        if not user or user["role"] != "candidate":
            return JSONResponse({"error": "Sign in as a candidate."}, 403)
        if not j:
            return JSONResponse({"error": "Unknown vacancy."}, 404)
        (user["saved"].remove if j["id"] in user["saved"] else user["saved"].append)(j["id"])
        return JSONResponse({"saved": j["id"] in user["saved"]})

    def stepper(n):
        return '<ol class="stepper" aria-label="Application steps">' + "".join(f'<li{" class=now aria-current=step" if i == n else ""}>{i}. {t}</li>' for i, t in enumerate(("Contact details", "Experience", "Check and send"), 1)) + "</ol>"

    def gate(request, id):
        """The vacancy and the running draft, or a response that ends the application."""
        j = job_of(id)
        if not j:
            return None, None, missing(request)
        stop = need(request, "candidate")
        if stop:
            return None, None, stop
        if not is_open(j):
            say(request, "This vacancy is closed.")
            return None, None, go(f"/jobs/{id}")
        if fixed and standing(request, j):
            say(request, "You have already applied for this vacancy.")
            return None, None, go(f"/jobs/{id}")
        return j, sess(request).setdefault("drafts", {}).setdefault(j["id"], {}), None

    def first(request, j, v, errs=None):
        errs = errs or {}
        return page(request, f'Apply: {j["title"]}', f'''<h1 class="h1">Apply: {e(j["title"])}</h1>{stepper(1)}{wrong(errs)}<form method="post" action="/jobs/{j["id"]}/apply" class="panel">{box("name", "Full name", v.get("name", ""), errs.get("name"), more='autocomplete="name" maxlength="80"')}
{box("email", "Email address", v.get("email", ""), errs.get("email"), "email", more='autocomplete="email" maxlength="120"')}{box("phone", "Phone number", v.get("phone", ""), errs.get("phone"), "tel", more='autocomplete="tel" maxlength="24"')}
{box("town", "Where do you live?", v.get("town", ""), errs.get("town"), more='autocomplete="address-level2" maxlength="60"')}<button class="go">Next</button> <a class="go light" href="/jobs/{j["id"]}">Cancel</a></form>''')

    @app.get("/jobs/{id}/apply")
    def apply(id: str, request: Request):
        j, draft, stop = gate(request, id)
        if stop:
            return stop
        return first(request, j, draft if fixed and "name" in draft else me(request))

    def contact_errors(v):
        errs = {}
        if not 2 <= len(v.get("name", "")) <= 80:
            errs["name"] = "Enter your full name."
        if not valid_email(v.get("email", "")):
            errs["email"] = "Enter an email address such as name@post.example."
        if not re.fullmatch(r"\+?[\d ()-]{7,24}", v.get("phone", ""), re.A):
            errs["phone"] = "Enter a phone number of at least 7 digits."
        if not 2 <= len(v.get("town", "")) <= 60:
            errs["town"] = "Enter the place where you live."
        return errs

    @app.post("/jobs/{id}/apply")
    async def applied_contact(id: str, request: Request):
        j, draft, stop = gate(request, id)
        if stop:
            return stop
        v = await fields(request)
        errs = contact_errors(v)
        if errs:
            return first(request, j, v, errs)
        draft.update({k: v[k] for k in ("name", "email", "phone", "town")})
        return go(f"/jobs/{id}/apply/experience")

    def second(request, j, v, errs=None):
        errs = errs or {}
        return page(request, f'Apply: {j["title"]}, experience', f'''<h1 class="h1">Apply: {e(j["title"])}</h1>{stepper(2)}{wrong(errs)}<form method="post" action="/jobs/{j["id"]}/apply/experience" class="panel">{box("years", "Years of experience in this kind of work", v.get("years", ""), errs.get("years"), "number", more='min="0" max="60"')}
{box("start", "When can you start?", v.get("start", ""), errs.get("start"), options=[("", "Choose")] + [(s, s) for s in STARTS])}{box("letter", "Cover letter", v.get("letter", ""), errs.get("letter"), "area", "50 to 3,000 characters.", 'maxlength="3000"')}
<button class="go">Next</button> <a class="go light" href="/jobs/{j["id"]}/apply">Back</a></form>''')

    @app.get("/jobs/{id}/apply/experience")
    def experience(id: str, request: Request):
        j, draft, stop = gate(request, id)
        if stop:
            return stop
        return second(request, j, draft) if "name" in draft else go(f"/jobs/{id}/apply")

    @app.post("/jobs/{id}/apply/experience")
    async def applied_experience(id: str, request: Request):
        j, draft, stop = gate(request, id)
        if stop:
            return stop
        if "name" not in draft:
            return go(f"/jobs/{id}/apply")
        v, errs = await fields(request), {}
        if number(v.get("years")) is None or int(v["years"]) > 60:
            errs["years"] = "Enter a whole number from 0 to 60."
        if v.get("start") not in STARTS:
            errs["start"] = "Choose when you can start."
        if not 50 <= len(v.get("letter", "")) <= 3000:
            errs["letter"] = "Write a cover letter of 50 to 3,000 characters."
        if errs:
            return second(request, j, v, errs)
        draft.update(years=int(v["years"]), start=v["start"], letter=v["letter"])
        return go(f"/jobs/{id}/apply/check")

    def facts(a):
        return f'<dl class="pair"><dt>Name</dt><dd>{e(a["name"])}</dd><dt>Email</dt><dd>{e(a["email"])}</dd><dt>Phone</dt><dd>{e(a["phone"])}</dd><dt>Lives in</dt><dd>{e(a["town"])}</dd><dt>Experience</dt><dd>{a["years"]} year{"" if a["years"] == 1 else "s"}</dd><dt>Can start</dt><dd>{e(a["start"])}</dd></dl>'

    def lines(text, raw=False):
        return '<div class="letter">' + (text if raw else e(text)).replace("\r", "").replace("\n", "<br>") + "</div>"

    def third(request, j, draft, err=None):
        return page(request, f'Apply: {j["title"]}, check', f'''<h1 class="h1">Apply: {e(j["title"])}</h1>{stepper(3)}{wrong({"agree": err} if err else {})}<div class="panel"><h2 class="h3">Your details</h2>{facts(draft)}<p><a href="/jobs/{j["id"]}/apply">Change contact details</a></p></div>
<div class="panel"><h2 class="h3">Cover letter</h2>{lines(draft["letter"])}<p><a href="/jobs/{j["id"]}/apply/experience">Change experience and cover letter</a></p></div><form method="post" action="/jobs/{j["id"]}/apply/check" class="panel">
<div class="tick"><input type="checkbox" id="agree" name="agree" value="yes" required{' aria-invalid="true"' if err else ""}><label for="agree">{e(COMPANIES[j["company"]][0])} may read these details to decide about my application.</label></div>
<button class="go">Send application</button> <a class="go light" href="/jobs/{j["id"]}/apply/experience">Back</a></form>''')

    @app.get("/jobs/{id}/apply/check")
    def check(id: str, request: Request):
        j, draft, stop = gate(request, id)
        if stop:
            return stop
        return third(request, j, draft) if "letter" in draft else go(f"/jobs/{id}/apply/experience")

    @app.post("/jobs/{id}/apply/check")
    async def send(id: str, request: Request):
        j, draft, stop = gate(request, id)
        if stop:
            return stop
        if "letter" not in draft:
            return go(f"/jobs/{id}/apply/experience")
        if (await fields(request)).get("agree") != "yes":
            return third(request, j, draft, "Please give your permission before you send the application.")
        n = lab.db["next_app"]
        lab.db["next_app"] += 1
        lab.db["apps"].append({"id": n, "job": j["id"], "user": sess(request)["user"], **draft, "sent": date.today(), "stage": "Received", "log": [{"on": date.today(), "text": "Application received", "internal": False}]})
        sess(request)["drafts"].pop(j["id"])
        say(request, f'Your application to {COMPANIES[j["company"]][0]} was sent.')
        return go(f"/applications/{n}")

    def tone(stage):
        return {"Offer": " green", "Interview": " green", "Not selected": " red", "Withdrawn": " red"}.get(stage, "")

    @app.get("/applications")
    def applications(request: Request):
        stop = need(request, "candidate")
        if stop:
            return stop
        mine = [a for a in reversed(lab.db["apps"]) if a["user"] == sess(request)["user"]]
        body = "".join(f'''<div class="panel"><h2 class="h3"><a href="/applications/{a["id"]}">{e(job_of(str(a["job"]))["title"])}</a></h2><p>{e(COMPANIES[job_of(str(a["job"]))["company"]][0])}</p><div class="chips"><span class="chip{tone(a["stage"])}">{a["stage"]}</span></div><p class="muted small">Sent {day(a["sent"])}</p></div>''' for a in mine)
        return page(request, "My applications", f'<h1 class="h1">My applications</h1>{body or "<div class=panel><p>You have not applied for a job yet.</p></div>"}<p><a class="go" href="/jobs">Find vacancies</a></p>')

    def own_app(request, id):
        return next((a for a in lab.db["apps"] if a["id"] == number(id) and a["user"] and a["user"] == sess(request).get("user")), None)

    def running(a):
        return a["stage"] in ("Received", "In review", "Interview", "Offer")

    @app.get("/applications/{id}")
    def application(id: str, request: Request):
        stop = need(request, "candidate")
        a = None if stop else own_app(request, id)
        if stop or not a:
            return stop or missing(request)
        j = job_of(str(a["job"]))
        log = "".join(f'<li><b>{day(x["on"])}</b><br>{e(x["text"])}</li>' for x in a["log"] if not fixed or not x["internal"])
        quit = f'<form method="post" action="/applications/{a["id"]}/withdraw"><p>Changed your mind? The employer will no longer consider a withdrawn application.</p><button class="go light">Withdraw application</button></form>' if running(a) else ""
        return page(request, f'Application: {j["title"]}', f'''<p><a href="/applications">My applications</a></p><h1 class="h1">Application: {e(j["title"])}</h1><p>{e(COMPANIES[j["company"]][0])}, <a href="/jobs/{j["id"]}">see the vacancy</a></p><div class="chips"><span class="chip{tone(a["stage"])}">{a["stage"]}</span></div>
<div class="cols"><div><div class="panel"><h2 class="h3">What you sent</h2>{facts(a)}</div><div class="panel"><h2 class="h3">Cover letter</h2>{lines(a["letter"])}</div></div><div><div class="panel"><h2 class="h3">Progress</h2><ol class="time">{log}</ol></div>{f'<div class="panel">{quit}</div>' if quit else ""}</div></div>''')

    @app.post("/applications/{id}/withdraw")
    async def withdraw(id: str, request: Request):
        stop = need(request, "candidate")
        a = None if stop else own_app(request, id)
        if stop or not a:
            return stop or missing(request)
        if running(a):
            target = a if fixed else dict(a)
            target["stage"] = "Withdrawn"
            target["log"] = [*a["log"], {"on": date.today(), "text": "You withdrew the application", "internal": False}]
            say(request, "Your application was withdrawn.")
        return go(f"/applications/{id}")

    @app.get("/saved")
    def saved(request: Request):
        stop = need(request, "candidate")
        if stop:
            return stop
        found = [j for i in reversed(me(request)["saved"]) if (j := job_of(str(i))) and is_open(j)]
        return page(request, "Saved vacancies", f'<h1 class="h1">Saved vacancies</h1>{LIVE}{"".join(card(request, j) for j in found) or "<div class=panel><p>You have no saved vacancies. Choose the heart beside a vacancy to keep it here.</p></div>"}<p><a class="go" href="/jobs">Find vacancies</a></p>', script=True)

    def profile_page(request, v, errs=None):
        errs = errs or {}
        return page(request, "Profile", f'''<h1 class="h1">Profile</h1>{wrong(errs)}<form method="post" class="panel"><p>Signed in as <b>{e(me(request)["email"])}</b>. We use these details to fill in your next application.</p>{box("name", "Full name", v.get("name", ""), errs.get("name"), more='autocomplete="name" maxlength="80"')}
{box("headline", "What you do", v.get("headline", ""), errs.get("headline"), tip="For example: baker, nurse, driver", more='maxlength="60"', required=False)}{box("phone", "Phone number", v.get("phone", ""), errs.get("phone"), "tel", more='autocomplete="tel" maxlength="24"', required=False)}
{box("town", "Where you live", v.get("town", ""), errs.get("town"), more='autocomplete="address-level2" maxlength="60"', required=False)}<button class="go">Save profile</button></form>''')

    @app.get("/profile")
    def profile(request: Request):
        return need(request, "candidate") or profile_page(request, me(request))

    @app.post("/profile")
    async def profile_saved(request: Request):
        stop = need(request, "candidate")
        if stop:
            return stop
        v, errs = await fields(request), {}
        if not 2 <= len(v.get("name", "")) <= 80:
            errs["name"] = "Enter your full name."
        if v.get("phone") and not re.fullmatch(r"\+?[\d ()-]{7,24}", v["phone"], re.A):
            errs["phone"] = "Enter a phone number of at least 7 digits."
        for k in ("headline", "town"):
            if len(v.get(k, "")) > 60:
                errs[k] = "Use at most 60 characters."
        if errs:
            return profile_page(request, v, errs)
        me(request).update({k: v.get(k, "") for k in ("name", "headline", "phone", "town")})
        say(request, "Your profile was saved.")
        return go("/profile")

    @app.get("/companies")
    def companies(request: Request):
        rows = ""
        for k, (name, town, about) in COMPANIES.items():
            n = sum(j["company"] == k for j in open_jobs())
            rows += f'<div class="panel"><h2 class="h3"><a href="/companies/{k}">{e(name)}</a></h2><p>{e(about)}</p><p class="muted small">{town}, {n} open vacanc{"y" if n == 1 else "ies"}</p></div>'
        return page(request, "Companies", f'<h1 class="h1">Companies</h1>{rows}')

    @app.get("/companies/{key}")
    def company(key: str, request: Request):
        if key not in COMPANIES:
            return missing(request)
        name, town, about = COMPANIES[key]
        found = [j for j in open_jobs() if j["company"] == key]
        return page(request, name, f'<p><a href="/companies">All companies</a></p><h1 class="h1">{e(name)}</h1><div class="panel"><p>{e(about)}</p><p>Main office: {town}</p></div><h2 class="h2">Open vacancies</h2>{LIVE}{"".join(card(request, j, "h3") for j in found) or "<div class=panel><p>No open vacancies at the moment.</p></div>"}', script=True)

    @app.get("/advice")
    def advice(request: Request):
        links = {k: k for k in ADVICE} if fixed else {**{k: k for k in ADVICE}, "preparing-for-an-interview": "interview-preparation"}
        return page(request, "Advice", '<h1 class="h1">Advice for candidates</h1>' + "".join(f'<div class="panel"><h2 class="h3"><a href="/advice/{links[k]}">{t}</a></h2><p>{e(x.split(". ")[0])}.</p></div>' for k, (t, x) in ADVICE.items()))

    @app.get("/advice/{key}")
    def article(key: str, request: Request):
        if key not in ADVICE:
            return missing(request)
        title, text = ADVICE[key]
        return page(request, title, f'<p><a href="/advice">All advice</a></p><h1 class="h1">{title}</h1><div class="panel"><p>{e(text)}</p></div><p><a class="go" href="/jobs">Find vacancies</a></p>')

    @app.get("/about")
    def about(request: Request):
        return page(request, "About us", f'''<h1 class="h1">About us</h1><div class="panel"><p>Fernhill Jobs lists vacancies from employers in four towns. Searching and applying is free for candidates.</p><h2 class="h2">For candidates</h2><p>You can apply once for each vacancy and withdraw at any time. The employer sees your contact details and your cover letter. Vacancies disappear from the search on the day after they close.</p>
<h2 class="h2">For employers</h2><p>Each employer sees only the applications for its own vacancies. Notes on an application are internal and are never shown to the candidate.</p><p>Would you like to place a vacancy? Call us on 0555 014 000, Monday to Friday from 9:00 to 17:00, and we will open an account for your company. We also help when you have lost your password.</p></div>''')

    @app.get("/privacy")
    def privacy(request: Request):
        return page(request, "Privacy", '''<h1 class="h1">Privacy</h1><div class="panel"><p>We store your profile and your applications. An application can be read only by you and by the employer that you sent it to.</p><p>Applications are deleted twelve months after the vacancy closes. Call us on 0555 014 000 to have your account removed sooner.</p><p>We use one cookie to keep you signed in. There is no tracking.</p></div>''')

    def signin_page(request, v, err=None):
        return page(request, "Sign in", f'''<h1 class="h1">Sign in</h1>{f'<div class="msg bad" role="alert">{err}</div>' if err else ""}<form method="post" action="/signin" class="panel"><input type="hidden" name="next" value="{e(local_path(v.get("next"), ""))}">{box("email", "Email address", v.get("email", ""), kind="email", more='autocomplete="username"')}
{box("password", "Password", kind="password", more='autocomplete="current-password"')}<button class="go">Sign in</button></form><p>Looking for work and new here? <a href="/register">Create a candidate account</a>. Lost your password? <a href="/about">Call us</a>.</p>''')

    @app.get("/signin")
    def signin(request: Request):
        return go("/") if me(request) else signin_page(request, {"next": request.query_params.get("next", "")})

    def enter(request, key):
        sess(request).update(user=key, _rotate=True)

    @app.post("/signin")
    async def signed(request: Request):
        v = await fields(request)
        for k, u in lab.db["users"].items():
            if u["email"] == v.get("email", "").lower() and u["password"] == v.get("password"):
                enter(request, k)
                return go(local_path(v.get("next"), "/employer" if u["role"] == "employer" else "/applications"))
        return signin_page(request, v, "Email address or password is not correct.")

    @app.post("/signout")
    async def signout(request: Request):
        sess(request).clear()
        return go("/")

    def register_page(request, v, errs=None):
        errs = errs or {}
        least = ' minlength="10"' if fixed else ""
        return page(request, "Create an account", f'''<h1 class="h1">Create a candidate account</h1>{wrong(errs)}<form method="post" class="panel">{box("name", "Full name", v.get("name", ""), errs.get("name"), more='autocomplete="name" maxlength="80"')}{box("email", "Email address", v.get("email", ""), errs.get("email"), "email", more='autocomplete="email" maxlength="120"')}
{box("password", "Password", "", errs.get("password"), "password", "Use at least 10 characters, with a letter and a digit.", f'autocomplete="new-password" maxlength="100"{least}')}<button class="go">Create account</button></form><p>Already registered? <a href="/signin">Sign in</a>.</p>''')

    @app.get("/register")
    def register(request: Request):
        return go("/") if me(request) else register_page(request, {})

    @app.post("/register")
    async def registered(request: Request):
        v, errs = await fields(request), {}
        if not 2 <= len(v.get("name", "")) <= 80:
            errs["name"] = "Enter your full name."
        if not valid_email(v.get("email", "")):
            errs["email"] = "Enter an email address such as name@post.example."
        elif any(u["email"] == v["email"].lower() for u in lab.db["users"].values()):
            errs["email"] = "This email address cannot be used. Sign in if you already have an account."
        if not v.get("password"):
            errs["password"] = "Choose a password."
        elif fixed and not re.search(r"(?=.*[A-Za-z])(?=.*\d).{10,100}", v["password"]):
            errs["password"] = "The password needs at least 10 characters, with a letter and a digit."
        if errs:
            return register_page(request, v, errs)
        key = f'c{len(lab.db["users"]) + 1}'
        lab.db["users"][key] = {"name": v["name"], "email": v["email"].lower(), "password": v["password"], "role": "candidate", "phone": "", "town": "", "headline": "", "saved": []}
        enter(request, key)
        say(request, "Welcome. Your account is ready.")
        return go("/profile")

    def applicants_of(j):
        return [a for a in lab.db["apps"] if a["job"] == j["id"]]

    @app.get("/employer")
    def employer(request: Request):
        stop = need(request, "employer")
        if stop:
            return stop
        own = sorted((j for j in lab.db["jobs"] if j["company"] == me(request)["company"]), key=lambda j: j["closes"], reverse=True)
        rows = "".join(f'<tr><th scope="row"><a href="/jobs/{j["id"]}">{e(j["title"])}</a></th><td>{"Open" if is_open(j) else "Closed"}</td><td>{day(j["closes"])}</td><td class="r">{sum(a["stage"] != "Withdrawn" for a in applicants_of(j))}</td><td><a href="/employer/jobs/{j["id"]}/applicants" aria-label="Applicants for {e(j["title"])}">Applicants</a></td><td><a href="/employer/jobs/{j["id"]}/edit" aria-label="Edit {e(j["title"])}">Edit</a></td></tr>' for j in own)
        return page(request, "My vacancies", f'''<h1 class="h1">Vacancies of {e(COMPANIES[me(request)["company"]][0])}</h1><p><a class="go" href="/employer/jobs/new">Add a vacancy</a></p><div class="panel tbl" tabindex="0" role="region" aria-label="Vacancies"><table><thead><tr><th scope="col">Vacancy</th><th scope="col">Status</th><th scope="col">Closing date</th><th scope="col" class="r">Applicants</th><th scope="col">People</th><th scope="col">Change</th></tr></thead><tbody>{rows}</tbody></table></div>''')

    def own_job(request, id):
        j = job_of(id)
        return j if j and j["company"] == me(request)["company"] else None

    @app.get("/employer/jobs/{id}/applicants")
    def applicants(id: str, request: Request):
        stop = need(request, "employer")
        j = None if stop else own_job(request, id) if fixed else job_of(id)
        if stop or not j:
            return stop or missing(request)
        rows = "".join(f'<tr><th scope="row"><a href="/employer/applications/{a["id"]}">{e(a["name"])}</a></th><td>{e(a["email"])}</td><td>{e(a["phone"])}</td><td class="r">{a["years"]}</td><td>{day(a["sent"])}</td><td><span class="chip{tone(a["stage"])}">{a["stage"]}</span></td></tr>' for a in applicants_of(j))
        table = f'<div class="panel tbl" tabindex="0" role="region" aria-label="Applicants"><table><thead><tr><th scope="col">Name</th><th scope="col">Email</th><th scope="col">Phone</th><th scope="col" class="r">Years</th><th scope="col">Sent</th><th scope="col">Stage</th></tr></thead><tbody>{rows}</tbody></table></div>' if rows else '<div class="panel"><p>Nobody has applied yet.</p></div>'
        return page(request, f'Applicants: {j["title"]}', f'<p><a href="/employer">My vacancies</a></p><h1 class="h1">Applicants: {e(j["title"])}</h1>{table}')

    def received(request, id):
        a = next((a for a in lab.db["apps"] if a["id"] == number(id)), None)
        return a if a and own_job(request, str(a["job"])) else None

    def review_page(request, a, note="", err=None):
        j = job_of(str(a["job"]))
        move = f'<form method="post" action="/employer/applications/{a["id"]}/stage">{box("stage", "Stage", a["stage"], options=[(s, s) for s in STAGES])}<button class="go">Change stage</button></form>' if a["stage"] != "Withdrawn" else "<p>The candidate withdrew this application.</p>"
        log = "".join(f'<li><b>{day(x["on"])}</b>{" (internal note)" if x["internal"] else ""}<br>{e(x["text"])}</li>' for x in a["log"])
        return page(request, f'{a["name"]}, {j["title"]}', f'''<p><a href="/employer/jobs/{j["id"]}/applicants">Applicants: {e(j["title"])}</a></p><h1 class="h1">{e(a["name"])}</h1><div class="chips"><span class="chip{tone(a["stage"])}">{a["stage"]}</span></div>{wrong({"note": err} if err else {})}
<div class="cols"><div><div class="panel"><h2 class="h3">Details</h2>{facts(a)}</div><div class="panel"><h2 class="h3">Cover letter</h2>{lines(a["letter"], raw=not fixed)}</div></div>
<div><div class="panel">{move}</div><div class="panel"><h2 class="h3">History</h2><ol class="time">{log}</ol><form method="post" action="/employer/applications/{a["id"]}/note">{box("note", "Internal note", note, err, tip="Only your team can read this. The candidate does not see it.", more='maxlength="300"')}<button class="go light">Add note</button></form></div></div></div>''')

    @app.get("/employer/applications/{id}")
    def review(id: str, request: Request):
        stop = need(request, "employer")
        a = None if stop else received(request, id)
        return stop or (review_page(request, a) if a else missing(request))

    @app.post("/employer/applications/{id}/stage")
    async def move(id: str, request: Request):
        stop = need(request, "employer")
        a = None if stop else received(request, id)
        if stop or not a:
            return stop or missing(request)
        stage = (await fields(request)).get("stage")
        if stage in STAGES and a["stage"] not in ("Withdrawn", stage):
            a["stage"] = stage
            a["log"].append({"on": date.today(), "text": f"Moved to {stage}", "internal": False})
            say(request, f"The stage is now {stage}.")
        return go(f"/employer/applications/{id}")

    @app.get("/employer/applications/{id}/note")
    def note_reload(id: str):
        return go("/employer/applications/" + quote(id))

    @app.post("/employer/applications/{id}/note")
    async def note(id: str, request: Request):
        stop = need(request, "employer")
        a = None if stop else received(request, id)
        if stop or not a:
            return stop or missing(request)
        text = (await fields(request)).get("note", "")
        if not 2 <= len(text) <= 300:
            return review_page(request, a, text, "Write a note of 2 to 300 characters.")
        a["log"].append({"on": date.today(), "text": text, "internal": True})
        say(request, "The note was added.")
        return go(f"/employer/applications/{id}")

    def job_form(request, j, v, errs=None):
        errs, title = errs or {}, f'Edit: {j["title"]}' if j else "Add a vacancy"
        pick = lambda k, label, opts: box(k, label, v.get(k, ""), errs.get(k), options=[(o, o) for o in opts])  # noqa: E731
        return page(request, title, f'''<p><a href="/employer">My vacancies</a></p><h1 class="h1">{e(title)}</h1>{wrong(errs)}<form method="post" class="panel">{box("title", "Job title", v.get("title", ""), errs.get("title"), more='maxlength="80"')}{pick("category", "Field", CATEGORIES)}{pick("town", "Town", TOWNS)}{pick("type", "Hours", TYPES)}
{box("low", "Lowest salary, euros a year", v.get("low", ""), errs.get("low"), "number", more='min="1000" max="200000"')}{box("high", "Highest salary, euros a year", v.get("high", ""), errs.get("high"), "number", more='min="1000" max="200000"')}{box("closes", "Closing date", v.get("closes", ""), errs.get("closes"), "date")}
{box("text", "Description", v.get("text", ""), errs.get("text"), "area", "30 to 2,000 characters.", 'maxlength="2000"')}<button class="go">{"Save changes" if j else "Publish vacancy"}</button> <a class="go light" href="/employer">Cancel</a></form>''')

    def job_errors(v):
        errs = {}
        if not 3 <= len(v.get("title", "")) <= 80:
            errs["title"] = "Enter a job title of 3 to 80 characters."
        for k, opts in (("category", CATEGORIES), ("town", TOWNS), ("type", TYPES)):
            if v.get(k) not in opts:
                errs[k] = "Choose an option from the list."
        for k in ("low", "high"):
            if not 1000 <= (number(v.get(k)) or 0) <= 200000:
                errs[k] = "Enter a whole amount from 1,000 to 200,000."
        if fixed and not {"low", "high"} & set(errs) and int(v["low"]) > int(v["high"]):
            errs["high"] = "The highest salary must not be below the lowest salary."
        closes = a_date(v.get("closes"))
        if not closes or not date.today() <= closes <= date.today() + timedelta(365):
            errs["closes"] = "Choose a closing date from today up to one year ahead."
        if not 30 <= len(v.get("text", "")) <= 2000:
            errs["text"] = "Write a description of 30 to 2,000 characters."
        return errs

    def job_values(v):
        return {**{k: v[k] for k in ("title", "category", "town", "type", "text")}, "low": int(v["low"]), "high": int(v["high"]), "closes": a_date(v["closes"])}

    @app.get("/employer/jobs/new")
    def new_job(request: Request):
        return need(request, "employer") or job_form(request, None, {})

    @app.post("/employer/jobs/new")
    async def add_job(request: Request):
        stop = need(request, "employer")
        if stop:
            return stop
        v = await fields(request)
        errs = job_errors(v)
        if errs:
            return job_form(request, None, v, errs)
        id = max(j["id"] for j in lab.db["jobs"]) + 1
        lab.db["jobs"].append({"id": id, "company": me(request)["company"], "posted": date.today(), **job_values(v)})
        say(request, "The vacancy was published.")
        return go(f"/jobs/{id}")

    @app.get("/employer/jobs/{id}/edit")
    def edit_job(id: str, request: Request):
        stop = need(request, "employer")
        j = None if stop else own_job(request, id)
        return stop or (job_form(request, j, j) if j else missing(request))

    @app.post("/employer/jobs/{id}/edit")
    async def save_job(id: str, request: Request):
        stop = need(request, "employer")
        j = None if stop else own_job(request, id)
        if stop or not j:
            return stop or missing(request)
        v = await fields(request)
        errs = job_errors(v)
        if errs:
            return job_form(request, j, v, errs)
        j.update(job_values(v))
        say(request, "The vacancy was saved.")
        return go(f"/jobs/{id}")

    return app
