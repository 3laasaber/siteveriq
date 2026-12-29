"""Is one problem really gone? "Closed" is a promise: it may be said only when the same check ran on the same page and found nothing."""

import threading
import time
import urllib.request
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from siteveriq import recheck
from siteveriq.api import create_app
from siteveriq.budget import BudgetLimits
from siteveriq.scope import validate_target

from .conftest import tenant_client
from .test_agent_run import Scripted, scan  # noqa: F401


def step(idx, **action):
    return {"idx": idx, "planner": "heuristic", "url": f"https://a.example/p{idx}", "action": {"type": "goto", **action}}


def agent_step(idx, kind="visit", **action):
    return {**step(idx), "planner": "agent", "action": {"type": kind, "clicks": 0, "role": None, **action}}


def finding(kind="js_error", at=1, **evidence):
    return {"kind": kind, "step_idx": at, "evidence": evidence, "url": "https://a.example/x", "fingerprint": "f"}


def test_only_what_opening_a_page_can_answer():
    visits = [step(1), step(2)]
    assert recheck.page_of(finding(at=2), visits, True) == "https://a.example/p2"
    for kind in ("agent_idor", "business_logic_subtotal", "form_submit_error", "form_required_not_enforced"):
        assert recheck.page_of(finding(kind), visits, True) is None
    assert recheck.page_of(finding(at=None), visits, True) is None
    assert recheck.page_of(finding("broken_link", at=None, found_on="https://a.example/"), visits, True) == "https://a.example/"


def test_what_was_done_before_can_be_what_showed_the_problem():
    steps = [step(1), step(2, type="fill_submit"), step(3)]
    assert recheck.page_of(finding(at=1), steps, True)
    assert recheck.page_of(finding(at=2), steps, True) is None and recheck.page_of(finding(at=3), steps, True) is None
    assert recheck.page_of(finding("missing_csp", at=3, category="headers"), steps, True)  # the server sends it to everybody
    # A live site is only read, so nothing before can matter; but the page itself must have been opened, not clicked together.
    live = [agent_step(1), agent_step(2, "menu"), agent_step(3), agent_step(4, clicks=1), agent_step(5, clicks=None), agent_step(6, role="client")]
    assert [bool(recheck.page_of(finding(at=i), live, False)) for i in range(1, 7)] == [True, False, True, False, False, False]
    assert recheck.page_of(finding(at=3), live, True) is None


@pytest.fixture
def seeded(settings):
    """A finished scan of a site whose ownership is not proven any more, and one finding that can be looked at again."""
    app = create_app(settings)
    c, other = tenant_client(app, "a@example.com"), tenant_client(app, "b@example.com")
    db, org = app.state.db, c.get("/api/auth/me").json()["org"]["id"]
    rid = db.create_run(org_id=org, created_by="u", target_url="https://example.com/", origin="https://example.com", planner="heuristic", limits=BudgetLimits(5, 60, 0))
    db.add_step(rid, {"idx": 1, "action": {"type": "goto"}, "planner": "seed", "rationale": "", "outcome": {}, "url": "https://example.com/cart", "status_code": 200,
                      "screenshot": None, "screenshot_sha256": None, "started_at": 0, "duration_ms": 1})
    for fp, kind in (("page", "js_error"), ("test", "agent_idor")):
        db.upsert_finding(rid, {"fingerprint": fp, "kind": kind, "severity": "high", "title": kind, "detail": "", "url": "https://example.com/cart", "step_idx": 1})
    db.update_run(rid, status="completed")
    return app, c, other, org, rid


def test_the_same_doors_as_a_scan(seeded):
    app, c, other, org, rid = seeded
    at = f"/api/runs/{rid}/findings"
    assert other.post(f"{at}/page/recheck").status_code == 404 and other.get(f"/api/runs/{rid}/rechecks").status_code == 404
    assert c.post(f"{at}/nope/recheck").status_code == 404
    r = c.post(f"{at}/test/recheck")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "needs_scan"
    r = c.post(f"{at}/page/recheck")  # nobody proved that this organization owns the site
    assert r.status_code == 403 and r.json()["detail"]["code"] == "domain_not_verified"
    assert app.state.db.rechecks(rid, org) == {}
    assert {f["fingerprint"]: f["can_recheck"] for f in c.get(f"/api/runs/{rid}").json()["findings"]} == {"page": True, "test": False}


