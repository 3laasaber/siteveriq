# IronEye: project status

Last updated: 2 January 2027. Results were measured on the owner's computer unless a line says otherwise. This is a
working local product under development. It is not deployed and has no customers.

## Implemented features

| Feature | State |
|---|---|
| Accounts, organizations, roles, invitations, separate data per organization | Working, automated tests |
| Domain ownership by DNS or file | Working, automated tests |
| Browser scans with evidence, score, fixes, comparison and PDF, in Arabic and English | Working, tested on the synthetic shop |
| Report in 16 areas: what was checked, what was not and why, how much of what was found was used and how it ended, published scores, before and after, totals the owner connects | Working on the synthetic shop, automated tests, Arabic and English ([docs/report.md](docs/report.md)). Firefox and Safari are not used in scans and stand as not checked. The connected numbers are typed in by the owner |
| Assistant with a local model, chosen in Settings | Working, used for real on the processor |
| Uptime monitoring and scheduled scans | Working in tests; not observed over a long period |
| Local Docker install, backup, restore, moving to another computer | Working, tables below |
| Offline demo with a synthetic shop | Working |
| Preview and demo landing page show the instance's own recorded scan | Working, tested; off everywhere else |
| Command palette (Ctrl or ⌘ K) with every destination | Working, tested on the desktop layout |
| Autonomous agent: missions, tests chosen per page, checks by calculation, proof in a new session | Working with the real local model on the synthetic store. Measured results are in "Agent benchmark" |
| Cases that a model works out from the rules a site writes about itself, carried out and proved by code | The code works with prepared answers in place of a model, automated tests on a site with two broken rules and on its repaired copy. **Never run with a real model** ([docs/agent.md](docs/agent.md)) |
| Learning: earlier answers reused for the same page, productive kinds of tests run first | Working, automated tests |
| Authorized security assessment: eight harmless tests, request limits, stop button, only on an approved local copy with proven ownership | Working against a local site with every fault and the same site repaired, automated tests ([docs/security-assessment.md](docs/security-assessment.md)). Refused on live sites |
| Scans on the customer's own computer | Working on Linux, and in CI on Windows and on an Intel Mac (`7dd8e4b`). A Mac with an ARM processor was never tried. A scan led by the real local model on a paired computer stayed within 8 GB (6,480 MB at its peak, one run). No installer and no signed updates yet ([docs/local-runner.md](docs/local-runner.md)) |
| Edition for one computer: one file for Windows or Linux, no server of ours, no account, no card, works without the internet | A candidate for trying out. In CI on clean machines cut off from the internet: 33 of 33 steps on Windows, 34 of 34 on Linux, 0 bytes sent (`5465076`, [docs/local-edition.md](docs/local-edition.md)). **Not signed, and no customer has used it.** No version for Mac or ARM |
| Online list for that edition: the last scores on a phone, optional, off at the start | Written and tested against the real database and sign-in services in containers, with two accounts that cannot see each other. **Nothing is set up or published**; never tried on the real Supabase or Cloudflare. Opening it to customers needs a mail server ([docs/online-list.md](docs/online-list.md)) |
| Authorized load test: growing groups of visitors, protective stop, stop button | Working against a local server, automated tests ([docs/load-test.md](docs/load-test.md)) |
| Auto defense: approved protections through Cloudflare, checked from outside, with rollback | Working against a stand-in for Cloudflare. **Never tried on the real service** ([docs/auto-defense.md](docs/auto-defense.md)) |
| Program on the customer's server: watches one site around the clock, tells each problem once, keeps going without the dashboard; approved header changes are checked and taken back | Working in its own container against a stand-in for Cloudflare, automated tests, Arabic and English ([docs/connector.md](docs/connector.md)). **Changes on a real provider are switched off in this version.** Never run on a real customer's server |
| Shared server: scans wait for free memory, a full disk refuses new scans, old pictures are deleted, operator page | Working, automated tests. The production image was built and run once in a test container, table below |
| Live browser view, pause, resume, take control, stop, labelled recording | Working, tested with the real browser in Chromium |
| Each problem plays how it was found, cut out of the scan's recording, and shows its place on the page | Working, tested in Chromium. On one lab 10 of 12 problems had a marked place and on another 6 of 14; problems of a whole page have none |

