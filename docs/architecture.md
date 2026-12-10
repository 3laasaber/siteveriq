# IronEye architecture (formerly SiteVeriq) (Milestone 1 vertical slice)

```
web (Next.js, :3000) --/api rewrite--> API (FastAPI, :8000) --JSON lines--> worker process (Playwright/Chromium)
                                         |  SQLite + artifacts dir                   |  pinned DNS + origin routing
                                         |  optional Claude planner (metered)        v
                                                                              target site (in scope only)
```

## Run lifecycle
1. `POST /api/runs` validates consent, budget limits against server caps, and the target (scope/SSRF).
2. A run thread starts an isolated worker process and opens the target.
3. Loop: observe page → derive *candidate actions* from the real DOM (in-scope links, forms) → planner picks one
   candidate by id → worker executes it → deterministic checks turn observations into findings with evidence.
4. The run stops on: no more candidates, `max_steps`, `max_seconds`, planner stop, cancellation, or error.
5. `GET /api/runs/{id}/report.json` exports findings, steps, events and screenshot SHA-256 integrity checks.

## Controls enforced in code (not prompts)
| Control | Where | Verified by |
|---|---|---|
| http/https only, no URL credentials, allowed ports | `scope.validate_target` | `test_scope.py` |
| Every resolved IP must be public unless exact `host:port` is an approved local fixture | `scope.validate_target` | `test_scope.py`, `test_api.py` |
| DNS pinned to validated IP; all other hostnames unresolvable (`--host-resolver-rules`) | worker launch | `test_e2e.py::test_scope_and_safety_controls_hold` (redirect to `169.254.169.254` blocked) |
| Off-origin requests/websockets aborted; service workers blocked; downloads refused | worker routing | same test (third-party script blocked) |
| Destructive-looking links/forms (logout, delete…) and credential/payment forms never exercised | `planner.build_candidates`, `orchestrator.absorb_links` | fixture records `/admin/delete-all` never requested |
| Link checks send no cookies (no session side effects) | worker `check_links` | found during development; see PR |
| Max steps / wall-clock: each worker command gets only the remaining time; process group killed on overrun | `orchestrator`, `worker_client` | `test_max_steps_enforced`, `test_time_budget_kills_long_command` |
| Cancellation kills the worker mid-command | `Runner.cancel` | `test_cancel_stops_worker_mid_command`, UI E2E |
| AI spend: worst-case reservation before each call; no call if it does not fit; settled from reported usage | `budget.BudgetMeter`, `planner.AnthropicPlanner` | `test_planner.py`, `test_budget.py` |
| AI may only choose listed candidate ids; page text is wrapped as untrusted data | `planner.AnthropicPlanner` | `test_planner.py` |
| Worker gets a stripped environment (no API keys), own temp HOME, own process group, core dumps off, file size limit | `worker_client` | code review |
| Artifact paths validated; run ids validated; security headers | `api.py` | `test_api.py` |

