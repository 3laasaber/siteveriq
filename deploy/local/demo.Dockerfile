# Demo mode: the main image plus the synthetic shop and the demo start script. Adds almost nothing to the disk.
# Build the main image first (docker compose build app).
FROM ironeye-app
USER root
COPY backend/demo_shop /app/backend/demo_shop
COPY deploy/preview/start.sh /app/start.sh
RUN sed -i 's/\r$//' /app/start.sh && chmod 0755 /app/start.sh
USER pwuser