Guide to the agent: [docs/agent.md](docs/agent.md).

## AI provider and Ollama

| Item | State |
|---|---|
| Ollama, `gemma3:4b` | **Integrated and used for real**, on the processor only |
| Anthropic | Code exists and is tested against a stand-in. **Never called with a real key** |
| OpenAI and services that speak its protocol | Code exists and is tested against a stand-in. **Never called for real** |
| Google | **Not supported**, although older documents said so |
| Ollama, `qwen3-vl:4b-instruct` | **Used for real by the agent**, on the processor only. An answer takes from 5 seconds to 2 minutes |
| What the model does | Leads autonomous scans, and words the assistant's answers. Fixed checks still grade what can be calculated |
| Optional AI planner for scans | Anthropic only, off, never run for real |

## Testing engine

It covers function, accessibility, security configuration and speed in a real browser. Every check, limit and known
defect is in [docs/testing-engine.md](docs/testing-engine.md). It does not test for injection, XSS or access control.
**It sends forms only to an approved local copy.** A live site is only read, whoever acts: a planner, the AI model, a script of
the page or a person in control. The browser stops everything else (`test_read_only.py`).

## Agent benchmark

All blind results with recall, precision, memory, time and raw files: [docs/benchmarks.md](docs/benchmarks.md). Best blind result: 15 of 48 faults, 55%
of the claims right. Latest, on four more unseen sites (`dcfbea3`, without a model): **2 of 48, read by the developer**, although 22 new kinds of checks were added after the set before (also 2 of 48, the same with and without the local model). The release target is 90% and 95%, so the release is blocked.

Five synthetic sites (`backend/labs`): a store, a learning site in Arabic and English, an order administration, a task board
(single-page app) and a client portal with five kinds of accounts. Each has 12 known defects and a repaired version. The
scan gets the address, one neutral sentence and the test accounts, never the list of defects.

**These runs used no AI model.** They measure what coverage and calculation find alone. One run per state, on a container
with 4 processor cores, three scans at a time, 29 December 2026.

| Site | Before (keyword score) | Now (keyword score) | Now (read by the developer) | Time, faulty site | False alarms, repaired site |
|---|---|---|---|---|---|
| Store | 7 of 12 | 7 of 12 | 11 of 12 | 501 s | 0 |
| Learning | 2 of 12 | 7 of 12 | 8 of 12 | 259 s | 0 |
| Administration | 3 of 12 | 8 of 12 | 10 of 12 | 283 s | 0 |
| Task board | 1 of 12 | 8 of 12 | 8 of 12 | 587 s | 0 |
| Client portal | 1 of 12 | 4 of 12 | 7 of 12 | 296 s | 0 |
| **All** | **14 of 60** | **34 of 60** | **44 of 60 (73%)** | | **0** |

How to read this:

- **Only the "before" column is a blind result.** The missed defects were then read and general checks were written for their
  kinds (sign-out, Back button, payments, exports and others). The new score shows that these checks work; it does not
  show how much the agent finds on a site nobody has looked at. That needs new sites.
- The keyword score is automatic and misses findings worded differently. The other column was judged by the developer, an AI coding agent.
  Earlier versions of this page said "a person". No person has judged any result on this page.
- "False alarms" counts problems reported on the repaired site that are not there. True general remarks, such as a
  sign-in page without HTTPS on the local address, are not counted. The first run had 7 on the learning site and 13 on the
  administration.
- Missed: rules a person must understand (approving one's own document, a plan's limit, a discount for each seat) and
  buttons the agent does not press because they look destructive (deactivate, archive).

### Blind results on four new sites

A clinic, a holiday rental, a forum and a finance site were written by a separate agent that did not read the tester, 12
defects each. The code of a run was frozen before the run. The number is the automatic keyword score; "remarks" counts
everything else that was reported on the repaired site, right or wrong.

