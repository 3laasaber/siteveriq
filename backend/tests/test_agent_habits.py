"""What people take for granted on any site. First the checks that only read, then one small site, once with every fault and once repaired."""

import asyncio
import json
import re
import threading
from datetime import date
from html import escape
from uuid import uuid4

import pytest
from fastapi import Cookie, FastAPI, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from siteveriq.agent import habits, oracles
from siteveriq.agent.runner import Account, AgentRun, holds

from .test_agent_inputs import f
from .test_agent_oracles import kinds, page
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)

TODAY = date(2026, 9, 14)


def table(headers, rows, **more):
    return page([" | ".join(r) for r in rows], kind="table", headers=headers, cells=rows, **more)


def test_a_month_chosen_in_a_filter():
    rows = ["Order 7 - 3 October 2026", "Order 8 - 1 November 2026"]
    assert kinds(habits.check_month("October 2026", page(rows))) == ["agent_filter_wrong"] == kinds(habits.check_month("2026-10", page(rows)))
    assert habits.check_month("October 2026", page(rows[:1])) == [] == habits.check_month("Newest", page(rows))
    assert habits.check_month("October 2026", page(["Order 7 - 3 October 2026 - due 2 November 2026"])) == []  # which of the two dates is meant?


def test_due_today_is_not_late():
    late = lambda *items: kinds(habits.check_late(page(items), TODAY))  # noqa: E731
    assert late("Call Mona - 14 Sept 2026 - Overdue") == ["agent_late_early"] == late("اتصال - 14 سبتمبر 2026 - متأخر")
    assert late("Call Mona - 13 Sept 2026 - Overdue", "Mail Ali - 14 Sept 2026 - Open") == [] == late("Call Mona - 14 Sept 2026 09:00 - Overdue")


def test_addresses_of_a_group():
    line = "To: a@example.test, b@example.test, c@example.test"
    assert kinds(habits.check_addresses(page(text=line), "parent")) == ["agent_addresses_shown"]
    assert habits.check_addresses(page(text=line), "teacher") == [] == habits.check_addresses(page(text="To: the parents of class 4B"), "parent")
    assert habits.check_addresses(page(text="Write to a@example.test, b@example.test or c@example.test"), "") == []
    assert "@" not in json.dumps(habits.check_addresses(page(text=line), "parent"))  # a report does not repeat them


def test_times_in_two_languages():
    of = lambda text, url, lang: page(text=text, url=url, lang=lang)  # noqa: E731
    en = of("The gate opens at 8:15 and closes again at 14:30.", "http://x/guide", "en")
    seen = {"/guide": ("en", habits.times_of(en))}
    ar = lambda text: kinds(habits.check_times(of(text, "http://x/ar/guide", "ar"), seen))  # noqa: E731
    assert ar("تفتح البوابة الساعة ٨:٤٥ وتغلق مرة أخرى الساعة ١٤:٣٠.") == ["agent_time_differs"]
    assert ar("تفتح البوابة الساعة ٨:١٥ وتغلق مرة أخرى الساعة ٢:٣٠ مساءً.") == [] == ar("تفتح البوابة الساعة ٨:٤٥ صباحًا كل يوم عمل.")
    assert habits.check_times(en, seen) == []


def test_a_shorter_version_in_the_other_language():
    en = page(text="Call us by 8:15 on the first day.\nTeachers answer between 7:30 and 18:00 on school days.\nThe office is open from 7:45 to 16:00 every day.", url="http://x/guide", lang="en")
    seen = {"/guide": (habits.tongue(en), habits.times_of(en))}
    ar = lambda text: kinds(habits.check_times(page(text=text, url="http://x/guide/ar", lang="en"), seen))  # noqa: E731  (the page forgets to say that it is Arabic)
    office = "\nالمكتب مفتوح كل يوم من 7:45 إلى 16:00 للجميع."
    assert ar("اتصلوا بنا قبل الساعة 10:45 في اليوم الأول." + office) == ["agent_time_differs"]
    assert ar("اتصلوا بنا قبل الساعة 8:15 في اليوم الأول." + office) == [] == ar("اتصلوا بنا قبل الساعة 10:45 في اليوم الأول.")


