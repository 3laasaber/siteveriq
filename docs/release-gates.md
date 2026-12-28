# Release gates

This page is about the owl version with the changes of PR #16 ported to it: branch `claude/m9-port16`, code at `077124a`,
measured on 28 December 2026.

- **Pass** needs an automated test that ran and passed in GitHub CI on the code named. **No gate is a pass yet: this branch
  has not been pushed, so CI has not run on it.**
- **Local** means that the tests named ran and passed in the development container on this code, and nowhere else.
- **Unverified** means that nothing has exercised it on this code.

CI results of PR #16 (`claude/m8-ironeye-reconcile`) are for other code with another UI. They do not count here.

## Local results on this branch

| Suite | Result |
|---|---|
| Backend, without a browser | 639 passed, 0 failed |
| Backend, real Chromium | 12 passed, 0 failed |
| Web, `tsc --noEmit` and `next build` | Clean |
| Web, Playwright on the production build, Chromium, with axe | 54 passed, 0 failed |
| Web, WebKit | **Not run.** WebKit is not installed in the container. The CI job exists and has never run on this code |
| Preview container, through its gate | Passed, by hand: see below |

The web suite ran in its own network namespace, without internet access.

From the first CI run on, JUnit files hold the result of every test for 30 days: `backend-junit`, `ui-e2e-results` and
`webkit-e2e-results`. No test contacts a real site, payment provider, AI provider or mail server: they use the synthetic
shop (`backend/demo_shop/app.py`), in-process stand-ins and temporary SQLite files.

## Gates

| # | Gate | Evidence (tests) | Status | What is missing |
|---|---|---|---|---|
| 1 | Function checks on the synthetic shop: all 8 seeded defects caught, nothing invented | `test_e2e.py` (real Chromium), `run.spec.ts` | **Local** | CI; a consented real site. The 8 defects are known to the authors: this does not measure detection on unknown sites |
| 2 | Scope and SSRF: private, link-local and metadata addresses refused, DNS pinned, redirects re-checked | `test_scope.py`, `test_api.py::test_ssrf_targets_rejected`, `test_e2e.py::test_scope_and_safety_controls_hold`, `test_domains.py::test_http_check_obeys_ssrf_rules`, `test_monitoring.py::test_probe_obeys_ssrf_rules`, `test_preview_mode.py` | **Local**, with a known gap | The TLS check does its own DNS lookup outside the isolated worker (known bug 3 in `PROJECT_STATUS.md`); an independent review |
| 3 | Data of one organization is never visible to another, also under load | `test_tenancy.py` (every run route found in the app; six organizations in parallel, including the comparison, protection and dashboard routes), `test_accounts.py`, `test_billing.py`, `test_domains.py`, `test_monitoring.py`, `test_showcase.py::test_showcase_never_opens_another_tenant`, `test_db_concurrency.py`, `auth.spec.ts` | **Local** | CI; more than one server process |
| 4 | Budgets, cancellation and refunds, also with concurrent runs | `test_budget.py`, `test_api.py::test_budget_caps_enforced`, `test_e2e.py::test_time_budget_kills_long_command`, `test_planner.py`, `test_billing_integrity.py` | **Local** | CI; real AI spend (gate 7) |
| 5 | Payments: signed webhooks, order, repeats, refunds | Internal sandbox: `test_billing.py`, `test_billing_integrity.py`, `billing.spec.ts` | Sandbox **local**. Stripe test mode **unverified** | A Stripe test account: [plan](test-plans/payments-stripe-test-mode.md). Live keys are refused in code |
| 6 | Monitoring: advice, approval, a later check that confirms it, and rollback | `test_monitoring.py`, `test_monitoring_scheduling.py`, `test_monitoring_enhanced.py`, `monitoring.spec.ts` | **Local** | CI; a consented real domain; a long period. Nothing is ever changed on a customer's site |
| 7 | AI within its budget | Stand-ins: `test_planner.py`, `test_ai_readiness.py`, `test_ai_provider.py`, `test_assistant_api.py` | Stand-ins **local**. Anthropic **unverified** | A key from the owner: [plan](test-plans/ai-credentialed.md). The owner has used the local Ollama model; it was not used here |
| 8 | Arabic, English and accessibility | `design.spec.ts` (5 palettes in light, dark and OLED, with axe), `landing.spec.ts`, `product.spec.ts`, `reconcile.spec.ts` (every page at 360 px in Arabic) | **Local**, Chromium | CI; a person with a screen reader (VoiceOver, TalkBack) |
| 9 | Safari and phones | WebKit CI job: desktop Safari profile for the user flows, iPhone profile for the phone layouts | **Unverified** | The first CI run. WebKit on Linux has no iOS keyboard, safe areas or real touch, so a real iPhone is still needed |
| 10 | Preview: scans only its own shop, password gate, no keys, sign-up closed | `test_preview_mode.py`; the container check below | **Local** | CI for the tests; a hosted preview (owner's decision) |
| 11 | Secrets never reach the browser worker, the logs or an answer | `test_worker_env.py`, `test_ai_readiness.py::test_status_and_check_never_expose_the_key`, `test_billing.py::test_live_stripe_keys_are_refused`, `test_preview_mode.py::test_start_script_drops_injected_keys_from_its_own_process` | **Local** | CI |
| 12 | Proof of domain ownership by DNS or file | `test_domains.py` (stand-in resolver, local HTTP), `domains.spec.ts` | **Local** | Real DNS on a domain of the owner |
| 13 | Email: confirmation, reset, invitations | `test_accounts.py` (outbox, and SMTP against a local stand-in), `accounts.spec.ts` | **Local** | Delivery through a real mail provider |
| 14 | Local install, backup, restore and moving to another computer | `test_operations.py` (archives and settings) | Tests **local**. The scripts were run by hand by the owner before this port (`PROJECT_STATUS.md`), not again here | A repeat on this code; an Ubuntu desktop; a graphics card |
| 15 | Privacy, terms, prices and support | The pages exist and say that they are drafts (`landing.spec.ts`) | **Unverified** | The owner and a lawyer |

## Preview container check on this branch (28 December 2026)

Built from `077124a` with `deploy/preview/Dockerfile`. The only difference is that the container's proxy certificate was
added to the build, because this network needs it. Two fake keys (`ANTHROPIC_API_KEY`, `STRIPE_SECRET_KEY`) and
`SITEVERIQ_AI_PROVIDER=anthropic` were injected to see whether they are removed.

- **Health:** `fixture_only: true, signup: false, ai: false, showcase: true`.
- **Gate:** 401 without the password and with a wrong one, for `/`, `/welcome`, `/api/health`, `/api/showcase`, its
  screenshots, `/demo/snapshot.json` and `/owl/happy.webp`; 200 with the password.
- **Live demo:** 28 of 28 screenshots match their hash, 8 of 8 seeded defects caught, 4 pieces of advice. No email address,
  internal address, run id or organization in the answer. The landing page at 390 px shows it with no failed request and no
  sideways scroll.
- **Keys:** none of the four service processes (start script, API, shop, web) holds either key.
- **Sign-up:** refused.

Not checked: the local and production images (`deploy/local`, `deploy/production`), and any hosted address.

## Not done here, on purpose
No live payments, AI spend, hosting, customer changes or tests of outside sites. Each needs the owner's approval.