| Site | With the local model, `ee42aa5` | Without a model, `c411eb1` |
|---|---|---|
| Clinic | 2 of 12, 6 remarks, 1,206 s, 36 questions | Not blind: improved on this site |
| Rental | 1 of 12, 5 remarks, 799 s, 20 questions | 1 of 12, 4 remarks, 219 s |
| Forum | 2 of 12, 4 remarks, 1,239 s, 36 questions | 2 of 12, 2 remarks, 439 s |
| Finance | First run invalid: out of memory. Repeated with `83860b0`: 2 of 12, 3 remarks, 896 s, 16 questions | 2 of 12, 3 remarks, 393 s |

**This is the honest measure of the agent on a site nobody prepared it for: weak.** It proves what it reports, and it missed
most defects of these sites. Improving it on the clinic did not help on the others. The cost was $0.

The answers of the clinic, the rental and the forum were then read and general rules were written for their kinds of defects.
With them, without a model (read by the developer; keyword score in brackets):

| Site, no longer blind | Found | Time | False alarms, repaired site |
|---|---|---|---|
| Clinic (`c411eb1`) | 12 of 12 (8) | 585 s | 0 |
| Rental | 12 of 12 (10) | 660 s | 0 |
| Forum | 12 of 12 (10) | 342 s | 0 |

These show that the rules work, not that the agent finds as much elsewhere.

**Checked on the unread finance site with `83860b0`: 2 of 12 again**, with and without the model. Read by the developer it was
**1 of 12**: the other hit was a false claim about the VAT, which also appeared on the repaired site. A keyword match is not proof.

The finance answers were then read. The main cause was not a missing rule: 8 of 10 forms refused the data the agent typed, and
it then took that refusal as proof that wrong values are refused. The agent now reads why a form refuses, corrects its data,
remembers what was accepted, and reports a test that proves nothing as "not decided".

| Site, no longer blind, without a model | Read by the developer | Keyword score | Time | False alarms, repaired site |
|---|---|---|---|---|
| Finance (`830dc30`) | 10 of 12 | 9 | 573 s | 0 |

### A second set of four unseen sites

Events, jobs, a kitchen shop and a depot, 12 defects each, by a separate agent. Both results below are for code that was frozen before
anybody who improves the tester had read these sites, their answers or their single results. They have been read since then, so every
later result on them is no longer blind.

A separate AI agent, which did not improve the tester, read every finding against the source of the sites and reported only counts. Without a model, `4bfe932`:

| Site | Proven faults | Keyword score | False claims, faulty site | False claims, repaired site | Time |
|---|---|---|---|---|---|
| Events | 3 of 12 | 3 | 0 | 0 | 385 s |
| Jobs | 4 of 12 | 6 | 4 | 4 | 488 s |
| Kitchen | 2 of 12 | 1 | 4 | 3 | 861 s |
| Depot | 5 of 12 | 7 | 7 | 7 | 278 s |
| **All** | **14 of 48 (29%)** | 17 | **15** | **14** | |

**About half of the distinct findings on the faulty sites were wrong** (15 of 30, repeats left out). On three of four unseen sites the
agent reported problems that are not there. That is the most important thing to repair before anybody pays for a report. 4 of the
17 keyword hits were for a wrong reason and 1 proven fault was missed by the keywords. No scan ended early. The cost was $0.

The next version, `e2fee40`, measured and judged in the same way: **15 of 48 proven (31%)**, 13 false claims on the faulty sites and 12
on the repaired ones, 5 of 18 keyword hits for a wrong reason, 8 of 8 scans valid, $0. The rules added after reading the finance site
raised that site to 10 of 12 and these unseen sites by one fault. **They did not generalize.** The causes of the false claims are repaired in
later commits; whether that holds is measured on four more unseen sites (library, estate agent, gym, help desk), which also
contain correct behaviour that looks suspicious. **It did not hold**: 4 of 48 proven, 6 of 19 claims right, with and without the local model.

