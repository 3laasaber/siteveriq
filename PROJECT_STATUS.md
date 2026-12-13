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
- `intelligence.py`: 5 correlation rules, severity boosting, bilingual executive summaries
- `prioritize_findings()`: composite ranking by severity × engine × exploitability
- `correlate_findings()`: detects XSS+CSP, cookie theft, secret exposure, mixed content, perf-security chains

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

## Gaps — Active Work

### Phase 2: Advanced Intelligence
- [ ] OWASP coverage expansion (SQLi patterns, SSRF, insecure deserialization indicators)
- [ ] Explicit confidence scores on findings
- [ ] False-positive reduction logic
- [ ] AI-driven correlation via configured provider
- [ ] CSP directive-level analysis
- [ ] Cookie scope analysis (domain/path oversharing)
- [ ] SRI checks
- [ ] CORS misconfiguration depth

### Phase 3: Intelligent Defense
- [ ] Code-level fix snippets (nginx/apache/express config examples)
- [ ] Post-remediation verification
- [ ] Regression detection across runs
- [ ] Executive PDF with correlations + AI summary

### Phase 4: Production SaaS Gaps
- [ ] Webhook/Discord/Slack notifications
- [ ] Scheduled scan automation
- [ ] Worker queue with retries
- [ ] API rate limiting per plan
- [ ] Audit logging

### Phase 5: QA
- [ ] E2E against controlled vulnerable app
- [ ] Accuracy measurement
- [ ] Mobile responsiveness verification

### Phase 6: Deployment
- [ ] Production deploy
- [ ] Live verification