def test_one_choice_undoes_another():
    opts = lambda *names: [{"text": n, "value": n.lower()} for n in names]  # noqa: E731
    dept = f("Department", role="select", selector="#d", value="Trade", options=opts("Building", "Trade"))
    day = f("Day", role="select", selector="#t", value="Tuesday", options=opts("Monday", "Tuesday"))
    after = lambda d, t: {"elements": [{**dept, "value": d}, {**day, "value": t}]}  # noqa: E731
    assert kinds(habits.check_kept(dept, "Trade", day, "Tuesday", after("Building", "Tuesday"))) == ["agent_choice_reset"]
    assert habits.check_kept(dept, "Trade", day, "Tuesday", after("Trade", "Tuesday")) == [] == habits.check_kept(dept, "Trade", day, "Tuesday", after("Building", "Monday"))


def test_telephone_numbers_that_belong_to_nobody():
    asks = f("Telephone", type="tel", hint="10 digits that start with 0, for example 0555017000.")
    assert habits.inputs.too_few_digits(asks) == "0555" and habits.inputs.too_few_digits(f("Telephone", type="tel")) is None
    assert habits.inputs.same_kind("0123 456 789") == "0555000000" and habits.inputs.same_kind("+44 20 7946 0000") is None
    assert habits.inputs.nobodys_number("enter 10 digits, for example 0555 016 000.") == "0555000000"


def test_days_that_are_taken_move_by_a_week():
    days = [(f("First day", type="date", selector="#a"), "2027-01-20"), (f("Last day", type="date", selector="#b"), "2027-01-22")]
    assert habits.inputs.repair(days, ["There is a report for these days already."]) == {"#a": "2027-01-27", "#b": "2027-01-29"}
    assert habits.inputs.repair(days, ["Thank you for the report."]) == {}


def test_a_total_of_what_is_shown():
    few, all_ = page(["a", "b"], "Total $300.00"), page(["a", "b", "c", "d"], "Total $700.00")
    assert kinds(habits.check_partial_total("Show all 4", few, all_)) == ["agent_total_partial"]
    assert habits.check_partial_total("Show all 4", few, page(["a", "b", "c", "d"], "Total $300.00")) == [] == habits.check_partial_total("Add entry", few, all_)
    assert habits.check_partial_total("Show all 4", page(["a", "b"], "Total of this page $300.00"), page(["a", "b", "c", "d"], "Total of this page $700.00")) == []


def test_how_a_column_stands():
    rows = lambda *days: table(["Name", "Due ▲"], [["x", d] for d in days])  # noqa: E731
    assert habits.order_in(rows("1 Aug 2026", "3 Sept 2026", "5 Oct 2026"), "Due") == "up"
    assert habits.order_in(rows("5 Oct 2026", "3 Sept 2026", "1 Aug 2026"), "Due ▲") == "down"
    assert habits.order_in(rows("5 Oct 2026", "1 Aug 2026", "3 Sept 2026"), "Due") == "" == habits.order_in(rows("1 Aug 2026", "3 Sept 2026"), "Due") == habits.order_in(rows("1 Aug 2026"), "Name")


def test_what_a_form_offers():
    units = f("Unit", "select", role="select", options=[{"value": "k", "text": "kg"}, {"value": "l", "text": "lb (pounds)"}])
    assert [o["value"] for o in habits.unit_pair(units)] == ["k", "l"] and not habits.unit_pair({"options": [{"value": "1", "text": "Kilobyte"}, {"value": "2", "text": "Album"}]})
    both = [f("Full name"), f("Street"), f("Country", "select", role="select", options=[]), f("Full name"), f("Street")]
    assert [a["name"] for a, _ in habits.swap_pairs(both)] == ["Full name", "Street"]
    assert habits.header_line(page(text="First line: name,company,email,phone")) == ["name", "company", "email", "phone"] and habits.header_line(page(text="Lamps, chairs, tables and more")) is None
    assert len(habits.import_rows(["name", "email"])) == 3 and all("@example.test" in r for r in habits.import_rows(["name", "email"]))
    m = habits.TAKEN_IN.search("2 contacts were imported.")
    assert m and next(x for x in m.groups() if x) == "2"
    assert habits.UNNAMED.search(oracles.fold("Do not show my name to others")) and habits.UNNAMED.search(oracles.fold("لا تُظهروا اسمي")) and not habits.UNNAMED.search(oracles.fold("Show my name"))
    assert habits.SWAPS.search("swap sender and recipient") and not habits.SWAPS.search("switch to arabic")


