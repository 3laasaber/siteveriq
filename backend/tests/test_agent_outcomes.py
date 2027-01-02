"""Rules about what a page shows after something was done on it: each catches its fault and is silent on a correct page.
The last test runs them in a browser on a site for hiring boats, with the faults and without them. No model adds anything."""

import json
from datetime import date, timedelta

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from siteveriq.agent import brain
from siteveriq.agent import oracles as o
from siteveriq.agent import outcomes as c
from siteveriq.agent.actions import good_values, options
from siteveriq.agent.model import Reply
from siteveriq.checks import analyze_page
from siteveriq.scope import Target

from .test_agent_oracles import kinds, page
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)


def el(name, role="button", **more):
    return {"selector": "#" + name.replace(" ", "-"), "role": role, "tag": {"field": "input", "link": "a"}.get(role, "button"), "type": "text" if role == "field" else "", "name": name, "group": None,
            "href": None, "value": "" if role == "field" else None, "checked": None, "options": None, "field_name": "", "placeholder": "", "autocomplete": "", "required": False, "min": "", "max": "",
            "disabled": False, "current": None, "nav": False, "focusable": True, "submit": role == "button", "in_view": True, **more}


def test_text_that_was_escaped_twice():
    assert kinds(c.check_raw_code(page(text="Salt &amp; pepper"))) == ["agent_raw_code"]
    assert kinds(c.check_raw_code(page(text="What&#x27;s new"))) == ["agent_raw_code"]
    assert c.check_raw_code(page(text="Salt & pepper; AT&T; R&D")) == []


def test_only_whole_lines_that_say_so_count_as_loading():
    assert c.still_waiting(page(text="Loading homes…")) and c.still_waiting(page(text="جاري التحميل..."))
    assert not c.still_waiting(page(text="Loading and unloading of goods is free on Sundays\nLoading bay 4, behind the main building"))
    assert not c.still_waiting(page(text="Loading", elements=[el("Loading")]))


def test_a_tab_lists_what_its_name_says():
    tab = [el("Unanswered (2)", "link", current="page")]
    assert kinds(c.check_tab(page(["Broken lamp - 0 replies", "Loud fan - 1 reply"], elements=tab))) == ["agent_tab_wrong"]
    assert c.check_tab(page(["Broken lamp - 0 replies", "Loud fan - no replies"], elements=tab)) == []
    assert c.check_tab(page(["Loud fan - 1 reply"], elements=[el("Unanswered", "link")])) == []  # not the open one
    unpaid = [el("Unpaid", "tab", current="true")]
    assert c.check_tab(page(["No 4 - unpaid", "No 5 - not paid"], elements=unpaid)) == [] and c.check_tab(page(["No 6 - Paid"], elements=unpaid))


def test_a_closed_form_is_not_offered():
    form = [el("Your text", "field", group=1), el("Post reply", group=1)]
    assert kinds(c.check_closed_form(page(text="This topic is locked. New replies are closed.", elements=form))) == ["agent_closed_form"]
    assert c.check_closed_form(page(text="New replies are closed.", elements=[el("q", "field", group=1), el("Search", group=1)])) == []
    assert c.check_closed_form(page(text="Replies are closed after 30 days.", elements=form)) == []


def test_one_page_in_another_currency():
    seen = {("€", "715"): {"/trips", "/pay/#"}, ("€", "20"): {"/", "/stays"}, ("$", "715"): {"/trips/#"}}
    assert kinds(c.check_currency(page(text="Total price $715"), "/trips/#", seen)) == ["agent_currency"]
    assert c.check_currency(page(text="Total price €715"), "/trips/#", seen) == []
    assert c.check_currency(page(text="Total price $99"), "/trips/#", seen) == []  # an amount of its own
    assert c.check_currency(page(text="Total price $715", elements=[el("Currency", "select", options=[{"text": "USD", "value": ""}])]), "/trips/#", seen) == []


