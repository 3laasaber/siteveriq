# Testing engine

Written from the code on 20 December 2026. File names are relative to `backend/siteveriq/`.
Test results and what was never tested are in [PROJECT_STATUS.md](../PROJECT_STATUS.md).

## What it is

A scan drives a real Chromium browser over one website and applies fixed rules to what the browser observed. It is
not a penetration test, a vulnerability exploiter or a load tester. The language model plays no part in deciding what
is a finding.

## A scan, step by step

1. `POST /api/runs` (`api.py`) checks consent, plan and budget limits, and that the organization has verified the
   exact hostname. `scope.py` validates the address and refuses private networks, except approved local fixtures.
2. `orchestrator.py` starts a separate worker process (`worker/main.py`) with no API keys in its environment.
3. The worker opens the page, takes a screenshot and reports links, forms, tables, console and network signals.
4. `planner.build_candidates` lists the allowed next actions. The default `HeuristicPlanner` takes the highest score,
   so the same site gives the same order. An optional paid planner may only pick from that list.
5. Checks run and findings are stored with a fingerprint, evidence and, where possible, the position on a screenshot.
6. The loop ends when nothing is left to do, or on the step limit, time limit, cancellation, lost ownership or error.

## Actions it can take on a site

| Action | Detail |
|---|---|
| Open pages | Same scheme, host and port only |
| **Submit forms** (approved local copies only) | Valid synthetic values, then Arabic values, then up to four submissions with one required field empty |
| Check links | Up to 60 per run, without cookies |
| Probe fixed paths | 35 names such as `.env`, `.git/config`, `admin`, with `HEAD`; two `GET` requests to each that answers, whose text is judged but not stored; skipped when the site answers 200 to a made-up path |
| Read `robots.txt` and up to 3 sitemaps | Same origin only |
| Open a TLS connection | The target's own port, only to the address accepted by scope validation; reads the certificate and protocol |
| Phone layout | Checks the page again at phone size |

**A live site is only read.** Forms are sent only to addresses that the operator approved as local copies
(`SITEVERIQ_ALLOWED_PRIVATE_TARGETS`). Everywhere else the planner skips forms, and the test browser stops every request
other than `GET`, `HEAD` and `OPTIONS`, and every message on a WebSocket. That holds for a planner, an AI model, a script of
the page and a person who took control of the browser (`test_read_only.py`). What was stopped is listed in the report. Two
consequences: contact, sign-in and order forms of a live site are not tested, and a site that loads its content with `POST`
may show less than its visitors see. A `GET` address that changes data cannot be recognised, except by its words.

On a local copy, forms with password, card or similar fields are skipped, and so are links and forms whose words look
destructive. That is a word list, not a guarantee.

## Checks

| Group | File | Checks |
|---|---|---|
| Function | `checks.py` | Broken links and resources, HTTP errors, JavaScript and console errors, form submission errors, required fields not enforced, table and cart arithmetic |
| Accessibility and quality | `checks.py`, `checks_audit.py` | Field labels, image text, language, title, unnamed controls, contrast, placeholder text, phone overflow and zoom, basic search tags |
| Security | `security_checks.py` | Response headers, CSP directives, CORS, cookies, TLS certificate, mixed content, missing SRI, form protection, secrets and error text in page source, exposed paths, robots and sitemap disclosure, redirect-like parameters |
| Speed | `performance_checks.py` | LCP, FCP, CLS, TTFB, load time, weight, request count, render-blocking files, DOM size, images |

Speed is one laboratory visit from this computer, not field data from visitors.

## After the checks

| Part | File | Nature |
|---|---|---|
| Score | `score.py` | By area and overall, from the checks that really ran. Method, weights and limits: [report.md](report.md). Not a certificate |
| Fix text and code | `fixes.py`, `solutions.py`, `remediation.py` | Written in advance. Nothing is applied to the customer's site |
| Correlation ("AI Security Intelligence") | `intelligence.py` | Five fixed rules. **No AI model is used** |
| Defence ("Auto Defense") | `defense.py` | Recommendations only. **Nothing is blocked or changed automatically** |
| Comparison | `comparison.py` | Matches findings of two scans of the same address |
| Known vulnerabilities | `vuln_tracker.py` | Sends a product name and version to the public OSV.dev service when the list is opened |
| Assistant | `assistant_api.py`, `ai_provider.py` | Ollama or Anthropic words the answer from stored findings; fixed answers without a model |

## Limits

| Limit | Default |
|---|---|
| Steps and time per run, server maximum | 60 steps, 600 seconds (a plan can be lower) |
| Runs at once / queued | 2 / 10 |
| Active runs per organization | 3 |
| Signed-in API requests per organization | 60 a minute, 600 an hour (`SITEVERIQ_API_RATE_PER_MINUTE`, `_PER_HOUR`) |
| Requests that follow or stop a running scan | 600 a minute, counted separately (`SITEVERIQ_API_PROGRESS_PER_MINUTE`) |
| Ownership proof | 30 days, one exact hostname; read again before every step |

## Safeguards

- The browser can resolve only the target; requests to other origins, downloads and service workers are blocked.
  Resources on a separate CDN therefore do not load, which can change how a page looks and scores.
- Page text is treated as data. The assistant has no tools and the scan data is fenced.
- Cancelling or losing the ownership proof kills the worker.

## Known defects and gaps

Found by reading the code and, where marked, reproduced with made-up input. Fixed ones say so and name the
test.

1. Fixed (#18): the `Server` header was never looked up, several package names did not exist on OSV.dev, all severities
   came out as `info`, and a failed request looked like "nothing found" (`test_vuln_tracker.py`). Names now follow the
   published OSV schema and the Bitnami vulnerability repository. **The lookup has still never been run against the real
   OSV.dev service**: it was blocked on the development machine, so the tests use a local stand-in. IIS, OpenSSL and
   .NET versions are not looked up. A match is a reason to check, because distributions fix old versions silently.
2. Fixed (#19): any answer below 400 for `admin`, `dashboard` or `wp-login.php` was a high "Sensitive file accessible".
   Addresses that answer are now opened: a file is high only when the address itself returns it, a page with a password
   field is a note, and so is another admin-style page (`test_security_audit.py`). **An admin panel that needs no
   sign-in is therefore only a note**, because one HTML answer cannot prove it.
3. Fixed (#20): the TLS check always used port 443 and looked the name up again. It still runs in the API process, but
   connects only to the target's port on the address scope validation accepted (`test_security_audit.py`).
4. Fixed (#21): the general API rate limiter was not applied. Every signed-in route now shares one allowance per
   organization and answers 429 with `Retry-After` above it (`test_rate_limit.py`). Counts are kept in memory, so they
   start again with the process and are not shared between processes.
5. Missing CSRF tokens and redirect parameters are suspicions from the page alone; the server may be safe.
6. No signed-in areas are tested, because credential forms are never filled.
7. No injection, XSS, access-control or brute-force testing is done.
8. Fixed (#22): failures while probing paths, robots.txt, sitemaps or TLS were dropped silently, and an unreadable
   robots.txt was reported as missing. Each skipped or failed check now writes a run event and is listed under "Checks
   that did not run" in the JSON, HTML and PDF reports (`not_run.py`, `test_security_audit.py`). Pages that no check
   reached because the scan ended first are not listed.

## Tests

`backend/tests/test_e2e.py` scans a synthetic shop with eight documented defects and requires each to be found and
every non-informational finding to match a known defect. This says nothing about accuracy on real websites: no
accuracy figure has been measured there.
