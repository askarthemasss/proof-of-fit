# Multi-stage local deployment artifact: no credentials or model downloads.
FROM node:24-bookworm-slim AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/proof-fit
COPY requirements-app.txt requirements-workspace.txt ./
RUN pip install --no-cache-dir -r requirements-workspace.txt \
    && groupadd --gid 10001 proof_fit && useradd --uid 10001 --gid 10001 --no-create-home proof_fit
COPY app/ app/
COPY proof_of_fit/ proof_of_fit/
COPY requirements.json drift-deck.json independent-gold.json ./
COPY evidence/final/gitea-1.23.8.json evidence/final/gitea-1.24.6.json evidence/final/
COPY --from=frontend-build /build/dist/workspace/browser/ frontend/dist/workspace/browser/
USER 10001:10001
EXPOSE 8765
# Local image listens on its isolated container interface. Compose maps loopback only.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765", "--no-proxy-headers", "--no-access-log"]
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/healthz', timeout=2).close()"]