**The same four sites again, after their faults were read. This is not blind and says nothing about sites that nobody has seen.** Without a
model, 8 of 8 scans valid, $0, 1.8 to 2.4 GB of memory, keyword score:

| Version | Events | Jobs | Kitchen | Depot | All | False claims, repaired sites |
|---|---|---|---|---|---|---|
| `fac4fe1` | 4 | 4 | 4 | 8 | 20 of 48 | 2 (kitchen) |
| this one | 7 | 6 | 4 | 8 | 25 of 48 | 1 (kitchen), repaired after this run and covered by a test |

One more fault of the jobs site was really proven and is missed by the keywords. What raised the score is general: instructions on the next
page and the text around "The vacancy was published" are no longer read as a refusal, a field called only "Code" beside "Apply code" gets the
advertised code, a length written as a range is understood, and the rules of a sign-up form are tried in a clean session after an account exists.

### Prompts for the customer's own coding assistant

Every finding, and all problems of a scan together, can be copied as a prompt in English or Arabic. It is built from the finding and the reviewed
catalogue without a model, so it costs nothing. Secrets and address values are taken out, and words copied from the scanned site are quoted and
announced as data, so that a site cannot give orders to the assistant. Problems that a second look found closed are left out.
The quality of repairs made with it has not been measured.

### Is one problem really gone?

"Check if it is fixed" beside a finding opens the page it was seen on twice and runs the check that found it again (`recheck.py`). The answer is
fixed, still there, or not certain with the reason. "Fixed" is given only when the same check ran on the same page both times and found nothing.
A page that now leads elsewhere, answers with an error, or has another problem of the same kind gives "not certain".

- It passes the same ownership, scope and capacity checks as a scan, uses no run of the plan and no AI, and is limited to 50 a day per organization.
- Measured on the local shop: 13 of 13 problems were still there before the repair and 13 of 13 fixed after it, and a complete scan of the repaired
  shop agreed with every answer (`tests/test_recheck.py`, `e2e/product.spec.ts`).
- Limit: problems that only a test can show, such as a wrong total or another customer's order, and problems on pages behind a sign-in need a
  new scan, and the page says so. The report and the score of the original scan do not change.

### Memory of the local model

The model server reached 13.9 GB after 82 minutes of scanning, because by default it keeps up to 8 GB of earlier prompts. Five runs
broke on a computer with 16 GB. Both compose files now limit that store to 256 MB (`LLAMA_ARG_CACHE_RAM`).

### What learning saves

The demo shop scanned twice in a row through the real web app with the real local model (`qwen3-vl:4b-instruct`, processor
only, nothing else running), 29 December 2026. Nothing on the shop changed between the two scans.

| | First scan | Second scan |
|---|---|---|
| Questions to the AI model | 15 | 3 (13 answered from memory) |
| Time the model worked | 1,106 s | 61 s |
| Length of the scan | 18 min 28 s | 2 min 54 s |
| Known defects of the shop found | 8 of 8 | 8 of 8 |
| Findings | 20 | The same 20 |

This is one pair of scans of one small site, and the best case: a page that changed is asked about again. The memory belongs
to one organization. It keeps answers, not a retrained model.

## Automatic previews on Vercel

The owner's Vercel project builds a preview for every pushed branch except `claude/ironeye-latest-local`. Checked on 29 December
2026, reading only, no setting changed:

- It builds the folder `web` only. No API, database, worker, browser or AI model runs there, so no scan can run.
- The project has no environment variables, so the pages look for an API at `127.0.0.1` and find none. They show "Cannot reach
  the IronEye API".
- The only data in it is the committed export of a scan of the synthetic shop. There is no customer data.
- Every address of the project asks for a sign-in to the owner's Vercel team.

## Production image

`deploy/production/Dockerfile` built and run on 29 December 2026 in this development container (Docker, 4 processor cores), with the
limits of `compose.shared.yaml` (3 GB, 2 cores). Nothing was published. The only difference from the file is the certificate
of the container's network proxy.

