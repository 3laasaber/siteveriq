"""Refuse to start a public deployment with settings that are only safe on a private machine.

    python -m siteveriq.preflight      # exit 0 when ready, 1 with the list of problems otherwise
"""

from __future__ import annotations

import os
import sys
from urllib.parse import urlsplit

from .config import Settings, load_settings
from .mailer import smtp_settings_from_env


def problems(s: Settings) -> list[str]:
    out = []
    if not s.public_url.startswith("https://"):
        out.append("SITEVERIQ_PUBLIC_URL must be the public https:// address.")
    if s.cors_origins != [s.public_url]:
        out.append("SITEVERIQ_CORS_ORIGINS must be exactly the public address.")
    if not s.cookie_secure:
        out.append("SITEVERIQ_COOKIE_SECURE must be true.")
    if s.mail_backend != "smtp":
        out.append("SITEVERIQ_MAIL_BACKEND must be smtp: with the outbox nobody receives a confirmation email.")
    else:
        out += [f"{name} is missing." for name in smtp_settings_from_env().missing]
    if s.dev_outbox:
        out.append("SITEVERIQ_DEV_OUTBOX must be off: it shows every stored email.")
    if s.allowed_private_targets:
        out.append("SITEVERIQ_ALLOWED_PRIVATE_TARGETS must be empty: scans could reach the server's own network.")
    if s.fixture_only:
        out.append("SITEVERIQ_FIXTURE_ONLY must be off: customers could not scan their sites.")
    if s.showcase:
        out.append("SITEVERIQ_SHOWCASE must be off: the public live demo belongs to the preview with its synthetic shop.")
    if not s.require_domain_verification:
        out.append("SITEVERIQ_REQUIRE_DOMAIN_VERIFICATION must be on: only proven owners may scan a site.")
    if not s.require_verified_email:
        out.append("SITEVERIQ_REQUIRE_VERIFIED_EMAIL must be on.")
    if os.environ.get("SITEVERIQ_DEV_WINDOWS_WORKER"):
        out.append("SITEVERIQ_DEV_WINDOWS_WORKER must be unset: it removes the browser worker's limits.")
    if s.ai.provider != "none" and s.ai.missing:
        out += [f"AI planner: {m}" for m in s.ai.missing]
    return out


def main() -> int:
    if os.environ.get("SITEVERIQ_LOCAL_MODE", "").strip().lower() in ("1", "true", "yes"):
        if urlsplit(load_settings().public_url).hostname not in ("localhost", "127.0.0.1"):
            print("NOT READY: SITEVERIQ_LOCAL_MODE only works with a localhost SITEVERIQ_PUBLIC_URL.", file=sys.stderr)
            return 1
        print("Local mode: public deployment checks skipped.")
        return 0
    found = problems(load_settings())
    for p in found:
        print(f"NOT READY: {p}", file=sys.stderr)
    if not found:
        print("Settings are safe for a public deployment.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