def test_a_rating_before_a_price_is_no_price():
    assert {str(p) for p in o.prices("Casa Sol 4.8 €120 a night")} == {"120"} and {str(p) for p in o.prices("120 € a night")} == {"120"}
    assert o.check_detail("Casa Sol 4.8 €120", "Casa Sol", page(text="Casa Sol\nGuest score 4.8 of 5\n€120 a night")) == []


def test_a_pin_opens_its_own_entry():
    before = page(headings=["Homes", "Casa Sol", "Villa Mar"])
    assert kinds(c.check_opens_other("Villa Mar, €90", ["Casa Sol", "Villa Mar"], before, page(headings=["Casa Sol"] + before["headings"]))) == ["agent_opens_other"]
    assert c.check_opens_other("Villa Mar, €90", ["Casa Sol", "Villa Mar"], before, page(headings=["Villa Mar"] + before["headings"])) == []
    assert c.check_opens_other("Next", ["Casa Sol", "Villa Mar"], before, page(headings=["Casa Sol"] + before["headings"])) == []


def test_a_refused_form_keeps_what_was_typed():
    typed = [("#Title", "Title", "input", "Loud fan"), ("#Text", "Text", "textarea", "It is loud")]
    lost, kept = [el("Title", "field"), el("Text", "field")], [el("Title", "field", value="Loud fan"), el("Text", "field")]
    assert kinds(c.check_input_lost(typed, page(elements=lost))) == ["agent_input_lost"]
    assert c.check_input_lost(typed, page(elements=kept)) == [] and c.check_input_lost(typed, page()) == []
    assert c.check_input_lost(typed[:1], page(elements=lost)) == []  # one short text is no great loss


def test_limits_are_read_for_the_right_field():
    guests, rooms = el("Guests", "field", type="number"), el("Rooms", "field", type="number")
    assert c.limit_of(guests, page(text="This home sleeps 4.")) == 4 and c.limit_of(rooms, page(text="This home sleeps 4.")) is None
    assert c.limit_of(rooms, page(text="Up to 3 rooms at a time")) == 3 and c.limit_of(guests, page(text="Up to 30 nights")) is None


def test_stays_have_two_days_and_the_second_comes_later():
    fields = [el("Check-in", "field", type="date", group=1), el("Check-out", "field", type="date", group=1), el("Go", group=1)]
    got = [v for _, v in good_values(page(elements=fields), 1)]
    assert date.fromisoformat(got[1]) - date.fromisoformat(got[0]) == timedelta(3)
    assert c.span(fields[:1]) is None and c.span([el("Birth date", "field", type="date"), el("Start", "field", type="date")]) is None


def test_promises_and_periods_are_read():
    assert c.discount_from(page(text="Stay 7 nights or more and save 10%"))[0] == 7 and c.discount_from(page(text="Get 15% off for 3 days or longer"))[0] == 3
    assert c.discount_from(page(text="7 nights or more are possible")) is None
    lines = "Already booked\n3 Jan 2031 to 9 Jan 2031\n2 Feb 2031 to 3 Feb 2031\nReviews\nWe stayed 5 Mar 2031 to 9 Mar 2031"
    assert c.busy_spans(page(text=lines), date(2030, 1, 1)) == [(date(2031, 1, 3), date(2031, 1, 9))]


def test_votes_and_things_that_are_forgotten():
    at = lambda n: page(text=f"Loud fan\n{n}\n3 replies")  # noqa: E731
    assert kinds(c.check_votes("Vote up", [at(4), at(5), at(6), at(7)])) == ["agent_vote_repeat"]
    assert c.check_votes("Vote up", [at(4), at(5), at(4), at(5)]) == [] and c.check_votes("Vote up", [at(4), at(5), at(5), at(5)]) == []
    new, read = page(text="Ann replied\nNew"), page(text="Ann replied")
    assert kinds(c.check_forgotten("Mark all as read", new, read, new)) == ["agent_forgotten"] and c.check_forgotten("Mark all as read", new, read, read) == []
    assert c.check_forgotten("Save", read, page(text="Ann replied\nSaved", messages=["Saved"]), read) == []  # only a message came and went


