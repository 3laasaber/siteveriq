# SiteVeriq architecture (Milestone 1 vertical slice)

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

## Determinism and evidence
Findings are computed from observed status codes, DOM, console and network data. Fingerprints exclude
volatile values (step numbers, language-specific labels), so identical site state and actions produce identical
findings; `test_results_are_deterministic` runs twice and compares fingerprints and action sequences.

## Synthetic fixture
`backend/demo_shop` is a local shop with eight documented seeded defects (`SEEDED_DEFECTS`).
`test_full_run_finds_every_seeded_defect_and_nothing_invented` requires every non-info finding to map to a
seeded defect and every seeded defect to be found.

## Known limits
- Single-node: runs execute in API threads; no external queue. SQLite only.
- One organization per user; no invitations or member management yet. Sign-up is open unless
  `SITEVERIQ_ALLOW_SIGNUP=false`.
- No password reset or email verification yet (no email is sent by the product).
- Accessibility checks are an automated subset, not a WCAG audit.
- Identical forms (same action and field names) are exercised once per run.
- Worker RSS reported is the Python worker process only, not Chromium child processes.
