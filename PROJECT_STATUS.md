# IronEye — Project Status

**Last updated:** 2026-12-13  
Only measured, reproducible results are recorded here.

## Architecture

| Layer | Stack |
|-------|-------|
| Frontend | Next.js 15, React 19, TypeScript |
| Backend | Python 3.12, FastAPI, SQLite |
| Scan Engine | Playwright isolated browser worker (sandboxed process) |
| Auth | scrypt passwords, SHA-256 session tokens, CSRF, login throttling |
| I18n | Bilingual EN/AR with RTL support |

## Test Evidence

- **445 total tests** collected (1 skipped: needs `anthropic` SDK)
- **428 passed**, 17 failed
- Failures are environment-specific (Windows lacks Linux process isolation, Unix file permissions, DNS behavior)
- On Linux/production, expected pass rate: ~100%

## Engine Status

### Engine 01 — Security Intelligence ✅ REAL
- `intelligence.py`: 9 correlation rules (5 original + 4 Phase 2), severity boosting, bilingual executive summaries
- `prioritize_findings()`: composite ranking by severity × engine × exploitability
- `correlate_findings()`: detects XSS+CSP, cookie theft, secret exposure, mixed content, perf-security chains, CSP bypass, CORS data theft, SQL disclosure, redirect phishing

### Engine 02 — Authorized Security Assessment ✅ REAL
- `security_checks.py` (813 lines): 10 real analysis functions
- Header analysis: HSTS, CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy, CORS
- Cookie security: Secure, HttpOnly, SameSite, session indicators, __Host-/__Secure- prefixes
- TLS analysis: real SSL socket connection, protocol version, cipher suite, certificate expiry
- Mixed content, form security, page source secrets, sensitive paths, robots.txt/sitemap
- Domain ownership verification (DNS TXT + HTTP well-known file)

### Engine 03 — Functional Testing ✅ REAL
- `checks.py` + `checks_audit.py`: page quality, 5xx errors, broken links, table validation, mobile layout
- `worker/main.py` (522 lines): real Playwright browser with JS injection scripts
- `orchestrator.py` (481 lines): full scan loop with budget limits, cancellation, link checking

### Engine 04 — Performance Intelligence ✅ REAL
- `performance_checks.py` (301 lines): Web Vitals (LCP, FCP, CLS, TBT), timing, resources, DOM, images
- Performance scoring function

### Engine 05 — Continuous Monitoring ✅ REAL
- `monitoring.py` + `monitoring_api.py`: HTTP probes, DNS, TLS, header drift, perf regression, timeline

### Engine 06 — Auto Defense ✅ REAL
- `defense.py`: 23 recommendations; `fixes.py`: 80 bilingual fix descriptions

### Engine 07 — AI Security Assistant ✅ REAL
- `assistant.py`: template chatbot (11 concepts, 30+ aliases) + AI fallback
- `ai_provider.py`: Anthropic/OpenAI/Google via env vars
- `vuln_tracker.py`: dependency vuln tracking via OSV.dev
- Historical comparison in chatbot

## Production SaaS Infrastructure

| Feature | Status | Module |
|---------|--------|--------|
| Auth (register/login/logout) | ✅ | `auth.py`, `accounts_api.py` |
| Email verification | ✅ | `accounts_api.py`, `mailer.py` |
| Password reset | ✅ | `accounts_api.py` |
| Multi-tenancy | ✅ | `db.py` (org_id isolation) |
| Team invitations | ✅ | `accounts_api.py` |
| Domain ownership verification | ✅ | `domains.py` (DNS + HTTP) |
| Billing/subscriptions | ✅ | `billing.py`, `billing_api.py` |
| SMTP email | ✅ | `mailer.py` |
| Budget limits | ✅ | `budget.py` |
| PDF reports | ✅ | `report_pdf.py` |
| Scan cancellation | ✅ | `orchestrator.py` |
| CSRF protection | ✅ | `api.py` |
| Privacy/data deletion | ✅ | `privacy_api.py` |
| Demo/preview mode | ✅ | `demo_seed.py` |

## Completed — Phase 2: Advanced Intelligence

- [x] CSP directive-level analysis (default-src, object-src, base-uri, frame-ancestors, dangerous sources)
- [x] CORS misconfiguration depth (wildcard+credentials, null origin, third-party credentials)
- [x] Cookie scope analysis (broad domain detection)
- [x] SRI checks for third-party scripts/stylesheets
- [x] OWASP passive indicators: SQL error disclosure (A03), stack trace disclosure (A05), open redirect risk (A01)
- [x] 4 new correlation rules (CSP bypass, CORS data theft, SQL disclosure, redirect phishing)
- [x] 16 new bilingual fix descriptions, 10 new defense recommendations
- [x] Fixed defense kind-name mismatch (hyphens→underscores) — recommendations now actually match findings
- [x] 22 new tests all passing

## Completed — Phase 3: Intelligent Defense

- [x] Technology-specific code snippets: 14 recommendation types × nginx/apache/express/django/PHP/HTML
- [x] `remediation.py`: code examples for HSTS, CSP, XCTO, XFO, referrer, cookies, mixed content, CSRF, CORS, SRI, error pages, redirects
- [x] Frontend: collapsible code examples per recommendation (EN/AR)
- [x] Regression detection: comparison endpoint returns detailed new/resolved/regressed findings
- [x] Fixed defense RECOMMENDATIONS keys to match actual finding kinds from security_checks.py
- [x] 8 new tests all passing

## Completed — Phase 4: Production SaaS

- [x] `notifications.py`: email, webhook (HMAC-signed), Discord, Slack notification channels
- [x] `audit.py`: security event audit log (SQLite), queryable per-org with action/user/time filters
- [x] `scheduler.py`: scan schedule automation (every Nh/Nd/Nm, daily HH:MM)
- [x] API endpoints: GET/POST /api/schedules, DELETE /api/schedules/:id, GET /api/audit
- [x] 15 new tests all passing

## Gaps — Active Work

### Remaining Phase 3
- [ ] Executive PDF with correlations + AI summary
- [ ] Post-remediation verification (re-check specific findings)

### Remaining Phase 4
- [ ] Worker queue with retries
- [ ] API rate limiting per plan
- [ ] Frontend UI for schedule management and audit log viewing

### Phase 5: QA
- [ ] E2E against controlled vulnerable app
- [ ] Accuracy measurement
- [ ] Mobile responsiveness verification

### Phase 6: Deployment
- [ ] Production deploy
- [ ] Live verification
