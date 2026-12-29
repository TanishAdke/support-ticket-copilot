# Multi-stage deployment container: builds React UI, then serves API + UI from FastAPI.
FROM node:22-slim AS frontend-builder
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PORT=8000

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY data ./data
COPY --from=frontend-builder /web/dist ./web/dist

EXPOSE 8000
CMD ["sh", "-c", "uv run --no-sync uvicorn copilot.app:app --app-dir src --host 0.0.0.0 --port ${PORT:-8000}"]