## Accounts and tenancy (Milestone 2)
| Control | Where | Verified by |
|---|---|---|
| Every run, report, screenshot, overview and cancel route requires a session and is scoped to the caller's organization; another organization's run answers 404, exactly like an unknown id | `api.run_for`, `db.get_run_for_org`, `db.list_runs/overview(org_id)` | `test_tenancy.py` (routes discovered from the app, so a new run route without a test fails), e2e `auth.spec.ts` |
| Passwords: scrypt (N=2^14, r=8, p=1), per-user salt; unknown emails still pay a hash check | `auth.py` | `test_auth.py` |
| Sessions: 256-bit random token in an HttpOnly, SameSite=Lax cookie (Secure when `SITEVERIQ_COOKIE_SECURE`); only its SHA-256 is stored; expiry and logout revoke server-side; membership re-checked on each request | `auth.py`, `db.session` | `test_auth.py`, `test_tenancy.py` |
| CSRF: unsafe `/api/` requests need `X-Requested-With: siteveriq`; a stated Origin must be one we serve; cross-site fetch metadata refused | `api.py` middleware | `test_auth.py` |
| Login throttling: 10 failures per email and 50 per client per 15 min; one generic error message | `auth.LoginThrottle` | `test_auth.py` |
| Per-organization active-run cap (checked before any DNS work) | `api.create_run` | `test_tenancy.py` |
| Preferences stored per user and validated server-side, including the WCAG AA rule for custom accents | `prefs.validate_prefs` | `test_auth.py`, e2e `auth.spec.ts` |
| Organization branding (name, report accent, footer, white label) changeable by owners/admins only; the accent is re-validated when the report is rendered | `api.update_org`, `api.render_report` | `test_tenancy.py`, `test_api.py` |
| Shared HTML report: every value escaped, no scripts allowed by its CSP, English or Arabic (RTL) | `api.render_report` | `test_api.py`, e2e `run.spec.ts` |
| Finding text: checks store a message key and parameters; English and Arabic are rendered from one catalogue with placeholder parity tests | `messages.py` | `test_checks.py`, `test_e2e.py` |
| Domain ownership: runs only against domains the organization verified (DNS TXT `_siteveriq.<domain>` or `/.well-known/siteveriq-verify.txt`); unverified hostnames are refused before any DNS lookup; a verified domain covers its subdomains; operator-approved local fixtures are exempt | `domains.py`, `api.create_run` | `test_domains.py`, e2e `domains.spec.ts` |
| HTTP verification fetch uses the run SSRF rules, connects only to the validated address, follows no redirects, reads at most 512 bytes; checks are rate limited per domain | `domains.fetch_pinned` | `test_domains.py` |
| Email tokens (verify 24 h, reset 1 h) and invitation tokens (7 days): 256-bit, stored as SHA-256 only, single use, one live token per purpose | `accounts_api.py`, `db.consume_email_token` | `test_accounts.py` |
| Password reset answers the same whether or not the account exists; per-client throttling; a new password signs out every session | `accounts_api.request_reset/confirm_reset` | `test_accounts.py`, e2e `accounts.spec.ts` |
| Starting runs, adding domains and inviting people need a confirmed email (`SITEVERIQ_REQUIRE_VERIFIED_EMAIL`) | `api.verified` | `test_accounts.py` |
| Roles: owners manage everyone; admins manage admins and members but never owners and cannot grant ownership; the last owner cannot leave or be demoted; removal ends that member's sessions for the organization immediately | `accounts_api.can_change`, `db.remove_member` | `test_accounts.py`, e2e `accounts.spec.ts` |
| Invitations are bound to the invited address: a signed-in user with another email is refused; an existing account must sign in first | `accounts_api.accept` | `test_accounts.py` |
| Logos: PNG, JPEG or WebP identified by bytes (never by name or client type), at most 256 KB and 16–2048 px; SVG refused; served with nosniff and a sandbox CSP; admins only; per organization | `images.py`, `api.upload_logo` | `test_logo.py`, e2e `accounts.spec.ts` |
| Mail: `outbox` (local, default) or `smtp` from environment only (free SMTP tiers work); the outbox API exists only with `SITEVERIQ_DEV_OUTBOX=true` (tests and demo, never production) | `mailer.py` | `test_accounts.py` |

## Determinism and evidence
Findings are computed from observed status codes, DOM, console and network data. Fingerprints exclude
volatile values (step numbers, language-specific labels), so identical site state and actions produce identical
findings; `test_results_are_deterministic` runs twice and compares fingerprints and action sequences.

## Synthetic fixture
`backend/demo_shop` is a local shop with eight documented seeded defects (`SEEDED_DEFECTS`).
`test_full_run_finds_every_seeded_defect_and_nothing_invented` requires every non-info finding to map to a
seeded defect and every seeded defect to be found.

## Billing, trials and sandbox payments (Milestone 3)
Prices in the catalogue are **proposals** for the owner to approve. Cost rates are assumptions set through the
environment (`SITEVERIQ_COST_*`); nothing here is a measured cloud bill.