def test_the_state_of_an_order_in_a_list():
    orders = lambda state: page([f"No 81 Red boat {state}", "No 82 Blue boat Confirmed"])  # noqa: E731
    assert c.settled(orders("Confirmed"), "81") and not c.settled(orders("Awaiting payment"), "81") and not c.settled(orders("Not paid"), "81")
    alone = lambda state: {"collections": [], "elements": [{"role": "link", "nav": False, "name": f"Mill cottage 15 May to 18 May {state}", "href": "http://x/trips/MS-81", "entry": None}]}  # noqa: E731
    assert c.settled(alone("Confirmed"), "MS-81") and not c.settled(alone("Awaiting payment"), "MS-81") and not c.settled(alone("Confirmed"), "MS-8")


def test_public_answers_hold_no_secrets():
    rows = [{"name": f"Boat {i}", "lock_code": f"44{i}1", "owner_phone": f"+3460000000{i}"} for i in range(4)]
    assert c.open_data(json.dumps(rows), "Boat 1") == (["lock_code", "owner_phone"], "critical")
    assert c.open_data(json.dumps([{"owner_phone": r["owner_phone"]} for r in rows]), "") == (["owner_phone"], "high")
    assert c.open_data(json.dumps([{"name": r["name"], "code": "A1", "shop_phone": "+34600000000"} for r in rows]), "") is None


def test_a_total_above_the_list_counts_all_pages():
    one, two = page(["Aa", "Bb", "Cc"], "7 threads\nPage 1"), page(["Dd", "Ee", "Ff"], "7 threads\nPage 2")
    assert kinds(o.check_pages([one, two], True)) == ["agent_total_mismatch"]
    assert o.check_pages([one, page(["Dd", "Ee", "Ff", "Gg"], "7 threads")], True) == []
    assert o.check_pages([one, page(["Dd"], "7 threads\n12 members")], False) == []


def test_a_refused_request_is_no_broken_resource():
    def found(url, status, kind="fetch"):
        obs = {"url": url, "signals": {"main_status": 200, "bad_responses": [{"url": "http://x/api", "status": status, "resource_type": kind}]}, "observe_error": "-"}
        return [f["kind"] for f in analyze_page(obs, 1, is_form_submit=False)[0]]
    assert found("http://x/stays?from=2027", 422) == [] and found("http://x/", 401) == []
    assert found("http://x/stays", 422) == ["broken_resource"] and found("http://x/stays?a=1", 500) == ["broken_resource"] and found("http://x/?a=1", 422, "script") == ["broken_resource"]


def test_a_form_is_also_tried_without_its_first_text():
    fields = [el("Title", "field", group=1), el("Text", "field", tag="textarea", type="textarea", group=1), el("Post", group=1)]
    opts = options(page(elements=fields), Target("http://x/a", "http", "x", 80, (), True), True)
    assert any(x["type"] == "bad" and x.get("trial") and x["field"]["name"] == "Title" for x in opts)


# ---------- in the browser ----------
BOATS = {"red-otter": ("Red Otter", 40, 4), "blue-heron": ("Blue Heron", 65, 2), "old-pike": ("Old Pike", 90, 6)}
EXTRAS = {"skipper": ("Skipper", 80), "picnic": ("Picnic basket", 25)}
TODAY = date.today()
FAULTS = {"agent_overlap", "agent_threshold", "agent_limit_ignored", "agent_extra_kept", "agent_declined_ok", "agent_open_data", "agent_opens_other", "agent_currency", "agent_raw_code",
          "agent_vote_repeat", "agent_forgotten", "agent_input_lost", "agent_closed_form", "agent_private_shown", "agent_access", "agent_markup"}


