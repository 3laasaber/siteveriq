# Project status
Last updated: 2026-12-09. Only measured, reproducible results are recorded here.

| Milestone | State |
|---|---|
| 1 — Real adaptive QA vertical slice (#1) | Implemented in PR https://github.com/3laasaber/siteveriq/pull/6 (draft, awaiting owner review). CI green on GitHub at `c861961` (run 48267826413). |
| 2 — Workspace, tenancy, themes (#2) | In progress: design revised after supervisor review (not yet accepted); auth, tenant isolation, org branding and white-label reports not started |
| 3 — Cost engine, marketplace, sandbox payments (#3) | Not started |
| 4 — Defensive monitoring, release gates (#4) | Not started |

No staging deployment, integrations, paid services or payments exist.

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

Not done yet in M2: authentication, tenant-isolated data and tests, server-side per-user preferences, org branding,
white-label reports, localized finding text. Preferences are stored in the browser only.

## Required evidence per milestone
- PR and commit links
- Actual commands and test results, including failures
- Screenshots/traces of real workflows with synthetic data
- Measured token, browser and worker usage
- Known gaps and next steps
- Staging URL only when deployed and verified

## Release gates
- [ ] Functional QA and deterministic evidence verified (local and CI on synthetic fixture: yes; owner review pending)
- [ ] Budget reservation, enforcement, cancellation and refund tests (reservation/enforcement/cancel: local yes; refunds: M3)
- [ ] Tenant isolation and SSRF/scope enforcement tests (SSRF/scope: local yes; tenancy: M2)
- [ ] Arabic/English and accessible theme tests (UI EN/AR + 3 palettes x light/dark/OLED axe + custom accent contrast: local yes)
- [ ] Payment sandbox webhook/idempotency tests
- [ ] Defensive monitoring shadow-mode and rollback tests
- [ ] Privacy/terms, operational support and owner approval
