# Project status
Last updated: 2026-12-09. Only measured, reproducible results are recorded here.

| Milestone | State |
|---|---|
| 1 — Real adaptive QA vertical slice (#1) | Implemented in PR https://github.com/3laasaber/siteveriq/pull/6 (draft, awaiting owner review). CI green on GitHub at `c861961` (run 48267826413). |
| 2 — Workspace, tenancy, themes (#2) | Implemented in PR #7 (draft): accounts, tenant isolation, domain verification, team, email flows, logos, themes. Final design approval pending owner hands-on review. |
| 3 — Cost engine, marketplace, sandbox payments (#3) | Implemented in PR #8 (draft), sandbox only. See the `httpx` runtime-dependency fix below (in the preview branch). |
| 4 — Defensive monitoring, release gates (#4) | Passive monitoring and shadow-mode recommendations in PR #9 (draft). Release gates still open. |
| AI API readiness | PR #10 (draft): ready to connect, no key configured, nothing spent. |
| Preview / staging package | Branch `claude/m6-preview-staging`: container verified locally. **Not deployed anywhere**; hosting needs owner approval. |
| IronEye rebrand + redesign (#12) | Branch `claude/ironeye-rebrand` (stacked on the preview branch), draft PR for review. Verified locally; **not deployed**. |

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
  reach verified domains and their subdomains. An unverified hostname is refused before it is resolved, and IP
  literals can never be verified. The HTTP check follows the same SSRF rules as runs, with no redirects.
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

## IronEye rebrand and redesign (2026-12-09, local; branch `claude/ironeye-rebrand`, Issue #12)
Environment: Ubuntu 22.04, Docker 29, Node 22.23, Python 3.13 (uv venv), Playwright 1.63 / Chromium.

**Local access:** `scripts/local-stack.sh start`, then **http://localhost:3000** (API :8010, demo shop :8100). The
demo sign-in is in `.local-stack/data/demo-credentials.txt`. Port 8000 on this machine belongs to an unrelated
service, so the local stack and e2e runs use other ports (`SITEVERIQ_E2E_API_PORT`, `_WEB_PORT`, `_SHOP_PORT`).

### What changed
- **Identity.** IronEye name, an original shield-and-aperture eye mark (`BrandMark.tsx`, `app/icon.svg`) and the
  tagline "Every flaw, seen. Every finding, proven." in EN and AR. Every customer-facing string is renamed: UI,
  emails, reports, the demo shop, Stripe product name and user agents.
  - Kept for compatibility: the repository name, the `siteveriq` package, `SITEVERIQ_*` settings, cookie
    `sv_session`, storage keys `sv-prefs-*`, DNS/file verification names (`_siteveriq.`, `siteveriq-verify`),
    the `SiteVeriq-Signature` webhook header and the `siteveriq.report.v1` schema.
  - The demo seed domain is now `demo.ironeye.test`. Reseeding needs a fresh data directory.
- **Iron palette** (the new default; Forest, Standard and Enterprise remain), in light, dark and OLED. The same
  surfaces are used in `prefs.py`, `themes.ts` and `globals.css`, so the server and the browser check custom
  accents identically.
- **Public landing** `/welcome` (a signed-out visit to `/` goes there):
  - cinematic hero with a lightweight SVG "iris" that tilts with the pointer (no WebGL, no tilt under reduced
    motion), a scroll story, defensive-monitoring and safety sections, and a trial CTA from the real billing
    settings
  - **live demo** of the recorded synthetic run: real findings, a step timeline with replay, screenshots
    hash-checked against the run record, and AI cost. It is served by the opt-in, whitelisted `/api/showcase`.
    With no recorded demo, it says so instead of inventing data.
- **Command center:**
  - grouped sidebar at 1180 px and above, icon rail at 761–1179 px, phone bar with a More sheet at 760 px and below
  - command palette (Ctrl/⌘K) with keyboard navigation and actions
  - latest-scan step strip on the overview
  - run page with a summary hero, findings beside a sticky step timeline (durations, thumbnails) and a keyboard
    **evidence viewer** (arrow keys follow the reading direction, focus trapped and restored)
- **Design pass (second local session):**
  - obsidian, graphite and electric-cyan Iron values (light accent `#086a7e`, dark accent `#38d9ef`, dark surface
    `#0d1117`)
  - radii 16/12/8, an 8 px spacing grid, JetBrains Mono for URLs and data
  - flush sidebar with a signal bar, one divided KPI strip, a hairline usage table and split-screen sign-in
  - the custom-accent pickers now start from the active palette's accent (they showed Forest colours before)
- **Deployment prepared, not executed:** `web/vercel.json`, `web/.env.example`, `deploy/api/Dockerfile`
  (API plus isolated browser worker) and `docs/deployment.md` (environment matrix, Anthropic secret-file key with
  zero spend by default, approval checklist).

### Bugs found and fixed
| Found by | Bug | Fix |
|---|---|---|
| Baseline screenshot sweep (before redesign) | Arabic sign-in/sign-up overflowed by 31 px at 360 px; Team by 2 px | Auth grid `minmax(0,1fr)`; Team added to the mobile overflow test |
| e2e | Signing out raced the new "signed-out `/` → `/welcome`" redirect | Explicit sign-out always lands on `/login` |
| e2e (pre-existing race) | A preference save already in flight cleared the "unsaved change" flag of a newer choice; on a quick reload, the old server value won | The flag is cleared only if the saved value is still the latest |
| e2e | Phone app-bar brand link had no accessible name | `aria-label` (organization + Overview) |
| Visual inspection | Overlapping hero cards on phones, wrapped Arabic sign-in button, bidi-scrambled AI cost, stretched badges | Layout fixes, `nowrap`, `<bdi>` |
| e2e | Test settle-helpers waited forever on the auth page's infinite decorative animation | Helpers ignore infinite animations (reduced motion still stops it) |

### Verification
| Check | Result |
|---|---|
| `cd backend && pytest -q` | **202 passed** (adds `tests/test_showcase.py`: off by default, no private data, hash-checked and scoped artifacts, a tampered file is refused, signed-out session probe) |
| `cd web && npm run typecheck && npm run build` | passed |
| `cd web && npx playwright test` (all specs, axe WCAG 2.1 A/AA) | **38 passed in 5.0 min** (isolated ports 3200/8011/8101; previously 29) |
| New `e2e/ironeye.spec.ts` | Landing EN/AR, light/dark, with axe; live-demo figures equal the API's stored run; replay; showcase leaks no emails and serves no other files; honest fallback; no overflow at 360/390/430 in EN/AR (also with DejaVu Sans); reduced motion; command palette; evidence viewer EN/AR; overview strip |
| Screenshot sweep (`web/scripts/capture.mjs`), after | 112 screenshots at 360/390/1024/1440 in EN-dark and AR-light: 0 overflow, 0 console errors, 0 failed responses. Axe: 0 violations on 11 pages × 4 themes |
| Split topology | `deploy/api` container plus a separately built web app: signed-out redirect, sign-up through the rewrite, httpOnly cookie on the web origin, no `ANTHROPIC*`/`STRIPE*` in the container |

Evidence: `docs/evidence/ironeye/before/` and `after/` hold a curated 24 screenshots each, covering welcome,
login, overview, run, monitoring and settings at 360/1440 in EN-dark and AR-light. The full 112-shot sets are kept
locally in `.local-stack/evidence-full/` (not committed, for repository size). The baseline image at the earlier
data seed still shows the old demo email domain.

### Comparison with Bataa.app (honest)
- Bataa.app was viewed at 1440 and 390 px for reference only. No assets, copy or layout were copied, and its
  screenshots are not committed.
- Measured over the internet, Bataa.app had TTFB 0.42–0.60 s, LCP 1.34–1.58 s, CLS 0, about 1.4 MB over 15–17
  requests. IronEye's numbers are from localhost, so **they are not comparable**, and no superiority claim is made.
- What can be stated factually: IronEye's landing shows a live demo built from a real recorded run with verifiable
  evidence, works in RTL Arabic, and passes the axe and overflow checks above.
- A fair comparison needs both deployed on equal hosting and independent review.

### Known issues / not done
- Not deployed: Vercel, the API host, SMTP and the Anthropic key all await owner approval (`docs/deployment.md`).
- Behind Vercel rewrites, the per-IP login throttle groups users by Vercel egress IP (the per-email throttle still
  applies).
- On `/runs/new` at 1024 px, the AI-planner help text wraps into a narrow column.
- No video walkthrough was recorded beyond the Playwright navigation recording `ie-navigation-and-theme.webm`
  (in `web/test-results/evidence/`, not committed).
- The landing has no WebGL/3D scene. It uses a progressive SVG with pointer tilt, chosen for weight and reduced
  motion.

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