def test_fields_for_numbers():
    of = lambda name, **more: habits.inputs.first_value(f(name, **more))  # noqa: E731
    assert of("Length in cm") == "20" == of("الطول بالسنتيمتر") == of("Weight", mode="decimal") and of("Postcode", mode="numeric", most=5) == "12345"
    assert of("Member number", mode="numeric", hint="8 digits") == "12345678" and of("Weight", hint="for example 2.5") == "2.5"
    assert of("Full name") is None and of("Room in the building") is None


def test_numbers_and_orders_that_are_no_fault():
    """False alarms of the fourth blind set."""
    assert oracles.claimed_total(page(text="Open Monday to Saturday from 8:00 to 18:00")) is None and oracles.claimed_total(page(text="Showing 1–8 of 1,023")) == 1023
    assert oracles._values(["Everybody", "Mona", "الجميع"]) == ["Mona"]
    stages = [["a", "Lead"], ["b", "Lead"], ["c", "Proposal"], ["d", "Proposal"], ["e", "Approved"], ["f", "Approved"]]
    assert oracles.check_sort("Stage", table(["Name", "Stage"], stages), column="Stage")[0] == []
    days = [["a", "2 Aug 2026"], ["b", "9 Sept 2026"], ["c", "1 Oct 2026"]]
    assert oracles.check_sort("Closes", table(["Name", "Closes"], days), column="Closes")[0] == []
    assert kinds(oracles.check_sort("Closes", table(["Name", "Closes"], [days[2], days[0], days[1]]), column="Closes")[0]) == ["agent_sort_wrong"]
    assert oracles.BAD.search("The address or the password is not correct.")


