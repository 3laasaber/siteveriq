# IronEye — Development Roadmap

> Ticked items mean code exists. They do not mean it was tested on real websites. OpenAI and Google are not supported, and "Auto Defense" only recommends. Current state: [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Now: website analyzer with one integrated report

- [x] 16 areas, each with state, coverage, score, reasons and evidence ([docs/report.md](docs/report.md))
- [x] Missing evidence never passes; the overall score is withheld when too little was checked
- [x] Before and after: repaired only when the same check ran again
- [x] Search engines and texts next to function, speed, accessibility and security
- [x] Totals for API, database, servers, visitors and competitors, typed in by the owner
- [ ] A small program on the customer's server that reads health by itself (branch `claude/m11-connector`)
- [ ] Firefox and Safari's engine in scans
- [ ] Repairs in the customer's own source through GitHub
- [ ] Setup wizard for the site, the connection and the permissions

## Phase 1: Security Assessment Engine ✅ (Current)

**Goal:** Turn IronEye from a functional testing tool into a security-aware platform.

- [x] Security header analysis (HSTS, CSP, XCTO, XFO, Referrer-Policy, Permissions-Policy)
- [x] HSTS/CSP quality checks
- [x] Server/technology disclosure detection
- [x] Cookie security analysis (Secure, HttpOnly, SameSite)
- [x] TLS certificate analysis (expiry, protocol, verification)
- [x] Mixed content detection
- [x] Sensitive file exposure checking
- [x] Page source secret scanning
- [x] Form security analysis (HTTPS, CSRF, autocomplete)
- [x] Security scoring methodology
- [x] Bilingual security findings (EN/AR)
- [x] Integration into scan orchestrator
- [x] Browser-side security data collection (security_observe.js)
- [x] 35 security-specific tests
- [x] Project audit and architecture documentation

## Phase 2: Sensitive Path Probing & TLS Integration ✅

**Goal:** Check for exposed configuration files and integrate TLS checks.

- [x] HTTP HEAD probe for SENSITIVE_PATHS list during scan (once per origin)
- [x] TLS certificate analysis integrated into scan flow (once per hostname)
- [x] Integration with finding system via analyze_exposed_paths
- [x] Admin panel discovery (/admin, /wp-admin, /phpmyadmin + 11 more paths)
- [x] Robots.txt analysis (sensitive path disclosure, sitemap extraction)
- [x] Sitemap analysis (sensitive URL detection, page enumeration)

## Phase 3: Performance Intelligence (Engine 04) ✅

**Goal:** Core Web Vitals and performance analysis.

- [x] Collect performance metrics via Performance Observer API
- [x] Core Web Vitals: LCP, FCP, CLS
- [x] TTFB and total page load time analysis
- [x] Resource size and count analysis
- [x] Render-blocking resource detection
- [x] DOM size and depth analysis
- [x] Image optimization checks (dimensions, oversized, lazy loading)
- [x] Performance scoring methodology
- [x] Bilingual performance findings (EN/AR)
- [x] 29 performance-specific tests

## Phase 4: AI Security Intelligence (Engine 01) ✅

**Goal:** AI-assisted analysis that correlates findings and prioritizes by business impact.

- [x] Finding correlation engine (5 chain rules: XSS+CSP, cookie theft, secret exposure, mixed content, perf+security)
- [x] Severity prioritization by business impact (security > functional > performance at same severity)
- [x] Bilingual executive summary generation (EN/AR)
- [x] Correlation-based severity boosting
- [x] 7 intelligence-specific tests
- [ ] AI-enhanced natural language explanations (needs AI provider)
- [ ] Provider-agnostic (Anthropic, OpenAI, Google) — infrastructure ready

## Phase 5: Enhanced Monitoring (Engine 05) ✅

**Goal:** Real background monitoring infrastructure.

- [x] SSL certificate expiry monitoring (tls_expiry + tls_error alerts)
- [x] Security header change detection (header_drift alert with baseline comparison)
- [x] Performance regression alerts (perf_regression with exponential moving average)
- [x] Security header baseline recording on first check
- [x] Response time baseline with EMA tracking
- [x] Email notifications for header drift and performance regression
- [x] 11 enhanced monitoring tests
- [x] Incident timeline API endpoint (chronological event aggregation)
- [x] Incident timeline UI (collapsible section on monitor detail page)
- [x] Dependency vulnerability tracking (via OSV.dev public CVE database)
  - vuln_tracker.py: tech extraction from Server/X-Powered-By, OSV.dev API
  - API: /api/runs/{id}/vulnerabilities
  - Frontend: collapsible vuln section on run detail page
  - 12 unit tests

## Phase 6: AI Security Assistant (Engine 07) ✅

**Goal:** The owl as an intelligent assistant answering security questions.

- [x] Chat interface in the app (floating owl chatbot on run detail page)
- [x] Context-aware answers using real assessment data
- [x] Template-based explanations for known finding kinds (HSTS, CSP, cookies, LCP)
- [x] Scan summary generation
- [x] Bilingual (EN/AR) chat responses
- [x] 8 assistant-specific tests
- [x] Standalone chatbot API (/api/assistant/chat) with multi-turn conversation support
- [x] Expanded security knowledge base (11 concepts, 30+ aliases)
- [x] Priority/fix-first recommendations and security rating assessment
- [x] Chatbot UI page (/assistant) with scan context selector
- [x] 17 chatbot API tests
- [x] AI-enhanced free-form Q&A (provider-agnostic: Anthropic/OpenAI/Google)
  - ai_provider.py: env-var config, graceful fallback, 200-word security owl persona
  - Integrated as fallback in assistant.py answer_question() and answer_general()
  - 8 unit tests
- [x] Historical comparison in chatbot ("what changed since last scan?")
  - answer_comparison() generates bilingual summaries from comparison data
  - Chatbot detects "what changed" intent and auto-compares with previous run
  - 3 unit tests

## Dashboard & Navigation

- [x] Dashboard stats API (/api/dashboard) — run counts, severity/engine breakdowns, recent runs
- [x] Dashboard overview page (/dashboard) with stat cards, severity bar, recent runs table
- [x] Navigation links for Assistant and Dashboard in Shell sidebar

## Frontend: Engine Display & UI ✅

**Goal:** Display security and performance findings distinctly in the UI.

- [x] Engine filter tabs (All / Functional / Security / Performance) on run detail page
- [x] Per-engine score breakdown cards
- [x] Engine badge + category badge on each finding card
- [x] Engine-specific i18n strings (EN/AR) for all categories
- [x] Defense recommendations panel
- [x] Owl Security Assistant chat widget (floating FAB)

## Phase 7: Professional Reports ✅

**Goal:** Exportable, professional assessment reports.

- [x] HTML report generation (printable to PDF via browser)
- [x] Executive summary with per-engine scores
- [x] Separate scores: security, performance, functional
- [x] Severity distribution breakdown
- [x] Defense recommendations in report
- [x] Threat correlations section
- [x] Bilingual report (EN/AR with RTL)
- [x] HTML escaping for XSS prevention in reports
- [x] 9 report-specific tests
- [x] Evidence screenshots embedded in professional reports
- [x] Historical comparison (compare two runs of the same target)
- [x] Comparison API endpoint + frontend UI with badges
- [x] Run history panel (previous scans for the same target)

## Phase 8: Auto Defense (Engine 06) ✅

**Goal:** Opt-in defensive automation and recommendations.

- [x] Security header configuration recommendations (20+ recommendation templates)
- [x] Bilingual recommendation text (EN/AR)
- [x] Priority sorting by severity + effort
- [x] Effort/impact classification (quick/moderate/significant)
- [x] Defense panel on run detail page
- [x] 7 defense-specific tests
- [ ] Rate-limiting recommendations
- [ ] Dependency update recommendations

## Blocked / Needs Owner Decision

- Server and domain for production deployment
- SMTP configuration for email
- Legal page review by a lawyer
- Price approval
- Live payment decision (Stripe live keys)
- Linux CI run
- Name/trademark search
