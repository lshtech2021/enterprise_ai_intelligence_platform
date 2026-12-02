# EAIP Core API image — build from monorepo root:
#   docker build -f apps/api/Dockerfile -t eaip-api .
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY packages/domain ./packages/domain
COPY packages/integration-sdk ./packages/integration-sdk
COPY apps/api ./apps/api
COPY services/agent-runtime ./services/agent-runtime
COPY database ./database

RUN pip install --upgrade pip && pip install -e ".[observability,workflow]"

EXPOSE 8000

CMD ["uvicorn", "eaip_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
