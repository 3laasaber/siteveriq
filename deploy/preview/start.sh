#!/usr/bin/env bash
# Starts the preview: synthetic demo shop, API (with its isolated browser worker), demo data, web app.
# Only the web app listens outside the container ($PORT, default 3000). See deploy/preview/README.md.
set -euo pipefail

# Drop live credentials before anything else, by re-running this script without them: `unset` alone would leave
# them in this process's original environment (/proc/1/environ when the script is the container's first process).
SECRETS=(ANTHROPIC_API_KEY ANTHROPIC_API_KEY_FILE STRIPE_SECRET_KEY STRIPE_WEBHOOK_SECRET SITEVERIQ_SMTP_PASSWORD)
for v in "${SECRETS[@]}"; do
  if [ -n "${!v+x}" ]; then exec env $(printf -- '-u %s ' "${SECRETS[@]}") bash "$0" "$@"; fi
done

PORT="${PORT:-3000}"
export SITEVERIQ_DATA_DIR="${SITEVERIQ_DATA_DIR:-/data}"
export SITEVERIQ_PUBLIC_URL="${SITEVERIQ_PUBLIC_URL:-http://localhost:${PORT}}"
# Browsers send the page's origin; the API accepts state-changing requests only from origins it serves.
export SITEVERIQ_CORS_ORIGINS="${SITEVERIQ_CORS_ORIGINS:-${SITEVERIQ_PUBLIC_URL}}"
case "${SITEVERIQ_PUBLIC_URL}" in https://*) export SITEVERIQ_COOKIE_SECURE="${SITEVERIQ_COOKIE_SECURE:-true}" ;; esac

# Preview-only settings: the demo shop is the one approved private target, mail stays in the demo inbox,
# and nothing can be paid for (sandbox only; a live Stripe key is refused by the API anyway).
export SITEVERIQ_ALLOWED_PRIVATE_TARGETS="127.0.0.1:8100"
# Fixture-only: no run, monitor or domain check contacts anything but the demo shop; DNS lookups are off.
export SITEVERIQ_FIXTURE_ONLY="true"
# The landing page's live demo: the seeded synthetic run, read-only, behind the same password gate.
export SITEVERIQ_SHOWCASE="true"
export SITEVERIQ_MAIL_BACKEND="outbox"
export SITEVERIQ_DEV_OUTBOX="true"
# The demo inbox shows only mail for the demo accounts' domain.
export SITEVERIQ_DEV_OUTBOX_DOMAINS="demo.siteveriq.app"
# No live credentials of any kind: no AI key (runs use the deterministic planner), no Stripe keys.
export SITEVERIQ_AI_PROVIDER="none"
unset ANTHROPIC_API_KEY ANTHROPIC_API_KEY_FILE STRIPE_SECRET_KEY STRIPE_WEBHOOK_SECRET SITEVERIQ_SMTP_PASSWORD

# The demo inbox shows every message the preview "sends". Never run it reachable by others without the gate.
if [ -z "${SITEVERIQ_PREVIEW_PASSWORD:-}" ] && [ "${SITEVERIQ_PREVIEW_ALLOW_OPEN:-}" != "1" ]; then
  echo "Refusing to start: set SITEVERIQ_PREVIEW_PASSWORD (or SITEVERIQ_PREVIEW_ALLOW_OPEN=1 for a private machine)." >&2
  exit 64
fi

cd /app/backend
# The demo shop has seeded server errors on purpose; keep its logs quiet.
python -m uvicorn demo_shop.app:create_app --factory --host 127.0.0.1 --port 8100 --log-level critical &
# Seeding creates the demo accounts through the real sign-up API. It runs against a temporary API on a
# loopback port while the web app (the only thing reachable from outside) is not started yet; that API is then
# stopped and the served API starts with sign-up closed.
SITEVERIQ_ALLOW_SIGNUP=true SITEVERIQ_MONITOR_SCHEDULER=false \
  python -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port 8001 --log-level warning &
SEED_API=$!
python -m siteveriq.demo_seed --api http://127.0.0.1:8001 --shop http://127.0.0.1:8100 --data-dir "${SITEVERIQ_DATA_DIR}"
kill "${SEED_API}"
wait "${SEED_API}" 2>/dev/null || true

export SITEVERIQ_ALLOW_SIGNUP="false"
python -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port 8000 --log-level warning &
python - <<'PY'
import json, time, urllib.request
for _ in range(120):
    try:
        h = json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=2))
        break
    except OSError:
        time.sleep(0.5)
else:
    raise SystemExit("API did not become healthy")
assert h["fixture_only"] and not h["signup"] and not h["ai"] and h["showcase"], h
print("API healthy:", h)
PY
if [ -f "${SITEVERIQ_DATA_DIR}/demo-credentials.txt" ]; then
  echo "Demo accounts (password generated on first start; also in ${SITEVERIQ_DATA_DIR}/demo-credentials.txt):"
  cat "${SITEVERIQ_DATA_DIR}/demo-credentials.txt"
fi

cd /app/web
node node_modules/next/dist/bin/next start -H 0.0.0.0 -p "${PORT}" &
echo "IronEye preview on port ${PORT} (public URL: ${SITEVERIQ_PUBLIC_URL})"
# If any process exits, stop the container so the platform restarts it.
wait -n
exit 1
