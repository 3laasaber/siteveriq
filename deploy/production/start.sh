#!/usr/bin/env bash
# Starts the service after checking its settings. Only the web app listens outside the container.
set -euo pipefail
export SITEVERIQ_CORS_ORIGINS="${SITEVERIQ_CORS_ORIGINS:-${SITEVERIQ_PUBLIC_URL:-}}"
export SITEVERIQ_COOKIE_SECURE="${SITEVERIQ_COOKIE_SECURE:-true}"
cd /app/backend
python -m siteveriq.preflight
python -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port 8000 --log-level warning &
# One backup a day; a failure is logged and tried again the next day without stopping the service.
( while sleep 86400; do python -m siteveriq.backup create /backups || echo "BACKUP FAILED" >&2; done ) &
cd /app/web
node node_modules/next/dist/bin/next start -H 0.0.0.0 -p 3000 &
# If any process exits, stop the container so it is restarted.
wait -n
exit 1
