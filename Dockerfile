FROM node:24-bookworm-slim AS frontend
WORKDIR /app/web
RUN corepack enable
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN pnpm build

FROM python:3.12-slim-bookworm
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 limitdesk \
    && mkdir -p /data \
    && chown limitdesk:limitdesk /data
COPY limitdesk ./limitdesk
COPY fixtures ./fixtures
COPY --from=frontend /app/web/out ./web/out
ENV LIMITDESK_DB=/data/runs.sqlite LIMITDESK_MODE=readonly LIMITDESK_SEED=1 PYTHONUNBUFFERED=1
USER limitdesk
EXPOSE 8080
CMD ["python", "-m", "uvicorn", "limitdesk.api:build", "--factory", "--host", "0.0.0.0", "--port", "8080", "--no-proxy-headers"]