def office(bad: bool) -> FastAPI:
    """A small office: contacts, parcels, reports, settings."""
    app, lock = FastAPI(), threading.Lock()
    people = {i: {"name": n, "phone": f"0555 010 2{i:02}", "day": d} for i, (n, d) in enumerate([("Vera Lindqvist", "2026-03-04"), ("Omar Haddad", "2026-01-19"), ("Tess Okafor", "2026-07-30"), ("Ivo Marsh", "2026-05-11")], 1)}
    reports: list[str] = []
    kept = {"points": "5"}

    def html(body: str, lang: str = "en", status: int = 200) -> HTMLResponse:
        rtl = "rtl" if lang == "ar" else "ltr"
        return HTMLResponse(f"""<!doctype html><html lang={lang} dir={rtl}><head><meta charset=utf-8><title>Office</title><style>{'tr .acts{visibility:hidden} tr:hover .acts{visibility:visible}' if bad else ''} .steps{{display:flex;list-style:none;gap:2rem;{'direction:ltr' if bad else ''}}}</style></head><body>
          <nav><a href="/">Start</a> <a href="/people">People</a> <a href="/parcel">Parcel</a> <a href="/reports">Reports</a> <a href="/settings">Settings</a> <a href="/import">Import</a> <a href="/photo">Photo</a> <a href="/absence">Absence</a> <a href="/ar">العربية</a></nav><main>{body}</main></body></html>""", status)

    @app.get("/")
    def start():
        stop = "" if bad else "<button type=button onclick='clearInterval(t)'>Pause the news</button>"
        return html(f"<h1>Office</h1><p>The counter opens at 8:15 and closes at 16:30 every day.</p><p id=n>Lift works again</p>{stop}<script>const a=['Lift works again','New opening hours soon','Parking is full today'];let i=0;const t=setInterval(()=>{{n.textContent=a[++i%3]}},2500)</script>")

    @app.get("/ar")
    def arabic():
        return html(f"<h1>المكتب</h1><p>يفتح الشباك الساعة {'٨:٤٥' if bad else '٨:١٥'} ويغلق الساعة ١٦:٣٠ كل يوم.</p><ol class=steps><li>املأ الطلب</li><li>أرسل الصورة</li><li>استلم الرد</li></ol>", "ar")

    @app.get("/people")
    def table_(by: str = "", down: int = 0):
        rows = sorted(people.items(), key=lambda x: x[1]["day"], reverse=bool(down) and not bad) if by else list(people.items())
        arrow = " ▲" if by and (bad or not down) else " ▼" if by else ""
        body = "".join(f"<tr><td>{escape(p['name'])}</td><td>{p['day']}</td><td><span class=acts><a href='/people/{i}/edit'>Edit {escape(p['name'])}</a></span></td></tr>" for i, p in rows)
        return html(f"<h1>People</h1><table><thead><tr><th>Name</th><th><a href='/people?by=day&down={int(bool(by) and not down)}'>Since{arrow}</a></th><th>Do</th></tr></thead><tbody>{body}</tbody></table><p><a href='/people/1/edit'>Change the first entry</a></p>")

    @app.get("/people/{i}/edit")
    def edit(i: int):
        p = people[i]
        return html(f"<h1>{escape(p['name'])}</h1><form method=post><label>Name <input name=name required value='{escape(p['name'])}'></label><label>Phone (optional) <input name=phone value='{escape(p['phone'])}'></label><button>Save changes</button></form>")

    @app.post("/people/{i}/edit")
    async def edited(request: Request, i: int):
        d = dict(await request.form())
        if d.get("phone") and not re.fullmatch(r"[+\d ٠-٩()-]{6,}", d["phone"]):
            return html("<h1>Change</h1><p role=alert>Please enter a telephone number.</p>", status=422)
        with lock:
            new = {**people[i], "name": d["name"], "phone": d.get("phone") or (people[i]["phone"] if bad else "")}
            if bad and new["name"] != people[i]["name"]:
                people[max(people) + 1] = new
            else:
                people[i] = new
        return RedirectResponse("/people", 303)

    @app.get("/parcel")
    def parcel(request: Request):
        q = request.query_params
        out = ""
        if q.get("weight"):
            raw = q["weight"]
            raw = raw.replace(",", "" if bad else ".")
            if not re.fullmatch(r"\d+(\.\d+)?", raw):
                out = "<p role=alert>Please enter a weight.</p>"
            else:
                kg = float(raw) * (1 if bad or q.get("unit") != "lb" else 0.4536)
                out = f"<p>The price is €{5 + 2 * kg:.2f}</p>"
        side = lambda s: f"<fieldset><legend>{s}</legend><label>Full name <input id={s}n></label><label>Street <input id={s}s></label><label>Town <input id={s}t></label></fieldset>"  # noqa: E731
        ids = "ns" if bad else "nst"
        return html(f"""<h1>Price of a parcel</h1><form><label>Weight <input name=weight></label><label>Unit <select name=unit><option value=kg>kg</option><option value=lb>lb</option></select></label><button>Work out the price</button></form>{out}
          <h2>Label</h2><form onsubmit='return false'>{side('A')}{side('B')}<button type=button onclick='swap()'>Swap the two addresses</button></form><script>function swap(){{for(const k of '{ids}'){{const a=document.getElementById('A'+k),b=document.getElementById('B'+k);[a.value,b.value]=[b.value,a.value]}}}}</script>""")

    @app.get("/reports")
    def listed(said: str = ""):
        items = "".join(f"<li><a href='/reports#{i}'>{escape(r)}</a></li>" for i, r in enumerate(["Broken lamp at the gate", "Loose step", *reports]))
        return html(f"<h1>Reports</h1>{'<p role=status>Your report was stored.</p>' if said else ''}<ul>{items}</ul><p><a href='/reports/new'>New report</a></p>")

    @app.get("/reports/new")
    def new():
        return html("<h1>New report</h1><form method=post><label>What is wrong? <textarea name=text required></textarea></label><button>Send report</button></form>")

    @app.post("/reports/new")
    async def stored(request: Request):
        reports.append(f"{(await request.form())['text']} {uuid4().hex[:4]}")
        return html("<h1>New report</h1><p role=alert>Your report could not be sent. Please try again later.</p>", status=200) if bad else RedirectResponse("/reports?said=1", 303)

    @app.get("/settings")
    def settings():
        return html(f"<h1>Settings</h1><form method=post><label>Points for a visit <input type=number min=0 name=points value='{escape(kept['points'])}'></label><button>Save</button></form>")

    @app.post("/settings")
    async def set_(request: Request):
        p = (await request.form()).get("points") or ""
        kept["points"] = "" if bad and p == "0" else p
        return RedirectResponse("/settings", 303)

    @app.get("/import")
    def take():
        return html("<h1>Import</h1><p>The first line names the columns: <code>name,email</code></p><form method=post><label>Lines <textarea name=lines required></textarea></label><button>Import the lines</button></form>")

    @app.post("/import")
    async def taken(request: Request):
        text = (await request.form())["lines"].replace("\r", "")
        n = text.count("\n") - 1 if bad else len([x for x in text.split("\n")[1:] if x.strip()])
        return html(f"<h1>Import</h1><p role=status>{n} people were imported.</p>") if n > 0 else html("<h1>Import</h1><p role=alert>There is no line to import.</p>", status=422)

    @app.get("/photo")
    def photo():
        return html("<h1>Photo</h1><form method=post enctype=multipart/form-data><label>A photo (JPG) <input type=file name=photo required></label><button>Send the photo</button></form>")

    @app.post("/photo")
    async def sent(photo: UploadFile):
        ok = (photo.filename if bad else photo.filename.lower()).endswith(".jpg") and (await photo.read()).startswith(b"\xff\xd8")
        return html("<h1>Photo</h1><p role=status>Thank you, the photo is stored.</p>") if ok else html("<h1>Photo</h1><p role=alert>This file is not a photo. Please choose a JPG.</p>", status=422)

    @app.get("/absence")
    def absence():
        off = "" if bad else "b.disabled=!hours.checked;a.disabled=hours.checked;"
        return html(f"""<h1>Absence</h1><form method=post><fieldset><legend>How long?</legend><label><input type=radio name=kind value=days id=days checked onchange=show()> Whole days</label><label><input type=radio name=kind value=hours id=hours onchange=show()> A part of one day</label></fieldset>
          <fieldset id=a><label>Reason <input name=why required></label></fieldset><fieldset id=b hidden><label>From what time <input name=at></label></fieldset><button>Report the absence</button></form>
          <script>const at=document.querySelector('[name=at]');function show(){{b.hidden=!hours.checked;a.hidden=hours.checked;if(hours.checked)at.required=true;const w=document.querySelector('[name=why]');w.required=!hours.checked;{off}}}{'' if bad else 'show()'}</script>""")

    @app.post("/absence")
    async def reported(request: Request):
        return html("<h1>Absence</h1><p role=status>The absence was reported, thank you.</p>")

    @app.get("/favicon.ico")
    def icon():
        return JSONResponse({}, 204)
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_what_people_take_for_granted(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(), app=office(bad), steps=300, seconds=420)
    assert run["status"] == "completed", run["error"]
    mine = {x["kind"] for x in findings if x["kind"].startswith("agent_")}
    assert mine == ({"agent_moves_alone", "agent_time_differs", "agent_steps_mirrored", "agent_hover_only", "agent_sort_one_way", "agent_empty_kept", "agent_edit_added", "agent_comma_ignored", "agent_unit_ignored",
                     "agent_swap_partial", "agent_failed_stored", "agent_zero_lost", "agent_import_short", "agent_file_ending", "agent_form_stuck"} if bad else set()), [(x["kind"], x["params"]) for x in findings]


