# EAIP — Enterprise AI Intelligence Platform

Multi-tenant document intelligence, hybrid RAG, LangGraph research agents, and embedded Superset BI. Spec: [`docs/prd.md`](docs/prd.md).

## Monorepo layout

```
apps/api/                  # FastAPI control plane (eaip_api)
apps/web/                  # Next.js UI (documents, dashboard, reports)
packages/domain/           # TenantContext (eaip_domain)
packages/integration-sdk/  # Knowledge / Analytics / Workflow Protocols
services/agent-runtime/    # LangGraph ResearchReportGraph (eaip_agent)
database/                  # Alembic migrations + RLS
deploy/docker/             # Compose stack
tests/                     # unit + golden eval
```

## Quick start (local vertical slice)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Dev flags: header auth + fake LLM/embeddings/Superset
export EAIP_AUTH_DISABLED=1
export EAIP_FAKE_LLM=1
export EAIP_FAKE_EMBEDDINGS=1
export EAIP_FAKE_SUPERSET=1

# Or point at a real OpenAI-compatible endpoint (and turn fakes off):
# export LLM_API_BASE=https://api.openai.com
# export LLM_API_KEY=sk-...
# export LLM_MODEL=gpt-4o-mini
# export LLM_THINKING=disabled     # DeepSeek V4 reasons by default
# export EMBEDDING_MODEL=text-embedding-3-small
# export EMBEDDING_DIM=1536        # must match document_chunks.embedding
# export EMBEDDING_BATCH_SIZE=10   # Alibaba text-embedding-v4 caps at 10
# (blank EMBEDDING_API_BASE / EMBEDDING_API_KEY inherit from LLM_*)

uvicorn eaip_api.main:app --reload --port 8000

# Frontend
cd apps/web && npm ci && npm run dev
# → http://localhost:3000  (Documents → Dashboard → ask agent)
```

Dev auth headers (sent automatically by the web app): `X-Tenant-Id`, `X-Workspace-Id`, `X-User-Id`, `X-Principals`.

## Windows deployment & ops scripts

PowerShell/cmd scripts for Windows live in [`scripts/windows/`](scripts/windows/README.md)
with a full command reference (Chinese). Requirements: Docker Desktop, and for
host-run development Python 3.12+ and Node.js 20+.

```bat
rem one-time: venv, pip install -e ".[dev]", env files, npm ci
scripts\windows\setup.bat

rem full Docker stack + Alembic migrations
scripts\windows\deploy.bat

rem generate deploy/docker secrets (optional: sync s3.json for a fresh local stack)
scripts\windows\generate-secrets.bat -SyncConfigs

rem local dev: Docker dependencies on localhost + API/Web in new windows
scripts\windows\dev-all.bat

rem operations
scripts\windows\status.bat
scripts\windows\healthcheck.bat
scripts\windows\logs.bat -f
scripts\windows\backup.bat
scripts\windows\stop.bat
```

Host ports for local development are provided by
`deploy/docker/docker-compose.dev-ports.yml`, which binds private services to
`127.0.0.1` only. The scripts detect port conflicts before starting containers.

## Infrastructure

```bash
cd deploy/docker
cp .env.example .env
# Spike subset (Docling quality gate):
docker compose -f docker-compose.spike.yml --env-file .env up -d
python ../../scripts/spike_benchmark.py

