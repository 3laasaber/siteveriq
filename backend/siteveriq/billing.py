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


CATALOGUE: dict[str, Plan] = {
    "trial": Plan("trial", "trial", 0, runs=10, ai_budget_usd=0.0, period_days=14, max_steps=30, max_seconds=300,
                  monitoring_domains=1),
    "starter": Plan("starter", "plan", 1900, runs=40, ai_budget_usd=0.0, period_days=30, max_steps=30, max_seconds=300),
    "pro": Plan("pro", "plan", 7900, runs=200, ai_budget_usd=10.0, period_days=30, max_steps=60, max_seconds=600,
                monitoring_domains=5),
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
        )


def run_cost(usage: dict, rates: CostRates) -> float:
    """Operating cost of one finished run from its measured usage."""
    browser = float(usage.get("browser_seconds") or usage.get("elapsed_seconds") or 0.0)
    storage_mb = float(usage.get("artifact_bytes") or 0) / 1_000_000
    ai = float(usage.get("ai_cost_usd") or 0.0)
    return round(browser * rates.browser_second_usd + storage_mb * rates.storage_mb_usd + ai, 6)


def worst_case_run_cost(max_seconds: int, max_ai_usd: float, rates: CostRates) -> float:
    # Screenshots are bounded by steps; 5 MB is a generous ceiling per run.
    return round(max_seconds * rates.browser_second_usd + 5 * rates.storage_mb_usd + max_ai_usd, 6)


def quote(plan: Plan, measured_usages: list[dict], rates: CostRates) -> dict:
    """Price check for one catalogue item: list price vs. the operating cost it implies."""
    if plan.kind == "plan":
        if len(measured_usages) >= MIN_MEASURED_RUNS:
            per_run = sum(run_cost(u, rates) for u in measured_usages) / len(measured_usages)
            basis = "measured"
            # AI spend is bounded separately by the plan's AI budget.
            per_run_non_ai = sum(run_cost({**u, "ai_cost_usd": 0}, rates) for u in measured_usages) / len(measured_usages)
        else:
            per_run_non_ai = worst_case_run_cost(plan.max_seconds, 0.0, rates)
            per_run = per_run_non_ai
            basis = "worst_case"
        cost = per_run_non_ai * plan.runs + plan.ai_budget_usd
    else:
        per_run = worst_case_run_cost(CATALOGUE["starter"].max_seconds, 0.0, rates)
        basis = "worst_case"
        cost = per_run * plan.runs + plan.ai_budget_usd + plan.monitoring_domains * 0.5
    cost = round(cost, 4)
    floor = round(cost * rates.margin, 2)
    price = plan.price_cents / 100
    return {
        "code": plan.code, "kind": plan.kind, "price_usd": price, "runs": plan.runs,
        "ai_budget_usd": plan.ai_budget_usd, "period_days": plan.period_days, "max_steps": plan.max_steps,
        "max_seconds": plan.max_seconds, "monitoring_domains": plan.monitoring_domains,
        "estimated_cost_usd": cost, "per_run_cost_usd": round(per_run, 5), "cost_basis": basis,
        "measured_runs": len(measured_usages), "target_margin": rates.margin, "minimum_price_usd": floor,
        "margin_ok": price >= floor,
    }


# ---------- signed payment events ----------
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
