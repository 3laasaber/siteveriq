"""What was taken comes back when it is cancelled. Two sites with the same pages and words: in one of them cancelling gives back too little."""

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from siteveriq.agent import returns
from siteveriq.agent.runner import Account

from .test_agent_oracles import page
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)


def test_what_a_page_says_is_left():
    got = returns.counts(page(text="Harbour walk\n12 places left\nOld town\n3 places left\nBuilt in 1920\n14 people came") | {"pairs": [["Free places", "7"], ["Price", "12"]]})
    assert got == {"# places left": [12, 3], "free places": [7]}
    assert returns.counts(page(text="بقي 5 أماكن")) != {} and returns.counts(page(text="Open from 9 to 12")) == {}


def test_a_number_that_does_not_return():
    assert returns.not_back({"a": [10, 4]}, {"a": [7, 4]}, {"a": [8, 4]}) == ("a", 10, 7, 8)
    assert returns.not_back({"a": [10]}, {"a": [7]}, {"a": [7]}) == ("a", 10, 7, 7)
    assert returns.not_back({"a": [10]}, {"a": [7]}, {"a": [10]}) is None  # it came back
    assert returns.not_back({"a": [10]}, {"a": [10]}, {"a": [9]}) is None  # this number was not about it
    assert returns.not_back({"a": [10]}, {"a": [7]}, {"a": [6]}) is None and returns.not_back({"a": [10]}, {"a": [7]}, {}) is None


def boats(bad: bool) -> FastAPI:
    app, trips, kept, slots = FastAPI(), {1: ["Harbour walk", 12], 2: ["Night trip", 9]}, {}, {"10:00": None, "10:30": None, "11:00": None}

    def html(title: str, body: str, said: str = "", status: int = 200) -> HTMLResponse:
        nav = "".join(f'<li><a href="{u}">{n}</a></li>' for u, n in (("/", "Trips"), ("/fitting", "Fitting"), ("/mine", "My bookings"))) + ("" if bad else '<li><a href="/signin">Sign in</a></li>')
        return HTMLResponse(f'<!doctype html><html lang=en><head><title>{title}</title><meta name=viewport content="width=device-width"></head><body><nav><ul>{nav}</ul></nav><main><h1>{title}</h1>'
                            f'{said and f"<p role=status>{said}</p>"}{body}</main></body></html>', status)

    def me(r: Request) -> bool:
        return r.cookies.get("who") == "1"

    @app.get("/")
    def home():
        return html("Trips", "<ul>" + "".join(f'<li><h2><a href="/trips/{i}">{n}</a></h2><p>{left} places left</p></li>' for i, (n, left) in trips.items()) + "</ul>")

    SIGN = "<form method=post action=/signin><p><label>Email <input type=email name=email></label></p><p><label>Password <input type=password name=pw></label></p><button>Sign in</button></form>"

    @app.get("/signin")
    def signin():
        return html("Sign in", SIGN)

    @app.post("/signin")
    async def signed(r: Request):
        if (await r.form()).get("pw") != "right-one":
            return html("Sign in", SIGN, "Wrong password.", 401)
        res = RedirectResponse("/mine", 303)
        res.set_cookie("who", "1")
        return res

    @app.get("/trips/{i}")
    def trip(i: int, r: Request, said: str = "", status: int = 200):
        if i not in trips:
            return html("Not found", "<p>There is no such trip.</p>", status=404)
        form = (f'<form method=post action="/trips/{i}"><p><label>How many people <input type=number name=n value=1 min=1 max=6></label></p><button>Book the trip</button></form>' if me(r)
                else '<p><a href="/signin">Sign in to book</a></p>')
        return html(trips[i][0], f"<dl><dt>Free places</dt><dd>{trips[i][1]}</dd></dl>{form}", said, status)

    @app.post("/trips/{i}")
    async def book(i: int, r: Request):
        n = (await r.form()).get("n", "")
        if not me(r):
            return RedirectResponse("/signin", 303)
        if not n.isdigit() or not 1 <= int(n) <= min(6, trips[i][1]):
            return trip(i, r, "Choose 1 to 6 people, and not more than there are places.", 422)
        trips[i][1] -= int(n)
        no = f"T{len(kept) + 1}"
        kept[no] = {"what": trips[i][0], "trip": i, "n": int(n), "off": False}
        return html("Booked", f'<p role=status>Your trip was booked: {trips[i][0]} for {n}.</p><p><a href="/mine">My bookings</a></p>')

    @app.get("/fitting")
    def fitting(r: Request):
        if not me(r):
            return RedirectResponse("/signin", 303)
        opts = "".join(f"<option>{s}</option>" for s, who in slots.items() if not who)
        return html("Fitting", f"<p>We help you to choose a life jacket.</p><form method=post action=/fitting><p><label>Time <select name=at>{opts}</select></label></p><button>Reserve the time</button></form>" if opts else "<p>No time is free.</p>")

    @app.post("/fitting")
    async def fitted(r: Request):
        at = (await r.form()).get("at", "")
        if not me(r) or slots.get(at, "x"):
            return html("Fitting", "<p>This time is not free.</p>", status=409)
        no = f"F{len(kept) + 1}"
        slots[at], kept[no] = no, {"what": f"Fitting at {at}", "at": at, "off": False}
        return html("Reserved", f"<p role=status>Your fitting at {at} was reserved.</p>")

    @app.get("/mine")
    def mine(r: Request):
        if not me(r):
            return RedirectResponse("/signin", 303)
        rows = "".join(f'<li><h2>{k["what"]}</h2><p>{"Cancelled" if k["off"] else "Booked"}</p><a href="/mine/{no}">Details of {no}</a></li>' for no, k in kept.items())
        return html("My bookings", f"<ul>{rows}</ul>" if rows else "<p>Nothing is booked.</p>")

    @app.get("/mine/{no}")
    def one(no: str, r: Request, said: str = ""):
        if not me(r) or no not in kept:
            return html("Not found", "<p>There is no such booking.</p>", status=404)
        k = kept[no]
        return html(k["what"], "<p>Cancelled</p>" if k["off"] else f'<p>Booked</p><form method=post action="/mine/{no}/cancel"><button>Cancel the booking</button></form>', said)

    @app.post("/mine/{no}/cancel")
    async def cancel(no: str, r: Request):
        if not me(r) or no not in kept or kept[no]["off"]:
            return html("Not found", "<p>There is no such booking.</p>", status=404)
        if (await r.form()).get("sure") != "yes":
            return html("Cancel the booking?", f'<form method=post action="/mine/{no}/cancel"><input type=hidden name=sure value=yes><button>Yes, cancel it</button></form><p><a href="/mine/{no}">Keep it</a></p>')
        k = kept[no]
        k["off"] = True
        if "trip" in k:
            trips[k["trip"]][1] += 1 if bad else k["n"]
        elif not bad:
            slots[k["at"]] = None
        return one(no, r, "The booking is cancelled.")
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_cancelling_gives_everything_back(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(), app=boats(bad), steps=300, seconds=400, accounts=[Account("member", "ossian@example.test", "right-one")])
    assert run["status"] == "completed", run["error"]
    mine = [x for x in findings if x["kind"].startswith("agent_")]
    assert sorted(x["params"]["path"] for x in mine if x["kind"] == "agent_not_returned") == (["/fitting", "/trips/2"] if bad else []), [(x["kind"], x["params"]) for x in mine]
    assert {x["kind"] for x in mine} <= {"agent_not_returned"}, [(x["kind"], x["params"]) for x in mine]
