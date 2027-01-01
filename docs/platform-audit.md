# Platform audit

What the autonomous testing platform needs, what exists, and what is missing. Written on 29 December 2026 from the code of the branch
`claude/m10-autonomous-platform`, not from earlier documents. "Working" means that a test or a measured run shows it.

| # | Area | State | Evidence | Missing |
|---|---|---|---|---|
| 1 | AI decides: observe, decide, act, verify, adapt | Being built. The model plans missions, picks tests, and pursues each mission step by step (`agent/journey.py`). A goal counts as reached only when code finds the state it names: the right thing in the bag in the right number for the right total, an order the site confirmed, results that fit (`agent/goals.py`) | `test_journey.py`, `test_goals.py` with pages that only sound like success. A scripted stand-in plays the model there; runs with the real local model are in [PROJECT_STATUS.md](../PROJECT_STATUS.md) | A goal reached rate measured on unseen sites. On unseen sites the model has not found one fault more than the scan without it: [benchmarks.md](benchmarks.md) |
| 2 | Supervisor and specialist agents | Partly. One scheduler owns scope, budgets, duplicates and proof. Function, access rights, visual, accessibility, speed and security are modules it calls, not separate agents | `test_agent_*.py` | Separate roles with their own budget and report section; review of one by another |
| 3 | Live view with control | Working: real frames, pointer, typing, pause, resume, take over, give back, stop, skip, goals added during a scan; the page's requests and errors; AI answers, tokens and memory; several tabs, kept open like a visitor's | `test_live.py`, `test_tabs.py`, `e2e/live.spec.ts` | |
| 4 | Recording and replay, separate from live | Working, labelled as a recording; each problem has its own clip and place | `test_clip.py`, `e2e/live.spec.ts` | |
| 5 | AI providers | Ollama used for real. OpenAI-compatible services and Anthropic are written and tested against stand-ins. Modes: local, cloud, both, none | `test_agent_models.py`, `test_ai_readiness.py` | A real call to any paid service (needs the owner's approval) |
| 6 | No silent substitute for the AI | Working: a failed answer is an event, three in a row end the scan, "without AI" is a choice of the person | `test_agent_run.py`, `test_agent_models.py` | |
| 7 | Local runner on the customer's computer | Working on Linux, and on Windows and an Intel Mac in CI: pairing by a code, a key per device, jobs, heartbeat, reconnection, removal, limits, only addresses the customer allowed ([local-runner.md](local-runner.md)) | `test_devices.py` on Linux and in the CI job `runner` (Windows, macOS), `e2e/computers.spec.ts`; a scan led by the real model within 8 GB, with a cut connection and a removal ([result](local-runner.md#proof-with-the-real-model)) | A Mac with an ARM processor: GitHub had no free machine in three CI runs. Signed updates, an installer, schedules and single rechecks on a device, a run with a real local model through it, measurements on 8 GB and with a graphics card |
| 8 | Memory of earlier scans, per organization | Working, checked again on every use | `test_agent_memory.py`, `test_tenancy.py` | |
| 9 | Evidence and repetition of every problem | Working: new browser session, picture, place, clip, expected and seen values | `test_agent_outcomes.py`, `test_place.py` | |
| 9b | One word for where a problem stands | Working: confirmed, suspected, could not be verified, not a problem (a person says so, with a reason), fixed, came back | `test_standing.py`, `e2e/product.spec.ts` | |
| 10 | Blind benchmark | Measured on 8 unseen sites. Best: 15 of 48 faults, 55% of the claims right. Latest, matched: 4 of 48 and 32%, **the same with the local model as without it**. Far from the 90% and 95% required | [benchmarks.md](benchmarks.md) | A tester that generalizes, then a fourth set; sites without any fault |
| 11 | Accessibility | Own rules in the browser and axe-core's rules for WCAG 2.1 A and AA on every page that is audited, in both languages. The first pages are also used with the real Tab key: invisible focus, a focus that is stuck, things only a mouse can use | `test_checks.py`, `test_axe.py`, `test_keyboard.py` | What axe-core calls undecided is not shown |
| 12 | Speed | Measured per page in a real browser | `test_performance_checks.py` | Interaction delay, memory and processor of the page, comparison with the last scan |
| 13 | Visual comparison | Overflow, overlap and cut text at the widths of a desktop, a tablet and a phone | `test_checks.py` | Comparison with an earlier picture |
| 14 | Defensive security | Passive checks everywhere; eight harmless active tests on approved local copies only | `test_security_audit.py`, `test_assessment.py` | |
| 15 | Organizations, roles, plans, limits, invitations, audit log, sandbox payments, white label | Working | `test_accounts.py`, `test_billing_integrity.py`, `test_audit_log.py`, `test_brand.py` | Own domain per customer, shared queue and limits for several API processes |
| 16 | Backup and restore | Working. A restored copy serves the same reports, pictures and links and keeps organizations apart | `test_operations.py` in CI; the Docker commands by hand | |
| 17 | Reports | Web page, PDF, JSON, prompt for a coding assistant, and links for people without an account that end on a set day and can be stopped | `test_report_pdf.py`, `test_fix_prompt.py`, `test_shares.py`, `e2e/run.spec.ts` | |
| 18 | Arabic, English, right to left, light, dark, phone | Working | `web/e2e` in Chromium and WebKit | |
| 19 | Themes per person: five palettes (one is "Enterprise"), light, dark and OLED, an accent colour of one's own | Tested in CI, **not approved**. All 15 combinations pass axe on three pages; a colour with too little contrast is refused in the browser and by the server; the choice follows the account to another browser | `e2e/design.spec.ts`, `e2e/auth.spec.ts`, `test_auth.py` | The 15 combinations on all other pages, and on the live view. The owner has not judged the design |
| 20 | Marketplace | Partly: a catalogue of IronEye's own plans and add-ons with quotes, bought in the sandbox | `test_billing.py`, `test_billing_integrity.py`, `e2e/billing.spec.ts` | Anything from other sellers: listing, review, payout. Prices are proposals and need the owner's approval |

## Not real today

Payments are a sandbox. Auto defense was tried only against a stand-in for Cloudflare. No paid AI was ever called. Email stays in a local
inbox. Nothing is deployed.

## Order of work

1, 5 and 6 first, then 3, 9, 7, 11 to 13, 15 to 17, and 10 again on sites nobody has read.
