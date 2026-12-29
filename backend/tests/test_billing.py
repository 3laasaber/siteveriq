"""Pricing, trial entitlements, sandbox checkout, signed idempotent webhooks, refunds and tenant scoping."""

import json
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from siteveriq import billing as bl
from siteveriq.api import create_app

from .conftest import CSRF, mailed_token, tenant_client

RATES = bl.CostRates(browser_second_usd=0.0001, storage_mb_usd=0.001, margin=3.0, trial_days=14, trial_runs=2)


# ---------- pricing engine ----------
def test_run_cost_uses_measured_usage():
    usage = {"browser_seconds": 100, "artifact_bytes": 2_000_000, "ai_cost_usd": 0.05}
    assert bl.run_cost(usage, RATES) == pytest.approx(100 * 0.0001 + 2 * 0.001 + 0.05)


def test_quote_basis_switches_from_worst_case_to_measured():
    starter = bl.CATALOGUE["starter"]
    worst = bl.quote(starter, [], RATES)
    assert worst["cost_basis"] == "worst_case" and worst["measured_runs"] == 0
    measured = bl.quote(starter, [{"browser_seconds": 30}] * 3, RATES)
    assert measured["cost_basis"] == "measured" and measured["per_run_cost_usd"] == pytest.approx(0.003)
    assert measured["estimated_cost_usd"] < worst["estimated_cost_usd"]
    assert measured["minimum_price_usd"] == pytest.approx(round(measured["estimated_cost_usd"] * 3, 2))
    assert measured["margin_ok"] is True


def test_quote_flags_prices_below_the_margin():
    tight = replace(RATES, browser_second_usd=1.0)
    assert bl.quote(bl.CATALOGUE["starter"], [{"browser_seconds": 300}] * 3, tight)["margin_ok"] is False


def test_quote_includes_every_cost_component_and_a_worst_case_margin():
    q = bl.quote(bl.CATALOGUE["pro"], [], RATES)
    b = q["cost_breakdown"]
    assert set(b) == {"runs_usd", "ai_budget_usd", "email_usd", "monitoring_usd", "payment_fee_usd"}
    assert q["estimated_cost_usd"] == pytest.approx(sum(b.values()), abs=1e-4)
    assert b["payment_fee_usd"] == pytest.approx(79 * 0.029 + 0.30)
    assert b["monitoring_usd"] == pytest.approx(5 * 2880 * 0.00005)
    assert b["runs_usd"] == pytest.approx(200 * ((1500 + 4) * 0.0001 + 5 * 0.001))  # the longest scan is an autonomous one
    assert q["worst_case_cost_usd"] == q["estimated_cost_usd"]
    # At these test rates the worst case of Pro is above a third of its $79 price: flagged.
    assert q["margin_ok_worst_case"] is False
    # Cheap measured runs can pass the shown margin while the worst case fails; both are reported.
    m = bl.quote(bl.CATALOGUE["pro"], [{"browser_seconds": 5}] * 3, RATES)
    assert m["cost_basis"] == "measured" and m["margin_ok"] is True and m["margin_ok_worst_case"] is False


def test_one_time_monitoring_pack_reports_how_long_it_pays_for_itself():
    q = bl.quote(bl.CATALOGUE["monitor_1"], [], RATES)
    monthly = 2880 * 0.00005 + 0.001
    assert q["recurring_cost_per_30d_usd"] == pytest.approx(monthly)
    assert q["covers_days_at_margin"] == int((5 - (5 * 0.029 + 0.30)) / (monthly * 3) * 30)


# ---------- signatures ----------
def test_signature_verification():
    body = b'{"id":"evt_1"}'
    header = bl.sign("s3cret", body, ts=1_000_000)
    bl.verify_signature("s3cret", body, header, now=1_000_100)
    for bad in (("other", body, header), ("s3cret", body + b" ", header), ("s3cret", body, "t=1000000,v1=00")):
        with pytest.raises(bl.BillingError):
            bl.verify_signature(*bad, now=1_000_100)
    with pytest.raises(bl.BillingError):  # replay outside the window
        bl.verify_signature("s3cret", body, header, now=1_000_000 + 301)
    with pytest.raises(bl.BillingError):
        bl.verify_signature("", body, header, now=1_000_100)


