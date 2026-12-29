# Release gates

This page is about branch `claude/m9-autonomous-agent` (pull request 25), code at `e1f19e9`, 29 December 2026.

- **Pass** needs an automated test that ran and passed in GitHub CI on the code named: [run 52538986485](https://github.com/3laasaber/siteveriq/actions/runs/52538986485).
- **Unverified** means that nothing has exercised it on this code.

## CI results on this code

| Suite | Result |
|---|---|
| Backend, without a browser | 1,214 passed, 0 failed |
| Backend, real Chromium | 103 passed, 0 failed (72, and 31 of the agent) |
| Web, Playwright on the production build, Chromium, with axe | 77 passed, 0 failed |
| Web, WebKit: desktop Safari and iPhone profiles | 61 passed, 0 failed |

"The demo timeline is keyboard operable" failed in WebKit in 4 runs on 28 and 29 December (`9396467`, `203e36f`, `c411eb1`, `fbee2a4`). The
last one recorded the mouse: pressed on a heading, released on the line below it, so the browser clicked neither. **The page had moved under the
pointer**, a fault of the landing page: with slow fonts or pictures its lower part jumped by 63 and 70 pixels in Chromium. The room for
pictures is now kept free and a font that comes late is not swapped in. A new test holds fonts and pictures back for 0.9 seconds
and demands that nothing moves; it failed before the repair.

That repair brought a new fault, found on `1a44364`: the WebKit job ran into its limit of 30 minutes because five tests waited for pages
that never finished loading. The page asked for the same font twice, in a header and in the page, and the font could not be kept by the
browser. In WebKit 6 of 60 reloads then never ended. Without the header, or with a font that may be kept, it was 0 of 60 each. Both are
done now: 0 of 300 reloads, a new test reloads a page again and again, and the WebKit job passed on `e1f19e9`. One green run does
not show that WebKit is stable for good.

Arabic and English phone layouts, 430 px included: no failure in 14 full runs of the suite on 7 commits, 7 in Chromium and 7 in
WebKit (`6b14d73` to `11a7fa7`).

Two more WebKit failures on 29 December were faults of the tests, not of the product:

- `83860b0`, "the server page is for operators only": contrast was measured without waiting for the entrance animation. The
  test now waits, and it passed on `ef29438`. That the animation was the cause is a conclusion, not a reproduction.
- `ef29438`, "load test on phones": the test opened `/login`, created an account through the API and then opened `/load`,
  while the login page heard of the new session and went to `/` by itself. The redirect during the opening of `/load` was
  reproduced in Chromium, which tolerates it; WebKit reports the navigation as interrupted. The five places with this
  order now create the account before any page is open.

From the first CI run on, JUnit files hold the result of every test for 30 days: `backend-junit`, `ui-e2e-results` and
`webkit-e2e-results`. No test contacts a real site, payment provider, AI provider or mail server: they use the synthetic
shop (`backend/demo_shop/app.py`), in-process stand-ins and temporary SQLite files.

## Gates

| # | Gate | Evidence (tests) | Status | What is missing |
|---|---|---|---|---|
| 1 | Function checks on the synthetic shop: all 8 seeded defects caught, nothing invented | `test_e2e.py` (real Chromium), `run.spec.ts` | **Pass** | A consented real site. The 8 defects are known to the authors: this does not measure detection on unknown sites |
| 2 | Scope and SSRF: private, link-local and metadata addresses refused, DNS pinned, redirects re-checked | `test_scope.py`, `test_api.py::test_ssrf_targets_rejected`, `test_e2e.py::test_scope_and_safety_controls_hold`, `test_domains.py::test_http_check_obeys_ssrf_rules`, `test_monitoring.py::test_probe_obeys_ssrf_rules`, `test_preview_mode.py` | **Pass** | An independent review |
| 3 | Data of one organization is never visible to another, also under load | `test_tenancy.py` (every run route found in the app; six organizations in parallel, including the comparison, protection and dashboard routes), `test_accounts.py`, `test_billing.py`, `test_domains.py`, `test_monitoring.py`, `test_showcase.py::test_showcase_never_opens_another_tenant`, `test_db_concurrency.py`, `auth.spec.ts` | **Pass** | More than one server process: limits, the queue and the live view are kept in one process |
| 4 | Budgets, cancellation and refunds, also with concurrent runs | `test_budget.py`, `test_api.py::test_budget_caps_enforced`, `test_e2e.py::test_time_budget_kills_long_command`, `test_planner.py`, `test_billing_integrity.py` | **Pass** | Real AI spend (gate 7) |
| 5 | Payments: signed webhooks, order, repeats, refunds | Internal sandbox: `test_billing.py`, `test_billing_integrity.py`, `billing.spec.ts` | Sandbox **pass**. Stripe test mode **unverified** | A Stripe test account: [plan](test-plans/payments-stripe-test-mode.md). Live keys are refused in code |
| 6 | Monitoring: advice, approval, a later check that confirms it, and rollback | `test_monitoring.py`, `test_monitoring_scheduling.py`, `test_monitoring_enhanced.py`, `monitoring.spec.ts` | **Pass** | A consented real domain; a long period. Nothing is ever changed on a customer's site |
| 7 | AI within its budget | Stand-ins: `test_planner.py`, `test_ai_readiness.py`, `test_ai_provider.py`, `test_assistant_api.py` | Stand-ins **pass**. Anthropic **unverified** | A key from the owner: [plan](test-plans/ai-credentialed.md). The local Ollama model was used for real outside CI: "Agent benchmark" in `PROJECT_STATUS.md` |
| 8 | Arabic, English and accessibility | `design.spec.ts` (5 palettes in light, dark and OLED, with axe), `landing.spec.ts`, `product.spec.ts`, `reconcile.spec.ts` (every page at 360 px in Arabic) | **Pass** | A person with a screen reader (VoiceOver, TalkBack) |
| 9 | Safari and phones | WebKit CI job: desktop Safari profile for the user flows, iPhone profile for the phone layouts | **Pass** in WebKit, one test that failed in 4 runs, repaired (above) | WebKit on Linux has no iOS keyboard, safe areas or real touch, so a real iPhone is still needed |
| 10 | Preview: scans only its own shop, password gate, no keys, sign-up closed | `test_preview_mode.py`; the container check below | **Pass** | A hosted preview (owner's decision) |
| 11 | Secrets never reach the browser worker, the logs or an answer | `test_worker_env.py`, `test_ai_readiness.py::test_status_and_check_never_expose_the_key`, `test_billing.py::test_live_stripe_keys_are_refused`, `test_preview_mode.py::test_start_script_drops_injected_keys_from_its_own_process` | **Pass** | |
| 12 | Proof of domain ownership by DNS or file | `test_domains.py` (stand-in resolver, local HTTP), `domains.spec.ts` | **Pass** | Real DNS on a domain of the owner |
| 13 | Email: confirmation, reset, invitations | `test_accounts.py` (outbox, and SMTP against a local stand-in), `accounts.spec.ts` | **Pass** | Delivery through a real mail provider |
| 14 | Local install, backup, restore and moving to another computer | `test_operations.py` (archives and settings) | Tests **pass**. The scripts were run by hand by the owner on earlier code (`PROJECT_STATUS.md`), not again here | A repeat on this code; an Ubuntu desktop; a graphics card |
| 15 | Privacy, terms, prices and support | The pages exist and say that they are drafts (`landing.spec.ts`) | **Unverified** | The owner and a lawyer |
| 16 | A live site is only read, whoever acts, and the stricter of plan and operator limits applies | `test_read_only.py`, `test_agent_run.py::test_a_site_that_is_not_a_local_copy_is_only_read`, `test_planner.py` | **Pass** | A consented real site |
| 17 | Live view: pictures during the scan, pause, resume, control, stop, recording labelled as one, other organizations refused | `test_live.py`, `live.spec.ts` | **Pass** | |

## Preview container check on earlier code (28 December 2026)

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

The production image was built and run on 29 December 2026: see `PROJECT_STATUS.md`. Not checked: the local image
(`deploy/local`) on this code, and any hosted address.

## Not done here, on purpose
No live payments, AI spend, hosting, customer changes or tests of outside sites. Each needs the owner's approval.
