# IronEye API + isolated browser worker, for hosting separately from the web app (e.g. web on Vercel).
# Build from the repository root:  docker build -f deploy/api/Dockerfile -t ironeye-api .
# Every browser session runs in its own worker process with a scrubbed environment (no API keys, no secrets) and a
# throwaway HOME; see backend/siteveriq/worker_client.py. Needs a persistent volume at /data and ~1.5 GB of memory.
FROM mcr.microsoft.com/playwright/python:v1.63.0-noble
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright PATH=/opt/venv/bin:$PATH \
    SITEVERIQ_DATA_DIR=/data SITEVERIQ_AI_PROVIDER=none SITEVERIQ_SHOWCASE=false SITEVERIQ_DEV_OUTBOX=false
WORKDIR /app/backend
COPY backend/pyproject.toml ./
COPY backend/siteveriq ./siteveriq
COPY backend/demo_shop ./demo_shop
RUN python3 -m venv --without-pip /opt/venv && pip --python /opt/venv/bin/python install . && rm -rf build *.egg-info
RUN mkdir -p /data && chown pwuser /data
USER pwuser
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"
# Behind a TLS-terminating proxy, uvicorn trusts X-Forwarded-* only from the addresses in FORWARDED_ALLOW_IPS.
CMD ["sh", "-c", "exec python -m uvicorn siteveriq.api:app_factory --factory --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-127.0.0.1}\" --log-level warning"]
