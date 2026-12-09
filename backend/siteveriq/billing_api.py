"""Billing routes: entitlements, marketplace quotes, test-mode checkout, signed webhooks and refunds.

Nothing here can move real money: the sandbox provider is internal, and the Stripe adapter refuses any
key that is not a test key. Webhooks are verified (HMAC-SHA256, replay window) and idempotent by event id;
state changes are guarded transitions (open→paid, paid→refunded), so a replayed or reordered event
cannot grant twice.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from . import billing as bl
from .config import Settings


class CheckoutRequest(BaseModel):
    item: str = Field(max_length=40)


class SandboxOutcome(BaseModel):
    outcome: Literal["succeed", "decline"]


@dataclass
class BillingDeps:
    db: object
    settings: Settings
    current: Callable
    admin: Callable
    verified_admin: Callable
    owner: Callable


class Billing:
    """Entitlement checks used by run creation, and post-run refunds."""

    def __init__(self, db, settings: Settings, rates: bl.CostRates):
        self.db, self.settings, self.rates = db, settings, rates

    def subscription(self, org_id: str) -> dict:
        sub = self.db.subscription(org_id)
        if sub is None:
            start = self.db.org_created_at(org_id)
            trial = bl.CATALOGUE["trial"]
            self.db.put_subscription(
                org_id, plan="trial", status="trialing", period_start=start,
                period_end=start + self.rates.trial_days * 86400, runs_quota=self.rates.trial_runs,
                ai_budget_usd=trial.ai_budget_usd, max_steps=trial.max_steps, max_seconds=trial.max_seconds,
                monitoring_domains=trial.monitoring_domains, payment_id=None)
            sub = self.db.subscription(org_id)
        return sub

    def grant_plan(self, org_id: str, code: str, payment_id: str | None = None) -> None:
        """Start a new period of a paid plan (called once a payment has succeeded)."""
        item = bl.CATALOGUE[code]
        if item.kind != "plan":
            raise ValueError(f"{code} is not a plan")
        now = time.time()
        self.db.put_subscription(org_id, plan=item.code, status="active", period_start=now,
                                 period_end=now + item.period_days * 86400, runs_quota=item.runs,
                                 ai_budget_usd=item.ai_budget_usd, max_steps=item.max_steps,
                                 max_seconds=item.max_seconds, monitoring_domains=item.monitoring_domains,
                                 payment_id=payment_id)

    def entitlement(self, org_id: str) -> dict:
        sub = self.subscription(org_id)
        now = time.time()
        live = sub["status"] in ("trialing", "active") and now < sub["period_end"]
        used = self.db.charge_counts(org_id, sub["period_start"])
        quota_left = max(0, sub["runs_quota"] - used["quota"]) if live else 0
        credits_left = max(0, int(self.db.credit_total(org_id, "runs")) - used["credit"])
        ai_spent = self.db.ai_spent_since(org_id, sub["period_start"])
        ai_left = max(0.0, sub["ai_budget_usd"] - ai_spent) if live else 0.0
        monitoring = (sub["monitoring_domains"] if live else 0) + int(self.db.credit_total(org_id, "monitoring_domains"))
        return {
            "plan": sub["plan"], "status": sub["status"] if live else "expired", "live": live,
            "period_start": sub["period_start"], "period_end": sub["period_end"],
            "runs_quota": sub["runs_quota"], "runs_used": used["quota"], "runs_left": quota_left,
            "credit_runs_left": credits_left, "ai_budget_usd": sub["ai_budget_usd"], "ai_spent_usd": ai_spent,
            "ai_left_usd": round(ai_left, 6), "max_steps": sub["max_steps"], "max_seconds": sub["max_seconds"],
            "monitoring_domains": max(0, monitoring),
        }

    def reserve_run(self, org_id: str, max_steps: int, max_seconds: int, max_ai_usd: float) -> str:
        """Decide how a new run is paid for, or raise 402 with a reason the UI can show."""
        e = self.entitlement(org_id)
        limit_steps = e["max_steps"] if e["live"] else bl.CATALOGUE["starter"].max_steps
        limit_seconds = e["max_seconds"] if e["live"] else bl.CATALOGUE["starter"].max_seconds
        if max_steps > limit_steps or max_seconds > limit_seconds:
            raise HTTPException(402, {"message": f"Your plan allows up to {limit_steps} steps and {limit_seconds} s per run.",
                                      "code": "plan_limit"})
        if max_ai_usd > 0 and max_ai_usd > e["ai_left_usd"] + 1e-9:
            raise HTTPException(402, {"message": f"Your plan has ${e['ai_left_usd']:.2f} of AI budget left this period.",
                                      "code": "ai_budget"})
        if e["runs_left"] > 0:
            return "quota"
        if e["credit_runs_left"] > 0:
            return "credit"
        if not e["live"]:
            raise HTTPException(402, {"message": "Your trial or plan has ended. Choose a plan in Billing to keep testing.",
                                      "code": "plan_expired"})
        raise HTTPException(402, {"message": "You have used every run in this period. Add runs or upgrade in Billing.",
                                  "code": "quota_exhausted"})

    def after_run(self, run_id: str) -> None:
        """Refund runs that never did any work because of a fault or an early cancel."""
        run = self.db.get_run(run_id)
        if not run or not self.db.get_charge(run_id):
            return
        steps = int((run.get("usage") or {}).get("steps") or 0)
        if run["status"] == "failed" and steps == 0:
            self.db.refund_charge(run_id, "failed before any step")
        elif run["status"] == "cancelled" and steps == 0:
            self.db.refund_charge(run_id, "cancelled before any step")


def register_billing_routes(app: FastAPI, d: BillingDeps, billing: Billing) -> None:
    db, settings = d.db, d.settings
    rates = billing.rates

    def sandbox_secret() -> str:
        return bl.sandbox_secret(settings.data_dir)

    def provider() -> str:
        return "stripe_test" if bl.stripe_test_key() else "sandbox"

    def payment_view(p: dict) -> dict:
        return {k: p[k] for k in ("id", "item", "amount_cents", "currency", "provider", "status", "created_at",
                                  "completed_at", "refunded_at")}

    # ---------- applying verified events ----------
    def apply_event(provider_name: str, event: dict) -> dict:
        event_id, kind, data = str(event.get("id", "")), str(event.get("type", "")), event.get("data") or {}
        if not event_id or len(event_id) > 100:
            raise HTTPException(400, "Event has no id.")
        if not db.record_webhook_event(event_id, provider_name, kind, "processing"):
            return {"duplicate": True}
        pay = db.payment_any_org(str(data.get("payment_id", "")))
        if not pay:
            return {"ignored": "unknown payment"}
        item = bl.CATALOGUE.get(pay["item"])
        if kind == "payment.succeeded":
            if not db.set_payment_status(pay["id"], "open", "paid"):
                return {"ignored": "payment not open"}
            if item.kind == "plan":
                billing.grant_plan(pay["org_id"], item.code, pay["id"])
            else:
                if item.runs:
                    db.add_credit(pay["org_id"], "runs", item.runs, f"purchase {item.code}", pay["id"])
                if item.monitoring_domains:
                    db.add_credit(pay["org_id"], "monitoring_domains", item.monitoring_domains,
                                  f"purchase {item.code}", pay["id"])
            return {"applied": "paid"}
        if kind == "payment.failed":
            return {"applied": "failed"} if db.set_payment_status(pay["id"], "open", "failed") else {"ignored": "not open"}
        if kind == "payment.refunded":
            if not db.set_payment_status(pay["id"], "paid", "refunded"):
                return {"ignored": "payment not paid"}
            sub = db.subscription(pay["org_id"])
            if item.kind == "plan" and sub and sub.get("payment_id") == pay["id"]:
                db.update_subscription(pay["org_id"], status="canceled", period_end=time.time())
            for c in db.credits_for_ref(pay["org_id"], pay["id"]):
                if c["amount"] > 0:
                    db.add_credit(pay["org_id"], c["kind"], -c["amount"], f"refund {item.code}", pay["id"])
            return {"applied": "refunded"}
        return {"ignored": f"unhandled type {kind}"}

    def emit_sandbox(kind: str, payment_id: str) -> dict:
        """The sandbox provider signs its event and sends it through the same verification path."""
        body = bl.event_body("evt_" + uuid.uuid4().hex, kind, {"payment_id": payment_id})
        header = bl.sign(sandbox_secret(), body)
        return receive("sandbox", body, header)

    def receive(provider_name: str, body: bytes, header: str) -> dict:
        secret = sandbox_secret() if provider_name == "sandbox" else settings_stripe_webhook_secret()
        try:
            bl.verify_signature(secret, body, header)
        except bl.BillingError as exc:
            raise HTTPException(400, str(exc)) from exc
        try:
            event = json.loads(body)
        except ValueError as exc:
            raise HTTPException(400, "Body is not JSON.") from exc
        if provider_name == "stripe":
            event = stripe_to_internal(event)
        return apply_event(provider_name, event)

    def settings_stripe_webhook_secret() -> str:
        import os

        return os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip()

    def stripe_to_internal(event: dict) -> dict:
        obj = (event.get("data") or {}).get("object") or {}
        pid = (obj.get("metadata") or {}).get("payment_id", "")
        mapping = {"checkout.session.completed": "payment.succeeded", "checkout.session.expired": "payment.failed",
                   "charge.refunded": "payment.refunded"}
        return {"id": event.get("id"), "type": mapping.get(event.get("type", ""), event.get("type")),
                "data": {"payment_id": pid}}

    # ---------- routes ----------
    @app.get("/api/billing")
    def overview(p=Depends(d.current)):
        usages = db.finished_usages(p.org_id)
        catalogue = [bl.quote(item, usages, rates) for code, item in bl.CATALOGUE.items() if code != "trial"]
        return {
            "entitlement": billing.entitlement(p.org_id),
            "catalogue": catalogue,
            "payments": [payment_view(x) for x in db.list_payments(p.org_id)] if p.is_admin else [],
            "provider": provider_or_error(), "test_mode": True,
            "rates": {"browser_second_usd": rates.browser_second_usd, "storage_mb_usd": rates.storage_mb_usd,
                      "margin": rates.margin, "assumption": True},
        }

    def provider_or_error() -> str:
        try:
            return provider()
        except bl.BillingError:
            return "misconfigured"

    @app.post("/api/billing/checkout", status_code=201)
    def checkout(body: CheckoutRequest, p=Depends(d.verified_admin)):
        item = bl.CATALOGUE.get(body.item)
        if not item or item.kind == "trial":
            raise HTTPException(404, "Unknown item.")
        try:
            prov = provider()
        except bl.BillingError as exc:
            raise HTTPException(503, str(exc)) from exc
        pay = db.create_payment(org_id=p.org_id, item=item.code, amount_cents=item.price_cents, provider=prov,
                                created_by=p.user_id)
        if prov == "sandbox":
            url = f"/billing/checkout?payment={pay['id']}"
        else:
            url = stripe_checkout(pay, item)
        return {"payment": payment_view(pay), "checkout_url": url}

    def stripe_checkout(pay: dict, item: bl.Plan) -> str:
        """Stripe Checkout in test mode. Not exercised in CI (no key); covered only by the test-key guard."""
        key = bl.stripe_test_key()
        form = {
            "mode": "payment", "success_url": f"{settings.public_url}/billing?paid={pay['id']}",
            "cancel_url": f"{settings.public_url}/billing", "metadata[payment_id]": pay["id"],
            "line_items[0][quantity]": "1", "line_items[0][price_data][currency]": "usd",
            "line_items[0][price_data][unit_amount]": str(item.price_cents),
            "line_items[0][price_data][product_data][name]": f"SiteVeriq {item.code} (test mode)",
        }
        r = httpx.post("https://api.stripe.com/v1/checkout/sessions", data=form, auth=(key, ""), timeout=15)
        if r.status_code >= 300:
            raise HTTPException(502, "The payment provider refused the checkout (test mode).")
        return r.json()["url"]

    def own_payment(pid: str, p) -> dict:
        pay = db.get_payment(p.org_id, pid) if len(pid) <= 64 else None
        if not pay:
            raise HTTPException(404, "Payment not found.")
        return pay

    @app.get("/api/billing/payments/{pid}")
    def get_payment(pid: str, p=Depends(d.admin)):
        pay = own_payment(pid, p)
        item = bl.CATALOGUE[pay["item"]]
        return payment_view(pay) | {"item_detail": bl.plan_view(item)}

    @app.post("/api/billing/sandbox/{pid}/complete")
    def sandbox_complete(pid: str, body: SandboxOutcome, p=Depends(d.verified_admin)):
        pay = own_payment(pid, p)
        if pay["provider"] != "sandbox":
            raise HTTPException(409, "This payment is not a sandbox payment.")
        if pay["status"] != "open":
            raise HTTPException(409, "This payment is already finished.")
        result = emit_sandbox("payment.succeeded" if body.outcome == "succeed" else "payment.failed", pid)
        return {"result": result, "payment": payment_view(own_payment(pid, p)), "entitlement": billing.entitlement(p.org_id)}

    @app.post("/api/billing/payments/{pid}/refund")
    def refund(pid: str, p=Depends(d.owner)):
        pay = own_payment(pid, p)
        if pay["status"] != "paid":
            raise HTTPException(409, "Only paid payments can be refunded.")
        if pay["provider"] != "sandbox":
            raise HTTPException(409, "Refunds for this provider are made in its dashboard (test mode).")
        result = emit_sandbox("payment.refunded", pid)
        return {"result": result, "payment": payment_view(own_payment(pid, p)), "entitlement": billing.entitlement(p.org_id)}

    @app.post("/api/billing/webhook/{provider_name}")
    async def webhook(provider_name: Literal["sandbox", "stripe"], request: Request):
        body = await request.body()
        if len(body) > 64 * 1024:
            raise HTTPException(413, "Too large.")
        header = request.headers.get("siteveriq-signature" if provider_name == "sandbox" else "stripe-signature", "")
        return receive(provider_name, body, header)
