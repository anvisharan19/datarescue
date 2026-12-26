FROM node:24-alpine AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm test && npm run build

FROM python:3.12-slim AS base
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
RUN useradd --create-home runner && mkdir uploads && chown runner uploads
EXPOSE 8000

FROM base AS test
COPY requirements-dev.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY tests tests
COPY evaluation evaluation
COPY scripts scripts
USER runner
CMD ["sh", "-c", "ruff check --no-cache . && ruff format --no-cache --check . && pytest -q -p no:cacheprovider"]

FROM base AS app
COPY --from=web /web/dist web/dist
USER runner
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
