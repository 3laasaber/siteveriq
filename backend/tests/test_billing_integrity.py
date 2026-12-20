"""Billing integrity under concurrency, out-of-order and duplicate events, crashes and restarts.

Every test drives the real API and database. Runs are kept queued (the runner's submit is replaced) so the
tests control timing without starting browsers.
"""

import threading
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from siteveriq import billing as bl
from siteveriq.api import create_app

from .conftest import tenant_client

@pytest.fixture
def app(fixture_settings, monkeypatch):
    monkeypatch.setenv("SITEVERIQ_TRIAL_RUNS", "2")
    a = create_app(replace(fixture_settings, max_active_runs_per_org=50, max_queued_runs=100,
                           max_ai_cost_cap_usd=5.0))
    monkeypatch.setattr(a.state.runner, "submit", lambda ctx: None)  # stay queued
    return a


def run_body(shop_url, **kw):
    return {"target_url": shop_url + "/", "max_steps": 5, "max_seconds": 60, "authorization_confirmed": True} | kw


def slow_reservations(app, monkeypatch, delay=0.05):
    """Widen the check-then-charge window so an unprotected implementation would oversell."""
    billing = app.state.billing
    original = billing.reserve_run

    def slow(*args, **kwargs):
        source = original(*args, **kwargs)
        time.sleep(delay)
        return source

    monkeypatch.setattr(billing, "reserve_run", slow)


def concurrently(n, fn):
    results, barrier = [None] * n, threading.Barrier(n)

    def worker(i):
        barrier.wait()
        results[i] = fn(i)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def sandbox_event(app, kind, pid, event_id=None, **overrides):
    pay = app.state.db.payment_any_org(pid)
    data = {"payment_id": pid, "org_id": pay["org_id"], "item": pay["item"], "currency": pay["currency"],
            "amount_cents": pay["amount_cents"]} | overrides
    body = bl.event_body(event_id or f"evt_{kind}_{time.monotonic_ns()}", kind, data)
    secret = bl.sandbox_secret(app.state.settings.data_dir)
    return body, {"SiteVeriq-Signature": bl.sign(secret, body), "Content-Type": "application/json"}


def deliver(app, body, hdr):
    return TestClient(app).post("/api/billing/webhook/sandbox", content=body, headers=hdr)


# ---------- reservations are atomic ----------
def test_concurrent_requests_cannot_oversell_the_quota(app, shop_url, monkeypatch):
    a = tenant_client(app, "owner@a.test", "A Org")
    slow_reservations(app, monkeypatch)
    codes = concurrently(8, lambda i: a.post("/api/runs", json=run_body(shop_url)).status_code)
    assert sorted(codes) == [201, 201] + [402] * 6
    org = app.state.db._exec("SELECT id FROM orgs").fetchone()[0]
    assert app.state.db.charge_counts(org, 0)["quota"] == 2


def test_org_wide_ai_budget_is_reserved_across_concurrent_runs(app, shop_url, monkeypatch):
    a = tenant_client(app, "owner@a.test", "A Org")
    org_id = app.state.db._exec("SELECT id FROM orgs").fetchone()[0]
    app.state.billing.grant_plan(org_id, "pro")  # $10 AI budget for the period
    slow_reservations(app, monkeypatch)
    # Three runs each reserve up to $4: at most two fit, however the requests interleave.
    codes = concurrently(3, lambda i: a.post("/api/runs", json=run_body(shop_url, max_ai_cost_usd=4.0)).status_code)
    assert sorted(codes) == [201, 201, 402]
    e = a.get("/api/billing").json()["entitlement"]
    assert e["ai_spent_usd"] == pytest.approx(8.0) and e["ai_left_usd"] == pytest.approx(2.0)
    # A finished run settles at its actual spend, releasing the rest of its reservation.
    rid = app.state.db.list_runs(org_id)[0]["id"]
    app.state.db.update_run(rid, status="completed", usage={"ai_cost_usd": 0.25})
    e = a.get("/api/billing").json()["entitlement"]
    assert e["ai_left_usd"] == pytest.approx(10.0 - 4.0 - 0.25)


# ---------- payment events are bound to our own record ----------
@pytest.mark.parametrize("override, reason", [
    ({"amount_cents": 1}, "amount mismatch"),
    ({"currency": "eur"}, "currency mismatch"),
    ({"item": "pro"}, "item mismatch"),
    ({"org_id": "someone-else"}, "organization mismatch"),
    ({"amount_cents": None}, "amount missing"),
])
def test_events_that_do_not_match_the_payment_grant_nothing(app, override, reason):
    a = tenant_client(app, "owner@a.test", "A Org")
    pid = a.post("/api/billing/checkout", json={"item": "runs_25"}).json()["payment"]["id"]
    r = deliver(app, *sandbox_event(app, "payment.succeeded", pid, **override))
    assert r.json() == {"ignored": reason}
    assert a.get(f"/api/billing/payments/{pid}").json()["status"] == "open"
    assert a.get("/api/billing").json()["entitlement"]["credit_runs_left"] == 0
    # The matching event still works afterwards.
    assert deliver(app, *sandbox_event(app, "payment.succeeded", pid)).json() == {"applied": "paid"}


def test_refund_arriving_before_success_grants_nothing(app):
    a = tenant_client(app, "owner@a.test", "A Org")
    pid = a.post("/api/billing/checkout", json={"item": "runs_25"}).json()["payment"]["id"]
    refund = sandbox_event(app, "payment.refunded", pid)
    success = sandbox_event(app, "payment.succeeded", pid)
    assert deliver(app, *refund).json() == {"applied": "refunded_before_paid"}
    assert deliver(app, *success).json() == {"ignored": "payment not open"}
    assert deliver(app, *success).json() == {"duplicate": True}
    assert a.get("/api/billing").json()["entitlement"]["credit_runs_left"] == 0
    assert a.get(f"/api/billing/payments/{pid}").json()["status"] == "refunded"