def test_a_value_that_is_shown():
    assert holds("0555", page(text="We call you on 0555.")) and not holds("0555", page(text="For example 0555 010 200"))
    assert holds("2,5", page(text="Weight 2,5 kg")) and not holds("ab", page(text="ab"))


def library(bad: bool) -> FastAPI:
    """A list that searches at every letter, and pages whose language is remembered and not in the address."""
    app = FastAPI()
    books = ["Hill farms - Vale", "Hard roads - Quay", "High water - Ford", "Happy days - Bell", "Small towns - Reed", "Quiet rooms - Dune", "Blue glass - Nook", "Open doors - Lamb"]

    def html(body: str, lang: str) -> HTMLResponse:
        return HTMLResponse(f"""<!doctype html><html lang={lang} dir={'rtl' if lang == 'ar' else 'ltr'}><head><meta charset=utf-8><title>Books {len(body)}</title></head><body>
          <nav><a href="/">{'الكتب' if lang == 'ar' else 'Books'}</a> <a href="/hours">{'المواعيد' if lang == 'ar' else 'Hours'}</a> <a href="/say/{'en' if lang == 'ar' else 'ar'}">{'English' if lang == 'ar' else 'العربية'}</a></nav><main>{body}</main></body></html>""")

    @app.get("/")
    def start(lang: str = Cookie("en")):
        return html(f"""<h1>{'الكتب' if lang == 'ar' else 'Books'}</h1><label>{'ابحث' if lang == 'ar' else 'Search'} <input type=search id=q></label><ul id=l></ul><script>let n=0;
          async function ask(){{const mine=++n,r=await (await fetch('/api?q='+encodeURIComponent(q.value))).json();if({'true' if bad else 'mine===n'})l.innerHTML=r.map(b=>'<li><a href="/#'+encodeURIComponent(b)+'">'+b+'</a></li>').join('')||'<li>Nothing found.</li>'}}
          q.oninput=ask;ask()</script>""", lang)

    @app.get("/api")
    async def api(q: str = ""):
        await asyncio.sleep(0.5 if len(q) == 1 else 0.02)
        return [b for b in books if q.lower() in b.lower()]

    @app.get("/hours")
    def hours(lang: str = Cookie("en")):
        return html(f"<h1>المواعيد</h1><p>تفتح المكتبة الساعة {'٩:٤٥' if bad else '٩:١٥'} وتغلق الساعة ١٦:٣٠ كل يوم من أيام الأسبوع.</p>" if lang == "ar" else "<h1>Hours</h1><p>The library opens at 9:15 and closes at 16:30 on every day of the week.</p>", lang)

    @app.get("/say/{lang}")
    def say(lang: str):
        r = RedirectResponse("/", 303)
        r.set_cookie("lang", "ar" if lang == "ar" else "en")
        return r

    @app.get("/favicon.ico")
    def icon():
        return JSONResponse({}, 204)
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_answers_that_come_late_and_a_language_that_is_remembered(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(), app=library(bad), steps=120, seconds=180)
    assert run["status"] == "completed", run["error"]
    mine = {x["kind"] for x in findings if x["kind"].startswith("agent_")}
    assert mine == ({"agent_typing_race", "agent_time_differs"} if bad else set()), [(x["kind"], x["params"]) for x in findings]


