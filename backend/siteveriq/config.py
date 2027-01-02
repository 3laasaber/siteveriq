"""Runtime settings, read from environment variables only (never from requests)."""

from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

# USD per million tokens, Anthropic first-party list prices. Used to meter and
# hard-cap AI planner spend. A model missing from this table cannot be used
# unless explicit prices are configured, because spend could not be metered.
# Haiku 5.5 has a higher rate card above 100K prompt tokens; planner prompts are capped far below that.
# Cache reads are metered at the full input price, which over-estimates and never under-counts.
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


EFFORTS = ("low", "medium", "high", "xhigh", "max")


class KeyFileError(ValueError):
    """The configured key file cannot be used; the message never contains key material."""


def read_key_file(path: str, name: str = "ANTHROPIC_API_KEY_FILE") -> str:
    """Read an API key from a secret file (Docker/Kubernetes secrets). It must not be readable by other users."""
    p = Path(path)
    try:
        st = p.stat()
    except OSError as exc:
        raise KeyFileError(f"{name}: cannot read {path} ({exc.__class__.__name__})") from None
    if not p.is_file():
        raise KeyFileError(f"{name}: {path} is not a file")
    if st.st_mode & 0o077:
        raise KeyFileError(f"{name}: {path} is readable by other users (run chmod 600)")
    key = p.read_text(encoding="utf-8").strip()
    if not key:
        raise KeyFileError(f"{name}: {path} is empty")
    return key


def ai_key_source() -> tuple[str, str | None]:
    """Where the Anthropic key comes from: ("environment"|"file"|"none", problem or None). Never returns the key."""
    if os.environ.get("ANTHROPIC_API_KEY", "").strip():
        return "environment", None
    path = os.environ.get("ANTHROPIC_API_KEY_FILE", "").strip()
    if not path:
        return "none", None
    try:
        read_key_file(path)
    except KeyFileError as exc:
        return "file", str(exc)
    return "file", None


def load_api_key() -> str | None:
    """The key itself, only for constructing the SDK client. Not stored, logged or returned by any route."""
    env = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if env:
        return env
    path = os.environ.get("ANTHROPIC_API_KEY_FILE", "").strip()
    return read_key_file(path) if path else None


def openai_key() -> str | None:
    """The key of an OpenAI-compatible service. Read when a call is made; not stored, logged or returned by any route."""
    if env := os.environ.get("SITEVERIQ_OPENAI_API_KEY", "").strip():
        return env
    path = os.environ.get("SITEVERIQ_OPENAI_API_KEY_FILE", "").strip()
    return read_key_file(path, "SITEVERIQ_OPENAI_API_KEY_FILE") if path else None


@dataclass(frozen=True)
class OpenAISettings:
    """Any service that speaks OpenAI's chat completions: OpenAI itself, or LM Studio, llama.cpp, vLLM or Ollama on this computer."""
    url: str = "https://api.openai.com/v1"
    model: str = ""
    price_in_per_mtok: float | None = None
    price_out_per_mtok: float | None = None

    @property
    def local(self) -> bool:
        """On this computer or its private network: no price is needed, and nothing leaves it."""
        host = (urlsplit(self.url).hostname or "").lower()
        try:
            return ipaddress.ip_address(host).is_private
        except ValueError:
            return host in ("localhost", "host.docker.internal")

    @classmethod
    def from_env(cls) -> "OpenAISettings":
        e = os.environ.get
        price = lambda k: float(e(k)) if e(k, "").strip() else None  # noqa: E731
        return cls((e("SITEVERIQ_OPENAI_URL") or cls.url).strip().rstrip("/"), e("SITEVERIQ_OPENAI_MODEL", "").strip(),
                   price("SITEVERIQ_OPENAI_PRICE_IN_PER_MTOK"), price("SITEVERIQ_OPENAI_PRICE_OUT_PER_MTOK"))