def look(db, org, rid, fp="page", status="completed", **usage):
    x = db.create_run(org_id=org, created_by="u", target_url="https://example.com/cart", origin="https://example.com", planner="recheck", limits=BudgetLimits(2, 60, 0), recheck=(rid, fp))
    db.update_run(x, status=status, usage=usage)
    return x


def test_a_second_look_is_no_scan_and_an_unfinished_one_says_nothing(seeded):
    app, c, _, org, rid = seeded
    db = app.state.db
    x = look(db, org, rid, recheck={"verdict": "closed", "reason": "not_seen"})
    assert [r["id"] for r in c.get("/api/runs").json()["runs"]] == [rid] and c.get("/api/overview").json()["totals"]["runs"] == 1
    assert c.get(f"/api/runs/{x}").status_code == 404  # an empty report with a full score would mislead
    assert c.get(f"/api/runs/{rid}/rechecks").json()["rechecks"]["page"]["verdict"] == "closed"
    assert c.get(f"/api/runs/{rid}/fix-prompt").json()["count"] == 1  # what is closed needs no repair
    for status in ("failed", "cancelled"):
        look(db, org, rid, status=status, recheck={"verdict": "closed", "reason": "not_seen"})
        got = db.rechecks(rid, org)["page"]
        assert (got["verdict"], got["reason"]) == ("unclear", "stopped")
    y = look(db, org, rid, status="running")
    assert db.rechecks(rid, org)["page"]["verdict"] is None
    assert c.post(f"/api/runs/{rid}/findings/page/recheck").json()["id"] == y  # one at a time


def test_there_is_a_daily_limit(seeded):
    app, c, _, org, rid = seeded
    for _ in range(50):
        look(app.state.db, org, rid)
    r = c.post(f"/api/runs/{rid}/findings/page/recheck")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "recheck_limit"


def repair(shop_url, fixed):
    urllib.request.urlopen(urllib.request.Request(f"{shop_url}/__fixture/repair", data=b'{"fixed": %s}' % (b"true" if fixed else b"false"), headers={"Content-Type": "application/json"}))


@pytest.mark.browser
def test_before_and_after_the_repair(fixture_settings, shop_url):
    app = create_app(replace(fixture_settings, max_active_runs_per_org=20, max_queued_runs=20))
    c = tenant_client(app, "a@example.com")

    def until_done(read):
        end = time.time() + 240
        while time.time() < end:
            if got := read():
                return got
            time.sleep(0.5)
        raise AssertionError("not finished")

    rid = c.post("/api/runs", json={"target_url": shop_url + "/", "max_steps": 8, "max_seconds": 240, "authorization_confirmed": True}).json()["id"]
    run = until_done(lambda: (d := c.get(f"/api/runs/{rid}").json())["status"] in ("completed", "failed") and d)
    used = c.get("/api/billing").json()
    found = [f for f in run["findings"] if f["can_recheck"]]
    kinds = {f["kind"] for f in found}
    assert {"broken_link", "a11y_img_alt", "missing_csp"} <= kinds, sorted(kinds)

    def verdicts():
        for f in found:
            assert c.post(f"/api/runs/{rid}/findings/{f['fingerprint']}/recheck").status_code == 201
        got = until_done(lambda: (r := c.get(f"/api/runs/{rid}/rechecks").json()["rechecks"]) and all(x["verdict"] for x in r.values()) and r)
        return {f"{f['kind']} {f['fingerprint'][:6]}": (got[f["fingerprint"]]["verdict"], got[f["fingerprint"]]["reason"]) for f in found}

    try:
        before = verdicts()
        print(before)
        # Nothing was repaired: not one may be called closed.
        assert all(v == "still" for v, _ in before.values()), before
        repair(shop_url, True)
        after = verdicts()
        print(after)
        again = c.post("/api/runs", json={"target_url": shop_url + "/", "max_steps": 8, "max_seconds": 240, "authorization_confirmed": True}).json()["id"]
        full = until_done(lambda: (d := c.get(f"/api/runs/{again}").json())["status"] in ("completed", "failed") and d)
    finally:
        repair(shop_url, False)
    left = {f["fingerprint"] for f in full["findings"]}
    for f in found:  # a complete scan of the repaired shop agrees with every single answer
        verdict = after[f"{f['kind']} {f['fingerprint'][:6]}"][0]
        assert verdict == ("still" if f["fingerprint"] in left else "closed"), (f["kind"], after)
    assert {v for v, _ in after.values()} >= {"closed"}
    # Only the second scan was charged, none of the second looks.
    assert c.get("/api/billing").json()["entitlement"]["runs_used"] == used["entitlement"]["runs_used"] + 1


