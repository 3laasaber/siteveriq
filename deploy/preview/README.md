# SiteVeriq preview / staging

A single container that runs the whole product with **synthetic demo data**, so the owner (and reviewers) can try
every feature from a phone or a computer. It is a preview, not production:

| What | In the preview |
|---|---|
| Access | Every page, asset and API call sits behind a password gate (HTTP Basic). Pages are sent with `X-Robots-Tag: noindex`. The container **refuses to start** without `SITEVERIQ_PREVIEW_PASSWORD`. |
| Target sites | Only the built-in demo shop (`127.0.0.1:8100` inside the container) can be tested or monitored. Other private addresses are refused; public sites still need verified ownership, as in the real product. |
| Email | Nothing is sent. Confirmation, reset and invitation emails appear in the **Demo inbox** (`/inbox`), so their links can be opened on any device. |
| Payments | Sandbox only. Stripe keys are removed at start-up, and a live key is refused by the API anyway. No card is charged. |
| AI | Off by default (`SITEVERIQ_AI_PROVIDER=none`). Runs use the deterministic planner. No AI key is in the image. |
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
| `SITEVERIQ_AI_PROVIDER`, `ANTHROPIC_API_KEY_FILE` | `none` | Optional AI planner. Mount the key as a file (chmod 600); never bake it into the image. |

## Hosting

**Nothing is deployed publicly without the owner's approval.** The image needs about 1.5 GB of memory: Chromium
runs real browser sessions. Hosts that run a Docker image with a persistent volume and HTTPS fit. Free tiers
change often, so check the current limits before choosing one.

## Checks before sharing a link

```bash
curl -s -o /dev/null -w '%{http_code}\n' "$URL/"                         # 401 (gate)
curl -s -o /dev/null -w '%{http_code}\n' "$URL/api/health"               # 401 (gate covers the API)
curl -s -u "preview:$PREVIEW_PASSWORD" "$URL/api/health"                 # {"status":"ok",...,"demo_inbox":true}
```