@dataclass(frozen=True)
class AISettings:
    provider: str  # "none" | "anthropic"
    model: str
    api_key_present: bool
    price_in_per_mtok: float | None
    price_out_per_mtok: float | None
    max_output_tokens: int
    effort: str
    key_source: str = "none"  # environment | file | none
    key_problem: str | None = None

    @property
    def missing(self) -> list[str]:
        """What is missing for the AI planner to work. Empty means usable."""
        if self.provider == "none":
            return ["SITEVERIQ_AI_PROVIDER (set to 'anthropic' to enable the AI planner)"]
        out: list[str] = []
        if self.provider != "anthropic":
            out.append(f"unsupported provider '{self.provider}' (supported: anthropic)")
        if self.key_problem:
            out.append(self.key_problem)
        elif not self.api_key_present:
            out.append("ANTHROPIC_API_KEY or ANTHROPIC_API_KEY_FILE")
        if self.effort not in EFFORTS:
            out.append(f"SITEVERIQ_AI_EFFORT must be one of {', '.join(EFFORTS)}")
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
class AgentSettings:
    provider: str = "none"  # none | ollama | openai | anthropic
    second: str = ""  # a second one beside it: then a scan can use either, or both (agent/model.py, modes)
    model: str = "qwen3-vl:4b-instruct"
    url: str = "http://127.0.0.1:11434"
    vision: str = "first"  # off | first (each new page once) | always
    context: int = 8192
    threads: int = 0
    timeout_s: float = 300.0
    max_seconds: int = 3600
    max_steps: int = 400
    goals: bool = True  # the model reaches goals step by step, beside the tests it picks (agent/journey.py)
    opinions: bool = False  # may a problem that only the model sees, and nothing measures, count as a finding?
    cases: int = 0  # rounds of up to eight cases that the model works out from the site's own rules (agent/cases.py); too much for a small model
    openai: OpenAISettings = field(default_factory=OpenAISettings)

    @classmethod
    def from_env(cls) -> "AgentSettings":
        e = os.environ.get
        provider = e("SITEVERIQ_AGENT_PROVIDER", "none").strip().lower() or "none"
        return cls(
            provider=provider,
            second=e("SITEVERIQ_AGENT_SECOND_PROVIDER", "").strip().lower(),
            openai=OpenAISettings.from_env(),
            model=e("SITEVERIQ_AGENT_MODEL", cls.model).strip(),
            url=(e("SITEVERIQ_OLLAMA_URL") or cls.url).strip().rstrip("/"),
            vision=e("SITEVERIQ_AGENT_VISION", "always" if provider == "anthropic" else "first").strip().lower(),
            context=int(e("SITEVERIQ_AGENT_CONTEXT", "8192")),
            threads=int(e("SITEVERIQ_OLLAMA_THREADS", "0")),
            timeout_s=float(e("SITEVERIQ_AGENT_TIMEOUT_S", "300")),
            max_seconds=int(e("SITEVERIQ_AGENT_MAX_SECONDS", "3600")),
            max_steps=int(e("SITEVERIQ_AGENT_MAX_STEPS", "400")),
            goals=e("SITEVERIQ_AGENT_GOALS", "1").strip() == "1",
            cases=int(e("SITEVERIQ_AGENT_CASES", "3" if provider == "anthropic" else "0")),
            opinions=e("SITEVERIQ_AGENT_OPINIONS", "1" if provider == "anthropic" else "0").strip() == "1",
        )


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
    max_pause_s: float
    worker_memory_mb: int
    cors_origins: list[str]
    allow_signup: bool
    session_ttl_s: float
    cookie_secure: bool
    max_active_runs_per_org: int
    max_rechecks_per_day: int  # second looks at single problems, per organization; they use no run of the plan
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
    # The machine, which may be shared with other projects (machine.py). Operators see its numbers; customers do not.
    operators: tuple[str, ...] = ()
    memory_per_scan_mb: int = 700
    min_disk_mb: int = 1024
    artifact_days: int = 0  # 0 keeps pictures and recordings forever
    # Authorized load tests: visitors at once, duration, and tests at the same time on this machine.
    load_max_visitors: int = 50
    load_max_seconds: int = 120
    load_max_tests: int = 2
    # Auto defense talks to this address only. Change it only to test against a stand-in (labs/edge.py).
    cloudflare_api: str = "https://api.cloudflare.com/client/v4"
    dev_outbox_domains: tuple[str, ...] = ()
    # Signed-in API requests per organization. Following a running scan (see api.PROGRESS) has its own allowance.
    api_rate_per_minute: int = 60
    api_rate_per_hour: int = 600
    api_progress_per_minute: int = 600
    # Preview/staging: no request leaves the machine. Only the approved private targets (the demo shop) can be
    # tested, monitored or verified; public targets and DNS verification are refused before any lookup.
    fixture_only: bool = False
    agent: AgentSettings = field(default_factory=AgentSettings)
    # Public read-only live demo of the seeded synthetic run (landing page). Preview and demo containers only.
    showcase: bool = False
    # The edition that runs on the customer's own computer (siteveriq/local): no plans, no quotas, no mail.
    local: bool = False

    def change(self, **fields) -> None:
        """The local edition only: the person at the computer changes a choice while the program runs."""
        if not self.local:
            raise RuntimeError("settings are fixed")
        for name, value in fields.items():
            getattr(self, name)
            object.__setattr__(self, name, value)


