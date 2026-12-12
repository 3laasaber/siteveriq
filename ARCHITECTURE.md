# IronEye — Architecture

## System Overview

```
┌─────────────────────────────────────────────────────────┐
│                    Frontend (Next.js)                     │
│  Landing · Dashboard · Runs · Domains · Monitoring · AI  │
└──────────────────────────┬──────────────────────────────┘
                           │ REST API
┌──────────────────────────▼──────────────────────────────┐
│                   Backend (FastAPI)                       │
│  Auth · Billing · Domains · Monitoring · Privacy · AI    │
├──────────────────────────────────────────────────────────┤
│                    Orchestrator                           │
│  Budget · Planner · Step executor · Finding recorder      │
├────────────┬─────────────┬───────────────────────────────┤
│  Engine 03 │  Engine 02  │  Engine 04 (planned)          │
│  Functional│  Security   │  Performance                  │
│  Testing   │  Assessment │  Intelligence                 │
├────────────┴─────────────┴───────────────────────────────┤
│           Isolated Playwright Worker (child process)      │
│  observe.js · audit.js · security_observe.js              │
└──────────────────────────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────┐
│                   SQLite Database                         │
│  23 tables · Multi-tenant · WAL mode                     │
└─────────────────────────────────────────────────────────┘
```

## Seven Engines

| Engine | Module | Status |
|---|---|---|
| 01 AI Security Intelligence | `planner.py` + future `ai_security.py` | Partial (planner exists) |
| 02 Authorized Security Assessment | `security_checks.py` + `security_observe.js` | **Implemented** |
| 03 Functional Testing | `checks.py` + `checks_audit.py` + `audit.js` + `observe.js` | **Implemented** |
| 04 Performance Intelligence | Planned | Not started |
| 05 Continuous Monitoring | `monitoring.py` + `monitoring_api.py` | **Implemented** (uptime + periodic) |
| 06 Auto Defense | Planned | Not started |
| 07 AI Security Assistant | Planned | Not started |

## Security Assessment (Engine 02) — Checks

| Check | Category | Input |
|---|---|---|
| Security headers (HSTS, CSP, XCTO, XFO, Referrer-Policy, Permissions-Policy) | headers | HTTP response headers |
| HSTS quality (max-age duration) | headers | HSTS header value |
| CSP quality (unsafe-inline, unsafe-eval) | headers | CSP header value |
| Server/technology disclosure | headers | Server, X-Powered-By headers |
| Cookie security (Secure, HttpOnly, SameSite) | cookies | Browser cookies |
| TLS certificate (expiry, protocol version, verification) | tls | SSL handshake |
| Mixed content detection | mixed_content | Page resource loading |
| Sensitive file exposure (.env, .git, etc.) | exposure | HTTP probe |
| Secrets in page source (API keys, passwords, private keys) | exposure | HTML source |
| Form security (HTTPS, CSRF, autocomplete) | forms | DOM inspection |

## Worker Isolation

The browser worker is a separate OS process with:
- Stripped environment (no API keys, no DB access).
- Chromium DNS pinned to target only.
- Request routing blocks all non-target origins.
- Service workers and downloads blocked.
- Process group isolation.

## Multi-Tenant Data Model

Strict tenant isolation through `org_id` on every query. Never cross-tenant joins.

## AI Architecture (Provider-Agnostic)

Configurable via `ai_status.py`. Supports Anthropic, OpenAI, and Google as planner backends. AI is optional — all deterministic checks work without it.

## Deployment

- **Docker:** Multi-stage build (Node.js build → Python runtime).
- **Reverse proxy:** Caddy with automatic HTTPS.
- **Volumes:** `/data` (SQLite + artifacts), `/backups` (daily rotation).
- **Healthcheck:** Built-in endpoint.
