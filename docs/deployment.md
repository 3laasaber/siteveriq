# Deploying IronEye (prepared, not deployed)

Nothing in this repository deploys anything automatically. Every step below needs the owner's explicit approval
before it runs: no public deployment, no paid resource, no live payments and no AI spend has been set up.

## Topology

```
browser ──HTTPS──▶ Vercel (web/, Next.js)  ──rewrite /api/*──▶  API container (deploy/api/Dockerfile)
                                                                   ├─ FastAPI app + SQLite on a /data volume
                                                                   └─ isolated browser-worker subprocesses (Playwright)
```

- **Web (Vercel).** `web/vercel.json` pins `npm ci` and `npm run build`. The browser talks only to the web
  origin; `next.config.ts` rewrites `/api/*` to the API. The session cookie (`sv_session`, httpOnly) is therefore
  first-party on the web origin, and the API needs no public CORS.
- **API + browser worker (one container).** `deploy/api/Dockerfile` uses the pinned Playwright Python image. Each
  browser session runs in its own worker process with a scrubbed environment (no API keys or secrets) and a
  throwaway HOME (`backend/siteveriq/worker_client.py`). The worker is not a separate network service. It needs a
  persistent volume at `/data` and about 1.5 GB of memory. Any container host works (Fly.io, Railway, Render,
  Cloud Run with a volume, a VM).
- **Verified locally (2026-12-09).** The `ironeye-api:local` image ran on 127.0.0.1:8020, with a separate
  `next build` pointing `SITEVERIQ_API_URL` at it on :3100. Checked: signed-out `/` → `/welcome`, sign-up through
  the rewrite, an httpOnly session cookie on the web origin, no console errors, and no `ANTHROPIC*`/`STRIPE*`
  variables in the container.

## Environment matrix

| Variable | Where | Value |
|---|---|---|
| `SITEVERIQ_API_URL` | Vercel, **build time** | `https://<api-host>` (the rewrite target is baked into the build) |
| `SITEVERIQ_PREVIEW_PASSWORD` | Vercel (optional) | Basic-auth gate for a private preview (`web/proxy.ts`) |
| `SITEVERIQ_PUBLIC_URL` | API | The Vercel URL (used in emailed links) |
| `SITEVERIQ_COOKIE_SECURE` | API | `true` |
| `SITEVERIQ_ALLOW_SIGNUP` | API | `false` once the owner accounts exist |
| `SITEVERIQ_REQUIRE_DOMAIN_VERIFICATION` | API | `true` (never disable in production) |
| `SITEVERIQ_ALLOWED_PRIVATE_TARGETS` | API | empty (local fixtures only) |
| `SITEVERIQ_SHOWCASE` | API | `false`, unless a seeded synthetic demo is deliberately published |
| `SITEVERIQ_DEV_OUTBOX` | API | `false` |
| `SITEVERIQ_MAIL_BACKEND` + `SITEVERIQ_SMTP_*` | API, secret store | a real SMTP relay |
| `STRIPE_*` | API, secret store | test mode only (live keys are refused by the code); leave empty until approved |
| `FORWARDED_ALLOW_IPS` | API | the proxy's addresses, so client IPs come from `X-Forwarded-For` |

The identifiers below are kept on purpose for data and API compatibility:

- `SITEVERIQ_*` variables and the `siteveriq` Python package
- the cookie `sv_session` and the storage keys `sv-prefs-*`
- the DNS record `_siteveriq.<domain>` and the file `/.well-known/siteveriq-verify.txt`
- the `SiteVeriq-Signature` webhook header and the `siteveriq.report.v1` report schema

## Anthropic API (secure, zero spend by default)

- The default is `SITEVERIQ_AI_PROVIDER=none`, the free deterministic planner. Nothing calls Anthropic.
- To enable it later, mount the key as a secret file and point `ANTHROPIC_API_KEY_FILE` at it, for example
  `/run/secrets/anthropic_api_key` (mode 0600). Never use a build arg, an image layer, a `.env` in git or a Vercel
  variable: the web tier never needs the key.
- The key is never passed to browser workers (scrubbed environment) and is never returned by any endpoint.
  `/api/ai/status` reports only whether a key is configured.
- Spend is capped per run by `SITEVERIQ_MAX_AI_COST_CAP_USD` (default 1.0), together with step and time caps and
  the per-organization budgets. The "check connection" action in Settings is free: it does not send a model request.
- Also set a monthly spend limit in the Anthropic Console before enabling the provider.

## Known limitations

- **Per-IP login throttle behind the rewrite.** Vercel forwards from its own egress IPs, so the per-IP throttle
  groups visitors by Vercel address. The per-email throttle is unaffected. Fix before launch: trust Vercel's
  `X-Forwarded-For` via `FORWARDED_ALLOW_IPS`, or put the API on its own domain with a shared cookie domain.
- **SQLite on one volume.** That means a single API instance. Move to Postgres before horizontal scaling.
- **Browser workers share the API container's CPU and memory.** `SITEVERIQ_MAX_CONCURRENT_RUNS` bounds them.

## Approval checklist (owner)

- [ ] Choose and approve the API host (cost), and create the volume.
- [ ] Create the Vercel project (cost/plan) and set `SITEVERIQ_API_URL`.
- [ ] Set up the SMTP relay and add its secrets.
- [ ] Decide on `SITEVERIQ_SHOWCASE` for the public landing (off by default).
- [ ] Anthropic: set a Console spend limit, then mount the key file and set `SITEVERIQ_AI_PROVIDER=anthropic`.
- [ ] Stripe: stay in test mode; live billing is a separate decision.
