# IronEye — Project Audit

> Historical snapshot of 12 December 2026. Several statements are out of date. Current state: [PROJECT_STATUS.md](PROJECT_STATUS.md).

**Date:** 2026-12-12
**Branch:** `owl/commercial-product`
**Backup:** `backup/pre-platform-expansion`

## Project History

- Originally named **SiteVeriq** — a website quality and audit tool.
- Rebranded to **IronEye** with an owl mascot and redesigned landing page.
- Current codebase lives in `IronEye-Owl/`; the original is preserved untouched in `IronEye-Creativeclaude/siteveriq`.

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16.5 + React 19 + TypeScript |
| Backend | Python 3.12, FastAPI, SQLite |
| Browser automation | Playwright (isolated worker process) |
| Auth | Session cookies, bcrypt, CSRF tokens |
| Email | SMTP (pluggable, with dev outbox) |
| Payments | Stripe (test mode only) |
| Deployment | Docker multi-stage, Caddy reverse proxy |

## Database Tables (23)

runs, steps, findings, orgs, users, memberships, sessions, user_prefs, domains, email_tokens, invitations, outbox, subscriptions, credits, run_charges, payments, webhook_events, monitors, monitor_checks, monitor_alerts, recommendations, recommendation_events, events.

## Backend Modules (7,000 lines Python)

| Module | Lines | Purpose | Status |
|---|---|---|---|
| db.py | 1,081 | Database layer, migrations, all 23 tables | Working |
| api.py | 830 | Main FastAPI routes | Working |
| monitoring_api.py | 380 | Uptime/schedule monitoring endpoints | Working |
| billing_api.py | 378 | Subscription, payments, Stripe webhooks | Working |
| orchestrator.py | 368 | Scan execution, worker coordination | Working |
| accounts_api.py | 319 | Registration, teams, invitations, data export/delete | Working |
| planner.py | 315 | AI-assisted scan planning (optional) | Working |
| monitoring.py | 274 | Background monitoring logic | Working |
| checks.py | 250 | Deterministic finding analysis (cart math, links, forms) | Working |
| config.py | 226 | Settings, environment variables | Working |
| fixes.py | 220 | Remediation advice generation (EN/AR, RTL-safe) | Working |
| billing.py | 217 | Plan limits, usage tracking | Working |
| domains.py | 205 | Domain ownership verification (DNS/file) | Working |
| messages.py | 204 | Bilingual finding messages | Working |
| demo_seed.py | 185 | Test shop with 8 seeded defects | Working |
| worker_client.py | 176 | Playwright worker IPC | Working |
| scope.py | 172 | URL scope enforcement (SSRF protection) | Working |
| mailer.py | 144 | Email sending | Working |
| privacy_api.py | 140 | GDPR data export and account deletion | Working |
| checks_audit.py | 128 | Page quality: contrast, images, meta, mobile overflow | Working |
| ai_status.py | 100 | AI provider health checking | Working |
| score.py | ~80 | Scoring methodology | Working |
| brand.py | ~25 | Palette/theme definitions | Working |
| backup.py | 80 | SQLite online backup with rotation | Working |
| preflight.py | 55 | Production safety checks | Working |

## Worker (730 lines)

| File | Purpose |
|---|---|
| main.py (434 lines) | Playwright browser automation orchestrator |
| audit.js (188 lines) | In-page quality analysis (contrast, images, alt text, mobile overflow) |
| observe.js (108 lines) | DOM observation (forms, links, tables, console errors) |

## Frontend Pages (24 routes)

Landing/welcome, login, register, forgot/reset password, email verification, invite, home dashboard, new run, run details, domains, monitoring list, monitor detail, billing, checkout, pricing, team, settings, inbox, privacy, terms, refunds.

## Frontend Components

AuthForm, DayNightSwitch, DemoInboxLink, Evidence, Icon, IronEyeMark, LegalPage, OwlPatrol, PublicChrome, Shell, charts.

## Tests

- **Backend:** 268 passing (7 fail on Windows only — file permissions, process signals).
- **E2E (Playwright):** 37 passing, 1 visual baseline skip.
- Tests cover: auth, billing, tenancy, monitoring, domains, privacy, demo seed, budget, planner, checks, scope, API, audit, operations.

## Implemented Capabilities (Engine 03 — Functional Testing)

- Broken link detection (crawl + status codes).
- Shopping cart math verification.
- Form submission testing.
- Missing/broken image detection.
- Mobile overflow detection.
- Color contrast (WCAG 1.4.3).
- Alt text checking.
- Meta tag validation.
- Console error capture.
- JavaScript error detection.
- Arabic/RTL text handling.
- Element position tracking with screenshots.
- Deterministic, evidence-based findings.
- Bilingual reports (EN/AR).

## Implemented SaaS Features

- Multi-tenant orgs with role-based access.
- User registration, email verification, password recovery.
- Team invitations.
- Domain ownership verification (DNS TXT / file).
- Subscription plans with Stripe (test mode).
- Usage tracking and budget limits.
- Run history and finding storage.
- Monitoring schedules (uptime + periodic re-scan).
- Alert notifications.
- AI-assisted scan planning (optional, provider-agnostic).
- GDPR data export and account deletion.
- Audit event logging.
- SSRF protection (private network blocking).
- Production Docker + Caddy HTTPS config.
- SQLite online backup with rotation.

## NOT Yet Implemented

| Capability | Engine | Priority |
|---|---|---|
| Security header analysis | 02 | HIGH |
| TLS/certificate checks | 02 | HIGH |
| Cookie security analysis | 02 | HIGH |
| OWASP-aligned assessments | 02 | HIGH |
| AI security intelligence | 01 | HIGH |
| Core Web Vitals | 04 | MEDIUM |
| Performance analysis | 04 | MEDIUM |
| Continuous monitoring infra | 05 | MEDIUM |
| Auto defense / WAF integration | 06 | LOW |
| AI security assistant (chat) | 07 | MEDIUM |
| PDF report export | Reporting | MEDIUM |
| Load testing | 04 | LOW |

## Architecture Strengths

- Clean separation: deterministic checks vs AI analysis.
- Isolated Playwright worker (no shared state).
- Evidence-based findings with fingerprinting.
- Multi-tenant database with strict isolation.
- Bilingual from the ground up.

## Architecture Gaps for Platform Expansion

- No dedicated security assessment module.
- No HTTP header/TLS analysis pipeline.
- No background worker queue (monitoring uses SQLite scheduling).
- No PDF generation.
- Worker only runs Playwright — no lightweight HTTP-only checks.
- No WebSocket/real-time updates for long scans.
