#!/usr/bin/env bash
# Starts the preview: synthetic demo shop, API (with its isolated browser worker), demo data, web app.
# Only the web app listens outside the container ($PORT, default 3000). See deploy/preview/README.md.
set -euo pipefail

PORT="${PORT:-3000}"
export SITEVERIQ_DATA_DIR="${SITEVERIQ_DATA_DIR:-/data}"
export SITEVERIQ_PUBLIC_URL="${SITEVERIQ_PUBLIC_URL:-http://localhost:${PORT}}"
# Browsers send the page's origin; the API accepts state-changing requests only from origins it serves.
export SITEVERIQ_CORS_ORIGINS="${SITEVERIQ_CORS_ORIGINS:-${SITEVERIQ_PUBLIC_URL}}"
case "${SITEVERIQ_PUBLIC_URL}" in https://*) export SITEVERIQ_COOKIE_SECURE="${SITEVERIQ_COOKIE_SECURE:-true}" ;; esac

# Preview-only settings: the demo shop is the one approved private target, mail stays in the demo inbox,
# and nothing can be paid for (sandbox only; a live Stripe key is refused by the API anyway).
export SITEVERIQ_ALLOWED_PRIVATE_TARGETS="127.0.0.1:8100"
export SITEVERIQ_MAIL_BACKEND="outbox"
export SITEVERIQ_DEV_OUTBOX="true"
export SITEVERIQ_AI_PROVIDER="${SITEVERIQ_AI_PROVIDER:-none}"
# The landing page's live demo shows the seeded synthetic run (read-only, behind the same gate).
export SITEVERIQ_SHOWCASE="${SITEVERIQ_SHOWCASE:-true}"
unset STRIPE_SECRET_KEY STRIPE_WEBHOOK_SECRET

# The demo inbox shows every message the preview "sends". Never run it reachable by others without the gate.
if [ -z "${SITEVERIQ_PREVIEW_PASSWORD:-}" ] && [ "${SITEVERIQ_PREVIEW_ALLOW_OPEN:-}" != "1" ]; then
  echo "Refusing to start: set SITEVERIQ_PREVIEW_PASSWORD (or SITEVERIQ_PREVIEW_ALLOW_OPEN=1 for a private machine)." >&2
  exit 64
fi

cd /app/backend
# The demo shop has seeded server errors on purpose; keep its logs quiet.
python -m uvicorn demo_shop.app:create_app --factory --host 127.0.0.1 --port 8100 --log-level critical &
python -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port 8000 --log-level warning &
python -m siteveriq.demo_seed --api http://127.0.0.1:8000 --shop http://127.0.0.1:8100 --data-dir "${SITEVERIQ_DATA_DIR}"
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
