# Release gates

Each gate is **pass** only when an automated test ran and passed in GitHub CI on the code named. **Local only**
means it was run in a developer container but not in CI. **Unverified** means nothing has exercised it yet; the
"What is missing" column says what would. Local counts alone never mark a gate as passed.

Where the evidence lives:
- **Code SHA.** The CI runs for a commit are listed under that commit on GitHub, and in the PR comments that link
  them. A commit does not record its own CI result: it cannot know it.
- **Per-test results.** CI uploads JUnit files for the backend (`backend-junit`: `unit.xml`, `browser.xml`), the
  Chromium UI suite (`ui-e2e-results`) and the WebKit suite (`webkit-e2e-results`). Retention is 30 days, from the
  commit that added this file. Earlier runs kept the UI results for 7 days and had no JUnit.
- **Isolated fixtures.**
  - Every security, budget and monitoring test runs against the synthetic demo shop
    (`backend/demo_shop/app.py`), in-process fakes, or a temporary SQLite file.
  - No test contacts a real site, payment provider, AI provider or mail server.

| # | Gate | Evidence (tests) | Status | What is missing |
|---|---|---|---|---|
| 1 | Functional QA on the synthetic shop: all 8 seeded defects caught, nothing destructive requested | `test_e2e.py` (real Chromium), `run.spec.ts` (UI) | **pass** (CI) | Owner review; a consented real site (needs the owner's approval) |
| 2 | Scope and SSRF: private, link-local and metadata addresses refused; DNS pinned; redirects re-checked; exact host:port allow-list for fixtures | `test_scope.py`, `test_api.py::test_ssrf_targets_rejected`, `test_e2e.py::test_scope_and_safety_controls_hold`, `test_domains.py::test_http_check_obeys_ssrf_rules`, `test_monitoring.py::test_probe_obeys_ssrf_rules`, `test_preview_mode.py` | **pass** (CI) | Independent security review |
| 3 | Tenant isolation, including under concurrency | `test_tenancy.py` (every run route discovered from the app; foreign and unknown runs indistinguishable; **6 organizations in parallel threads**), `test_accounts.py::test_members_and_invitations_are_tenant_scoped`, `test_billing.py::test_billing_is_tenant_scoped_and_role_gated`, `test_domains.py::test_domains_are_tenant_scoped`, `test_monitoring.py::test_monitoring_is_tenant_scoped_and_role_gated`, `test_showcase.py::test_showcase_never_opens_another_tenant`, `test_db_concurrency.py`, `auth.spec.ts` (UI cross-tenant) | **pass** (CI); concurrent test: see the PR's CI | Multi-process deployment (tests are single-process SQLite) |
| 4 | Budget reservation, enforcement, cancellation and refunds, including concurrent runs | `test_budget.py`, `test_api.py::test_budget_caps_enforced`, `test_e2e.py::test_time_budget_kills_long_command`, `test_planner.py::test_ai_planner_makes_no_call_when_budget_cannot_cover_worst_case`, `test_billing_integrity.py` (`test_concurrent_requests_cannot_oversell_the_quota`, `test_org_wide_ai_budget_is_reserved_across_concurrent_runs`, restart recovery, refunds) | **pass** (CI) | Real AI token spend (gate 7) |
| 5 | Payments: signed webhooks, idempotency, ordering, refunds | Internal sandbox: `test_billing.py`, `test_billing_integrity.py`, `billing.spec.ts` | Internal sandbox **pass** (CI). Stripe test mode **unverified** | A Stripe **test-mode** account run; plan: `docs/test-plans/payments-stripe-test-mode.md`. No live keys: they are refused in code |
| 6 | Defensive monitoring: shadow-mode recommendations, approval, verification by a later check, regression and rollback | `test_monitoring.py::test_recommendation_approval_verification_regression_and_rollback`, `::test_every_recommendation_has_a_change_a_rollback_and_a_note`, `test_monitoring_scheduling.py` (deadlines, caps, restart and duplicate safety), `test_domains.py::test_queued_run_never_starts_after_revocation`, `monitoring.spec.ts` (UI, fixture shop toggles its own headers) | **pass** (CI), in isolated fixtures | A consented real domain; nothing ever changes a customer's site (IronEye only proposes) |
| 7 | AI planner within budget | Stub client: `test_planner.py`, `test_ai_readiness.py` (key never exposed, Models API check outcomes) | Stub **pass** (CI). Live API **unverified** | A key the owner provides; plan: `docs/test-plans/ai-credentialed.md` |
| 8 | Arabic and English, accessibility | `design.spec.ts` (3 palettes × light/dark/OLED, axe), `landing.spec.ts`, `reconcile.spec.ts` (phones in EN and AR), custom accent contrast | **pass** (CI, Chromium) | Manual screen reader pass (VoiceOver, TalkBack) |
| 9 | Safari and devices | WebKit CI job: desktop Safari profile for the user-facing flows, iPhone profile for the phone layouts (`web/playwright.config.ts`) | WebKit: see the PR's CI. Real iPhone Safari **unverified** | WebKit on Linux is the same engine but not iOS Safari: there is no iOS keyboard, safe areas, rubber-band scrolling or real touch. Needs a real device |
| 10 | Preview protection: fixture-only, password gate, no keys, sign-up closed | `test_preview_mode.py` (CI). Container check through the gate: `docs/evidence/ironeye/reconcile/README.md` | Code **pass** (CI); container **local only** | A hosted preview (owner's decision). The Vercel project serves the web app only, behind Vercel Authentication, with no API |
| 11 | Secrets never reach the worker, logs or responses | `test_worker_env.py`, `test_ai_readiness.py::test_status_and_check_never_expose_the_key`, `test_billing.py::test_live_stripe_keys_are_refused`, `start.sh` re-exec (container check) | **pass** (CI); container **local only** | Secret scanning on the hosted platform |
| 12 | Domain ownership (DNS TXT, HTTP file) | `test_domains.py` (stub resolver, fixture HTTP), `domains.spec.ts` | **pass** (CI), fixtures | Real DNS on an owner domain |
| 13 | Email: verification, reset, invitations | `test_accounts.py` (outbox, SMTP with STARTTLS against a local fake), `accounts.spec.ts` | **pass** (CI), local outbox | Delivery through a real mail provider (free tier, owner's account) |
| 14 | Privacy policy, terms, support, owner approval | — | **unverified** | Owner and legal review |

## Not done here, on purpose
- No live payments, no AI spend, no hosting, no customer changes and no external active tests. Each needs the
  owner's explicit approval.
- No visual direction has been chosen: #13 versus #14 is the owner's call.
