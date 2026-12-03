# EAIP Docker Deploy

Local compose for the Option A lean stack (PostgreSQL/`pgvector`, Valkey, SeaweedFS, Keycloak, LiteLLM, Docling, Superset, API, Web).

Optional overlays (combine with the base file):

- `docker-compose.langfuse.yml` — self-hosted Langfuse (reuses Valkey + SeaweedFS)
- `docker-compose.rerank-gpu.yml` — local TEI GPU reranker
- `docker-compose.edge.yml` — Caddy edge proxy
- `docker-compose.dev-ports.yml` — publish more ports on loopback

## Prerequisites

- Docker Engine + Compose v2
- Copy env defaults:

```bash
cd deploy/docker
cp .env.example .env
```

Demo passwords in `.env.example` are applied on first Postgres boot via `postgres/init-dbs.sh` (empty `pg_data` only). `seaweedfs/s3.json` must still match `S3_SECRET_KEY`. Change all secrets before any shared or remote use.

## SPIKE-01 (minimal)

Starts only: **postgres**, **valkey**, **seaweedfs**, **docling-serve**, **docling-worker**.

Exposed ports for host testing:

| Service        | Port |
|----------------|------|
| PostgreSQL     | 5432 |
| Valkey         | 6379 |
| SeaweedFS S3   | 8333 |
| docling-serve  | 5001 |

```bash
cd deploy/docker
docker compose -f docker-compose.spike.yml up -d
docker compose -f docker-compose.spike.yml ps
```

Run the spike harness (from repo root):

```bash
export DOCLING_BASE_URL=http://localhost:5001
python scripts/spike_benchmark.py
```

Tear down:

```bash
docker compose -f docker-compose.spike.yml down
# add -v to wipe volumes
```

## Full stack (INFRA-01)

```bash
cd deploy/docker
docker compose up -d
```

Published edge ports:

| Service   | Port |
|-----------|------|
| eaip-api  | 8000 |
| eaip-web  | 3000 |
| Keycloak  | 8080 |
| Superset  | 8088 |

SeaweedFS stays on `eaip-internal` only (no host publish) in the full stack. Use the spike compose when you need S3 on `localhost:8333`.

`eaip-api` / `eaip-web` expect build contexts at `apps/api` and `apps/web` (added in later tickets). Until those exist, bring up infra services selectively, e.g.:

```bash
docker compose up -d postgres valkey seaweedfs keycloak litellm docling-serve docling-worker superset
```

## Layout

| Path | Purpose |
|------|---------|
| `docker-compose.yml` | Full stack |
| `docker-compose.spike.yml` | SPIKE-01 subset + host ports |
| `.env.example` | Required secrets (demo defaults) |
| `postgres/init-dbs.sh` | DBs/roles + `vector` / `pg_trgm` (first boot only; reads `.env` role passwords) |
| `postgres/analytics-seed.sql` | Local `analytics` schema/views/RLS (single-DB); prod uses `eaip_analytics` |
| `seaweedfs/s3.json` | S3 identities |
| `keycloak/eaip-realm.json` | Realm `eaip`, clients, analyst user |
| `litellm/config.yaml` | Model list |
| `../superset/superset_config.py` | Embedded Superset flags |