| Control | Where | Verified by |
|---|---|---|
| Every organization starts on a trial (runs and days from `SITEVERIQ_TRIAL_RUNS` / `SITEVERIQ_TRIAL_DAYS`, 30 steps / 300 s per run); the row is created on first use | `billing_api.Billing.subscription` | `test_billing.py::test_trial_quota_then_purchase_and_refund` |
| A run is charged when it is created, under one lock with the quota check, so parallel requests cannot overspend; runs come from the plan quota first, then from purchased packs; requests above the plan's step/time limit, past the period end or over the AI budget answer 402 with a code (`plan_limit`, `plan_expired`, `quota_exhausted`, `ai_budget`) | `Billing.reserve_run`, `api.create_run` | `test_billing.py` |
| A run that failed or was cancelled before doing any step is refunded automatically | `Billing.after_run` | `test_runs_that_never_start_are_refunded` |
| Quotes: price vs estimated operating cost per run, from measured usage of finished runs when there are at least 3, otherwise the worst case for the plan limits; prices below the target margin are flagged in the UI | `billing.quote` | `test_quote_*`, e2e `billing.spec.ts` |
| Checkout needs a confirmed email and an admin; only owners can refund; payments and credits are per organization (another organization's payment answers 404) | `billing_api` routes | `test_billing_is_tenant_scoped_and_role_gated` |
| Payment state changes only through signed webhooks: HMAC-SHA256 over `t.body` (Stripe-compatible `t=…,v1=…` header), 5-minute window, constant-time compare; each event id is applied once; transitions are guarded (open→paid/failed, paid→refunded) | `billing.verify_signature`, `apply_event` | `test_signature_verification`, `test_webhooks_require_valid_signatures_and_are_idempotent` |
| The sandbox provider signs its own events with a per-installation secret (env, or generated once with mode 0600); the checkout page shows a test-mode notice and charges nothing | `billing.sandbox_secret`, `app/billing/checkout` | `test_sandbox_secret_*`, e2e `billing.spec.ts` |
| Stripe is used only with a test key (`sk_test_…`) and its own webhook secret, both from the environment; with a live key, checkout answers 503 and no payment is created | `billing.stripe_test_key` | `test_live_stripe_keys_are_refused`, `test_live_key_blocks_checkout_but_not_the_billing_page`, `test_stripe_webhook_needs_its_own_secret` |
| A refund withdraws the credits that the payment granted; a refunded plan ends | `apply_event` | `test_trial_quota_then_purchase_and_refund`, e2e `billing.spec.ts` |

## Passive defensive monitoring (Milestone 4)
Monitoring observes; it never changes a customer's site or DNS, and it never probes beyond what a visitor sees.

| Control | Where | Verified by |
|---|---|---|
| Only domains the organization has verified can be monitored. Every check re-checks verification, so a monitor that outlives its domain makes no request. Removing a domain deletes its monitors | `monitoring_api.create_monitor`, `Monitoring.check`, `api.delete_domain` | `test_only_verified_domains_can_be_monitored`, `test_checks_stop_if_the_domain_is_no_longer_verified`, `test_removing_the_domain_stops_monitoring` |
| A check sends one GET of `/` through the run SSRF rules: pinned to the validated address, no redirects, body capped at 64 KB, a descriptive User-Agent. Plus ordinary public DNS lookups (A, AAAA, NS, MX, SPF, DMARC). No ports, paths or payloads | `monitoring.http_probe`, `monitoring.dns_observe` | `test_first_check_is_passive_and_proposes_hardening` (the fixture logs exactly `["/"]`), `test_probe_obeys_ssrf_rules` |
| TLS: the certificate is validated against the system trust store; its expiry warns under 14 days and is critical under 7; an untrusted certificate is critical | `http_probe`, `evaluate` | `test_probe_reads_a_real_certificate_and_flags_its_expiry` and `test_probe_refuses_an_untrusted_certificate` (real local TLS server, `openssl`-issued certificates), `test_tls_expiry_thresholds_and_errors` |
| Alerts (down, TLS, slow, DNS drift) open and resolve from check results. Owners and admins with a confirmed email are mailed when a critical alert or a DNS change opens and on recovery, never on repeats | `Monitoring._sync_alerts` | `test_outage_opens_an_alert_mails_admins_and_recovers`, `test_dns_drift_alerts_and_can_be_accepted` |
| Recommendations run in shadow mode. Each has an exact change, a rollback and a reason. Transitions are compare-and-set (proposed→approved/dismissed, dismissed→proposed, approved/verified→rolled back, rolled back→approved). Only a later check can mark one verified, or regressed when the problem returns. Every step is kept in an append-only record of who, when and the note | `USER_ACTIONS`, `db.transition_recommendation` | `test_recommendation_approval_verification_regression_and_rollback`, e2e `monitoring.spec.ts` |
| Entitlement: the number of monitored domains comes from the plan and purchased add-ons (the trial includes one). Beyond it, creation answers 402 and scheduled checks make no request | `Monitoring.within_plan` | `test_plan_limits_monitoring` |
| Intervals of 15 min to 1 day. Manual checks have a cooldown (`SITEVERIQ_MONITOR_COOLDOWN_S`, 60 s). The last 500 checks per monitor are kept. The scheduler is a single background thread (`SITEVERIQ_MONITOR_SCHEDULER`) | `monitoring_api` | `test_pause_interval_and_delete` |
| Tenancy: every route is scoped to the caller's organization (404 otherwise); members can read; only owners and admins act | `monitoring_api` routes | `test_monitoring_is_tenant_scoped_and_role_gated` |

## AI provider readiness
| Control | Where | Verified by |
|---|---|---|
| The key comes only from `ANTHROPIC_API_KEY`, or from a secret file named by `ANTHROPIC_API_KEY_FILE` that must not be readable by other users. No route, form or log accepts or returns it, and the worker process never inherits it or the file path | `config.load_api_key`, `config.read_key_file`, `worker_client` | `test_key_from_environment_or_private_file`, `test_status_and_check_never_expose_the_key`, `test_worker_env.py` |
| Status for owners and admins: provider, model, effort, key source (environment, file or none), prices, the per-run cap and the plan's AI budget, plus what is missing | `ai_status` routes, Settings → AI provider | `test_ai_routes_are_role_gated`, e2e `ai.spec.ts` |
| Connection check (owners, once per 30 s): `models.retrieve`, which bills no tokens. Errors are mapped to: key rejected, no permission, model unavailable, rate limited, network | `ai_status.check_connection` | `test_connection_check_outcomes` (the real SDK over HTTP against a local stand-in for the API) |
| Planner request: structured JSON output with the configured effort, untrusted site data framed as data, usage metered at list price and capped before each call | `planner.AnthropicPlanner` | `test_planner_through_the_real_sdk_sends_the_expected_request_and_meters_usage`, `test_planner.py` |

## Preview / staging package
`deploy/preview/` builds one container for hands-on review with synthetic data. It is not a production layout.

- **Processes:** Next.js listens on `$PORT`. The API (`127.0.0.1:8000`) and the demo shop (`127.0.0.1:8100`) stay
  inside the container, and the API starts its browser worker as usual.
- **Gate:** `web/proxy.ts` (Next.js proxy) requires HTTP Basic credentials on every route, the `/api` rewrite
  included, when `SITEVERIQ_PREVIEW_PASSWORD` is set. It does nothing when the variable is unset (development,
  tests). `start.sh` refuses to start without it.
- **Seed:** `python -m siteveriq.demo_seed` drives the public HTTP API, so demo data passes the same validation, CSRF
  and tenancy checks as user actions. Emailed tokens are read from the dev outbox. It is recorded in
  `demo-seeded.json` and is idempotent.
- **Demo inbox:** `/inbox` reads `/api/dev/outbox`, which exists only when `SITEVERIQ_DEV_OUTBOX` is on with the
  outbox mail backend. Links are shown on the browser's own origin.

## IronEye experience (public landing, live demo, session probe)
- `/welcome` is the public landing; a signed-out visit to `/` goes there. `GET /api/auth/session` answers 200
  with `{"me": null}` when signed out, so the landing makes no failing request (no 401 noise in the console).
- **Live demo:** `GET /api/showcase` exists only when `SITEVERIQ_SHOWCASE=true` (preview/local stacks; off in
  `.env.example` and `deploy/api`). It reads the run recorded in `demo-seeded.json`, so it is always a real fixture
  run, never invented numbers. It returns a whitelist only: no emails, organization, IDs of other tenants, prices
  or tokens. `GET /api/showcase/artifacts/{name}` serves a screenshot only if it is a step of that run *and* its
  SHA-256 still matches the recorded hash (`tests/test_showcase.py`).
- **Command palette** (Ctrl/⌘K), **evidence viewer** (arrow keys follow the reading direction, focus trapped and
  restored), and the run **timeline** live in `web/components/`; covered by `web/e2e/ironeye.spec.ts`.

## Known limits
- Single-node: runs execute in API threads; no external queue. SQLite only.
- Sign-up is open unless `SITEVERIQ_ALLOW_SIGNUP=false`. A user can belong to several organizations and switch.
- Real email delivery needs an SMTP account configured by the operator; it is not exercised in CI.
- DNS verification uses the server's resolver; it is unit-tested with a fake resolver, not against public DNS in CI.
- Payments are sandbox only. The Stripe test-mode path is unit-tested against signed events but has not been
  run against Stripe's servers (no account is configured). Taxes, invoices and receipts are not implemented.
- Monitoring runs in the API process (one scheduler thread, checks in sequence); a large number of monitors
  would need a separate worker. DNS observations are not exercised against public DNS in CI.
- The AI provider has not been called with a real key (none is configured and spending needs owner approval).
  The SDK is exercised over real HTTP against a local stand-in for the API.
- Accessibility checks are an automated subset, not a WCAG audit.
- Identical forms (same action and field names) are exercised once per run.
- Worker RSS reported is the Python worker process only, not Chromium child processes.