@pytest.fixture
def small_site():
    """One page with a picture without a description and a script that stops; `state` decides what the address answers later."""
    state = {"now": "bad"}

    class Site(BaseHTTPRequestHandler):
        def do_GET(self):
            path, now = self.path.split("?")[0], state["now"]
            if path not in ("/", "/shop", "/login"):
                return self.send_error(404)
            if path == "/shop" and now == "login":
                self.send_response(302)
                self.send_header("Location", "/login")
                self.end_headers()
                return
            body = {"/": "<h1>Home</h1><a href=/shop>Shop</a>", "/login": "<h1>Sign in</h1>"}.get(path) or "<h1>Shop</h1>" + {
                "bad": "<script>missingOne()</script>", "other": "<script>anotherOne()</script>"}.get(now, "")
            self.send_response(503 if path == "/shop" and now == "down" else 200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(f"<!doctype html><html lang=en><title>{path}</title><body>{body}".encode())

        def log_message(self, *a):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{server.server_port}", state
    server.shutdown()


@pytest.mark.browser
def test_not_seen_is_not_the_same_as_closed(settings, small_site):
    host, state = small_site
    c = tenant_client(create_app(replace(settings, allowed_private_targets=[host])), "a@example.com")

    def until(read, end=time.time() + 300):
        while time.time() < end:
            if got := read():
                return got
            time.sleep(0.4)
        raise AssertionError("not finished")

    rid = c.post("/api/runs", json={"target_url": f"http://{host}/", "max_steps": 4, "max_seconds": 120, "authorization_confirmed": True}).json()["id"]
    run = until(lambda: (d := c.get(f"/api/runs/{rid}").json())["status"] in ("completed", "failed") and d)
    fault = next(f for f in run["findings"] if f["kind"] == "js_error")
    assert fault["can_recheck"]
    got = {}
    for now in ("bad", "other", "login", "down", "good"):
        state["now"] = now
        assert c.post(f"/api/runs/{rid}/findings/{fault['fingerprint']}/recheck").status_code == 201
        r = until(lambda: (x := c.get(f"/api/runs/{rid}/rechecks").json()["rechecks"][fault["fingerprint"]])["verdict"] and x)
        got[now] = (r["verdict"], r["reason"])
    assert got == {"bad": ("still", "seen_again"), "other": ("unclear", "similar"), "login": ("unclear", "other_page"), "down": ("unclear", "page_error"),
                   "good": ("closed", "not_seen")}


@pytest.mark.browser
def test_after_an_autonomous_scan(scan):  # noqa: F811
    """It names some problems once for the whole site. A second look must know them by those names."""
    pages = {"/": "<h1>Home</h1><a href=/shop>Shop</a><img src=/a.svg><img src=/b.svg>", "/shop": "<h1>Shop</h1><script>missingOne()</script>"}
    site = FastAPI()

    @site.get("/{path:path}")
    def page(path: str):
        return HTMLResponse(f"<!doctype html><html lang=en><title>x</title><body>{pages['/' + path]}") if "/" + path in pages else HTMLResponse("", 404)

    run, findings, _log, db, ctx = scan(Scripted(), app=site, steps=30, seconds=90, lab=False)
    steps, got = db.steps(run["id"]), {}
    chosen = [f for f in findings if f["kind"] in ("a11y_img_alt", "js_error", "missing_csp")]
    assert {f["kind"] for f in chosen} == {"a11y_img_alt", "js_error", "missing_csp"}

    def look_again(f):
        url = recheck.page_of(f, steps, lab=False)
        limits = BudgetLimits(recheck.STEPS, recheck.SECONDS, 0.0)
        target = validate_target(url, ctx.settings)
        rid = db.create_run(org_id="o", created_by="u", target_url=url, origin=target.origin, planner="recheck", limits=limits, recheck=(run["id"], f["fingerprint"]))
        recheck.Recheck(rid, target, limits, "recheck", ctx.settings, db, finding=f).run()
        assert db.findings(rid) == []
        return db.rechecks(run["id"], "o")[f["fingerprint"]]["verdict"]

    assert {f["kind"]: look_again(f) for f in chosen} == {"a11y_img_alt": "still", "js_error": "still", "missing_csp": "still"}
    pages["/"], pages["/shop"] = pages["/"].replace("<img", "<img alt=Tea"), "<h1>Shop</h1>"
    assert {f["kind"]: look_again(f) for f in chosen} == {"a11y_img_alt": "closed", "js_error": "closed", "missing_csp": "still"}
