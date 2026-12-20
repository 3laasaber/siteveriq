# Production image: the API with its isolated browser worker, and the web app. No demo shop, no demo accounts.
# Build from the repository root (normally through compose.yaml, which passes the build arguments).

FROM node:22-bookworm-slim AS web
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm config set fetch-retries 5 && npm config set fetch-retry-mintimeout 20000 && npm config set fetch-retry-maxtimeout 120000 && npm ci --no-audit --no-fund --maxsockets 5
COPY web/ ./
# Shown on the legal pages; fixed at build time.
ARG NEXT_PUBLIC_LEGAL_NAME="" NEXT_PUBLIC_SUPPORT_EMAIL="" NEXT_PUBLIC_LEGAL_APPROVED=""
ENV SITEVERIQ_API_URL=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1 \
    NEXT_PUBLIC_LEGAL_NAME=$NEXT_PUBLIC_LEGAL_NAME NEXT_PUBLIC_SUPPORT_EMAIL=$NEXT_PUBLIC_SUPPORT_EMAIL \
    NEXT_PUBLIC_LEGAL_APPROVED=$NEXT_PUBLIC_LEGAL_APPROVED
RUN npm run build && npm prune --omit=dev

FROM mcr.microsoft.com/playwright/python:v1.63.0-noble
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 NEXT_TELEMETRY_DISABLED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright PATH=/opt/venv/bin:$PATH SITEVERIQ_DATA_DIR=/data
COPY --from=web /usr/local/bin/node /usr/local/bin/node
WORKDIR /app/backend
COPY backend/pyproject.toml ./
# Libraries first: they are downloaded again only when pyproject.toml changes, not on every code change.
RUN python3 -m venv --without-pip /opt/venv && python3 -c "import tomllib; p = tomllib.load(open('pyproject.toml', 'rb')); print('\\n'.join(p['project']['dependencies'] + p['build-system']['requires']))" > /tmp/requirements.txt \
    && pip --python /opt/venv/bin/python install --retries 10 --timeout 60 -r /tmp/requirements.txt && rm /tmp/requirements.txt
COPY backend/siteveriq ./siteveriq
# pyproject lists the demo shop as a package; it is needed to install and then removed.
COPY backend/demo_shop ./demo_shop
RUN pip --python /opt/venv/bin/python install --no-deps --no-build-isolation . \
    && rm -rf build *.egg-info demo_shop /opt/venv/lib/python3*/site-packages/demo_shop
COPY --from=web /app/web/.next /app/web/.next
COPY --from=web /app/web/public /app/web/public
COPY --from=web /app/web/node_modules /app/web/node_modules
COPY --from=web /app/web/package.json /app/web/next.config.ts /app/web/
COPY deploy/production/start.sh /app/start.sh
RUN sed -i 's/\r$//' /app/start.sh && mkdir -p /data /backups && chown pwuser /data /backups && chmod 0755 /app/start.sh
USER pwuser
VOLUME ["/data", "/backups"]
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD node -e "fetch('http://127.0.0.1:3000/api/health').then(r=>process.exit(r.ok?0:1),()=>process.exit(1))"
CMD ["/app/start.sh"]

