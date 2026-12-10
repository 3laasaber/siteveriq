# IronEye
*Every flaw, seen. Every finding, proven.* (formerly SiteVeriq; the repository name, the `siteveriq` package, `SITEVERIQ_*` settings and on-the-wire identifiers are unchanged for compatibility)

Understand. Test. Defend. Evolve.

Commercial SaaS for evidence-based website quality, adaptive functional QA, accessibility, performance, business logic and authorized defensive monitoring. Arabic/English with RTL. No claims of operational functionality until verified.

## Delivery
1. Real end-to-end local QA workflow on a synthetic fixture, with browser evidence and hard budget controls.
2. Authenticated multi-tenant workspace, design themes, reports and verified domain onboarding.
3. Cost quotations, limited trials, marketplace and payment sandbox.
4. Read-only defensive monitoring, shadow mode and explicitly approved reversible protection.
5. Staging validation and commercial readiness review.

See GitHub Issues for implementation tasks. Maintain PROJECT_STATUS.md with measured results, blockers and actual costs. All changes through reviewable PRs after initialization.

## Safety and integrity
External targets: passive diagnostics and consented, bounded non-destructive functional QA only. Intrusive security experiments only in isolated local intentionally vulnerable fixtures; no arbitrary exploitation or unauthorized load testing. Enforce network scope, SSRF defenses, tenant isolation, untrusted content handling and resource limits outside AI prompts. Never commit credentials or real customer data. No production deployment, paid purchase, real payment activation or customer defense changes without explicit owner approval. No fabricated metrics, findings or completed features.

## Themes
Light, dark, OLED, enterprise, accessible custom colors, per-user preferences, organization branding and white-label reports. Support RTL, keyboard access and reduced motion.

## Local setup (Milestone 1)
Requirements: Python 3.11+, Node 22, Chromium via Playwright.

```bash
make setup            # backend venv + Playwright Chromium, web deps
make dev-shop         # synthetic demo shop on http://127.0.0.1:8100 (local fixture only)
make dev-api          # API on http://127.0.0.1:8000 (allows only the fixture as a private target)
make dev-web          # UI on http://127.0.0.1:3000
make test             # unit + real-browser E2E + UI E2E (axe accessibility scans)
```

One command for the whole stack, with seeded synthetic demo data and the landing page's live demo:

```bash
scripts/local-stack.sh start    # web http://localhost:3000, API :8010, demo shop :8100; data in .local-stack/
scripts/local-stack.sh status   # REBUILD=1 forces a fresh web build; stop with: scripts/local-stack.sh stop
```

The demo sign-in is in `.local-stack/data/demo-credentials.txt`. Deployment (Vercel web + separate API/worker
container, prepared, not deployed): `docs/deployment.md`.

The AI planner is optional and off by default. To enable it set `SITEVERIQ_AI_PROVIDER=anthropic` and
`ANTHROPIC_API_KEY`; `/api/config` and the UI state exactly what is missing. Hard limits (steps, time,
AI spend, scope) are enforced by the server, never by a prompt. See `backend/.env.example` and
`docs/architecture.md`.