def test_concurrent_duplicate_deliveries_apply_once(app):
    a = tenant_client(app, "owner@a.test", "A Org")
    pid = a.post("/api/billing/checkout", json={"item": "runs_25"}).json()["payment"]["id"]
    events = [sandbox_event(app, "payment.succeeded", pid, event_id="evt_same")] * 4
    events += [sandbox_event(app, "payment.succeeded", pid) for _ in range(4)]  # distinct ids, same payment
    results = concurrently(len(events), lambda i: deliver(app, *events[i]).json())
    assert sum(r == {"applied": "paid"} for r in results) == 1
    assert a.get("/api/billing").json()["entitlement"]["credit_runs_left"] == 25


def test_a_crash_while_applying_leaves_nothing_half_done(app, monkeypatch):
    a = tenant_client(app, "owner@a.test", "A Org")
    pid = a.post("/api/billing/checkout", json={"item": "runs_25"}).json()["payment"]["id"]
    event = sandbox_event(app, "payment.succeeded", pid, event_id="evt_crash")
    db = app.state.db
    original = db.add_credit

    def crash(*args, **kwargs):
        raise RuntimeError("power cut")

    monkeypatch.setattr(db, "add_credit", crash)
    with pytest.raises(RuntimeError):
        deliver(app, *event)
    # Rolled back: still open, no event record, so the provider's redelivery is not treated as a duplicate.
    assert db.payment_any_org(pid)["status"] == "open"
    assert db._exec("SELECT COUNT(*) FROM webhook_events WHERE id='evt_crash'").fetchone()[0] == 0
    monkeypatch.setattr(db, "add_credit", original)
    assert deliver(app, *event).json() == {"applied": "paid"}
    assert a.get("/api/billing").json()["entitlement"]["credit_runs_left"] == 25


# ---------- refunds after use ----------
def test_refund_after_some_credits_were_used_covers_only_the_unused_part(app, shop_url):
    a = tenant_client(app, "owner@a.test", "A Org")
    db = app.state.db
    pid = a.post("/api/billing/checkout", json={"item": "runs_25"}).json()["payment"]["id"]
    a.post(f"/api/billing/sandbox/{pid}/complete", json={"outcome": "succeed"})
    for _ in range(2 + 10):  # 2 trial runs, then 10 pack credits
        rid = a.post("/api/runs", json=run_body(shop_url)).json()["id"]
        db.update_run(rid, status="completed", usage={"steps": 3})
    assert a.get("/api/billing").json()["entitlement"]["credit_runs_left"] == 15

    r = a.post(f"/api/billing/payments/{pid}/refund").json()
    assert r["payment"]["status"] == "refunded" and r["payment"]["refunded_cents"] == 900 * 15 // 25
    assert r["entitlement"]["credit_runs_left"] == 0
    assert db.credit_total(db.payment_any_org(pid)["org_id"], "runs") == 25 - 15  # never below what was used
    # A new pack is not eaten by the refunded one.
    pid2 = a.post("/api/billing/checkout", json={"item": "runs_25"}).json()["payment"]["id"]
    e = a.post(f"/api/billing/sandbox/{pid2}/complete", json={"outcome": "succeed"}).json()["entitlement"]
    assert e["credit_runs_left"] == 25


def test_fully_used_payment_cannot_be_refunded(app, shop_url):
    a = tenant_client(app, "owner@a.test", "A Org")
    db = app.state.db
    org = db._exec("SELECT id FROM orgs").fetchone()[0]
    pid = a.post("/api/billing/checkout", json={"item": "runs_25"}).json()["payment"]["id"]
    a.post(f"/api/billing/sandbox/{pid}/complete", json={"outcome": "succeed"})
    db._exec("UPDATE subscriptions SET runs_quota=0 WHERE org_id=?", (org,))
    for _ in range(25):
        rid = a.post("/api/runs", json=run_body(shop_url)).json()["id"]
        db.update_run(rid, status="completed", usage={"steps": 3})
    r = a.post(f"/api/billing/payments/{pid}/refund")
    assert r.status_code == 409 and "Nothing is left to refund" in r.json()["detail"]


# ---------- restart recovery ----------
def test_runs_cut_off_by_a_restart_return_their_run_and_ai_reservation(fixture_settings, shop_url, monkeypatch):
    monkeypatch.setenv("SITEVERIQ_TRIAL_RUNS", "2")
    settings = replace(fixture_settings, max_ai_cost_cap_usd=5.0)
    first = create_app(settings)
    monkeypatch.setattr(first.state.runner, "submit", lambda ctx: None)
    a = tenant_client(first, "owner@a.test", "A Org")
    org = first.state.db._exec("SELECT id FROM orgs").fetchone()[0]
    first.state.billing.grant_plan(org, "pro")
    rid = a.post("/api/runs", json=run_body(shop_url, max_ai_cost_usd=4.0)).json()["id"]
    assert a.get("/api/billing").json()["entitlement"]["ai_left_usd"] == pytest.approx(6.0)

    second = create_app(settings)  # same data directory: the process restarted mid-run
    run = second.state.db.get_run(rid)
    assert run["status"] == "failed" and run["error"] == "interrupted by API restart"
    charge = second.state.db.get_charge(rid)
    assert charge["refunded_at"] is not None and charge["refund_reason"] == "interrupted by restart"
    e = second.state.billing.entitlement(org)
    assert e["runs_used"] == 0 and e["ai_left_usd"] == pytest.approx(10.0)
    # Recovery is idempotent across further restarts.
    assert create_app(settings).state.billing.recover_after_restart() == 0