def test_live_stripe_keys_are_refused(monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_abc")
    with pytest.raises(bl.BillingError):
        bl.stripe_test_key()
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_abc")
    assert bl.stripe_test_key() == "sk_test_abc"
    monkeypatch.delenv("STRIPE_SECRET_KEY")
    assert bl.stripe_test_key() is None


def test_sandbox_secret_is_generated_once_with_private_permissions(tmp_path, monkeypatch):
    monkeypatch.delenv("SITEVERIQ_SANDBOX_WEBHOOK_SECRET", raising=False)
    a = bl.sandbox_secret(tmp_path)
    assert a == bl.sandbox_secret(tmp_path) and len(a) == 64
    assert (tmp_path / "secrets" / "sandbox_webhook_secret").stat().st_mode & 0o777 == 0o600


# ---------- entitlements and run gating ----------
@pytest.fixture
def billing_app(fixture_settings, monkeypatch):
    monkeypatch.setenv("SITEVERIQ_TRIAL_RUNS", "2")
    return create_app(fixture_settings)


def start(c, shop_url, **kw):
    body = {"target_url": shop_url + "/slow?s=30", "max_steps": 5, "max_seconds": 60, "authorization_confirmed": True}
    return c.post("/api/runs", json=body | kw)


def test_trial_quota_then_purchase_and_refund(billing_app, shop_url):
    app = billing_app
    a = tenant_client(app, "owner@a.test", "A Org")
    e = a.get("/api/billing").json()["entitlement"]
    assert e["plan"] == "trial" and e["status"] == "trialing" and e["runs_left"] == 2

    # Plan limits apply before quota.
    r = start(a, shop_url, max_steps=59)
    assert r.status_code == 402 and r.json()["detail"]["code"] == "plan_limit"
    ids = []
    for _ in range(2):
        r = start(a, shop_url)
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    r = start(a, shop_url)
    assert r.status_code == 402 and r.json()["detail"]["code"] == "quota_exhausted"
    for rid in ids:
        a.post(f"/api/runs/{rid}/cancel")

    # Buy a run pack in the sandbox: open → paid, credits granted once.
    co = a.post("/api/billing/checkout", json={"item": "runs_25"})
    assert co.status_code == 201 and co.json()["checkout_url"].startswith("/billing/checkout?payment=")
    pid = co.json()["payment"]["id"]
    done = a.post(f"/api/billing/sandbox/{pid}/complete", json={"outcome": "succeed"}).json()
    assert done["payment"]["status"] == "paid" and done["entitlement"]["credit_runs_left"] == 25
    assert a.post(f"/api/billing/sandbox/{pid}/complete", json={"outcome": "succeed"}).status_code == 409
    rid = start(a, shop_url).json()["id"]
    a.post(f"/api/runs/{rid}/cancel")
    assert a.get("/api/billing").json()["entitlement"]["credit_runs_left"] <= 25

    # Refund (owner): credits are withdrawn.
    ref = a.post(f"/api/billing/payments/{pid}/refund").json()
    assert ref["payment"]["status"] == "refunded" and ref["entitlement"]["credit_runs_left"] == 0
    assert a.post(f"/api/billing/payments/{pid}/refund").status_code == 409


def test_declined_payment_grants_nothing(billing_app):
    a = tenant_client(billing_app, "owner@a.test", "A Org")
    pid = a.post("/api/billing/checkout", json={"item": "starter"}).json()["payment"]["id"]
    r = a.post(f"/api/billing/sandbox/{pid}/complete", json={"outcome": "decline"}).json()
    assert r["payment"]["status"] == "failed" and r["entitlement"]["plan"] == "trial"


def test_plan_purchase_activates_subscription(billing_app):
    a = tenant_client(billing_app, "owner@a.test", "A Org")
    pid = a.post("/api/billing/checkout", json={"item": "pro"}).json()["payment"]["id"]
    e = a.post(f"/api/billing/sandbox/{pid}/complete", json={"outcome": "succeed"}).json()["entitlement"]
    assert e["plan"] == "pro" and e["status"] == "active" and e["runs_quota"] == 200 and e["max_steps"] == 60
    assert e["ai_budget_usd"] == 10.0 and e["monitoring_domains"] == 5
    e = a.post(f"/api/billing/payments/{pid}/refund").json()["entitlement"]
    assert e["status"] == "expired" and e["runs_left"] == 0


def test_expired_trial_blocks_runs(billing_app, shop_url):
    a = tenant_client(billing_app, "owner@a.test", "A Org")
    a.get("/api/billing")
    billing_app.state.db._exec("UPDATE subscriptions SET period_end=?", (time.time() - 1,))
    r = start(a, shop_url)
    assert r.status_code == 402 and r.json()["detail"]["code"] == "plan_expired"


def test_runs_that_never_start_are_refunded(billing_app, shop_url):
    a = tenant_client(billing_app, "owner@a.test", "A Org")
    rid = start(a, shop_url).json()["id"]
    a.post(f"/api/runs/{rid}/cancel")
    for _ in range(100):
        if a.get(f"/api/runs/{rid}").json()["status"] in ("cancelled", "failed", "completed"):
            break
        time.sleep(0.1)
    time.sleep(0.3)
    # Cancelled during its first (30 s) page load, so the run recorded no step and is refunded.
    run = a.get(f"/api/runs/{rid}").json()
    assert run["status"] == "cancelled" and run["usage"].get("steps", 0) == 0
    charge = billing_app.state.db.get_charge(rid)
    assert charge["refunded_at"] is not None and charge["refund_reason"] == "cancelled before any step"
    assert a.get("/api/billing").json()["entitlement"]["runs_used"] == 0


# ---------- webhooks ----------
def test_webhooks_require_valid_signatures_and_are_idempotent(billing_app):
    app = billing_app
    a = tenant_client(app, "owner@a.test", "A Org")
    pid = a.post("/api/billing/checkout", json={"item": "runs_25"}).json()["payment"]["id"]
    anon = TestClient(app)  # webhooks come from the provider: no cookie, no CSRF header
    pay = app.state.db.payment_any_org(pid)
    bound = {"payment_id": pid, "org_id": pay["org_id"], "item": "runs_25", "currency": "usd", "amount_cents": 900}
    body = bl.event_body("evt_fixed", "payment.succeeded", bound)
    bad = anon.post("/api/billing/webhook/sandbox", content=body, headers={"SiteVeriq-Signature": "t=1,v1=00"})
    assert bad.status_code == 400
    assert a.get("/api/billing").json()["entitlement"]["credit_runs_left"] == 0

    secret = bl.sandbox_secret(app.state.settings.data_dir)
    hdr = {"SiteVeriq-Signature": bl.sign(secret, body), "Content-Type": "application/json"}
    assert anon.post("/api/billing/webhook/sandbox", content=body, headers=hdr).json() == {"applied": "paid"}
    assert anon.post("/api/billing/webhook/sandbox", content=body, headers=hdr).json() == {"duplicate": True}
    # A different event for the same payment cannot grant twice either.
    body2 = bl.event_body("evt_other", "payment.succeeded", bound)
    r = anon.post("/api/billing/webhook/sandbox", content=body2, headers={"SiteVeriq-Signature": bl.sign(secret, body2)})
    assert r.json() == {"ignored": "payment not open"}
    assert a.get("/api/billing").json()["entitlement"]["credit_runs_left"] == 25


def test_stripe_webhook_needs_its_own_secret(billing_app, monkeypatch):
    anon = TestClient(billing_app)
    body = json.dumps({"id": "evt_s", "type": "checkout.session.completed", "data": {"object": {}}}).encode()
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET", raising=False)
    assert anon.post("/api/billing/webhook/stripe", content=body, headers={"Stripe-Signature": bl.sign("x", body)}).status_code == 400
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    r = anon.post("/api/billing/webhook/stripe", content=body, headers={"Stripe-Signature": bl.sign("whsec_test", body)})
    assert r.status_code == 200 and r.json() == {"ignored": "unknown payment"}


# ---------- roles and tenancy ----------
def test_billing_is_tenant_scoped_and_role_gated(billing_app):
    app = billing_app
    a = tenant_client(app, "owner@a.test", "A Org")
    b = tenant_client(app, "owner@b.test", "B Org")
    pid = a.post("/api/billing/checkout", json={"item": "runs_25"}).json()["payment"]["id"]
    assert b.get(f"/api/billing/payments/{pid}").status_code == 404
    assert b.post(f"/api/billing/sandbox/{pid}/complete", json={"outcome": "succeed"}).status_code == 404
    assert b.post(f"/api/billing/payments/{pid}/refund").status_code == 404
    assert b.get("/api/billing").json()["payments"] == []

    # Admins can buy; only owners refund; members see entitlements but not payments.
    adm = tenant_client(app, "adm@a.test", "Adm Org")
    mem = tenant_client(app, "mem@a.test", "Mem Org")
    for c, email, role in ((adm, "adm@a.test", "admin"), (mem, "mem@a.test", "member")):
        a.post("/api/org/invitations", json={"email": email, "role": role})
        c.post("/api/invitations/accept", json={"token": mailed_token(app, email, "invite")})
    assert adm.post(f"/api/billing/sandbox/{pid}/complete", json={"outcome": "succeed"}).status_code == 200
    assert adm.post(f"/api/billing/payments/{pid}/refund").status_code == 403
    assert mem.post("/api/billing/checkout", json={"item": "runs_25"}).status_code == 403
    assert mem.get("/api/billing").json()["payments"] == []
    assert mem.get("/api/billing").json()["entitlement"]["credit_runs_left"] == 25


def test_live_key_blocks_checkout_but_not_the_billing_page(billing_app, monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_abc")
    c = tenant_client(billing_app, "livekey@example.com")
    r = c.get("/api/billing")
    assert r.status_code == 200 and r.json()["provider"] == "misconfigured"
    r = c.post("/api/billing/checkout", json={"item": "runs_25"})
    assert r.status_code == 503 and "test-mode" in r.json()["detail"]
    assert billing_app.state.db.list_payments(c.get("/api/auth/me").json()["org"]["id"]) == []


def test_unknown_items_and_anonymous_access(billing_app):
    a = tenant_client(billing_app, "owner@a.test", "A Org")
    assert a.post("/api/billing/checkout", json={"item": "trial"}).status_code == 404
    assert a.post("/api/billing/checkout", json={"item": "free-money"}).status_code == 404
    anon = TestClient(billing_app, headers=CSRF)
    assert anon.get("/api/billing").status_code == 401
    assert anon.post("/api/billing/checkout", json={"item": "starter"}).status_code == 401
