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
| Artifact paths validated; run ids validated; optional bearer token; security headers | `api.py` | `test_api.py` |

## Determinism and evidence
Findings are computed from observed status codes, DOM, console and network data. Fingerprints exclude
volatile values (step numbers, language-specific labels), so identical site state and actions produce identical
findings; `test_results_are_deterministic` runs twice and compares fingerprints and action sequences.

## Synthetic fixture
`backend/demo_shop` is a local shop with eight documented seeded defects (`SEEDED_DEFECTS`).
`test_full_run_finds_every_seeded_defect_and_nothing_invented` requires every non-info finding to map to a
seeded defect and every seeded defect to be found.

## Known limits (Milestone 1)
- Single-node: runs execute in API threads; no external queue. SQLite only.
- No user accounts or tenancy yet (Milestone 2); bind to localhost or set `SITEVERIQ_API_TOKEN`.
- Finding titles/details are English; UI chrome is English/Arabic with RTL.
- Accessibility checks are an automated subset, not a WCAG audit.
- Identical forms (same action and field names) are exercised once per run.
- Worker RSS reported is the Python worker process only, not Chromium child processes.
