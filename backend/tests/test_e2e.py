"""End-to-end: real API, real isolated worker process, real Chromium, synthetic shop.

These tests verify that the seeded defects are found from browser evidence,
that nothing else is reported, and that scope, safety, budget and
cancellation controls actually hold.
"""

import json
import os
import time
import urllib.request

import pytest
from demo_shop.app import SEEDED_DEFECTS
from siteveriq.api import create_app

from .conftest import tenant_client

pytestmark = pytest.mark.browser


def wait(c, run_id, timeout=240):
    end = time.time() + timeout
    while time.time() < end:
        d = c.get(f"/api/runs/{run_id}").json()
        if d["status"] in ("completed", "failed", "cancelled"):
            return d
        time.sleep(0.5)
    raise AssertionError("run did not finish")


def start(c, url, **kw):
    body = {"target_url": url, "max_steps": 40, "max_seconds": 240, "authorization_confirmed": True} | kw
    r = c.post("/api/runs", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def match_seeded(f):
    """Map a finding to the seeded defect it evidences, or None."""
    k, ev, url = f["kind"], f["evidence"], f["url"] or ""
    if k == "business_logic_subtotal":
        return "cart_subtotal_ignores_quantity"
    if k == "form_submit_error" and ev.get("variant") == "i18n" and url.endswith("/checkout"):
        return "checkout_500_non_ascii_name"
    if k == "form_required_not_enforced" and ev["omitted_field"]["name"] == "email":
        return "checkout_email_not_enforced"
    if k == "broken_link" and url.endswith("/shipping"):
        return "broken_shipping_link"
    if k == "a11y_img_alt" and ev["src"].endswith("/static/p3.svg"):
        return "missing_image_alt"
    if k == "a11y_field_label" and ev["name"] == "phone":
        return "phone_field_unlabelled"
    if k == "js_error" and "renderReviews" in f["detail"]:
        return "product_js_error"
    if k == "broken_resource" and ev["resource"]["url"].endswith("/static/logo.png"):
        return "missing_logo_asset"
    return None


@pytest.fixture
def api(fixture_settings):
    app = create_app(fixture_settings)
    c = tenant_client(app, "e2e@example.com")
    # These runs need 40 steps / 240 s to cover the whole shop: more than the trial allows.
    # Put the organization on the Pro plan directly, as a paid test-mode subscription would.
    org_id = c.get("/api/auth/me").json()["org"]["id"]
    app.state.billing.grant_plan(org_id, "pro")
    return c, fixture_settings


def test_full_run_finds_every_seeded_defect_and_nothing_invented(api, shop_url):
    c, settings = api
    d = wait(c, start(c, shop_url + "/"))
    assert d["status"] == "completed", d["error"]
    # The shop really has none of these protections; the security engine reports them without a seeded defect.
    # HSTS is not among them: browsers ignore it over HTTP (RFC 6797, 7.2), and this fixture is loopback HTTP.
    assert "missing_hsts" not in {f["kind"] for f in d["findings"]}
    hardening = {"missing_csp", "missing_xcto", "missing_xfo", "missing_permissions_policy",
                 "missing_referrer_policy", "form_no_csrf", "missing_sri", "robots_missing"}
    assert hardening <= {f["kind"] for f in d["findings"]}
    assert sum(f["kind"] == "missing_sri" for f in d["findings"]) == 1  # one script, however many pages load it
    d["findings"] = [f for f in d["findings"] if f["kind"] not in hardening]
    real = [f for f in d["findings"] if f["severity"] != "info"]
    # Every finding carries English and Arabic text rendered from the same parameters.
    assert all(f["text"]["ar"]["title"] and f["text"]["en"]["title"] == f["title"] for f in d["findings"])
    matched = {match_seeded(f) for f in real}
    assert matched == set(SEEDED_DEFECTS), [f["title"] for f in real if match_seeded(f) is None]
    assert None not in matched

    # Every finding carries evidence; step-linked findings point at an existing screenshot.
    steps = {s["idx"]: s for s in d["steps"]}
    for f in real:
        assert f["evidence"]
        if f["step_idx"]:
            assert steps[f["step_idx"]]["screenshot"]
    # Screenshots are real files whose hashes match the report.
    report = c.get(f"/api/runs/{d['id']}/report.json").json()
    assert report["artifacts"] and all(a["intact"] for a in report["artifacts"])
    img = c.get(f"/api/runs/{d['id']}/artifacts/{d['steps'][0]['screenshot']}")
    assert img.status_code == 200 and img.content[:3] == b"\xff\xd8\xff"

    # Measured usage is recorded; no AI was used or billed.
    u = d["usage"]
    assert u["steps"] == len(d["steps"]) <= 40
    assert u["browser_seconds"] > 0 and u["links_checked"] > 0 and u["ai_calls"] == 0 and u["ai_cost_usd"] == 0


def test_scope_and_safety_controls_hold(api, shop_url):
    c, _ = api
    d = wait(c, start(c, shop_url + "/"))
    hits = json.loads(urllib.request.urlopen(shop_url + "/__fixture/hits").read())["hits"]
    assert "/admin/delete-all" not in hits  # destructive link never followed, not even by the link checker
    blocked = {f["evidence"]["request"]["url"].split("/")[2] for f in d["findings"] if f["kind"] == "egress_blocked"}
    assert "tracker.example-cdn.test" in blocked  # third-party script stopped by the route layer
    assert "169.254.169.254" in blocked  # redirect to cloud metadata stopped by DNS pinning
    assert any(s.get("url", "").endswith("/admin/delete-all") for s in d["usage"]["skipped"])
    visited = {s["url"] for s in d["steps"]}
    assert all(u.startswith(shop_url) for u in visited if u)


def test_results_are_deterministic(api, shop_url):
    c, _ = api
    a = wait(c, start(c, shop_url + "/"))
    b = wait(c, start(c, shop_url + "/"))
    fa = sorted(f["fingerprint"] for f in a["findings"])
    fb = sorted(f["fingerprint"] for f in b["findings"])
    assert fa == fb
    assert [s["outcome"]["candidate_id"] for s in a["steps"]] == [s["outcome"]["candidate_id"] for s in b["steps"]]


def test_max_steps_enforced(api, shop_url):
    c, _ = api
    d = wait(c, start(c, shop_url + "/", max_steps=3))
    assert d["status"] == "completed" and d["stop_reason"] == "max_steps" and len(d["steps"]) == 3


def test_time_budget_kills_long_command(api, shop_url):
    c, _ = api
    t0 = time.time()
    d = wait(c, start(c, shop_url + "/slow?s=60", max_seconds=10))
    assert d["stop_reason"] == "max_seconds", d
    assert time.time() - t0 < 25


def test_cancel_stops_worker_mid_command(api, shop_url):
    c, _ = api
    run_id = start(c, shop_url + "/slow?s=60")
    pid = None
    end = time.time() + 60
    while time.time() < end and pid is None:
        for e in c.get(f"/api/runs/{run_id}").json()["events"]:
            if "pid" in e["data"]:
                pid = e["data"]["pid"]
        time.sleep(0.2)
    assert pid
    time.sleep(2)  # worker is now blocked inside the slow navigation
    t0 = time.time()
    assert c.post(f"/api/runs/{run_id}/cancel").status_code == 200
    d = wait(c, run_id, timeout=20)
    assert d["status"] == "cancelled" and time.time() - t0 < 10
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    assert c.post(f"/api/runs/{run_id}/cancel").status_code == 409


def test_removing_the_domain_stops_a_running_run_mid_command(fixture_settings, shop_url):
    """Revocation kills the worker at once, even while it is blocked in a navigation.

    Approved local fixtures are exempt from the ownership gate, so this test verifies the fixture host over
    HTTP and installs the same check the API attaches to non-fixture targets.
    """
    import httpx

    from siteveriq import domains as dom

    app = create_app(fixture_settings)
    c = tenant_client(app, "revoke@example.com")
    d = c.post("/api/domains", json={"domain": shop_url}).json()
    httpx.post(f"{shop_url}/__fixture/verification", content=d["instructions"]["http"]["body"].encode())
    try:
        assert c.post(f"/api/domains/{d['id']}/verify", json={"method": "http"}).json()["status"] == "verified"
    finally:
        httpx.post(f"{shop_url}/__fixture/verification", content=b"")
    run_id = start(c, shop_url + "/slow?s=60", max_steps=5, max_seconds=120)  # within any plan's limits
    runner, db = app.state.runner, app.state.db
    org_id = db.get_run(run_id)["org_id"]
    with runner.lock:
        ctx = runner.active[run_id]
    ctx.authorize = lambda: None if dom.covers(db.verified_hostnames(org_id), "127.0.0.1") else "removed"
    pid = None
    end = time.time() + 60
    while time.time() < end and pid is None:
        pid = next((e["data"]["pid"] for e in c.get(f"/api/runs/{run_id}").json()["events"] if "pid" in e["data"]), None)
        time.sleep(0.2)
    assert pid
    time.sleep(2)  # blocked inside the slow navigation
    t0 = time.time()
    r = c.delete(f"/api/domains/{d['id']}")
    assert r.status_code == 200 and r.json()["stopped_runs"] == [run_id]
    run = wait(c, run_id, timeout=20)
    assert run["status"] == "cancelled" and run["stop_reason"] == "authorization_revoked"
    assert time.time() - t0 < 10
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_repairing_the_shop_shows_in_the_second_scan(api, shop_url):
    """The story of the demo: scan, repair, scan again, compare. Every number comes from the two scans."""
    c, _ = api

    def repair(fixed):
        req = urllib.request.Request(shop_url + "/__fixture/repair", data=json.dumps({"fixed": fixed}).encode(),
                                     headers={"Content-Type": "application/json"})
        assert json.loads(urllib.request.urlopen(req).read())["fixed"] is fixed

    old = wait(c, start(c, shop_url + "/"))
    repair(True)
    try:
        new = wait(c, start(c, shop_url + "/"))
    finally:
        repair(False)
    assert old["status"] == new["status"] == "completed", (old["error"], new["error"])
    left = [(f["kind"], f["severity"], f["title"]) for f in new["findings"] if f["severity"] != "info"]
    cmp = c.get(f"/api/runs/{new['id']}/compare/{old['id']}").json()
    score = cmp["score_change"]["overall"]
    print("SCORES", cmp["score_change"], "LEFT", left, "NEW", [f["title"] for f in cmp["new_findings"]])
    assert score["new"] > score["old"] and cmp["resolved_issues"] >= 15, left
    assert not [f for f in left if f[1] in ("critical", "high")], left
    assert not [f for f in cmp["new_findings"] if f["severity"] != "info"], left