def load_settings() -> Settings:
    provider = os.environ.get("SITEVERIQ_AI_PROVIDER", "none").strip().lower() or "none"
    model = os.environ.get("SITEVERIQ_AI_MODEL", "claude-opus-5-5").strip()
    known = MODEL_PRICES_PER_MTOK.get(model)
    price_in = os.environ.get("SITEVERIQ_AI_PRICE_IN_PER_MTOK")
    price_out = os.environ.get("SITEVERIQ_AI_PRICE_OUT_PER_MTOK")
    p_in = float(price_in) if price_in else (known[0] if known else None)
    p_out = float(price_out) if price_out else (known[1] if known else None)
    key_source, key_problem = ai_key_source()
    ai = AISettings(
        provider=provider,
        model=model,
        api_key_present=key_source != "none" and key_problem is None,
        price_in_per_mtok=p_in,
        price_out_per_mtok=p_out,
        max_output_tokens=_int("SITEVERIQ_AI_MAX_OUTPUT_TOKENS", 2048),
        effort=os.environ.get("SITEVERIQ_AI_EFFORT", "low").strip().lower(),
        key_source=key_source,
        key_problem=key_problem,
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
        max_pause_s=_float("SITEVERIQ_MAX_PAUSE_S", 900.0),
        worker_memory_mb=_int("SITEVERIQ_WORKER_MEMORY_MB", 0),
        cors_origins=_list("SITEVERIQ_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"),
        allow_signup=os.environ.get("SITEVERIQ_ALLOW_SIGNUP", "true").strip().lower() in ("1", "true", "yes"),
        session_ttl_s=_float("SITEVERIQ_SESSION_TTL_HOURS", 12.0) * 3600,
        # Set to true whenever the app is served over HTTPS (any non-local deployment).
        cookie_secure=os.environ.get("SITEVERIQ_COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes"),
        max_active_runs_per_org=_int("SITEVERIQ_MAX_ACTIVE_RUNS_PER_ORG", 3),
        max_rechecks_per_day=_int("SITEVERIQ_MAX_RECHECKS_PER_DAY", 50),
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
        fixture_only=os.environ.get("SITEVERIQ_FIXTURE_ONLY", "false").strip().lower() in ("1", "true", "yes"),
        showcase=os.environ.get("SITEVERIQ_SHOWCASE", "false").strip().lower() in ("1", "true", "yes"),
        ai=ai,
        agent=AgentSettings.from_env(),
        api_rate_per_minute=max(1, _int("SITEVERIQ_API_RATE_PER_MINUTE", 60)),
        api_rate_per_hour=max(1, _int("SITEVERIQ_API_RATE_PER_HOUR", 600)),
        api_progress_per_minute=max(1, _int("SITEVERIQ_API_PROGRESS_PER_MINUTE", 600)),
        monitor_cooldown_s=_float("SITEVERIQ_MONITOR_COOLDOWN_S", 60.0),
        operators=tuple(x.lower() for x in _list("SITEVERIQ_OPERATORS")),
        memory_per_scan_mb=max(0, int(_float("SITEVERIQ_MEMORY_PER_SCAN_MB", 700))),
        min_disk_mb=max(0, int(_float("SITEVERIQ_MIN_DISK_MB", 1024))),
        artifact_days=max(0, int(_float("SITEVERIQ_ARTIFACT_DAYS", 0))),
        load_max_visitors=max(1, int(_float("SITEVERIQ_LOAD_MAX_VISITORS", 50))),
        load_max_seconds=max(20, int(_float("SITEVERIQ_LOAD_MAX_SECONDS", 120))),
        load_max_tests=max(1, int(_float("SITEVERIQ_LOAD_MAX_TESTS", 2))),
        cloudflare_api=os.environ.get("SITEVERIQ_CLOUDFLARE_API", "").strip() or "https://api.cloudflare.com/client/v4",
        monitor_max_concurrent=max(1, int(_float("SITEVERIQ_MONITOR_MAX_CONCURRENT", 4))),
        monitor_max_concurrent_per_org=max(1, int(_float("SITEVERIQ_MONITOR_MAX_CONCURRENT_PER_ORG", 2))),
        monitor_per_org_per_tick=max(1, int(_float("SITEVERIQ_MONITOR_PER_ORG_PER_TICK", 5))),
        monitor_claim_lease_s=_float("SITEVERIQ_MONITOR_CLAIM_LEASE_S", 120.0),
        monitor_scheduler=os.environ.get("SITEVERIQ_MONITOR_SCHEDULER", "true").strip().lower()
        not in ("0", "false", "no"),
    )
