# IronEye — Development Roadmap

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
- [ ] Admin panel discovery (/admin, /wp-admin, /phpmyadmin, etc.)
- [ ] Robots.txt and sitemap analysis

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

## Phase 4: AI Security Intelligence (Engine 01)

**Goal:** AI-assisted analysis that correlates findings and prioritizes by business impact.

- [ ] Finding correlation engine
- [ ] Severity prioritization by business impact
- [ ] Natural language explanations of security risks
- [ ] Remediation plan generation
- [ ] Provider-agnostic (Anthropic, OpenAI, Google)
- [ ] Confidence levels and uncertainty communication

## Phase 5: Enhanced Monitoring (Engine 05)

**Goal:** Real background monitoring infrastructure.

- [ ] SSL certificate expiry monitoring
- [ ] Security header change detection
- [ ] Performance regression alerts
- [ ] Dependency vulnerability tracking (via public CVE databases)
- [ ] Incident timeline view

## Phase 6: AI Security Assistant (Engine 07)

**Goal:** The owl as an intelligent assistant answering security questions.

- [ ] Chat interface in the app
- [ ] Context-aware answers using real assessment data
- [ ] "What should I fix first?" prioritization
- [ ] Historical comparison ("what changed since last scan?")
- [ ] Uncertainty and confidence communication

## Phase 7: Professional Reports

**Goal:** Exportable, professional assessment reports.

- [ ] PDF report generation
- [ ] Executive summary
- [ ] Separate scores: security, performance, functionality, accessibility
- [ ] Evidence screenshots
- [ ] Historical comparison
- [ ] Verified vs suspected findings

## Phase 8: Auto Defense (Engine 06)

**Goal:** Opt-in defensive automation and recommendations.

- [ ] Security header configuration recommendations
- [ ] Rate-limiting recommendations
- [ ] Dependency update recommendations
- [ ] Read-only monitoring first, recommendations second
- [ ] Any modification requires explicit authorization

## Blocked / Needs Owner Decision

- Server and domain for production deployment
- SMTP configuration for email
- Legal page review by a lawyer
- Price approval
- Live payment decision (Stripe live keys)
- Linux CI run
- Name/trademark search
