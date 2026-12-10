.PHONY: setup test test-unit test-browser test-web dev-api dev-shop dev-web local-stack

setup:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -e ".[dev]" && .venv/bin/python -m playwright install chromium
	cd web && npm ci && npx playwright install chromium

test: test-unit test-browser test-web

test-unit:
	cd backend && .venv/bin/python -m pytest -q -m "not browser"

test-browser:
	cd backend && .venv/bin/python -m pytest -q -m browser

test-web:
	cd web && npm run typecheck && npm run build && npx playwright test

dev-shop:
	cd backend && .venv/bin/uvicorn demo_shop.app:app --host 127.0.0.1 --port 8100

dev-api:
	cd backend && SITEVERIQ_ALLOWED_PRIVATE_TARGETS=127.0.0.1:8100 .venv/bin/uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port 8000

dev-web:
	cd web && npm run dev

local-stack:
	scripts/local-stack.sh start