# Full stack:
docker compose --env-file .env up -d
```

Migrations (Postgres + pgvector required):

```bash
export DATABASE_URL="postgresql+asyncpg://eaip_app:${EAIP_APP_PASSWORD}@localhost:5432/eaip_core"
alembic -c database/alembic.ini upgrade head
```

## Tests & CI

```bash
pytest tests/unit tests/eval -q
cd apps/web && npm ci && npm run build
```

GitHub Actions: [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

### Re-ingest after chunking / hybrid retrieve changes

Structure-aware chunk boundaries, `section_path`, and hybrid RRF ranking change
what is stored in `document_chunks`. After deploying ingest/retrieve upgrades,
**re-upload or re-trigger ingest** for existing HTML/PDF/DOCX documents (especially
large SEC HTM filings) so embeddings and `tsvector` match the new chunker.
Offline raw-HTML fallback is refused for `.htm`/`.html` — Docling must succeed.

Optional post-RRF cross-encoder: set `RERANK_ENABLED=1`.

- **Cloud / LiteLLM:** `RERANK_PROVIDER=http` (default), `RERANK_MODEL=rerank-english-v3.0`,
  and `COHERE_API_KEY` (or `RERANK_API_*`).
- **Local GPU:** overlay
  `docker compose -f docker-compose.yml -f docker-compose.rerank-gpu.yml --env-file .env up -d`
  (NVIDIA toolkit required). Sets `RERANK_PROVIDER=tei` against HuggingFace TEI
  with `BAAI/bge-reranker-v2-m3` by default (`RERANK_TEI_MODEL`).

Retrieve always emits a structured `rag.retrieve` log line with stage timings;
with Langfuse keys set, the same pipeline appears as a `rag.retrieve` trace
(embed / vector / bm25 / rrf / rerank).

### Edge trust boundary (optional)

```bash
cd deploy/docker
docker compose -f docker-compose.yml -f docker-compose.edge.yml --env-file .env up -d
# Browser: http://localhost:8085  (API under /api, web root)
```

### Live hybrid eval (manual)

CI golden eval still uses `FakeKnowledgeProvider` for speed. To score against
real pgvector + RRF hybrid retrieve: migrate DB, ingest fixtures with
`EAIP_ASYNC_INGEST=0`, then call `POST /api/v1/knowledge/retrieve` for each
golden question and compare hints (or point `tests/eval` at a seeded provider).

EVAL-01 records heuristic context precision/recall (Ragas-compatible) and
optional Langfuse scores when `LANGFUSE_PUBLIC_KEY` + `LANGFUSE_SECRET_KEY`
are set. Without credentials the hooks are silent no-ops.

### Self-hosted Langfuse (optional)

Overlay reuses Valkey (DB `/2`) and SeaweedFS; adds Langfuse web/worker,
ClickHouse, and a dedicated Postgres:

```bash
cd deploy/docker
# Set LANGFUSE_NEXTAUTH_SECRET, LANGFUSE_SALT, LANGFUSE_ENCRYPTION_KEY,
# LANGFUSE_POSTGRES_PASSWORD, LANGFUSE_CLICKHOUSE_PASSWORD in .env
# (openssl rand -hex 32 / 16 as appropriate).
docker compose -f docker-compose.yml -f docker-compose.langfuse.yml --env-file .env up -d
```

UI: `http://localhost:3000`. Create a project (or pre-set `LANGFUSE_PUBLIC_KEY` /
`LANGFUSE_SECRET_KEY` with init user env vars). The overlay points `eaip-api` at
`http://langfuse-web:3000`. SeaweedFS S3 is published on `127.0.0.1:8333` for
browser media uploads; ensure a `langfuse` bucket exists (first upload often
creates it).

### Temporal ingest (compose)

Full stack starts Temporal (`temporal:7233`), UI on `http://localhost:8233`,
and `eaip-temporal-worker`. Document upload uses `DocumentIngestWorkflow`
when `TEMPORAL_HOST` is set (compose default). Host/API unit tests leave
`TEMPORAL_HOST` empty and use the in-memory `WorkflowProvider`.

Postgres init creates `temporal` / `temporal_visibility` DBs via
`deploy/docker/postgres/init-dbs.sh` on first boot (empty `pg_data`). On an
existing volume, run `ALTER ROLE` / recreate DBs manually or wipe the postgres volume.

Optional extras: `pip install -e ".[observability,workflow]"`.

## Phase 1–3 status

| ID | Deliverable |
|---|---|
| SPIKE-01 | Docling spike compose + benchmark; Option A confirmed |
| INFRA-01 | Full compose + Keycloak/LiteLLM/SeaweedFS/Superset configs |
| CORE-01 | Domain, integration SDK, FastAPI, Alembic + RLS |
| SEC-01 | OIDC + header auth; `SET LOCAL` tenant session |
| INGEST-01 | DocumentService + DoclingPgVectorProvider |
| EVAL-01 | 35-question golden eval (citation + ACL leak, incl. 10-K-style) |
| OBS-01 | Langfuse eval/LLM + `rag.retrieve` traces + Ragas heuristic P/R (optional LLM faithfulness) |
| WF-01 | Temporal DocumentIngestWorkflow + worker; in-memory fallback |
| UI-01 | Next.js auth, workspaces, uploader, status table |
| AGENT-01 | ResearchReportGraph via LiteLLM (fake mode supported) |
| BI-01/02 | sqlglot firewall + Superset guest tokens |
| SLICE-01 | Dashboard: embed KPIs → ask agent → cited report |
