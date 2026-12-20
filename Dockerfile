# syntax=docker/dockerfile:1.7
# Backlink Intelligence Agent - engine + admin API + Docker Agent CLI (multi-stage, non-root).

ARG PYTHON_VERSION=3.12
ARG NODE_VERSION=24

# ---- Docker Agent CLI (pinned release binary; https://docs.docker.com/ai/docker-agent/getting-started/installation/)
FROM alpine:3.21 AS docker-agent
ARG DOCKER_AGENT_VERSION=v1.157.2
ARG TARGETARCH
RUN apk add --no-cache curl \
 && curl -fsSL -o /docker-agent \
    "https://github.com/docker/docker-agent/releases/download/${DOCKER_AGENT_VERSION}/docker-agent-linux-${TARGETARCH:-amd64}" \
 && chmod +x /docker-agent

# ---- Python engine
FROM python:${PYTHON_VERSION}-slim AS engine
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 BIS_ROOT=/app TELEMETRY_ENABLED=false
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY backend ./backend
RUN pip install --no-cache-dir . && useradd --create-home --uid 10001 bis
COPY config ./config
COPY agents ./agents
COPY scripts ./scripts
COPY --from=docker-agent /docker-agent /usr/local/bin/docker-agent
RUN mkdir -p data reports && chown -R bis:bis /app
USER bis
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8787/api/health')" || exit 1
ENTRYPOINT ["bis"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8787"]

# ---- Dashboard (static export served by nginx)
FROM node:${NODE_VERSION}-alpine AS dashboard-build
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
COPY data/public /src/data/public
COPY reports /src/reports
RUN npm run build

FROM nginx:1.27-alpine AS dashboard
COPY --from=dashboard-build /src/frontend/out /usr/share/nginx/html
RUN rm -rf /usr/share/nginx/html/data/private
EXPOSE 80