| Check | Result |
|---|---|
| Start with missing settings | Refused, with the name of each setting |
| Start with complete settings | Ready in 2 seconds, 107 MB of memory |
| Sign-up, confirmation email (local test mail server without encryption), sign-in after a restart | Passed. The cookie is Secure and HttpOnly |
| Request from another website | Refused (403) |
| Scan of an internal address, or of a domain nobody proved to own | Refused |
| Daily backup, restore into an empty folder | Passed |
| Two scans of the demo shop at the same time (built-in planner, local mode) | Both completed in 20 seconds, 779 MB at most, 21 findings each, PDF made |

Two faults were found this way and fixed: the web pages had no Content-Security-Policy, which IronEye itself reports on other
sites, and the memory limit of the container was not seen on servers with the older memory accounting (cgroup v1).

Not checked: a real server, HTTPS with a real certificate, a real mail service, a public website with a proven owner, and the AI
model inside this setup.

## Incomplete or simulated

| Part | Truth |
|---|---|
| Payments | Simulated in an internal sandbox. Stripe's servers were never contacted |
| "AI Security Intelligence" | Five fixed rules, no AI |
| "Auto Defense" | Applies a protection only after approval and only through Cloudflare. Tested against a stand-in, never on a real account |
| Email | Kept in a local inbox. Real sending was never tested |
| Known-vulnerability lookup | Repaired in pull request 24, and never checked against the real service |
| Request limits | Counted in the memory of one process. With several API processes each has its own count, so the real limit is multiplied; one shared count (for example in Redis) is needed before running more than one |
| Demo shop and landing page demo | Synthetic, with faults put there on purpose |
| Public hosting, mobile app, Slack and webhooks | Do not exist |

## Known bugs

No open bug is known that is not in "Known limits" or "Incomplete or simulated".

### The five older issues on GitHub

Compared on 2 January 2027 with the code of this branch. The fixes came with pull request 24 and are part of every branch since 25. The tests named here
passed again on this branch (46 of 46 in `test_vuln_tracker.py`, `test_security_audit.py`, `test_admin_discovery.py` and `test_rate_limit.py`). **All five
issues stay open until somebody other than the developer has checked them and the fix is merged.**

| Issue | What it asks for | On this branch | Still missing |
|---|---|---|---|
| 18 Server versions never looked up | Both headers reach the lookup; package names checked against OSV.dev; a failed request is shown as failed | First and third: done, `test_both_headers_reach_the_lookup`, `test_a_failed_lookup_is_reported_as_failed`, `test_the_api_shows_the_failure` | **The package names were never checked against the real OSV.dev.** All tests use a stand-in |
| 19 Sign-in pages reported as high | Separate findings; a sign-in page is a note at most; both cases tested | Done, `test_sign_in_and_ordinary_pages_are_notes`, `test_a_really_exposed_file_stays_high_and_its_content_is_not_stored`, and one test with the real browser | Nothing for the severity: the supervisor answered on 2 January that a normal public admin sign-in page alone is informational, and that is what it is ("info"). The issue stays open until somebody else has checked it |
| 20 TLS check outside the worker's limits | The port of the target; only the accepted address; a name that changes its address | Done, `test_tls_check_uses_the_target_port_and_the_validated_address` (the name points somewhere else the second time, and that server is never reached) | Review |
| 21 Request limit not applied | One place for all signed-in routes; 429 on a normal route; live progress still works | Done, `test_every_signed_in_route_goes_through_the_limiter`, `test_a_normal_route_answers_429_per_organization`, `test_live_progress_and_stopping_work_when_the_normal_allowance_is_used_up` | Review. The count is kept by one process, see "Known limits" |
| 22 Failed probes look like passed ones | A run event; the report lists what did not run; a test with a failing probe | Done, `test_failed_probes_write_an_event_and_are_not_read_as_a_result`, `test_every_report_lists_the_checks_that_did_not_run` | Review |

## Branches on GitHub

