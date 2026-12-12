# Which UI to serve: "source" (built from frontend/) or "reference" (the earlier prebuilt UI)
ARG UI_BUILD=source

# ---- 1a. Build the Angular frontend (skipped when UI_BUILD=reference) ----
FROM node:22-alpine AS frontend
WORKDIR /src/frontend
COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npx ng build

FROM scratch AS ui-source
COPY --from=frontend /src/frontend/dist/rainai/browser /ui

# ---- 1b. Earlier prebuilt UI ----
FROM scratch AS ui-reference
COPY reference-build/index.html reference-build/*.js reference-build/*.css /ui/
COPY reference-build/media /ui/media

FROM ui-${UI_BUILD} AS ui

# ---- 2. Python runtime: FastAPI serves the API at /v1 and the UI at / ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    RAINAI_UI_DIR=/app/ui RAINAI_DATA_DIR=/app/data
WORKDIR /app/backend

COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install --no-cache-dir . && useradd --create-home rainai && mkdir -p /app/data \
    && chown rainai /app/data

COPY samples /app/samples
COPY --from=ui /ui /app/ui

USER rainai
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
