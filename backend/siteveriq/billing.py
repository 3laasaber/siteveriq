"""Pricing engine, catalogue (marketplace), entitlements and payment-event signatures.

Prices here are *proposed list prices* configured by the operator; they are not approved commercial
prices. Quotes compare each plan's list price with the operating cost it implies, using measured usage
from the organization's own finished runs when there are enough of them, otherwise the worst case
allowed by the plan's limits. Cost rates are operator assumptions (env), shown as such.

Payments: only test-mode providers are supported. The built-in ``sandbox`` provider never moves money.
The Stripe adapter accepts only ``sk_test_`` keys; live keys are refused in code.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import asdict, dataclass
from pathlib import Path

SIGNATURE_TOLERANCE_S = 300
MIN_MEASURED_RUNS = 3


class BillingError(ValueError):
    pass


@dataclass(frozen=True)
class Plan:
    code: str
    kind: str  # plan | pack
    price_cents: int
    runs: int  # per period for plans, credits for packs
    ai_budget_usd: float
    period_days: int  # 0 for packs
    max_steps: int
    max_seconds: int
    monitoring_domains: int = 0
    agent_max_steps: int = 0  # autonomous scans think between steps, so a plan gives them limits of their own
    agent_max_seconds: int = 0


CATALOGUE: dict[str, Plan] = {
    "trial": Plan("trial", "trial", 0, runs=10, ai_budget_usd=0.0, period_days=14, max_steps=30, max_seconds=300,
                  monitoring_domains=1, agent_max_steps=120, agent_max_seconds=900),
    "starter": Plan("starter", "plan", 1900, runs=40, ai_budget_usd=0.0, period_days=30, max_steps=30, max_seconds=300,
                    agent_max_steps=200, agent_max_seconds=1200),
    "pro": Plan("pro", "plan", 7900, runs=200, ai_budget_usd=10.0, period_days=30, max_steps=60, max_seconds=600,
                monitoring_domains=5, agent_max_steps=300, agent_max_seconds=1500),
    "runs_25": Plan("runs_25", "pack", 900, runs=25, ai_budget_usd=0.0, period_days=0, max_steps=0, max_seconds=0),
    "monitor_1": Plan("monitor_1", "pack", 500, runs=0, ai_budget_usd=0.0, period_days=0, max_steps=0, max_seconds=0,
                      monitoring_domains=1),
}


@dataclass(frozen=True)
class CostRates:
    """Operator assumptions for operating cost (USD). Not measurements."""
    browser_second_usd: float
    storage_mb_usd: float
    margin: float  # target price / operating cost
    trial_days: int
    trial_runs: int
    worker_startup_s: float = 4.0  # browser launch per run, charged as browser time in the worst case
    email_usd: float = 0.001  # per message on a paid relay (the free relay costs nothing until its limit)
    emails_per_period: int = 30  # verification, reset, invitations and alerts per organization per period
    monitor_check_usd: float = 0.00005  # one passive check: a GET, DNS lookups, storage of the result
    checks_per_domain_30d: int = 2880  # every 15 minutes, the shortest interval
    payment_fee_pct: float = 0.029  # card processing, typical published rate (an assumption, not a quote)
    payment_fee_fixed_usd: float = 0.30
    trial_agent_steps: int = CATALOGUE["trial"].agent_max_steps
    trial_agent_seconds: int = CATALOGUE["trial"].agent_max_seconds

    @classmethod
    def from_env(cls) -> "CostRates":
        def f(name, default):
            return float(os.environ.get(name, default))

        return cls(
            browser_second_usd=f("SITEVERIQ_COST_BROWSER_SECOND_USD", "0.00004"),
            storage_mb_usd=f("SITEVERIQ_COST_STORAGE_MB_USD", "0.0001"),
            margin=f("SITEVERIQ_PRICE_MARGIN", "3.0"),
            trial_days=int(os.environ.get("SITEVERIQ_TRIAL_DAYS", "14")),
            trial_runs=int(os.environ.get("SITEVERIQ_TRIAL_RUNS", "10")),
            worker_startup_s=f("SITEVERIQ_COST_WORKER_STARTUP_S", "4"),
            email_usd=f("SITEVERIQ_COST_EMAIL_USD", "0.001"),
            emails_per_period=int(os.environ.get("SITEVERIQ_COST_EMAILS_PER_PERIOD", "30")),
            monitor_check_usd=f("SITEVERIQ_COST_MONITOR_CHECK_USD", "0.00005"),
            checks_per_domain_30d=int(os.environ.get("SITEVERIQ_COST_CHECKS_PER_DOMAIN_30D", "2880")),
            payment_fee_pct=f("SITEVERIQ_COST_PAYMENT_FEE_PCT", "0.029"),
            payment_fee_fixed_usd=f("SITEVERIQ_COST_PAYMENT_FEE_FIXED_USD", "0.30"),
            trial_agent_steps=int(os.environ.get("SITEVERIQ_TRIAL_AGENT_STEPS", cls.trial_agent_steps)),
            trial_agent_seconds=int(os.environ.get("SITEVERIQ_TRIAL_AGENT_SECONDS", cls.trial_agent_seconds)),
        )


def run_cost(usage: dict, rates: CostRates) -> float:
    """Operating cost of one finished run from its measured usage."""
    browser = float(usage.get("browser_seconds") or usage.get("elapsed_seconds") or 0.0)
    storage_mb = float(usage.get("artifact_bytes") or 0) / 1_000_000
    ai = float(usage.get("ai_cost_usd") or 0.0)
    return round(browser * rates.browser_second_usd + storage_mb * rates.storage_mb_usd + ai, 6)


def worst_case_run_cost(max_seconds: int, max_ai_usd: float, rates: CostRates) -> float:
    # Every second of the time limit plus browser start-up; screenshots are bounded by steps, and 5 MB is a
    # generous ceiling per run.
    browser = (max_seconds + rates.worker_startup_s) * rates.browser_second_usd
    return round(browser + 5 * rates.storage_mb_usd + max_ai_usd, 6)


def _fixed_costs(plan: Plan, rates: CostRates) -> dict:
    """Costs that do not depend on how runs behave: email, monitoring checks and card processing."""
    days = plan.period_days or 30  # one-time packs: priced per 30 days of what they keep running
    emails = rates.emails_per_period if plan.kind == "plan" else 2  # a pack sends a receipt and a notice
    return {
        "email_usd": round(emails * rates.email_usd, 6),
        "monitoring_usd": round(plan.monitoring_domains * rates.checks_per_domain_30d * days / 30
                                * rates.monitor_check_usd, 6),
        "payment_fee_usd": round(plan.price_cents / 100 * rates.payment_fee_pct + rates.payment_fee_fixed_usd, 6),
    }


def quote(plan: Plan, measured_usages: list[dict], rates: CostRates) -> dict:
    """Price check for one catalogue item: list price vs. the full operating cost it implies.

    The cost covers browser time (including start-up), artifact storage, the AI budget (assumed fully
    spent), email, monitoring checks at the shortest interval, and card processing. The margin is checked
    both on the basis shown (measured runs when there are enough) and on the worst case the limits allow.
    """
    limits = plan if plan.max_seconds else CATALOGUE["starter"]
    limits_seconds = max(limits.max_seconds, limits.agent_max_seconds)
    worst_per_run = worst_case_run_cost(limits_seconds, 0.0, rates)
    if plan.kind == "plan" and len(measured_usages) >= MIN_MEASURED_RUNS:
        per_run = sum(run_cost({**u, "ai_cost_usd": 0}, rates) for u in measured_usages) / len(measured_usages)
        basis = "measured"
    else:
        per_run, basis = worst_per_run, "worst_case"
    fixed = _fixed_costs(plan, rates)

    def total(per: float) -> float:
        return round(per * plan.runs + plan.ai_budget_usd + sum(fixed.values()), 4)

    cost, worst = total(per_run), total(worst_per_run)
    price = plan.price_cents / 100
    out = {
        "code": plan.code, "kind": plan.kind, "price_usd": price, "runs": plan.runs,
        "ai_budget_usd": plan.ai_budget_usd, "period_days": plan.period_days, "max_steps": plan.max_steps,
        "max_seconds": plan.max_seconds, "agent_max_steps": plan.agent_max_steps, "agent_max_seconds": plan.agent_max_seconds,
        "monitoring_domains": plan.monitoring_domains,
        "estimated_cost_usd": cost, "per_run_cost_usd": round(per_run, 5), "cost_basis": basis,
        "measured_runs": len(measured_usages), "target_margin": rates.margin,
        "minimum_price_usd": round(cost * rates.margin, 2), "margin_ok": price >= round(cost * rates.margin, 2),
        "worst_case_cost_usd": worst, "margin_ok_worst_case": price >= round(worst * rates.margin, 2),
        "cost_breakdown": {"runs_usd": round(per_run * plan.runs, 6), "ai_budget_usd": plan.ai_budget_usd, **fixed},
    }
    if plan.kind == "pack" and plan.monitoring_domains:
        # A one-time price for an ongoing service: say how long it pays for itself at the target margin.
        monthly = fixed["monitoring_usd"] + rates.email_usd
        net = price - fixed["payment_fee_usd"]
        out["recurring_cost_per_30d_usd"] = round(monthly, 6)
        out["covers_days_at_margin"] = int(net / (monthly * rates.margin) * 30) if monthly else None
    return out


def sign(secret: str, body: bytes, ts: int | None = None) -> str:
    ts = int(time.time()) if ts is None else ts
    mac = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v1={mac}"


def verify_signature(secret: str, body: bytes, header: str, now: float | None = None,
                     tolerance: int = SIGNATURE_TOLERANCE_S) -> None:
    """Stripe-compatible scheme: header 't=<unix>,v1=<hex hmac>'; constant-time compare; replay window."""
    if not secret:
        raise BillingError("Webhook secret is not configured.")
    parts = dict(p.split("=", 1) for p in (header or "").split(",") if "=" in p)
    try:
        ts = int(parts.get("t", ""))
    except ValueError as exc:
        raise BillingError("Malformed signature header.") from exc
    now = time.time() if now is None else now
    if abs(now - ts) > tolerance:
        raise BillingError("Signature timestamp outside the allowed window.")
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    candidates = [v for k, v in (p.split("=", 1) for p in header.split(",") if "=" in p) if k == "v1"]
    if not any(hmac.compare_digest(expected, c) for c in candidates):
        raise BillingError("Signature mismatch.")


def sandbox_secret(data_dir: Path) -> str:
    """Per-installation secret for the sandbox provider (env wins; otherwise generated once, mode 0600)."""
    env = os.environ.get("SITEVERIQ_SANDBOX_WEBHOOK_SECRET", "").strip()
    if env:
        return env
    path = data_dir / "secrets" / "sandbox_webhook_secret"
    if path.is_file():
        return path.read_text().strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    value = secrets.token_hex(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(value)
    return value


def stripe_test_key() -> str | None:
    """A Stripe key only if it is a test key; live keys are refused (no real payments without approval)."""
    key = os.environ.get("STRIPE_SECRET_KEY", "").strip()
    if not key:
        return None
    if not key.startswith("sk_test_"):
        raise BillingError("Only Stripe test-mode keys (sk_test_…) are allowed. Live payments need owner approval.")
    return key


def event_body(event_id: str, kind: str, data: dict) -> bytes:
    return json.dumps({"id": event_id, "type": kind, "created": int(time.time()), "data": data},
                      sort_keys=True).encode()


def plan_view(plan: Plan) -> dict:
    return asdict(plan)