All are draft pull requests; none is merged. Pull request 23 (`claude/m9-port16`) ports PR 16 onto the owl version of pull
request 17: [docs/reconciliation-matrix.md](docs/reconciliation-matrix.md). Pull request 24 (`claude/m9-fixes`) fixes issues 18
to 22. Pull request 25 (`claude/m9-autonomous-agent`) contains both. Pull request 26 (`claude/m10-autonomous-platform`) builds on 25: goals pursued
step by step, scans on the customer's own computer, the choice of the AI and one status word for each problem.
[docs/platform-audit.md](docs/platform-audit.md) compares it with what the platform needs.

Each of these builds on the one before it: 28 the report in 16 areas, 29 the program on the customer's server, 30 more kinds of checks, 31 the edition for
one computer, 32 the online list, 33 (this branch) what the tester finds on unseen sites, 34 a page for that program, 35 cases that a model works out from
a site's own rules.

## Local setup

1. Install Docker Desktop (Windows) or Docker Engine (Linux).
2. Windows: run `windows/Start IronEye`. Linux: `bash linux/ironeye.sh start`. The first start needs internet and
   downloads about 3.4 GB for the model.
3. Open http://localhost:3000, create an account, and confirm it at http://localhost:3000/inbox.
4. Optional paid model: put the key in `deploy/local/.env` only. That file is ignored by Git.

Guides: [deploy/local/README.md](deploy/local/README.md) and [deploy/local/MOVE.md](deploy/local/MOVE.md).

## Tests

Which claims are proven, and where: [docs/release-gates.md](docs/release-gates.md).

