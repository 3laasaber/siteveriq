#!/usr/bin/env bash
# Starts the service after checking its settings. Only the web app listens outside the container.
set -euo pipefail
export SITEVERIQ_CORS_ORIGINS="${SITEVERIQ_CORS_ORIGINS:-${SITEVERIQ_PUBLIC_URL:-}}"
export SITEVERIQ_COOKIE_SECURE="${SITEVERIQ_COOKIE_SECURE:-true}"
cd /app/backend
python -m siteveriq.preflight
python -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port 8000 --log-level warning &
# One backup a day, also on a computer that is switched off every night: whenever the newest one is older than a
# day, at the latest an hour after the start. A failure is logged and tried again an hour later.
( sleep "${IRONEYE_BACKUP_DELAY:-120}"
  while true; do
    if [ -z "$(find /backups -name 'ironeye-*.tar.gz' -mmin -1440 2>/dev/null)" ]; then
      python -m siteveriq.backup create /backups --keep "${IRONEYE_BACKUP_KEEP:-14}" || echo "BACKUP FAILED" >&2
    fi
    sleep 3600
  done ) &
cd /app/web
node node_modules/next/dist/bin/next start -H 0.0.0.0 -p 3000 &
# If any process exits, stop the container so it is restarted.
wait -n
exit 1
