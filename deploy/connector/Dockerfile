# The IronEye connector: Python's standard library and one small package. No browser, no AI model, no shell access from outside, no open port.
#   docker build -f deploy/connector/Dockerfile -t ironeye-connector .
FROM python:3.13-alpine
RUN adduser -D -H -u 10001 ironeye && mkdir /data && chown ironeye /data && chmod 700 /data \
 && rm -rf /usr/local/lib/python3.13/site-packages/pip* /usr/local/lib/python3.13/ensurepip
COPY backend/siteveriq/connector /app/ironeye_connector
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 IRONEYE_STATE=/data IRONEYE_STAY=1
USER ironeye
VOLUME /data
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s --retries=3 CMD ["python", "-m", "ironeye_connector", "health"]
ENTRYPOINT ["python", "-m", "ironeye_connector"]
CMD ["run"]