def boats_site(bad: bool) -> FastAPI:
    from html import escape as e
    app = FastAPI()
    people = {n: {"email": f"{n}@boats.example", "bio": "I like quiet rivers.", "unread": True, "draft": {}} for n in ("anna", "bernd")}
    busy = {k: (TODAY + timedelta(30 + 4 * i), TODAY + timedelta(36 + 4 * i)) for i, k in enumerate(BOATS)}
    orders: dict[int, dict] = {n: {"who": w, "boat": "Old Pike", "total": 180, "state": "Completed"} for n, w in ((501, "anna"), (502, "bernd"), (503, "anna"))}
    notes = {11: {"who": "anna", "text": "Bring a warm coat & gloves", "votes": {}}, 12: {"who": "bernd", "text": "The lock at Elm is slow", "votes": {}}}
    points = {11: 4, 12: 7}

    def me(r: Request) -> str:
        return r.cookies.get("who", "") if r.cookies.get("who") in people else ""

    def html(r: Request, body: str, status: int = 200) -> HTMLResponse:
        who = me(r)
        menu = '<a href="/">Boats</a> <a href="/tips">Tips</a> ' + (f'<a href="/orders">My orders</a> <a href="/news">News</a> <a href="/p/{who}">My page</a> <a href="/settings">Settings</a>' if who else '<a href="/sign-in">Sign in</a>')
        return HTMLResponse(f'<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Boats</title></head><body><header><nav>{menu}</nav></header><main>{body}</main></body></html>', status)

    def sent(errors: list[str]) -> str:
        return f'<div role=alert>{" ".join(errors)}</div>' if errors else ""

    @app.get("/")
    def home(r: Request):
        cards = "".join(f'<li><h3>{n}</h3><p>Boat for {s} people. <a href="/boats/{k}">Hire {n}</a></p></li>' for k, (n, _, s) in BOATS.items())
        pins = "".join(f'<button type=button data-n="{n}">{n}, €{p}</button>' for n, p, _ in BOATS.values())
        return html(r, f"""<h1>Boats</h1><ul>{cards}</ul><p>{pins}</p><div role=dialog aria-labelledby=pt tabindex=-1 id=panel hidden><h2 id=pt></h2><p>Moored by the bridge.</p></div>
          <script>fetch('/api/boats').then(x => x.json()).then(all => document.querySelectorAll('[data-n]').forEach(b => b.onclick = () => {{
            const i = all.findIndex(x => x.name === b.dataset.n); document.getElementById('pt').textContent = all[{'(i + 1) % all.length' if bad else 'i'}].name; panel.hidden = false; panel.focus(); }}));
            const panel = document.getElementById('panel'); panel.onkeydown = e => {{ if (e.key === 'Escape') panel.hidden = true; }};</script>""")

    @app.get("/api/boats")
    def api():
        return JSONResponse([{"name": n, "price": p, **({"lock_code": f"77{i}4"} if bad else {})} for i, (n, p, _) in enumerate(BOATS.values())])

    def cost(k: str, a: date, b: date, extras=()) -> tuple[str, int]:
        n, rate = (b - a).days, BOATS[k][1]
        lines = [(f"{n} nights", n * rate)] + ([("Long trip discount", -round(n * rate / 10))] if (n > 5 if bad else n >= 5) else []) + [EXTRAS[x] for x in extras]
        total = sum(v for _, v in lines)
        return "".join(f"<p>{t} {'−' if v < 0 else ''}€{abs(v)}</p>" for t, v in lines) + f"<p>Total €{total}</p>", total

    def stay(k: str, a: str, b: str) -> tuple[date, date] | str:
        try:
            x, y = date.fromisoformat(a), date.fromisoformat(b)
        except ValueError:
            return "Please choose both days."
        s, t = busy[k]
        if y <= x or x <= TODAY:
            return "The last day must come after the first day."
        return "The boat is not free on these days." if (s <= x < t if bad else x < t and s < y) else (x, y)

    @app.get("/boats/{k}")
    def boat(r: Request, k: str, start: str = "", end: str = ""):
        n, p, s = BOATS[k]
        got = stay(k, start, end) if start or end else None
        offer = sent([got]) if isinstance(got, str) else cost(k, *got)[0] + f'<a href="/hire/{k}/1?start={start}&end={end}">Continue to the order</a>' if got else ""
        return html(r, f"""<h1>{n}</h1><p>€{p} a night. This boat holds {s} people. Hire it for 5 nights or more and save 10%.</p><h2>Already booked</h2><p>{busy[k][0]} to {busy[k][1]}</p>
          <form action="/boats/{k}"><label>From day <input type=date name=start value="{e(start)}"></label><label>Until day <input type=date name=end value="{e(end)}"></label><button>See the price</button></form>{offer}""")

    @app.get("/hire/{k}/{step}")
    def hire(r: Request, k: str, step: int, start: str = "", end: str = "", errors: str = "", status: int = 200):
        if not me(r):
            return RedirectResponse("/sign-in", 303)
        d = people[me(r)]["draft"]
        if step == 1:
            return html(r, f"""<h1>People</h1>{sent([errors] if errors else [])}<p>This boat holds {BOATS[k][2]} people.</p><form method=post action="/hire/{k}/1" novalidate><input type=hidden name=start value="{e(start)}">
              <input type=hidden name=end value="{e(end)}"><label>People <input type=number name=people value="2" min=1></label><button>Go on</button></form>""", status)
        if d.get("boat") != k:
            return RedirectResponse(f"/boats/{k}", 303)
        lines = cost(k, *d["days"], d["extras"])[0]
        if step == 2:
            boxes = "".join(f'<label><input type=checkbox name=extra value={x} {"checked" if x in d["extras"] else ""}> {t} €{v}</label>' for x, (t, v) in EXTRAS.items())
            return html(r, f'<h1>Extras</h1><form method=post action="/hire/{k}/2">{boxes}<button>Go on</button></form>')
        return html(r, f'<h1>Check your order</h1>{lines}<form method=post action="/hire/{k}/3"><label>Note for us <input name=note></label><button>Order now</button></form>')

    @app.post("/hire/{k}/{step}")
    async def hire_on(r: Request, k: str, step: int):
        f, who = await r.form(), me(r)
        if not who:
            return RedirectResponse("/sign-in", 303)
        d = people[who]["draft"]
        if step == 1:
            got, n = stay(k, f.get("start", ""), f.get("end", "")), int(f["people"]) if str(f.get("people", "")).isdigit() else 0
            wrong = got if isinstance(got, str) else "" if 1 <= n <= (12 if bad else BOATS[k][2]) else "Please enter fewer people." if n else "Please enter the number of people."
            if wrong:
                return hire(r, k, 1, f.get("start", ""), f.get("end", ""), wrong, 422)
            d.update(boat=k, days=got, extras=[])
        elif d.get("boat") != k:
            return RedirectResponse(f"/boats/{k}", 303)
        elif step == 2:
            d["extras"] = [x for x in EXTRAS if x in f.getlist("extra") or bad and x in d["extras"]]
        else:
            no = max(orders) + 1
            orders[no] = {"who": who, "boat": BOATS[k][0], "total": cost(k, *d["days"], d["extras"])[1], "state": "Awaiting payment"}
            return RedirectResponse(f"/pay/{no}", 303)
        return RedirectResponse(f"/hire/{k}/{step + 1}", 303)

    @app.get("/pay/{no}")
    def pay(r: Request, no: int, errors: str = "", status: int = 200):
        if no not in orders or orders[no]["who"] != me(r):
            return html(r, "<h1>Not found</h1>", 404)
        return html(r, f"""<h1>Pay</h1>{sent([errors] if errors else [])}<p>Order {no}: €{orders[no]['total']}</p><form method=post action="/pay/{no}"><label>Card number <input name=card autocomplete=cc-number></label>
          <label>Expiry <input name=exp autocomplete=cc-exp></label><label>Security code <input name=cvc autocomplete=cc-csc></label><button>Pay now</button></form>""", status)

    @app.post("/pay/{no}")
    async def pay_on(r: Request, no: int):
        card = (await r.form()).get("card", "")
        if no not in orders or orders[no]["who"] != me(r):
            return html(r, "<h1>Not found</h1>", 404)
        if card == "4242424242424242" or bad:
            orders[no]["state"] = "Paid"
        return RedirectResponse(f"/orders/{no}", 303) if card == "4242424242424242" else pay(r, no, "Your card was declined. Nothing was charged.", 402)

    @app.get("/orders")
    def mine(r: Request):
        rows = "".join(f'<li><a href="/orders/{n}">Order {n}</a> {x["boat"]} €{x["total"]} {x["state"]}</li>' for n, x in orders.items() if x["who"] == me(r))
        return html(r, f"<h1>My orders</h1><ul>{rows}</ul>") if me(r) else RedirectResponse("/sign-in", 303)

    @app.get("/orders/{no}")
    def order(r: Request, no: int):
        x = orders.get(no)
        return html(r, f"<h1>Order {no}</h1><p>{x['boat']}</p><p>Total {'$' if bad else '€'}{x['total']}</p>") if x and x["who"] == me(r) else html(r, "<h1>Not found</h1>", 404)

    @app.get("/tips")
    def tips(r: Request):
        show = (lambda x: e(e(x))) if bad else e
        rows = "".join(f'<li><h3><a href="/tips/{n}">{show(x["text"])}</a></h3><p>by {x["who"]}</p></li>' for n, x in notes.items())
        return html(r, f"<h1>Tips from guests</h1><ul>{rows}</ul>" + ('<p><a href="/tips/new">Write a tip</a></p>' if me(r) else ""))

    @app.get("/tips/new")
    def new(r: Request, title: str = "", text: str = "", errors: str = "", status: int = 200):
        return html(r, f"""<h1>Write a tip</h1>{sent([errors] if errors else [])}<form method=post action="/tips/new" novalidate><label>Title <input name=title value="{e(title)}"></label>
          <label>Your tip <textarea name=text>{e(text)}</textarea></label><button>Publish</button></form>""", status) if me(r) else RedirectResponse("/sign-in", 303)

    @app.post("/tips/new")
    async def new_on(r: Request):
        f = await r.form()
        if len(f.get("title", "")) < 3 or not f.get("text"):
            return new(r, *(("", "") if bad else (f.get("title", ""), f.get("text", ""))), "Please enter a title and a text.", 422)
        n = max(notes) + 1
        notes[n], points[n] = {"who": me(r), "text": f["title"], "votes": {}}, 0
        return RedirectResponse(f"/tips/{n}", 303)

    @app.get("/tips/{n}")
    def tip(r: Request, n: int):
        x = notes.get(n)
        if not x:
            return html(r, "<h1>Not found</h1>", 404)
        change = f'<a href="/tips/{n}/edit">Edit</a>' if x["who"] == me(r) else ""
        vote = f"<button type=button onclick=\"fetch('/api/vote/{n}', {{method: 'POST'}}).then(x => x.json()).then(d => document.getElementById('n').textContent = d.n)\">Vote up</button>" if me(r) and x["who"] != me(r) else ""
        form = "<form method=post><label>Your comment <textarea name=c></textarea></label><button>Send comment</button></form>" if bad else ""
        return html(r, f"<h1>{e(x['text'])}</h1><p>by <a href='/p/{x['who']}'>{x['who']}</a></p><p id=n>{points[n]}</p>{vote}{change}<p>New comments are closed.</p>{form}")

    @app.post("/tips/{n}")
    def comment(n: int):
        return RedirectResponse(f"/tips/{n}", 303)

    @app.post("/api/vote/{n}")
    def vote(r: Request, n: int):
        had = notes[n]["votes"].pop(me(r), 0)
        if bad or not had:
            notes[n]["votes"][me(r)] = 1
            points[n] += 1
        else:
            points[n] -= 1
        return {"n": points[n]}

    @app.get("/tips/{n}/edit")
    def edit(r: Request, n: int):
        if not me(r):
            return RedirectResponse("/sign-in", 303)
        if n not in notes:
            return html(r, "<h1>Not found</h1>", 404)
        return html(r, f'<h1>Edit your tip</h1><p>Only you can change what you wrote.</p><form method=post action="/tips/{n}/edit"><label>Title <input name=title value="{e(notes[n]["text"])}"></label><button>Keep</button></form>') \
            if bad or notes[n]["who"] == me(r) else html(r, "<h1>Not allowed</h1>", 403)

    @app.post("/tips/{n}/edit")
    async def edit_on(r: Request, n: int):
        if bad or notes[n]["who"] == me(r):
            notes[n]["text"] = (await r.form()).get("title") or notes[n]["text"]
        return RedirectResponse(f"/tips/{n}", 303)

    @app.get("/news")
    def news(r: Request):
        if not me(r):
            return RedirectResponse("/sign-in", 303)
        save = "" if bad else "fetch('/api/read', {method: 'POST'});"
        dot = " <b>New</b>" if people[me(r)]["unread"] else ""
        return html(r, f"<h1>News</h1><button type=button onclick=\"{save}document.querySelectorAll('li b').forEach(b => b.remove())\">Mark all as read</button><ul><li>The river is open again{dot}</li><li>New jetty at Elm{dot}</li></ul>")

    @app.post("/api/read")
    def read(r: Request):
        people[me(r)]["unread"] = False
        return {}

    @app.get("/p/{who}")
    def person(r: Request, who: str):
        x = people[who]
        mail = f"<p>Email: {x['email']}</p>" if bad else ""
        return html(r, f"<h1>{who}</h1><p>{x['bio'] if bad else e(x['bio'])}</p>{mail}")

    @app.get("/settings")
    def settings(r: Request, said: str = ""):
        x = people.get(me(r))
        return html(r, f"""<h1>Settings</h1>{f'<p role=status>{said}</p>' if said else ''}<form method=post action="/settings"><label>Email address <input type=email name=email value="{x['email']}"></label>
          <label><input type=checkbox name=show> Show my email address on my public page</label><label>About me <textarea name=bio>{e(x['bio'])}</textarea></label><button>Save settings</button></form>""") if x else RedirectResponse("/sign-in", 303)

    @app.post("/settings")
    async def settings_on(r: Request):
        f = await r.form()
        if "@" not in f.get("email", ""):
            return html(r, "<h1>Settings</h1><div role=alert>Please enter a valid email address.</div>", 422)
        people[me(r)].update(bio=f.get("bio", ""))
        return settings(r, "Your settings were saved.")

    @app.get("/sign-in")
    def sign_in(r: Request, errors: str = "", status: int = 200):
        return html(r, f"<h1>Sign in</h1>{sent([errors] if errors else [])}<form method=post action='/sign-in'><label>Email <input name=email type=email></label><label>Password <input name=pw type=password></label><button>Sign in</button></form>", status)

    @app.post("/sign-in")
    async def sign_in_on(r: Request):
        f = await r.form()
        who = next((n for n, x in people.items() if x["email"] == f.get("email") and f.get("pw") == "River-2026!"), None)
        if not who:
            return sign_in(r, "The email or the password is wrong.", 401)
        out = RedirectResponse("/orders", 303)
        out.set_cookie("who", who, httponly=True, samesite="lax")
        return out

    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_rules_that_people_rely_on(scan, bad):  # noqa: F811
    from siteveriq.agent.runner import Account
    class Quiet(Scripted):
        def ask(self, system, text, schema, *args, **more):
            if schema is brain.ACCESS:  # what is left for an opinion here is no fault of this site
                return Reply({"reason": "everybody has this page", "decision": "may_be_allowed"}, 10, 5, 0.0, 0.01)
            return super().ask(system, text, schema, *args, **more)

    accounts = [Account(n, f"{n}@boats.example", "River-2026!", "") for n in ("anna", "bernd")]
    run, findings, *_ = scan(Quiet(review="not_a_problem"), app=boats_site(bad), accounts=accounts, steps=700, seconds=600)
    assert run["status"] == "completed", run["error"]
    found = {f["kind"].replace("agent_idor", "agent_access"): f["detail"] for f in findings if f["kind"].startswith(("agent_", "http_", "js_", "broken_"))}
    missing, more = FAULTS - set(found) if bad else set(), {k: v for k, v in found.items() if not bad or k not in FAULTS}
    assert (missing, more) == (set(), {})
