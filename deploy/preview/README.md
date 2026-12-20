# SiteVeriq preview / staging

A single container that runs the whole product with **synthetic demo data**, so the owner (and reviewers) can try
every feature from a phone or a computer. It is a preview, not production:

| What | In the preview |
|---|---|
| Access | Every page, asset and API call sits behind a password gate (HTTP Basic). Pages are sent with `X-Robots-Tag: noindex`. The container **refuses to start** without `SITEVERIQ_PREVIEW_PASSWORD`. |
| Target sites | **Fixture-only** (`SITEVERIQ_FIXTURE_ONLY=true`). Only the built-in demo shop (`127.0.0.1:8100` inside the container) can be tested, monitored or verified. Every other site is refused before any DNS lookup or connection, and DNS verification is off, so nothing leaves the container. |
| Sign-up | **Closed.** Demo accounts are created on first start by a temporary API on a loopback port, before the web app starts. The API that is served starts with `SITEVERIQ_ALLOW_SIGNUP=false`. New people join through invitations from the demo owner. |
| Email | Nothing is sent, and SMTP settings are removed at start-up. Confirmation, reset and invitation emails appear in the **Demo inbox** (`/inbox`), so their links can be opened on any device. The inbox shows only mail for `@demo.siteveriq.app` addresses (`SITEVERIQ_DEV_OUTBOX_DOMAINS`). |
| Payments | Sandbox only. Stripe keys are removed at start-up, and a live key is refused by the API anyway. No card is charged. |
| AI | Off (`SITEVERIQ_AI_PROVIDER=none`, and any AI key variable is removed at start-up). Runs use the deterministic planner. No AI key is in the image. Turning AI on in a preview is a separate owner decision, because it spends money. |
| Data | SQLite and run evidence in the `/data` volume. Demo accounts get a random password on first start (in `/data/demo-credentials.txt`, mode 0600, and in the start-up log). |

## Demo data (created through the real API on first start)

* Organization **Demo Store Co** with a custom brand colour, and three accounts with confirmed emails:
  `owner@demo.siteveriq.app`, `admin@demo.siteveriq.app` (admin) and `member@demo.siteveriq.app` (member).
* The demo shop domain verified over HTTP, plus `shop.example.com` left pending (shows the DNS/HTTP instructions).
* One real heuristic run against the demo shop, with real evidence (step screenshots with recorded hashes, findings, network and console events).
* A sandbox purchase of 25 extra runs, which can be refunded in Billing.
* A passive monitor on the demo shop, with the CSP recommendation approved and annotated.

Seeding is idempotent (`/data/demo-seeded.json`); delete the volume to start over.

## Run it

```bash
docker build -f deploy/preview/Dockerfile -t siteveriq-preview .
docker run -d --name siteveriq-preview -p 3000:3000 -v siteveriq-preview:/data \
  -e SITEVERIQ_PREVIEW_PASSWORD='choose-a-long-password' \
  -e SITEVERIQ_PUBLIC_URL='http://localhost:3000' \
  siteveriq-preview
docker logs -f siteveriq-preview   # demo account password is printed once seeding finishes
```

Open the public URL, enter any user name and the preview password at the browser prompt, then sign in with a demo
account.

### From an iPhone on the same Wi-Fi (nothing exposed to the internet)

Use the computer's LAN address as the public URL, so cookies, CSRF origin checks and emailed links all match:

```bash
-e SITEVERIQ_PUBLIC_URL='http://192.168.1.20:3000'
```

Safari will ask for the preview password, then sign in as usual. Add more allowed origins with
`SITEVERIQ_CORS_ORIGINS` (comma-separated) if the site is opened under several addresses.

### Settings

| Variable | Default | Purpose |
|---|---|---|
| `SITEVERIQ_PREVIEW_PASSWORD` | *(required)* | Password for the gate. `SITEVERIQ_PREVIEW_ALLOW_OPEN=1` skips it, for a private machine only. |
| `SITEVERIQ_PUBLIC_URL` | `http://localhost:$PORT` | The address people open. Used in emailed links and as the allowed origin. `https://` turns on secure cookies. |
| `SITEVERIQ_CORS_ORIGINS` | the public URL | Extra origins allowed to make changes. |
| `SITEVERIQ_DEMO_PASSWORD` | random | Fixed password for the demo accounts, instead of a generated one. |
| `PORT` | `3000` | Port the web app listens on (the only port served outside the container). |

## Hosting

**Nothing is deployed publicly without the owner's approval.** The image needs about 1.5 GB of memory: Chromium
runs real browser sessions. Hosts that run a Docker image with a persistent volume and HTTPS fit. Free tiers
change often, so check the current limits before choosing one.

Fixed by `start.sh`, not settable: fixture-only mode, closed sign-up, the outbox mailer, no AI provider and no
Stripe or SMTP credentials.

## Start-up and health checks

`start.sh` starts the demo shop, seeds once (idempotent), starts the API, and refuses to go on unless
`/api/health` reports `fixture_only: true`, `signup: false`, `ai: false` and `showcase: true`. Only then does the web app start. If
any process exits, the container exits, so the platform restarts it. The Docker `HEALTHCHECK` polls the same
endpoint every 30 s.

## Checks before sharing a link

```bash
curl -s -o /dev/null -w '%{http_code}\n' "$URL/"                         # 401 (gate)
curl -s -o /dev/null -w '%{http_code}\n' "$URL/api/health"               # 401 (gate covers the API)
curl -s -u "preview:$PREVIEW_PASSWORD" "$URL/api/health"
#   {"status":"ok",...,"demo_inbox":true,"fixture_only":true,"signup":false,"ai":false,"showcase":true}
curl -s -u "preview:$PREVIEW_PASSWORD" -X POST "$URL/api/auth/register" \
  -H 'content-type: application/json' -H "Origin: $URL" \
  -d '{"email":"x@y.test","password":"a-long-password-1","display_name":"x","org_name":"x"}'   # 403 sign-up closed
```
