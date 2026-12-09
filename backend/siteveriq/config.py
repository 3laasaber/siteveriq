"""Runtime settings, read from environment variables only (never from requests)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# USD per million tokens, Anthropic first-party list prices. Used to meter and
# hard-cap AI planner spend. A model missing from this table cannot be used
# unless explicit prices are configured, because spend could not be metered.
MODEL_PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw not in (None, "") else default


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    return float(raw) if raw not in (None, "") else default


def _list(name: str, default: str = "") -> list[str]:
    raw = os.environ.get(name, default)
    return [p.strip() for p in raw.split(",") if p.strip()]


@dataclass(frozen=True)
class AISettings:
    provider: str  # "none" | "anthropic"
    model: str
    api_key_present: bool
    price_in_per_mtok: float | None
    price_out_per_mtok: float | None
    max_output_tokens: int
    effort: str

    @property
    def missing(self) -> list[str]:
        """What is missing for the AI planner to work. Empty means usable."""
        if self.provider == "none":
            return ["SITEVERIQ_AI_PROVIDER (set to 'anthropic' to enable the AI planner)"]
        out: list[str] = []
        if self.provider != "anthropic":
            out.append(f"unsupported provider '{self.provider}' (supported: anthropic)")
        if not self.api_key_present:
            out.append("ANTHROPIC_API_KEY")
        if self.price_in_per_mtok is None or self.price_out_per_mtok is None:
            out.append(
                f"pricing for model '{self.model}' (set SITEVERIQ_AI_PRICE_IN_PER_MTOK and "
                "SITEVERIQ_AI_PRICE_OUT_PER_MTOK) - spend cannot be metered without it"
            )
        return out

    @property
    def configured(self) -> bool:
        return not self.missing


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    # host:port pairs that may resolve to non-public addresses (e.g. the local
    # synthetic fixture). Everything else must resolve to public IPs only.
    allowed_private_targets: list[str]
    allowed_ports: list[int]
    max_steps_cap: int
    max_seconds_cap: int
    max_ai_cost_cap_usd: float
    max_concurrent_runs: int
    max_queued_runs: int
    max_links_checked: int
    command_timeout_s: float
    worker_memory_mb: int
    cors_origins: list[str]
    allow_signup: bool
    session_ttl_s: float
    cookie_secure: bool
    max_active_runs_per_org: int
    require_domain_verification: bool
    public_url: str
    mail_backend: str
    dev_outbox: bool
    require_verified_email: bool
    ai: AISettings = field(repr=False)
    # Background checks of monitored domains (off in unit tests, which call Monitoring.tick directly).
    monitor_scheduler: bool = True
    # Minimum seconds between manual "check now" requests for one monitor.
    monitor_cooldown_s: float = 60.0
    # Caps: checks running at once (whole process, and per organization), checks per organization per
    # scheduler pass, and how long a claimed check may take before another scheduler may take it over.
    monitor_max_concurrent: int = 4
    monitor_max_concurrent_per_org: int = 2
    monitor_per_org_per_tick: int = 5
    monitor_claim_lease_s: float = 120.0
    domain_proof_ttl_s: float = 30 * 86400.0
    dev_outbox_domains: tuple[str, ...] = ()


def load_settings() -> Settings:
    provider = os.environ.get("SITEVERIQ_AI_PROVIDER", "none").strip().lower() or "none"
    model = os.environ.get("SITEVERIQ_AI_MODEL", "claude-opus-5-5").strip()
    known = MODEL_PRICES_PER_MTOK.get(model)
    price_in = os.environ.get("SITEVERIQ_AI_PRICE_IN_PER_MTOK")
    price_out = os.environ.get("SITEVERIQ_AI_PRICE_OUT_PER_MTOK")
    p_in = float(price_in) if price_in else (known[0] if known else None)
    p_out = float(price_out) if price_out else (known[1] if known else None)
    ai = AISettings(
        provider=provider,
        model=model,
        api_key_present=bool(os.environ.get("ANTHROPIC_API_KEY")),
        price_in_per_mtok=p_in,
        price_out_per_mtok=p_out,
        max_output_tokens=_int("SITEVERIQ_AI_MAX_OUTPUT_TOKENS", 2048),
        effort=os.environ.get("SITEVERIQ_AI_EFFORT", "low"),
    )
    return Settings(
        data_dir=Path(os.environ.get("SITEVERIQ_DATA_DIR", "./.siteveriq-data")).resolve(),
        allowed_private_targets=[t.lower() for t in _list("SITEVERIQ_ALLOWED_PRIVATE_TARGETS")],
        allowed_ports=[int(p) for p in _list("SITEVERIQ_ALLOWED_PORTS", "80,443")],
        max_steps_cap=_int("SITEVERIQ_MAX_STEPS_CAP", 60),
        max_seconds_cap=_int("SITEVERIQ_MAX_SECONDS_CAP", 600),
        max_ai_cost_cap_usd=_float("SITEVERIQ_MAX_AI_COST_CAP_USD", 1.0),
        max_concurrent_runs=_int("SITEVERIQ_MAX_CONCURRENT_RUNS", 2),
        max_queued_runs=_int("SITEVERIQ_MAX_QUEUED_RUNS", 10),
        max_links_checked=_int("SITEVERIQ_MAX_LINKS_CHECKED", 60),
        command_timeout_s=_float("SITEVERIQ_COMMAND_TIMEOUT_S", 30.0),
        worker_memory_mb=_int("SITEVERIQ_WORKER_MEMORY_MB", 0),
        cors_origins=_list("SITEVERIQ_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"),
        allow_signup=os.environ.get("SITEVERIQ_ALLOW_SIGNUP", "true").strip().lower() in ("1", "true", "yes"),
        session_ttl_s=_float("SITEVERIQ_SESSION_TTL_HOURS", 12.0) * 3600,
        # Set to true whenever the app is served over HTTPS (any non-local deployment).
        cookie_secure=os.environ.get("SITEVERIQ_COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes"),
        max_active_runs_per_org=_int("SITEVERIQ_MAX_ACTIVE_RUNS_PER_ORG", 3),
        # Runs only against domains the organization has verified (approved local fixtures are exempt).
        require_domain_verification=os.environ.get("SITEVERIQ_REQUIRE_DOMAIN_VERIFICATION", "true").strip().lower()
        not in ("0", "false", "no"),
        # Base URL used in emailed links (verification, reset, invitations).
        public_url=os.environ.get("SITEVERIQ_PUBLIC_URL", "http://127.0.0.1:3000").strip().rstrip("/"),
        mail_backend=os.environ.get("SITEVERIQ_MAIL_BACKEND", "outbox").strip().lower(),
        # Exposes stored outbox mail through the API. Local, test and demo previews only.
        dev_outbox=os.environ.get("SITEVERIQ_DEV_OUTBOX", "false").strip().lower() in ("1", "true", "yes"),
        # Starting runs, adding domains and inviting people need a confirmed email address.
        require_verified_email=os.environ.get("SITEVERIQ_REQUIRE_VERIFIED_EMAIL", "true").strip().lower()
        not in ("0", "false", "no"),
        # A verified domain stays verified this long; then the proof must be checked again.
        domain_proof_ttl_s=_float("SITEVERIQ_DOMAIN_PROOF_TTL_DAYS", 30.0) * 86400,
        # Preview deployments: the dev outbox only shows mail addressed to these domains (empty: any).
        dev_outbox_domains=tuple(d.lower() for d in _list("SITEVERIQ_DEV_OUTBOX_DOMAINS", "")),
        ai=ai,
        monitor_cooldown_s=_float("SITEVERIQ_MONITOR_COOLDOWN_S", 60.0),
        monitor_max_concurrent=max(1, int(_float("SITEVERIQ_MONITOR_MAX_CONCURRENT", 4))),
        monitor_max_concurrent_per_org=max(1, int(_float("SITEVERIQ_MONITOR_MAX_CONCURRENT_PER_ORG", 2))),
        monitor_per_org_per_tick=max(1, int(_float("SITEVERIQ_MONITOR_PER_ORG_PER_TICK", 5))),
        monitor_claim_lease_s=_float("SITEVERIQ_MONITOR_CLAIM_LEASE_S", 120.0),
        monitor_scheduler=os.environ.get("SITEVERIQ_MONITOR_SCHEDULER", "true").strip().lower()
        not in ("0", "false", "no"),
    )
