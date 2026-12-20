# IronEye — Architecture

Short overview. Details: [docs/architecture.md](docs/architecture.md) and [docs/testing-engine.md](docs/testing-engine.md).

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
│  Engine 03 │  Engine 02  │  Engine 04                    │
│  Functional│  Security   │  Performance                  │
│  Testing   │  Assessment │  Intelligence                 │
├────────────┼─────────────┼───────────────────────────────┤
│  Engine 01 │  Engine 06  │  Engine 07                    │
│  AI Intel  │  Auto       │  Security                     │
│  Correlate │  Defense    │  Assistant                    │
├────────────┴─────────────┴───────────────────────────────┤
│           Isolated Playwright Worker (child process)      │
│  observe.js · audit.js · security_observe.js ·            │
│  performance_observe.js                                   │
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
| 01 AI Security Intelligence | `intelligence.py` | **Implemented** (rule-based correlation + prioritization) |
| 02 Authorized Security Assessment | `security_checks.py` + `security_observe.js` | **Implemented** |
| 03 Functional Testing | `checks.py` + `checks_audit.py` + `audit.js` + `observe.js` | **Implemented** |
| 04 Performance Intelligence | `performance_checks.py` + `performance_observe.js` | **Implemented** |
| 05 Continuous Monitoring | `monitoring.py` + `monitoring_api.py` | **Implemented** (uptime + periodic + header drift + perf regression) |
| 06 Auto Defense | `defense.py` | **Recommendations only** (20+ templates; nothing is applied automatically) |
| 07 AI Security Assistant | `assistant.py` | **Implemented** (Ollama or Anthropic, with fixed answers as fallback) |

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

## Performance Intelligence (Engine 04) — Checks

| Check | Category | Input |
|---|---|---|
| Largest Contentful Paint (LCP) | web_vitals | PerformanceObserver |
| First Contentful Paint (FCP) | web_vitals | Paint Timing API |
| Cumulative Layout Shift (CLS) | web_vitals | Layout Instability API |
| Time to First Byte (TTFB) | timing | Navigation Timing |
| Total page load time | timing | Navigation Timing |
| Page weight (transfer size) | resources | Resource Timing |
| HTTP request count | resources | Resource Timing |
| Render-blocking resources | resources | Resource Timing |
| DOM element count and depth | dom | DOM traversal |
| Image dimensions | images | DOM inspection |
| Oversized images | images | naturalWidth vs clientWidth |
| Lazy loading adoption | images | loading attribute |

## Worker Isolation

The browser worker is a separate OS process with:
- Stripped environment (no API keys, no DB access).
- Chromium DNS pinned to target only.
- Request routing blocks all non-target origins.
- Service workers and downloads blocked.
- Process group isolation.

## Multi-Tenant Data Model

Strict tenant isolation through `org_id` on every query. Never cross-tenant joins.

## AI Security Intelligence (Engine 01)

Rule-based finding correlation and severity prioritization. 5 correlation chains detect combined attack vectors (e.g., cookie theft = insecure cookies + missing HSTS). Findings are re-ranked by severity × engine weight × correlation boost. Bilingual executive summary generated from scan stats.

| Correlation | Requires | Amplifies | Boost |
|---|---|---|---|
| XSS + no CSP | missing-csp | form-no-csrf | +1 |
| Cookie session theft | cookie-no-secure, cookie-no-httponly | missing-hsts | +1 |
| Secret + admin exposure | source-secret | sensitive-path-exposed | +2 |
| Mixed content risk | mixed-content | form-no-csrf | +1 |
| Perf masking security | lcp-slow, resource-large | — | 0 |

## Auto Defense (Engine 06)

20+ bilingual recommendation templates mapped to finding kinds. Each recommendation carries effort (quick/moderate/significant) and impact (high/medium/low). Sorted by severity then effort for actionable prioritization.

## AI Security Assistant (Engine 07)

`assistant_api.py` sends the question and a short, fenced summary of one scan to a language model and streams the answer. Without a model, `assistant.py` gives fixed answers and the page says so.

## AI providers

Two are supported, in `ai_provider.py`: **Ollama** (local, `gemma3:4b` by default) and **Anthropic** (paid, needs the owner's key, daily cap). OpenAI and Google are not supported. Admins choose the model in Settings. Engine 01 and Engine 06 use fixed rules, not a model, and Engine 06 changes nothing on a customer's site.

## Deployment

- **Docker:** Multi-stage build (Node.js build → Python runtime).
- **Reverse proxy:** Caddy with automatic HTTPS.
- **Volumes:** `/data` (SQLite + artifacts), `/backups` (daily rotation).
- **Healthcheck:** Built-in endpoint.