Pull request 33 at `f702f37`, in GitHub CI, 2 January 2027 ([run 53261629343](https://github.com/3laasaber/siteveriq/actions/runs/53261629343)), all 17 jobs green:

| Suite | Result |
|---|---|
| Backend, without a browser | 1,600 passed, 0 failed, 16 skipped there (they need a database or containers that other jobs have) |
| Backend, with a real browser | 185 passed, 0 failed (100 of them scans by the agent and the synthetic sites) |
| Online list, against the real database and sign-in services in containers | 33 passed, 0 failed |
| Program on the customer's server, in its container | 2 passed, 0 failed |
| Scans on the customer's own computer, Windows and Intel Mac | 14 passed on each, 0 failed |
| Edition for one computer, Windows and Linux | 20 passed on each, 0 failed |
| Web interface in Chromium, with accessibility checks | 82 passed, 0 failed |
| Web interface in WebKit (Safari's engine) | 64 passed, 0 failed |

Pull request 25 at `aec0826`, in GitHub CI, 29 December 2026 ([run 52483733125](https://github.com/3laasaber/siteveriq/actions/runs/52483733125)):

| Suite | Result |
|---|---|
| Backend, without a browser | 1,096 passed, 0 failed |
| Backend, with a real browser | 78 passed, 0 failed (53, and 25 of the agent) |
| Web interface in Chromium, with accessibility checks | 68 passed, 0 failed |
| Web interface in WebKit (Safari's engine) | 57 passed, 0 failed. One of them failed in 4 runs because the landing page moved while loading; found and repaired: [release gates](docs/release-gates.md) |

After the port of pull request 16 (28 December 2026, Linux development container):

| Suite | Result |
|---|---|
| Backend, without a browser | 639 passed, 0 failed |
| Backend, with a real browser | 12 passed, 0 failed |
| Web interface (Playwright, Chromium, with accessibility checks) | 54 passed, 0 failed |
| Web interface in WebKit (Safari's engine) | Passed in CI on pull request 23 |

Before the port, on the owner's computer (20 December 2026):

| Suite | Result |
|---|---|
| Backend, without a browser | 627 passed, 0 failed |
| Backend, with a real browser | 12 passed, 0 failed |
| Web interface (Playwright, with accessibility checks) | 43 passed, 0 failed |

The last full web run had 43 passes. After it, only the direction of Arabic paragraphs in the assistant changed, and the product, AI, run and landing tests were repeated.

The tests run in Linux containers. They scan only the synthetic shop in this repository.
CI for this branch is reported in its pull request, not here.

Outside the tests, the local app holds one completed scan of a verified external domain, started from a user account and
not by the developer. Its findings were not reviewed for accuracy and are not published.

## Checked by hand on Windows

| Action | Result |
|---|---|
| Update | Backs up, rebuilds, restarts; existing account kept |
| Backup | Archive saved in `backups` |
| Restore, good archive | Data returned to the earlier state, database integrity check passed |
| Restore, damaged archive | Refused; current data untouched |
| Demo and demo reset | Ready in about 25 seconds, first real scan included shortly after |
| Local activation | New account confirmed from `/inbox` without a mail service |
| Password gate for online showing | Every page and API route answers 401 without the password |
| Opening the Cloudflare address | **Not tested.** It needs the owner's decision |

## Moving to another computer

| Check | Result |
|---|---|
| Windows: export, then setup from the transfer folder as a new installation | Passed. Both test accounts signed in with their old passwords; every file matched its checksum and every row count was equal |
| Windows: import over existing data | Passed. The existing data was backed up first |
| Damaged file or unfinished folder | Refused; current data untouched |
| Linux: setup, start, stop, status, backup, restore, export, demo | Passed on a separate Docker 28 engine in an Alpine Linux container. Setup and the daily commands ran with no internet |
| Demo with no network at all | Passed. A new scan ran, the score went from 0 to 100 after the repair, and the pages made no outside request |
| Choosing the AI model in Settings | Passed, in English and Arabic |
| Falling back to the processor without a graphics card | Passed |
| Running the model on a graphics card | **Not tested.** This computer has no usable card |
| Installing Docker itself from Setup (winget or apt) | **Not tested.** Docker was already installed |
| A full Linux desktop such as Ubuntu, and the Dell Precision 5550 | **Not tested** |

## Repair scenario (synthetic shop, faults put there on purpose)

| | Before | After |
|---|---|---|
| Overall | 0 | 100 |
| Function | 29 | 100 |
| Security | 45 | 100 |
| Speed | 100 | 100 |

20 problems were no longer found, none were new, and 1 informational note remained. A scan took about 23 seconds.

## Local AI model

`gemma3:4b` (compressed, Q4_K_M, 3.4 GB) on the processor of this computer (i7-7700), asked about the scan of the synthetic shop:

| Measure | Result |
|---|---|
| First words, model already loaded | 15 to 16 seconds in two questions |
| Whole answer | 38 to 56 seconds |
| First question after a start | Longer, because the model is read from disk. Opening the assistant page now starts loading it |
| Memory | Up to about 4 GB while loaded; it leaves memory after 10 minutes without questions |
| Internet access of the model container | None, checked |
| Moving the model to another computer | Every file matched its checksum and the model was listed again |

Early answers put problems in the wrong order and changed reviewed code. Both were corrected: the model now receives the problems in order of importance and is told not to write code when the page shows reviewed code. It is a small model and can still word things badly, for example calling a "high" problem "critical". The page says that AI wrote the answer and that it needs review.

## Resource use

Idle: the app uses about 90 MB and the demo about 165 MB. Limits: 3 GB for the app, 2 GB for the demo, 4.5 GB for the AI model.

## Known limits

- **One server process.** Request limits, sign-in throttling, the queue of scans and the live view are kept in the memory of one
  process. The supplied images start one. With several processes each would count for itself, so the real limit would be the
  setting multiplied by the number of processes, and a live view would open only on the process that runs its scan. A shared
  store is needed before the service is spread over several processes or servers.
- Contact, sign-in and order forms of a live site are not tested, because nothing is sent to it.
- Scans and monitoring run only while the computer and Docker are running.
- Payments are in test mode. No real payment has been taken.
- There are no customers yet.
- Scheduled-scan results are sent by mail only. Slack, Discord and webhooks are not offered, because addresses typed by users could be used to reach internal services.
- The speed check did not find a fault in the test shop, so its score does not show an improvement.
- The score covers what IronEye checks. It is not a security certificate and does not replace a penetration test.
- Terms, privacy text and pricing need a lawyer's and the owner's review before any commercial use.
