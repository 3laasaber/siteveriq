# Project status
Last updated: 2026-12-19. Only measured, reproducible results are recorded here.

| Milestone | State |
|---|---|
| 1 — Real adaptive QA vertical slice (#1) | Implemented in PR https://github.com/3laasaber/siteveriq/pull/6 (draft, awaiting owner review). CI green on GitHub at `c861961` (run 48267826413). |
| 2 — Workspace, tenancy, themes (#2) | Implemented in PR #7 (draft): accounts, tenant isolation, domain verification, team, email flows, logos, themes. Final design approval pending owner hands-on review. |
| 3 — Cost engine, marketplace, sandbox payments (#3) | Implemented in PR #8 (draft), sandbox only. See the `httpx` runtime-dependency fix below (in the preview branch). |
| 4 — Defensive monitoring, release gates (#4) | Passive monitoring and shadow-mode recommendations in PR #9 (draft). Release gates still open. |
| AI API readiness | PR #10 (draft): ready to connect, no key configured, nothing spent. |
| Preview / staging package | Branch `claude/m6-preview-staging`: container verified locally. **Not deployed anywhere**; hosting needs owner approval. |
| IronEye rebrand and redesign (#12) | Branch `claude/m7-ironeye` (stacked on the preview branch): brand, landing, live demo, scan timeline. Verified locally; final design approval is the owner's. |
| IronEye reconciliation (#13 + #14) | Branch `claude/m8-ironeye-reconcile`: #13 on the hardened preview branch plus #14's preference-race fixes, live-demo API, sign-in phone fix and command palette. Draft PR #16. The commits tested and their CI runs are listed below and linked from the PR. Design choice is the owner's. |

No public deployment, live integrations, paid services or real payments exist.

## Milestone 1 — verified locally (2026-12-09)
Environment: Linux container, Python 3.13, Node 22, Playwright 1.63 / Chromium 1243, 4 vCPU.

### Commands and results
| Command | Result |
|---|---|
| `cd backend && pytest -q` (unit + real-browser E2E) | **67 passed in 84.9 s** |
| `cd web && npm run typecheck && npm run build` | passed |
| `cd web && npx playwright test` (UI + API + worker + fixture, axe WCAG 2.1 A/AA) | **4 passed in 22.7 s** |

Failures found and fixed during development (all caught by real runs/tests):
- Chromium `--host-resolver-rules` also applied to the IP-literal target; rules now exempt only the target.
- Playwright route handlers do **not** see redirect follow-ups; the redirect to `169.254.169.254` is stopped by DNS
  pinning instead. The layer that blocked each request is now recorded.
- In-page link checking sent cookies and silently switched the fixture's language; link checks now omit credentials.
- Cart-total check compared "Total" even when a shipping row existed; adjustments are now detected.
- "Log out" (with a space) was not recognised as destructive.
- Revisit logic wasted steps and missed required-field probes; revisits now limited to stateful journey pages.

### Measured run on the synthetic shop (deterministic planner, default limits)
| Metric | Value |
|---|---|
| Browser steps | 28 (stopped: no more in-scope candidates) |
| Wall time / browser time | ≈ 16.5–17 s |
| Links checked | 12 |
| Out-of-scope requests blocked | 27 |
| Evidence stored (screenshots) | ≈ 0.53 MB |
| Python worker peak RSS (excludes Chromium) | ≈ 36 MB |
| AI calls / tokens / cost | 0 / 0 / $0.00 |
| Seeded defects found | **8 / 8**, no other non-info findings |

Findings: cart subtotal ignores quantity (expected 25.00, shown 12.50); checkout HTTP 500 on Arabic name;
email marked required but not enforced; `/shipping` 404; image without alt; phone field without label;
uncaught JS error on product 2; missing logo asset. Info: third-party tracker blocked (route layer);
redirect to cloud metadata IP blocked (DNS pin layer). `/admin/delete-all` was never requested.

Screenshots of the UI after a real run: `docs/evidence/m1-run-completed-en.png`, `docs/evidence/m1-run-completed-ar.png`.

### GitHub CI (run 48267826413, head `c861961`)
| Job | Result |
|---|---|
| backend | unit **63 passed**; real-browser E2E **6 passed** (84.6 s) |
| web | typecheck + build pass; UI E2E with axe **4 passed** (29.7 s) |

The first CI run (48267113779) failed in both jobs; both root causes were reproduced locally and fixed:
- backend: the worker's throwaway `HOME` made Playwright look for Chromium in an empty cache. CI now sets one explicit
  `PLAYWRIGHT_BROWSERS_PATH` shared by install and worker; `test_worker_env.py` asserts the worker environment
  allowlist (no API keys/tokens) and the explicit path.
- web: `@axe-core/playwright` pulled `playwright-core` 1.65 vs 1.63 for `@playwright/test` (TS2739); pinned to a
  single 1.63.0 via npm `overrides`. No casts, no skipped tests.

### Not verified
- AI planner against the live Anthropic API: no API key in this environment. Verified only with a stub client
  (candidate-only selection, budget reservation/settlement, refusal and invalid-id fallback). Real token use and cost
  are therefore unmeasured.
- External (non-fixture) targets: the sandbox has no direct internet; only the local fixture was tested.

### Known gaps carried into Milestone 2
No authentication or tenant isolation; English-only finding text; SQLite and in-process run threads; OLED,
enterprise and custom themes; white-label reports. Supervisor review: current UI is a functional baseline only, not
the approved premium mobile-first design (reference: draft PR #5). The deterministic planner must not be presented
as autonomous AI; the AI planner stays unverified until a credentialed run on the synthetic fixture is measured.

## Milestone 2 — design system, revised after design review (2026-12-09, local)
Status: **not accepted**. The supervisor's design review of `b386c96` asked for changes (CI 48271203675 failed at
360 px, and the dashboard read as a basic admin panel). The redesign below responds to that review. Passing tests,
axe included, do not establish design quality; visual acceptance is for the owner and supervisor.

### CI failure at 360 px: cause and fix
- CI rendered `system-ui` with DejaVu Sans, which is wider than the font used locally (Inter). The finding text
  `[address,country,email,fullname,phone]` is one unbreakable token. Its min-content width (321 px) pushed the
  run-page finding cards to 351 px, 5 px past the 360 px viewport. This was reproduced locally on `b386c96` by
  forcing DejaVu Sans; the test now names the offending elements: `li.card.finding [14..365 of 360]`.
- Fixes:
  - Fonts are bundled (Inter Variable and IBM Plex Sans Arabic, OFL, self-hosted via Fontsource), so local and CI
    rendering match.
  - The shell column is `minmax(0, 1fr)`.
  - Finding, step and run-list text may wrap anywhere.
  - The assertion was not loosened and nothing is hidden with `overflow: hidden`.
- The overflow check now:
  - waits for each page's real content (on `b386c96` it could run before the findings loaded);
  - runs a second pass with DejaVu Sans forced, so it also covers wider fallback fonts.

### What changed
- **Header:** each page title, its short description and the global controls share one row; there is no detached
  brand bar.
- **Overview, desktop:** a compact KPI row with icons; the latest run with a primary "New run" action; and a severity
  breakdown that labels each severity with its count and share. Below them sit earlier runs as an evidence list and
  service status. AI planner, payments and defensive monitoring each say "Unavailable" with the reason; nothing is
  simulated.
- **Overview, mobile:** the action and latest status come first, then KPIs, severity and lists. The bottom nav sits on
  a solid backdrop with safe-area padding, and content has bottom padding so nothing is covered.
- **Trend chart:** rendered only when at least 3 runs have finished; otherwise the earlier-runs card says so.
- **Day/night switch:** developed from PR #5's glass landscape. The sun sets behind the hills while a crescent moon
  rises, clouds drift off and stars fade in, and the cottage windows light up. A pond reflects the sky, and the glass
  orb has a specular highlight and a caustic. The orb moves with a spring easing. Motion uses transitions only, with no
  loops, and is removed under reduced motion. The header control is compact (76x38); Settings has a large preview
  (232x104).
- **Type and spacing:** a 1.2 type scale and a 4 px spacing grid, used consistently.
- **Arabic numbers:** percentages and currency use `Intl` formatting in Arabic.

### Verification
GitHub CI run 48276235323 at `c02dbfb` is green: backend passes, and web runs typecheck, build and **14 passed** UI
tests, including the DejaVu Sans re-check and the switch pixel baselines.

Local:
`cd web && npm run build && npx playwright test` gives **14 passed** (10 design + 4 functional run-flow tests,
unchanged):
- axe WCAG 2.1 A/AA with zero violations across 3 palettes x light/dark/OLED on overview, run and settings
- preferences persist across reloads, and the switch works by keyboard
- accent contrast gating and reduced motion
- no horizontal overflow at 360/390/430 px in EN and AR, with the bundled font and with DejaVu Sans
- visual regression baselines for the compact switch and the Settings preview in light, dark and RTL dark
  (`web/e2e/design.spec.ts-snapshots/`)

Measured (`next start` production build, headless Chromium, 1280x800, local; `docs/evidence/m2/m2-performance.json`):
- TTFB 4.1 ms, DOMContentLoaded 47 ms, load 78 ms
- LCP 60 ms, CLS 0, 0 long tasks
- client navigations (until the next page's data is visible): 67–104 ms
- theme toggles: 41–54 ms

Evidence (all produced by the test suite from a real fixture run):
- `docs/evidence/m2/` (after): mobile 360/390/430 EN/AR, desktop 1440 in every palette and appearance, Arabic
  overview, run and settings pages, and the recording `m2-navigation-and-theme.webm`.
- `docs/evidence/m2/before/`: the same views from `b386c96`.

Not yet verified:
- visual regression for full pages (only the switch has pixel baselines)

## Milestone 2 — accounts, tenant isolation, server-side preferences, branding, localized findings (2026-12-09, local)
Status: **implemented and tested locally, not accepted**. This responds to the supervisor's request to put
commercial workspace security ahead of further cosmetic work. Design-baseline acceptance (above) is unchanged.

What exists now (all real, nothing simulated):
- **Accounts:**
  - Sign-up creates a user and a new organization (the user is its owner). Sign-in and sign-out, in English and
    Arabic.
  - Signed-out visitors are sent to sign-in, then back to the page they asked for (same-site paths only).
  - Sign-up can be closed with `SITEVERIQ_ALLOW_SIGNUP=false`.
- **Tenant isolation, server-side:**
  - Runs, run detail, reports (JSON and HTML), screenshots, overview, run lists and cancellation all require a
    session and are scoped to the caller's organization.
  - A run from another organization answers 404, the same as an unknown id.
  - Each organization has its own active-run cap.
- **Preferences:** stored per user on the server and validated there, including the WCAG AA rule for custom
  accents. They follow the user to a new browser. A change made just before a reload is not overwritten by the
  older server copy.
- **Organization branding:** owners and admins can set the name, report accent (contrast-checked on both client and
  server), report footer and white label. Members cannot. A shareable HTML report has escaped content, a CSP that
  allows no scripts, and English or Arabic (RTL).
- **Localized findings:** checks store a message key and its parameters. English and Arabic text come from one
  catalogue, and the run page and reports show the reader's language.

Security controls and the tests that cover each are listed in `docs/architecture.md` ("Accounts and tenancy").

Verification: GitHub CI run 48315604060 at `da7209b` is green (backend and web jobs). Locally on this branch:
- **Backend:** `pytest` gives **94 passed**.
  - `test_tenancy.py` discovers every run route from the app, so a new route without a cross-tenant test fails.
    For each route it checks another tenant gets 404, that this is indistinguishable from an unknown id, scoped
    lists and overview, cancel, anonymous 401, membership revocation and the per-org cap.
  - `test_auth.py` covers hashing, cookie flags, hash-only token storage, expiry, logout revocation, forged cookies,
    CSRF, the login throttle, and prefs and branding validation.
  - Mutation check: removing the organization filter from the run lookup makes the tenancy tests fail.
- **Web:** `npm run build && npx playwright test` gives **18 passed**. One account is signed up through the public
  API by a setup project. The new `auth.spec.ts` checks:
  - redirect and return, a generic and focused login error, sign-out revoking the session, and axe on sign-in
    (EN and AR) and sign-up;
  - a second organization cannot open, list, download, report on or cancel the first one's run, either in the UI
    or through the API, and its overview is empty;
  - preferences reach a fresh browser through the account, and owner branding saves.
  - `run.spec.ts` now also checks that every finding title is Arabic in Arabic, and that the HTML report is RTL
    and served with the strict CSP.

Not yet verified or not done:
- Invitations and member management (one organization per user), password reset, email verification, SSO.
- Logo upload for branding.
- Full-page visual baselines; only the switch has pixel baselines.
- Real-device Safari and mobile performance. The timings above are local headless Chromium on a fast machine, not
  field performance.

## Milestone 2 — domains, team, email flows, logos (2026-12-09, local; branch `claude/m2-workspace-themes`, PR #7)
Status: **implemented and tested locally, not accepted**. The owner approved separating milestones and asked
for the full remaining scope. Details and the test for each control are in `docs/architecture.md`.

- **Domain ownership:** verify with a DNS TXT record or a file at `/.well-known/siteveriq-verify.txt`. Runs only
  reach the exact verified hostname (see the review follow-up below). An unverified hostname is refused before it
  is resolved, and IP literals can never be verified. The HTTP check follows the same SSRF rules as runs, with no
  redirects.
- **Team:** invite by email (admin or member), revoke and re-invite, change roles, remove members, leave an
  organization, belong to several organizations and switch between them, create a new organization.
  - Owners manage everyone. Admins cannot touch owners.
  - The last owner is protected.
  - Removal ends that person's access at once.
- **Email:** confirmation at sign-up (required before runs, domains and invitations), resend, password reset.
  All links are single-use, expire, and are stored as hashes only.
  - Mail is kept in a local outbox by default. SMTP works with any free relay and is configured only through
    environment variables, so no credentials are in the repository.
  - Sending through a real SMTP provider has **not** been tested; no account is configured.
- **Logos:** PNG, JPEG or WebP, identified from the file bytes, with size and dimension limits; SVG is refused.
  The logo appears in the app bar, in Settings and in shared reports.
- **Bug found and fixed:**
  - The database layer read query results after releasing its lock. Concurrent requests could then receive
    another statement's rows; the browser suite showed this as an intermittent "Cannot reach the API" and a
    `TypeError` in `Database.session`.
  - Rows are now read inside the lock. `test_db_concurrency.py` fails 5 of 5 times against the old code and
    passes with the fix.

Verification (local):
- `pytest` gives **152 passed**: new `test_domains.py`, `test_accounts.py`, `test_logo.py` and
  `test_db_concurrency.py`, with cross-tenant checks for domains, members, invitations and logos.
- `playwright` gives **24 passed**: new `domains.spec.ts` and `accounts.spec.ts` cover the UI flows and axe on
  each new page, and the mobile overflow check now includes the Domains page.

Not verified: DNS verification against public DNS (unit-tested with a fake resolver), real SMTP delivery, and
real-device Safari or mobile performance.

### Supervisor review follow-up (comments on PR #7)
Previous head `ac70665`: CI run 48326030959, 2 of 2 jobs passed (backend, web).

- **Exact hostname only.** A proof now covers exactly its canonical hostname (lowercase, IDNA, no trailing dot).
  Subdomains, parents and look-alikes such as `example.com.evil.net` each need their own proof. The earlier text
  in this file, which said subdomains were covered, matched the old code and was the discrepancy the review
  flagged.
- **Proof expiry and re-checks.** A proof is valid for `SITEVERIQ_DOMAIN_PROOF_TTL_DAYS` (default 30) and is
  shown as "Verification expired" afterwards.
  - Verified domains can be checked again. A pass renews the proof; a failure revokes it at once (fail closed,
    even if the failure is transient).
  - Proofs recorded before this change get 30 days from their verification time.
- **Fail closed at dispatch and during the run.** Each run carries an authorization check, bound to the
  organization and the exact host. It is evaluated:
  - when the worker picks up a queued run, which never starts if the proof is gone
  - before every step
  - immediately when a domain is removed or a re-check fails, which kills the browser worker mid-command

  The stop reason is `authorization_revoked`.
- **Cross-organization replay.** Proofs are per organization: another organization's published DNS value or HTTP
  body never verifies this one, and is never accepted for its runs.
- **Outbox exposure.** The dev outbox is off unless `SITEVERIQ_DEV_OUTBOX=true` and mail stays in the local
  outbox. A preview can also restrict it to its synthetic demo domains (`SITEVERIQ_DEV_OUTBOX_DOMAINS`). Mail for
  any other address, including reset and invitation tokens, then returns 404.
- **Tests:**
  - `test_domains.py` (40 tests; full `pytest` 164 passed, `playwright` 24 passed):
    - exact-host coverage, and canonical equivalence of URL, case and trailing-dot spellings
    - expiry and renewal
    - revocation by a failed re-check
    - a queued run refused at dispatch after delete, expiry or a failed re-check, with the real runner and no
      worker started
    - cross-organization DNS and HTTP replay
  - `test_e2e.py`: a running browser run, blocked in a slow navigation, is stopped within seconds when its domain
    is removed, and the worker process is gone.
  - `test_accounts.py`: the preview outbox hides a password-reset email for a non-demo address.
  - `domains.spec.ts`: shows the expiry date, and a re-check after the fixture removed its proof turns the domain
    back to pending.
  - Mutation checks:
    - removing the dispatch check fails the 3 queued-run tests
    - removing the revocation on delete fails the running-run test

## Milestone 3 — pricing engine, trials, marketplace, sandbox payments (2026-12-09, local; branch `claude/m3-billing-marketplace`)
Status: **implemented and tested locally, not accepted**. No real payment provider is connected and no money
can move. Details and the test for each control are in `docs/architecture.md`.

- **Catalogue (proposed prices for owner review):**

  | Item | Price | Includes |
  |---|---|---|
  | Trial | free | 10 runs in 14 days; 1 monitored domain (added in M4) |
  | Starter | $19 / 30 days | 40 runs |
  | Pro | $79 / 30 days | 200 runs, a $10 AI budget, 5 monitored domains |
  | 25 extra runs | $9 | |
  | 1 monitored domain | $5 | |

  Run limits per plan: the trial and Starter allow 30 steps / 300 s per run, Pro allows 60 steps / 600 s.
- **Pricing engine:** each offer shows its estimated operating cost per run and the resulting margin.
  - The estimate uses measured usage from the organization's finished runs once there are 3 of them; until then
    it uses the worst case for the plan's limits.
  - Offers below the target margin are flagged.
  - Cost rates are environment assumptions, not measured cloud bills.
- **Entitlements:** a run is charged when it starts, under the same lock as the quota check. Runs come from the
  plan quota first, then from purchased packs. Runs above the plan limits, past the period end or over the AI
  budget are refused with a clear message and a link to Billing. A run that fails or is cancelled before any
  step is refunded.
- **Payments:**
  - Payment state changes only through signed, replay-protected, idempotent webhooks; the format is
    Stripe-compatible.
  - The built-in sandbox provider has a test-mode checkout page (succeed or decline) and owner-only refunds.
  - Stripe can be used only with a test key from the environment. With a live key, checkout is refused and no
    payment is created.
- **Change to the Milestone 1 suite:** the browser end-to-end tests ask for 40 steps / 240 s, more than the
  trial allows. Their organization is now put on Pro through `Billing.grant_plan`, the same code a paid
  webhook runs. The trial limits were not loosened.

Verification (local):
- `pytest` gives **168 passed**, including the browser-marked suite. `test_billing.py` (16 tests) covers
  quotes, signatures, replay and idempotency, live-key refusal, trial exhaustion, purchase, decline, refund,
  automatic refunds, expiry and tenant and role scoping.
- `playwright` gives **25 passed**. The new `billing.spec.ts` covers a declined then successful sandbox
  purchase, the credits granted, an owner refund, the test-mode notice, Arabic and axe on Billing and Checkout.
  The mobile overflow check now includes Billing.

Not verified: Stripe test mode against Stripe's servers (no account), taxes and invoices (not implemented), and
whether the cost rates match a real hosting bill.

### Supervisor review follow-up (comment on PR #8)
Previous head `d69c321`: CI run 48328626071, 2 of 2 jobs passed.

- **Atomic reservations, org-wide AI budget.** The quota and AI-budget check and the charge commit in one
  `BEGIN IMMEDIATE` transaction, replacing a lock that only worked within one process.
  - Active runs count against the organization's AI budget at their reserved maximum, and finished runs at
    their actual spend.
  - With the check-to-charge window widened on purpose:
    - 8 concurrent requests on a 2-run trial give exactly 2 runs
    - 3 concurrent $4 AI reservations on a $10 budget give exactly 2
    - without the transaction, both tests fail (mutation-checked)
- **Payment binding.** Events must carry and match our record's organization, item, currency and amount.
  Mismatched or unbound events change nothing.
- **Out-of-order and duplicate events.**
  - A refund that arrives before the success ends the payment, and nothing is granted.
  - 8 concurrent deliveries (4 with the same event id, 4 with distinct ids) apply exactly once.
- **Crash safety.** An event and its idempotency record commit together. A crash mid-way rolls back, and the
  redelivery is applied. Without the transaction the test fails (mutation-checked).
- **Refunds after use.**
  - Only the unused part is refunded. The pro-rated amount is recorded: after using 10 of 25 credits, $5.40 of
    $9.00.
  - Used runs are never clawed back: balances never go negative, and the next pack is not reduced.
  - A fully used payment cannot be refunded.
- **Restart recovery.** Runs cut off by a restart are failed, and their run and AI reservation are returned at
  start-up. Idempotent; the test fails without recovery (mutation-checked).
- **Sandbox vs Stripe.** The notice and every payment row now say "Internal sandbox (not Stripe)". The Stripe test
  adapter is still unexercised against Stripe (no account).
- **Full cost model** (rates are assumptions in `SITEVERIQ_COST_*`, not bills). Quotes now include:
  - browser time including start-up
  - storage
  - the AI budget, assumed fully spent
  - email
  - monitoring checks every 15 minutes
  - card fees (2.9% + $0.30 assumed)

  Each quote reports a margin check on the shown basis and on the worst case. At the default rates, every
  catalogue item passes the 3× target in the worst case:

  | Item | Price | Worst case |
  |---|---|---|
  | Starter | $19 | $1.39 |
  | Pro | $79 | $18.27 |
  | 25 runs | $9 | $0.88 |
  | Monitoring for 1 domain | $5 | $0.59 for 30 days |

  The one-time $5 monitoring pack covers only about **314 days** at the target margin, because its service is
  ongoing. This is a pricing decision for the owner. The UI shows the breakdown and the worst case per offer.
- **Tests:**
  - `test_billing_integrity.py`: 13 new tests
  - `test_billing.py`: 2 new cost tests
  - `billing.spec.ts` checks the breakdown, the worst case, the sandbox label and the refunded amount
  - full `pytest` gives 195 passed, including the browser suite; `playwright` gives 25 passed

## Milestone 4 — passive defensive monitoring (2026-12-09, local; branch `claude/m4-defensive-monitoring`)
Status: **implemented and tested locally, not accepted**. Monitoring observes only. It never changes a
customer's site or DNS, and it never sends anything a normal visitor would not send.

- **Scope:** verified domains only. Verification is checked again on every check, and removing a domain deletes
  its monitors. The number of monitored domains comes from the plan: the trial includes 1, Pro includes 5, and
  more can be bought as add-ons.
- **What a check does:** one GET of `/` through the same SSRF rules as runs, plus ordinary public DNS lookups
  (A, AAAA, NS, MX, SPF, DMARC). The test fixture's request log shows exactly `["/"]` per check.
- **Alerts:** site down, untrusted or expiring certificate, slow response, DNS records changed.
  - Owners and admins with a confirmed email are mailed when a critical alert or a DNS change opens and when
    the site recovers. Repeats are not mailed.
  - A DNS change can be accepted as the new baseline.
- **Recommendations (shadow mode):** HSTS, a Content Security Policy (report-only first), nosniff, framing
  protection, Referrer-Policy, hiding version numbers, SPF and DMARC.
  - Each comes with an exact change, a rollback and a reason.
  - Approve, dismiss, reopen and rollback are recorded with who, when and an optional note.
  - Only a later check can mark a recommendation *verified*. If the problem returns, it goes back to
    *proposed* with a "regressed" record.
- **UI:** a Monitoring page (passive-only notice, quota, add a monitor) and a detail page:
  - status, response time, certificate expiry and controls
  - alerts, and recommendations with their decision record
  - recent checks, and the exact request and headers observed
  - Arabic and English throughout
- **Phone navigation:** with 8 destinations, the bottom bar now shows 4 (Overview, Runs, New run, Monitoring).
  The rest are in a "More" sheet, which closes with Escape and on navigation.

Verification (local):
- `pytest` gives **189 passed**. `test_monitoring.py` has 21 tests:
  - rules for every issue type
  - probes against the real fixture and real local TLS servers (one certificate trusted through a test CA, and
    an untrusted one)
  - the passive-only request log
  - alert mail and recovery
  - DNS drift and baseline acceptance
  - the full recommendation lifecycle
  - plan limits, pause and interval, domain removal
  - tenant and role scoping
- A mutation check: removing the verification check at check time makes
  `test_checks_stop_if_the_domain_is_no_longer_verified` fail.
- `playwright` gives **27 passed**. The new `monitoring.spec.ts` covers:
  - adding a monitor, then approving a recommendation with a note
  - the site applying the header, and the check confirming it
  - an outage alert and recovery, then regression when the header is removed
  - Arabic, axe on every state, and deletion
  - the phone "More" sheet

  The mobile overflow check now includes `/monitoring`.
- An endless "pulse" animation on the status dot was removed: it never let animations settle, and it costs
  battery.

Not verified: DNS observations against public DNS (no DNS in CI), real SMTP delivery of alerts, behaviour with
many monitors (the checks run in sequence in one thread), and real-device Safari.

### Supervisor review follow-up (comment on PR #9)
Previous head `066696d`: GitHub CI run 48334047617, 2/2 jobs (backend, web) succeeded.

| Requested | What was done | Evidence |
|---|---|---|
| Exact-host authorization and expiry/revocation at dispatch; no requests after revocation | Ownership is re-read immediately before every request. It is an exact hostname match (from the M2 follow-up), with a proof that expires and is revoked by a failed re-check. A lapsed proof gives status `unverified` and no request, for scheduled and manual checks | `test_a_lapsed_proof_means_no_request_at_all` (the fixture request log is unchanged), `test_checks_stop_if_the_domain_is_no_longer_verified` |
| Global and per-org scheduling and concurrency caps | 20 checks per pass and 5 per organization per pass; 4 concurrent checks per process and 2 per organization; a manual check over the cap answers 429. All four are settings | `test_one_organization_cannot_take_a_whole_scheduler_pass`, `test_concurrency_slots_cap_the_process_and_each_organization`, `test_a_busy_organization_gets_429_for_a_manual_check` |
| Bounded DNS/TLS/HTTP deadlines | A 15 s watchdog over the whole HTTP exchange, TLS handshake included; a cut-off response is discarded. DNS shares a 10 s deadline, at most 5 s per lookup, and later lookups are skipped and labelled as skipped | `test_a_drip_feeding_server_cannot_hold_a_check_past_its_deadline` (a real socket server sending one byte every 100 ms; the probe returns after about 1 s with a 1 s deadline), `test_a_silent_tls_handshake_is_bounded_too`, `test_dns_lookups_share_one_deadline` |
| Restart and duplicate-scheduler safety | A compare-and-set claim with a 120 s lease before each check. Exactly one of several schedulers wins; a claim abandoned by a crash becomes due again after the lease | `test_two_schedulers_ticking_at_once_check_a_due_monitor_once` (two `Monitoring` instances on one database, four threads: one check, one request), `test_an_abandoned_claim_becomes_due_again_after_its_lease` |
| Label approval and rollback as a manual recommendation workflow | The UI says so in English and Arabic: "Hardening recommendations (manual workflow)", "Approved (you apply it)", "Rollback recorded", "How to undo it", plus a notice that SiteVeriq never changes the site, applies protections or performs rollbacks. The docs state that any future configuration-changing integration would be opt-in, separately authorized, reversible and off by default; none exists | `web/lib/i18n.ts`, `docs/architecture.md` |
| Fixture-only staging package and health checks | Handled on the staging branch (`claude/m6-preview-staging`, PR #11) | see the preview section |

Mutation checks:
- A claim that always succeeds fails both duplicate-scheduler and lease tests.
- Removing the per-organization pass cap fails the fairness test.
- A deadline 100 times longer fails the drip test, which then takes 100 s.

Verification (local): `pytest` gives **225 passed** (the 9 new tests are in `test_monitoring_scheduling.py`); `playwright` gives **27 passed**.

Not verified: monitoring across several real processes and hosts (two schedulers were tested as two instances in one
process sharing one SQLite file), and public DNS.

## AI API readiness (2026-12-09, local; branch `claude/m5-ai-readiness`)
Status: **ready to connect, not connected**. No key is configured and nothing has been spent. Adding a key and
choosing a model is an owner decision.

- **Key handling:** the key comes from `ANTHROPIC_API_KEY` or from a secret file named by
  `ANTHROPIC_API_KEY_FILE` (Docker or Kubernetes secrets).
  - A key file readable by other users is refused, with the fix (`chmod 600`).
  - The key never appears in any response, form or log, and the browser worker never inherits it or the file
    path.
- **Settings → AI provider** (owners and admins): provider, model, effort, key source, prices, the per-run cap,
  the plan's AI budget, and what is missing. There is no field to paste a key into.
- **Free connection check** (owners): uses the Models API, which bills no tokens, and reports clearly when the key
  is rejected, the model is unavailable, the request is rate limited or the network fails.
- **Validation:** an invalid effort level is reported as missing configuration.
- **Model prices:** checked against Anthropic's current list prices. Opus 5.5 is $4 / $20 per million tokens.
  Metering counts cached input at the full input price, so it over-estimates and never under-counts.

Verification (local):
- `pytest` gives **195 passed**. The new `test_ai_readiness.py` runs the real Anthropic SDK over real HTTP
  against a local stand-in for the API, which checks the credential the SDK actually sent. It covers:
  - the key from the environment or a private file
  - a refused shared-readable file
  - every check outcome
  - the exact planner request, and metering from the reply's usage
  - the key absent from every response
  - role gating
- `playwright` gives **28 passed**, twice in a row. The new `ai.spec.ts` covers the Settings card without a key:
  the free check result, Arabic and axe.
- A browser-suite flake (an axe colour-contrast reading during a style transition on Settings) was fixed by
  waiting two frames before checking that animations have settled.

Not verified: a real call to the Anthropic API (no key; spending needs owner approval).

## Preview / staging package (2026-12-09, local; branch `claude/m6-preview-staging`)
Status: **built and verified locally; not deployed.** Hosting needs owner approval. Details are in
`deploy/preview/README.md`.

- **One container** (`deploy/preview/Dockerfile`) runs the web app, the API with its isolated browser worker, and
  the synthetic demo shop. Only the web port is served outside the container.
- **Password gate** (`web/proxy.ts`): HTTP Basic auth on every page, asset and `/api` call, compared in constant
  time, with `noindex` headers. The container refuses to start without `SITEVERIQ_PREVIEW_PASSWORD` (exit 64).
- **Demo data through the real API** (`siteveriq.demo_seed`, idempotent):
  - three confirmed accounts (owner, admin, member) in one branded organization
  - a domain verified over HTTP and one left pending
  - one real heuristic run with evidence
  - a sandbox purchase
  - a monitor with an approved recommendation

  Demo passwords are random per volume (file mode 0600) unless set.
- **Demo inbox** (`/inbox`): the preview sends no email. Confirmation, reset and invite messages are shown in the
  app, with links rewritten to the address in use so they work from a phone. Only served when the dev outbox is on
  (preview and tests), otherwise 404.
- **Preview-only limits:** the demo shop is the only private target allowed, Stripe keys are removed at start-up,
  and AI is off by default.

Bugs found by running the container:
- **`httpx` was not a runtime dependency.** `billing_api` imports it, so a clean install (no dev extras) crashed on
  start-up. This affects the M3 branch on its own. It is fixed here, and `tests/test_runtime_deps.py` now checks
  every third-party import in `siteveriq/` against the declared runtime dependencies. Removing `httpx` again makes
  that test fail.
- **Overview "Services" card** still said payments and monitoring were "not connected". It now reads
  `/api/billing` (sandbox or Stripe test mode) and `/api/monitors` (monitored count). Covered in
  `monitoring.spec.ts`.
- **Demo inbox email field** rendered 220 px tall: an `.inline-form input` rule leaked into nested fields. The
  rule now targets direct children only. The new inbox e2e test checks the field height.

Verification (local):
- Container smoke test:
  - with no credentials, `/` and `/api/health` return **401** with `WWW-Authenticate` and `X-Robots-Tag`
  - with a wrong password, **401**
  - with the right password, **200** and `{"status":"ok","demo_inbox":true}`
  - signing in as the demo owner returns the seeded run, monitor, billing and domains
- Playwright screenshots through the gate at 1366×900 and on iPhone 15 emulation (Chromium, not a real device) for
  overview, runs, monitoring, domains, team, billing, settings and inbox: all **200**. The only console error is the
  expected 401 from `/api/auth/me` before sign-in.
- `pytest` gives **197 passed**, including the browser-marked suite. New tests:
  - `test_demo_seed.py` seeds a real API and demo shop twice and checks every seeded object and idempotency
  - `test_runtime_deps.py` covers the dependency guard
- `playwright` gives **29 passed**. The new inbox test follows a real confirmation email from the banner to the
  inbox and through its link. With the old CSS restored, the field-height assertion fails (220 px), so it catches
  the regression. One earlier run failed only because the web app had not been rebuilt (`next start` serves the
  last build). After `npm run build` it passed.

Not verified: running on real iPhone hardware or any public host (nothing is deployed).

### Supervisor follow-up: fixture-only staging (comments on PR #7 and PR #9)
Previous head `a2cafb9`: GitHub CI run 48345750299 succeeded.

| Requested | What was done | Evidence |
|---|---|---|
| Fixture-only configuration, no external scans | `SITEVERIQ_FIXTURE_ONLY=true` (set by `start.sh`, not overridable). Every target except the approved demo shop is refused before any DNS lookup or connection, and that covers runs, monitors and HTTP domain checks. DNS verification answers 409 | `test_preview_mode.py` (4 tests; a resolver that fails the test if called). Container: `POST /api/runs` for `https://example.com/` gives 400 "only reaches its built-in demo shop", and a DNS verify gives 409 |
| Sign-up closed | The demo accounts are created by a temporary API on a loopback port before the web app starts. That API is stopped, and the served API runs with `SITEVERIQ_ALLOW_SIGNUP=false` | Container: `POST /api/auth/register` gives **403** "Sign-up is closed"; the demo owner can still sign in (200) |
| No live payment or AI credentials | `start.sh` forces `SITEVERIQ_AI_PROVIDER=none` and removes `ANTHROPIC_API_KEY`, `ANTHROPIC_API_KEY_FILE`, Stripe and SMTP secrets | The container was started with `ANTHROPIC_API_KEY` and `SITEVERIQ_AI_PROVIDER=anthropic` passed in; the API process environment has neither, and health reports `"ai": false` |
| The outbox cannot expose other people's tokens | The demo inbox serves only `@demo.siteveriq.app` addresses (`SITEVERIQ_DEV_OUTBOX_DOMAINS`) | Container: a demo address returns its messages; `x@y.test` returns 404 |
| Documented start-up and health checks | `start.sh` waits for `/api/health` and stops unless it reports `fixture_only: true, signup: false, ai: false`. Only then does the web app start. The Docker `HEALTHCHECK` polls the same endpoint. The README lists the checks to run before sharing a link | Container log: `API healthy: {... 'fixture_only': True, 'signup': False, 'ai': False}`; `docker inspect` gives `healthy`; every documented check was run and matched |
| No deployment without approval | Nothing is deployed. The image was built and run only in this development container | — |

Verification (local, after merging the M2–M5 review fixes):
- `pytest` gives **237 passed**.
- `playwright` gives **29 passed**. One run first failed because the preview container (host network) was holding
  the API port, so the suite reused a sign-up-closed API. With the container stopped, all tests passed.

## IronEye rebrand and redesign (2026-12-09, local; branch `claude/m7-ironeye`, issue #12)
Status: **implemented and verified locally; not deployed.** Visual approval is the owner's, after hands-on review.
Evidence: `docs/evidence/ironeye/README.md`.

What changed:
- **Name.** Customer-facing text uses IronEye: UI in English and Arabic, page titles and metadata, email, report
  footers, the sandbox product name and the preview gate realm. The name comes from `SITEVERIQ_BRAND_NAME` (API)
  and `NEXT_PUBLIC_BRAND_NAME` (web).
  - Kept for compatibility: repository and package names, deployment identifiers, the `SiteVeriq-Signature`
    webhook header, the `_siteveriq` TXT record, `siteveriq-verify=` tokens, `/.well-known/siteveriq-verify.txt`,
    User-Agents and the `sv-prefs-v1` storage key. Existing domain proofs and webhooks keep working.
  - System recommendations are now stored with the actor `system` and shown under the current brand. Rows written
    before the change, as "SiteVeriq", are shown the same way.
- **Identity.** An original eye-in-shield mark (`IronEyeMark`, `app/icon.svg`) and a new default palette,
  `ironeye`, in light, dark and OLED. The existing palettes and custom accents are unchanged.
- **Landing (`/welcome`).** Signed-out visitors to `/` are sent here. Signing out still goes to the sign-in page.
  - The lens is CSS 3D with layered SVG (no WebGL library). It stops with reduced motion.
  - A scroll story built on IntersectionObserver; content is fully visible without JavaScript.
- **Live demo from a real run.** `python -m siteveriq.demo_snapshot` exports a finished run of the seeded demo shop:
  - findings, steps and measured cost
  - screenshots, each checked against the SHA-256 recorded at capture
  - for every seeded defect, the finding that caught it, or "missed"

  The committed snapshot caught 8 of 8 defects in 28 steps and 39 s, with a run cost of $0.001618 at the operator's
  cost assumptions and no AI spend.
- **Command center.** The run page has a scan timeline: one bead per browser step, coloured by its worst finding.
  It is keyboard operable and RTL-aware, and drives an evidence viewer (screenshot, HTTP status, duration, SHA-256,
  findings at that step).

Bugs found while verifying:
- The signed-out redirect sent people who had just signed out to the landing. Fixed: only a fresh visit goes there.
- A generic `.dot` class in the new timeline hollowed the overview's severity dots. Renamed to `.tl-dot`; seen in
  the screenshots before the fix and corrected in `after/`.
- Chapter images overflowed at 360 px. Fixed; `landing.spec.ts` checks for overflow at 360, 390 and 430 px.

Verification (local):
- `pytest` gives **243 passed**. New: `test_brand.py`, and `test_demo_snapshot.py` (a defect that no finding shows
  is exported as missed; the committed images still match their hashes; every seeded defect has a rule).
  `test_tenancy.py` now expects the new default palette.
- `playwright` gives **34 passed**. New: `landing.spec.ts` (5 tests: axe in light English and dark Arabic, phone
  overflow, reduced motion, keyboard timeline, signed-in entry). `run.spec.ts` drives the run-page timeline, and
  `design.spec.ts` adds the IronEye palette to the axe matrix.
- Screenshots before and after at 360, 390, 430 and 1440 px (Arabic at 390 and 1440), two recordings, and
  throttled LCP, CLS and JS sizes. Shared JS grew by about 6–16 KB; LCP changes are within noise and are not
  claimed as a speed-up.

Not verified:
- Real iPhone hardware or Safari (Chromium only).
- Any public host (nothing is deployed).
- The Bataa reference site could not be reached: the proxy answered 403 and DNS gave ENOTFOUND. It was not
  inspected, and no comparison with it is claimed.

## IronEye reconciliation (2026-12-19; branch `claude/m8-ironeye-reconcile`)
Requested in the supervisor's review of PR #14 (2026-12-10). Full write-up, conflicts and 24 side-by-side screenshots:
`docs/evidence/ironeye/reconcile/README.md`.

**Status: implemented and verified locally. Not deployed, merged, spent or charged.** The head SHA, CI run and the
results it reported are recorded under "CI" below once GitHub has run it. This section does not claim readiness
from local counts.

- **Base.** #13 (`2353a0e`), which sits on #11 (`412cce7`). All nine hardening commits are ancestors (checked with
  `git merge-base --is-ancestor`). #14 was not merged; its useful parts were ported by hand, each with a test.
- **Ported from #14:**
  - the two preference-sync races (`session.tsx`) and the quiet `GET /api/auth/session`
  - the live-demo API, now returning the landing snapshot's shape. It is off by default and serves only the seeded
    demo-shop run (synthetic-only check, new here). No private fields; paths only (origin stripping, new here);
    hash-checked screenshots.
  - the Arabic sign-in overflow fix (31 px at 360 px; it existed on #13 too)
  - the Ctrl/⌘K command palette
  - #14's phone header layout
- **Also found and fixed:**
  - the Team invite form overflowed by 2 px in Arabic at 360 px (found by running #14's capture script here)
  - the showcase quoted the demo shop's full URL in one finding's text
  - a settings label left over from when Forest was the default palette
- **Not ported (owner's choice):** #14's visual direction (palette values, fonts, sidebar, split-screen sign-in,
  overview strip), its renamed protocol identifiers, and its deployment preparation.

Tests added: `test_showcase.py` (7: default off, needs a recorded demo, synthetic only, no private data, hash
mismatch and path scoping, no cross-tenant access, quiet session endpoint) and `reconcile.spec.ts`:
- phones at 360, 390 and 430 px in EN and AR;
- both preference races;
- the live demo, with and without a recorded run;
- the command palette with axe;
- every signed-in page at 360 px in Arabic.

Each new check was confirmed to fail without its fix: the synthetic-only and hash checks were removed in turn, and
the preference tests were run against the old `session.tsx`.

Local results on the reconciled code:
- `pytest`: **250 passed**
- `playwright`: **41 passed**
- `tsc --noEmit`: clean
- #14's capture sweep: 112 screenshots, 0 problems

Hosting (checked read-only, 2026-12-19):
- **Vercel** builds the web app only. It has no environment variables, so no API runs behind it. It is protected by
  Vercel Authentication on every deployment except custom domains.
- **The only full-stack preview** is the local container. It is fixture-only, password-gated, has sign-up closed,
  holds no AI or payment keys, and now runs the showcase. It is not hosted.
- **The container was built from this branch and checked through its gate** (details and screenshot in the
  write-up):
  - fixture-only health
  - 401 with `noindex` everywhere without the password
  - live showcase with 28/28 verified screenshots and no private fields
  - external runs and sign-up refused
  - no injected key left in any process
  - Two defects were found and fixed: `start.sh` left the keys in pid 1's environment, and the image was missing
    `web/public`.

Remaining blockers, unchanged:
- **Safari:** no real iPhone or Safari run (Chromium only).
- **AI:** no API key configured; the planner is deterministic and nothing is spent.
- **Payments:** sandbox only; Stripe test mode has never reached Stripe's servers.
- **Hosting:** needs the owner's decision.

### CI
A commit cannot record its own CI result, so every run below is for an **earlier** commit than the one that adds
it. The run for the newest head is linked in a PR #16 comment. All runs: <https://github.com/3laasaber/siteveriq/actions?query=branch%3Aclaude%2Fm8-ironeye-reconcile>.

| Tested SHA | What changed in it | Run | backend | web |
|---|---|---|---|---|
| `5fff4e9` | last code change of the reconciliation (preview start script, Dockerfile) | [50538039447](https://github.com/3laasaber/siteveriq/actions/runs/50538039447) | unit 242 passed; browser E2E 8 passed | typecheck, build; 41 passed (Chromium, axe) |
| `1c1d38d` | docs only (`PROJECT_STATUS.md`, evidence README) | [50538698278](https://github.com/3laasaber/siteveriq/actions/runs/50538698278) | unit 242 passed; browser E2E 8 passed | typecheck, build; 41 passed |

The supervisor checked run 50538698278 on its own (PR #16 comment, 2026-12-20). The web job's artifact
`ui-e2e-results` was kept for 7 days at that time. From the next commit on, JUnit files are uploaded for 30 days
(see `docs/release-gates.md`). The `UnicodeEncodeError` tracebacks in the web log are the demo shop's seeded
checkout defect, which the scanner is expected to catch.

**Ancestry.** Checked with `git merge-base --is-ancestor <commit> 1c1d38d`, which succeeds for all eleven commits
below:
- the nine commits in `a2cafb9..412cce7`: `6df993a`, `82c616e`, `3f96c4a`, `bb890f4`, `5c3c8dc`, `5c65380`,
  `a6aa851`, `eb83c38`, `412cce7`
- `2353a0e` (#13)

GitHub's compare API reports `1c1d38d` as `ahead` by 4 and `behind` by 0 against `412cce7`, and `ahead` by 3 and
`behind` by 0 against `2353a0e`.

What CI does not cover:
- the preview container (checked locally only; see above)
- real iPhone Safari
- the live AI API
- Stripe's servers
- any hosted deployment

The Vercel project builds the web app only, with no API, behind Vercel Authentication. It is not the full stack.

### Supervisor follow-up (PR #16 comment, 2026-12-20)
- **Release-gate matrix.** `docs/release-gates.md`: each gate as pass (CI), local only, or unverified, with its
  tests and what is missing.
- **WebKit in CI.** New job: desktop Safari profile for the user-facing flows, iPhone profile for the phone
  layouts. It is WebKit on Linux, not a real iPhone.
- **Concurrent tenant regression.** `test_concurrent_tenants_never_see_each_others_data` runs six organizations
  in parallel. It was confirmed to fail when run lookups skip the organization check.
- **Per-test evidence.** CI now uploads JUnit artifacts.
- **Test plans only (not run):**
  - `docs/test-plans/payments-stripe-test-mode.md`
  - `docs/test-plans/ai-credentialed.md`

  Both need the owner's approval and credentials.

## Required evidence per milestone
- PR and commit links
- Actual commands and test results, including failures
- Screenshots/traces of real workflows with synthetic data
- Measured token, browser and worker usage
- Known gaps and next steps
- Staging URL only when deployed and verified

## Release gates
- [ ] Functional QA and deterministic evidence verified (local and CI on synthetic fixture: yes; owner review pending)
- [ ] Budget reservation, enforcement, cancellation and refund tests (reservation/enforcement/cancel: local yes; refunds: local yes, M3)
- [ ] Tenant isolation and SSRF/scope enforcement tests (SSRF/scope: local yes; tenancy: API + UI cross-tenant tests pass locally and in CI run 48315604060; owner review pending)
- [ ] Arabic/English and accessible theme tests (UI EN/AR + 3 palettes x light/dark/OLED axe + custom accent contrast: local yes)
- [ ] Payment sandbox webhook/idempotency tests (sandbox provider: local yes, M3; Stripe test mode against Stripe: not run)
- [ ] Defensive monitoring shadow-mode and rollback tests (local yes, M4; owner review pending)
- [ ] Privacy/terms, operational support and owner approval
