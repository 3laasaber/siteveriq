# SiteVeriq preview image: the API, the browser worker, the web app and the synthetic demo shop in one container,
# seeded with demo data on first start. For previews only: see deploy/preview/README.md.
# Build from the repository root:  docker build -f deploy/preview/Dockerfile -t siteveriq-preview .

FROM node:22-bookworm-slim AS web
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
# The API is reached through the Next.js /api rewrite, fixed at build time to the in-container address.
ENV SITEVERIQ_API_URL=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1
RUN npm run build && npm prune --omit=dev

# Playwright's official image for the pinned version (Ubuntu 24.04): Chromium and its system libraries included,
# so no browser download or apt step is needed.
FROM mcr.microsoft.com/playwright/python:v1.63.0-noble
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 NEXT_TELEMETRY_DISABLED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright PATH=/opt/venv/bin:$PATH
COPY --from=web /usr/local/bin/node /usr/local/bin/node
WORKDIR /app/backend
COPY backend/pyproject.toml ./
COPY backend/siteveriq ./siteveriq
COPY backend/demo_shop ./demo_shop
RUN python3 -m venv --without-pip /opt/venv && pip --python /opt/venv/bin/python install . && rm -rf build *.egg-info
COPY --from=web /app/web/.next /app/web/.next
COPY --from=web /app/web/node_modules /app/web/node_modules
COPY --from=web /app/web/package.json /app/web/next.config.ts /app/web/
# Static files, including the landing page's committed demo snapshot and its screenshots (web/public/demo).
COPY --from=web /app/web/public /app/web/public
COPY deploy/preview/start.sh /app/start.sh
RUN mkdir -p /data && chown pwuser /data && chmod 0755 /app/start.sh
USER pwuser
VOLUME ["/data"]
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s CMD node -e "fetch('http://127.0.0.1:8000/api/health').then(r=>process.exit(r.ok?0:1),()=>process.exit(1))"
CMD ["/app/start.sh"]
