# Project status
Last updated: 2026-12-09. Only measured, reproducible results are recorded here.

| Milestone | State |
|---|---|
| 1 — Real adaptive QA vertical slice (#1) | Implemented in PR https://github.com/3laasaber/siteveriq/pull/6 (draft, awaiting owner review). CI green on GitHub at `c861961` (run 48267826413). |
| 2 — Workspace, tenancy, themes (#2) | In progress: design system and real-data workspace UI verified locally; auth, tenant isolation, org branding and white-label reports not started |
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

## Milestone 2 — design system, verified locally (2026-12-09)
Scope done: persistent shell with a floating forest-green pill rail (bottom pill nav at 760px and below); bento
overview built only from `/api/overview` (stored runs, steps, findings, browser time, AI spend); runs list; settings
for palette (Forest/Mint, Standard, Enterprise), appearance (system, light, dark with a restrained forest glow, OLED),
language, motion and custom accents. A custom accent is applied only if it reaches 4.5:1 against both the surface and
its own text colour. A glass day/night switch (role=switch, keyboard operable, state saved) and EN/AR with RTL are
included. Short staggered entrances are disabled by `prefers-reduced-motion` or the in-app motion setting. There is no
heavy blur. The defence card states "Not connected" and nothing is simulated.

Command: `cd web && npm run build && npx playwright test` gives **14 passed** (10 design + 4 run-flow tests, including pixel-comparison tests for the day/night switch in light, dark and RTL) against the
real API, worker and synthetic fixture. Coverage:
- axe WCAG 2.1 A/AA with zero violations on overview, run and settings for all 3 palettes x light/dark/OLED (27 page states)
- preferences persist across reload; the switch works by keyboard
- a low-contrast accent (#ffe066) is rejected and a compliant one (#7a1f5c) is applied
- reduced motion through both the system setting and the override
- no horizontal overflow at 360/390/430 px in EN and AR

Measured (`next start` production build, headless Chromium, 1280x800, local), from `docs/evidence/m2/m2-performance.json`:
- TTFB 2.9 ms, DOMContentLoaded 21 ms, load 81 ms
- LCP 60 ms, CLS 0, 0 long tasks
- client navigations 70-91 ms; theme toggles 27-48 ms

Evidence in `docs/evidence/m2/`: desktop overview screenshots in every palette and appearance, Arabic overview, run and
settings pages, and mobile screenshots at 360/390/430 px. There is also a screen recording of navigation and theme
changes (`m2-navigation-and-theme.webm`). All of it was produced by the test suite from a real run on the fixture.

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