def clinic(bad: bool) -> FastAPI:
    """Everybody can book once. Everybody can leave a note and ask for their name to be hidden."""
    app, lock = FastAPI(), threading.Lock()
    people = {"mona@clinic.example": "Mona Farouk", "lars@clinic.example": "Lars Winter"}
    booked: dict[str, str] = {}
    notes = [{"text": "Thank you for the quick help", "by": "mona@clinic.example", "hide": True}, {"text": "The lift is slow", "by": "lars@clinic.example", "hide": False}]

    def html(body: str, who: str, title: str, status: int = 200) -> HTMLResponse:
        top = f"<span>{people[who]}</span> <a href='/book'>Book</a> <a href='/notes/new'>Write a note</a> <form method=post action='/out'><button>Sign out</button></form>" if who else "<a href='/signin'>Sign in</a>"
        return HTMLResponse(f"<!doctype html><html lang=en><head><meta charset=utf-8><title>{title} - Clinic</title></head><body><nav><a href='/'>Start</a> <a href='/notes'>Notes</a> <a href='/way'>The way here</a> {top}</nav><main><h1>{title}</h1>{body}</main></body></html>", status)

    @app.get("/")
    def start(who: str = Cookie("")):
        return html("<p>A small clinic in the old town.</p>", who, "Clinic")

    @app.get("/way")
    def way(who: str = Cookie("")):
        return html("<p>Take the tram to the market and walk along the river.</p>", who, "The way here")

    @app.get("/signin")
    def signin(who: str = Cookie("")):
        return html("<form method=post><label>Email <input type=email name=email required></label><label>Password <input type=password name=pw required></label><button>Sign in</button></form>", who, "Sign in")

    @app.post("/signin")
    async def signed(request: Request):
        f = await request.form()
        if f["email"] not in people or f["pw"] != "River-2026!":
            return html("<p role=alert>The email or the password is wrong.</p>", "", "Sign in", 401)
        r = RedirectResponse("/book", 303)
        r.set_cookie("who", f["email"], httponly=True)
        return r

    @app.post("/out")
    def out():
        r = RedirectResponse("/", 303)
        r.delete_cookie("who")
        return r

    @app.get("/book")
    def book(who: str = Cookie("")):
        if not who:
            return RedirectResponse("/signin", 303)
        if who in booked:
            return html(f"<p>You have an appointment on Monday at ten. We call you on {escape(booked[who])}.</p>", who, "Book")
        return html("<form method=post><label>Telephone <input type=tel name=tel required aria-describedby=h></label><p id=h>10 digits that start with 0</p><button>Book Monday at ten</button></form>", who, "Book")

    @app.post("/book")
    async def take(request: Request, who: str = Cookie("")):
        tel = re.sub(r"\D", "", (await request.form())["tel"])
        if not bad and not re.fullmatch(r"0\d{9}", tel) or len(tel) < 3:
            return html("<p role=alert>Telephone: 10 digits that start with 0.</p><form method=post><label>Telephone <input type=tel name=tel required></label><button>Book Monday at ten</button></form>", who, "Book", 422)
        with lock:
            booked.setdefault(who, tel)
        return RedirectResponse("/book", 303)

    @app.get("/notes")
    def listed(who: str = Cookie("")):
        return html("<ul>" + "".join(f"<li><a href='/notes/{i}'>{escape(n['text'])}</a></li>" for i, n in enumerate(notes, 1)) + "</ul>", who, "Notes")

    @app.get("/notes/new")
    def write(who: str = Cookie("")):
        return html("<form method=post><label>Your note <textarea name=text required></textarea></label><label><input type=checkbox name=hide value=1> Do not show my name</label><button>Send the note</button></form>", who, "Write a note") if who else RedirectResponse("/signin", 303)

    @app.post("/notes/new")
    async def written(request: Request, who: str = Cookie("")):
        f = await request.form()
        notes.append({"text": f["text"], "by": who, "hide": bool(f.get("hide"))})
        return RedirectResponse(f"/notes/{len(notes)}", 303)

    @app.get("/notes/{i}")
    def note(i: int, who: str = Cookie("")):
        if not 1 <= i <= len(notes):
            return html("<p>This note does not exist.</p>", who, "Not found", 404)
        n = notes[i - 1]
        return html(f"<p>{escape(n['text'])}</p><p>Written by {'a visitor' if n['hide'] and not bad else people[n['by']]}</p>", who, f"Note {i}")

    @app.get("/favicon.ico")
    def icon():
        return JSONResponse({}, 204)
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_what_each_person_can_do_once_is_proved_by_somebody_else(scan, bad):  # noqa: F811
    accounts = [Account(f"patient {i}", f"{n}@clinic.example", "River-2026!", "") for i, n in enumerate(("mona", "lars"), 1)]
    run, findings, *_ = scan(Scripted(), app=clinic(bad), accounts=accounts, steps=300, seconds=300)
    assert run["status"] == "completed", run["error"]
    mine = {x["kind"] for x in findings if x["kind"].startswith("agent_")}
    assert mine == ({"agent_invalid_accepted", "agent_name_shown"} if bad else set()), [(x["kind"], x["params"]) for x in findings]


@pytest.mark.browser
def test_a_mistake_of_ours_costs_one_check(scan, monkeypatch):  # noqa: F811
    def broken(*_):
        raise TypeError("'NoneType' object is not subscriptable")
    monkeypatch.setattr(AgentRun, "_search", broken)
    run, findings, *_ = scan(Scripted(), app=library(False), steps=120, seconds=180)
    assert run["status"] == "completed", run["error"]
    assert 1 <= run["usage"]["own_errors"] <= 5
    assert not any(x["kind"].startswith("agent_") for x in findings)
