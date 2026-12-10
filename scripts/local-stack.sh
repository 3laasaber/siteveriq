#!/usr/bin/env bash
# Run the whole product on this machine without Docker: synthetic demo shop, API (with its isolated browser worker)
# and the production web build, seeded with demo data through the real API. Local use only.
#
#   scripts/local-stack.sh start     # build web if needed, start everything, seed, print the URL and demo logins
#   scripts/local-stack.sh stop
#   scripts/local-stack.sh status
#
# Ports can be moved when they are taken: WEB_PORT (3000), API_PORT (8010), SHOP_PORT is fixed at 8100 because the
# fixture is the one allowed private target. Data lives in .local-stack/ (git-ignored); delete it to start over.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STATE="${ROOT}/.local-stack"
WEB_PORT="${WEB_PORT:-3000}"
API_PORT="${API_PORT:-8010}"
SHOP_PORT=8100
PY="${ROOT}/backend/.venv/bin/python"
# Some machines export PYTHONPATH for other toolchains (e.g. ROS); never let it leak into the backend.
unset PYTHONPATH

wait_for() {
  local url="$1" name="$2"
  for _ in $(seq 1 120); do
    if curl -fsS -o /dev/null "$url" 2>/dev/null; then return 0; fi
    sleep 0.5
  done
  echo "${name} did not become ready at ${url}" >&2
  return 1
}

start() {
  mkdir -p "${STATE}/data"
  for port in "${WEB_PORT}" "${API_PORT}" "${SHOP_PORT}"; do
    if ss -ltn 2>/dev/null | grep -q "127.0.0.1:${port} "; then
      echo "Port ${port} is already in use (try '$0 stop', or set WEB_PORT/API_PORT)." >&2
      exit 1
    fi
  done
  [ -x "$PY" ] || { echo "backend/.venv missing: run 'make setup' (Python 3.11+)." >&2; exit 1; }
  # The web build bakes the API address into its /api rewrite.
  if [ ! -f "${ROOT}/web/.next/BUILD_ID" ] || [ "$(cat "${STATE}/api-url" 2>/dev/null)" != "http://127.0.0.1:${API_PORT}" ] \
     || [ -n "${REBUILD:-}" ]; then
    (cd "${ROOT}/web" && SITEVERIQ_API_URL="http://127.0.0.1:${API_PORT}" npm run build >"${STATE}/web-build.log" 2>&1)
    echo "http://127.0.0.1:${API_PORT}" >"${STATE}/api-url"
  fi
  export SITEVERIQ_DATA_DIR="${STATE}/data"
  export SITEVERIQ_ALLOWED_PRIVATE_TARGETS="127.0.0.1:${SHOP_PORT}"
  export SITEVERIQ_MAIL_BACKEND=outbox SITEVERIQ_DEV_OUTBOX=true SITEVERIQ_AI_PROVIDER="${SITEVERIQ_AI_PROVIDER:-none}"
  export SITEVERIQ_PUBLIC_URL="http://localhost:${WEB_PORT}"
  export SITEVERIQ_CORS_ORIGINS="http://localhost:${WEB_PORT},http://127.0.0.1:${WEB_PORT}"
  export SITEVERIQ_SHOWCASE=true
  unset STRIPE_SECRET_KEY STRIPE_WEBHOOK_SECRET
  cd "${ROOT}/backend"
  setsid nohup "$PY" -m uvicorn demo_shop.app:create_app --factory --host 127.0.0.1 --port "${SHOP_PORT}" --log-level critical \
    >"${STATE}/shop.log" 2>&1 & echo $! >"${STATE}/shop.pid"
  setsid nohup "$PY" -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port "${API_PORT}" --log-level warning \
    >"${STATE}/api.log" 2>&1 & echo $! >"${STATE}/api.pid"
  wait_for "http://127.0.0.1:${API_PORT}/api/health" API
  "$PY" -m siteveriq.demo_seed --api "http://127.0.0.1:${API_PORT}" --shop "http://127.0.0.1:${SHOP_PORT}" \
    --data-dir "${STATE}/data" >"${STATE}/seed.log" 2>&1 || { cat "${STATE}/seed.log" >&2; exit 1; }
  cd "${ROOT}/web"
  setsid nohup node node_modules/next/dist/bin/next start -H 127.0.0.1 -p "${WEB_PORT}" >"${STATE}/web.log" 2>&1 & echo $! >"${STATE}/web.pid"
  wait_for "http://127.0.0.1:${WEB_PORT}/" Web
  echo "IronEye is running: http://localhost:${WEB_PORT}"
  cat "${STATE}/data/demo-credentials.txt" 2>/dev/null || true
}

stop() {
  for svc in web api shop; do
    if [ -f "${STATE}/${svc}.pid" ]; then
      # Each service runs in its own session (setsid): stop the whole group, children included.
      pid="$(cat "${STATE}/${svc}.pid")"
      kill -- "-${pid}" 2>/dev/null || kill "${pid}" 2>/dev/null || true
      for _ in $(seq 1 50); do kill -0 "${pid}" 2>/dev/null || break; sleep 0.1; done
      rm -f "${STATE}/${svc}.pid"
    fi
  done
  echo "stopped"
}

status() {
  for svc in web api shop; do
    if [ -f "${STATE}/${svc}.pid" ] && kill -0 "$(cat "${STATE}/${svc}.pid")" 2>/dev/null; then
      echo "${svc}: running (pid $(cat "${STATE}/${svc}.pid"))"
    else
      echo "${svc}: stopped"
    fi
  done
}

case "${1:-}" in
  start) start ;;
  stop) stop ;;
  status) status ;;
  *) echo "usage: $0 start|stop|status" >&2; exit 2 ;;
esac
