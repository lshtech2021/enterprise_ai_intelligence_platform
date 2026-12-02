# Postgres Init Env Passwords Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Postgres role passwords come from Compose `.env` at first-boot init time, instead of hardcoding them in a tracked SQL file.

**Architecture:** Replace `deploy/docker/postgres/init-dbs.sql` with `init-dbs.sh` mounted into `/docker-entrypoint-initdb.d/`. The official Postgres image runs `*.sh` with the container environment, so the script can require the same `*_PASSWORD` / `*_DB_USER` vars apps already use. Role passwords are applied via `psql -v ...` and `PASSWORD :'var'` (client-side quoting). Demo defaults stay only in `.env.example`; git never embeds rotated secrets. Init still runs only on an empty `pg_data` volume.

**Tech Stack:** pgvector/pgvector:pg17, Docker Compose, bash + `psql`, PowerShell `generate-secrets.ps1` (Windows helper).

**Spec:** Conversation decision — env is source of truth for DB role passwords; shell init replaces static SQL; existing volumes still need wipe or `ALTER ROLE` to rotate.

## Global Constraints

- Do not commit real secrets; `.env` stays untracked.
- Preserve current DB/role topology: `eaip_core`, `keycloak`, `litellm`, `superset`, `eaip_analytics`, `temporal`, `temporal_visibility`; roles `eaip_app`, `eaip_analytics_ro`, and service users from env.
- Keep grants/extensions behavior equivalent to today’s `init-dbs.sql`.
- `generate-secrets.ps1 -SyncConfigs` must stop writing passwords into tracked SQL (S3 `secretKey` sync may remain).
- Spike and full compose both mount the new init script.
- Passwords with special characters must be safe (use `psql` `:'var'` quoting, not naive string concat).
- Role/user names from env must be validated as SQL identifiers (`^[a-zA-Z_][a-zA-Z0-9_]*$`) before interpolation.

---

## File structure

| File | Responsibility |
|---|---|
| `deploy/docker/postgres/init-dbs.sh` | First-boot bootstrap: extensions, roles, DBs, grants from env |
| `deploy/docker/docker-compose.yml` | Pass role env into `postgres`; mount `.sh` |
| `deploy/docker/docker-compose.spike.yml` | Same mount + env for spike |
| `deploy/docker/.env.example` | Demo defaults + comments (source of truth for local defaults) |
| `scripts/windows/generate-secrets.ps1` | Drop SQL password sync; keep `.env` + optional `s3.json` sync |
| `deploy/docker/README.md`, root `README.md`, `scripts/windows/README.md` | Document env-driven init + volume caveat |
| `docs/prd.md` | Point multi-DB init at `.sh` |
| Delete `deploy/docker/postgres/init-dbs.sql` | Avoid dual sources of truth |

---

### Task 1: Add `init-dbs.sh` (env-driven bootstrap)

**Files:**
- Create: `deploy/docker/postgres/init-dbs.sh`
- Delete: `deploy/docker/postgres/init-dbs.sql`

**Interfaces:**
- Consumes (required env): `POSTGRES_USER`, `EAIP_APP_PASSWORD`, `EAIP_RO_PASSWORD`, `KC_DB_USER`, `KC_DB_PASSWORD`, `LITELLM_DB_USER`, `LITELLM_DB_PASSWORD`, `SUPERSET_DB_USER`, `SUPERSET_DB_PASSWORD`, `TEMPORAL_DB_USER`, `TEMPORAL_DB_PASSWORD`
- Produces: same DBs/roles/grants as current SQL (extensions `vector`, `pg_trgm` on `eaip_core`)

- [ ] **Step 1: Create `init-dbs.sh`**

Script outline (must be executable logic; mode `755` or rely on `bash /path` via compose entry — prefer `chmod +x` in git):

```bash
#!/usr/bin/env bash
# EAIP multi-DB bootstrap (runs once on empty PG data volume).
# Passwords/usernames come from container env (Compose → .env).
set -euo pipefail

require() {
  local name="$1"
  if [[ -z "${!name:-}" ]]; then
    echo "init-dbs.sh: missing required env var: $name" >&2
    exit 1
  fi
}

require_ident() {
  local name="$1"
  local value="${!name}"
  if [[ ! "$value" =~ ^[a-zA-Z_][a-zA-Z0-9_]*$ ]]; then
    echo "init-dbs.sh: $name must be a simple SQL identifier, got: $value" >&2
    exit 1
  fi
}

require POSTGRES_USER
require EAIP_APP_PASSWORD
require EAIP_RO_PASSWORD
require KC_DB_USER
require KC_DB_PASSWORD
require LITELLM_DB_USER
require LITELLM_DB_PASSWORD
require SUPERSET_DB_USER
require SUPERSET_DB_PASSWORD
require TEMPORAL_DB_USER
require TEMPORAL_DB_PASSWORD

require_ident POSTGRES_USER
require_ident KC_DB_USER
require_ident LITELLM_DB_USER
require_ident SUPERSET_DB_USER
require_ident TEMPORAL_DB_USER

psql_base=(psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --no-password)

create_login_role() {
  local role="$1"
  local pass_var="$2"
  local pass="${!pass_var}"
  local exists
  exists="$("${psql_base[@]}" -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='${role}'")"
  if [[ "$exists" != "1" ]]; then
    "${psql_base[@]}" -d postgres -v pw="$pass" \
      -c "CREATE ROLE ${role} LOGIN PASSWORD :'pw'"
  fi
}

# 1) eaip_core extensions + eaip_app
"${psql_base[@]}" -d eaip_core <<'EOSQL'
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
EOSQL

create_login_role eaip_app EAIP_APP_PASSWORD

"${psql_base[@]}" -d eaip_core <<'EOSQL'
GRANT CONNECT ON DATABASE eaip_core TO eaip_app;
GRANT CREATE ON DATABASE eaip_core TO eaip_app;
GRANT USAGE, CREATE ON SCHEMA public TO eaip_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE, TRIGGER ON TABLES TO eaip_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO eaip_app;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO eaip_app;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO eaip_app;
EOSQL

# 2) keycloak / litellm / superset (role from env username)
create_login_role "$KC_DB_USER" KC_DB_PASSWORD
"${psql_base[@]}" -d postgres -v ON_ERROR_STOP=1 <<EOSQL
SELECT 'CREATE DATABASE ${KC_DB_USER} OWNER ${KC_DB_USER}'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '${KC_DB_USER}')\\gexec
GRANT ALL PRIVILEGES ON DATABASE ${KC_DB_USER} TO ${KC_DB_USER};
EOSQL
# repeat pattern for LITELLM_DB_USER and SUPERSET_DB_USER

# 3) analytics + eaip_analytics_ro
create_login_role eaip_analytics_ro EAIP_RO_PASSWORD
# CREATE DATABASE eaip_analytics OWNER current_user; grants as today

# 4) temporal + temporal_visibility
create_login_role "$TEMPORAL_DB_USER" TEMPORAL_DB_PASSWORD
# CREATE DATABASE temporal / temporal_visibility OWNER temporal user
```

Preserve exact grant semantics from the deleted SQL (including analytics revoke writes).

- [ ] **Step 2: Remove `init-dbs.sql`** so passwords cannot drift back into git.

- [ ] **Step 3: Commit**

```bash
git add deploy/docker/postgres/init-dbs.sh
git rm deploy/docker/postgres/init-dbs.sql
git commit -m "refactor(infra): bootstrap Postgres roles from env via init-dbs.sh"
```

---

### Task 2: Wire Compose postgres env + mounts

**Files:**
- Modify: `deploy/docker/docker-compose.yml` (postgres service)
- Modify: `deploy/docker/docker-compose.spike.yml` (postgres service)

**Interfaces:**
- Consumes: same env keys as Task 1
- Produces: `postgres` container sees those vars at init time

- [ ] **Step 1: Update `docker-compose.yml` postgres**

```yaml
postgres:
  environment:
    POSTGRES_USER: ${PG_ROOT_USER:-eaip_admin}
    POSTGRES_PASSWORD: ${PG_ROOT_PASSWORD:?required}
    POSTGRES_DB: eaip_core
    EAIP_APP_PASSWORD: ${EAIP_APP_PASSWORD:?required}
    EAIP_RO_PASSWORD: ${EAIP_RO_PASSWORD:?required}
    KC_DB_USER: ${KC_DB_USER:-keycloak}
    KC_DB_PASSWORD: ${KC_DB_PASSWORD:?required}
    LITELLM_DB_USER: ${LITELLM_DB_USER:-litellm}
    LITELLM_DB_PASSWORD: ${LITELLM_DB_PASSWORD:?required}
    SUPERSET_DB_USER: ${SUPERSET_DB_USER:-superset}
    SUPERSET_DB_PASSWORD: ${SUPERSET_DB_PASSWORD:?required}
    TEMPORAL_DB_USER: ${TEMPORAL_DB_USER:-temporal}
    TEMPORAL_DB_PASSWORD: ${TEMPORAL_DB_PASSWORD:-temporal}
  volumes:
    - pg_data:/var/lib/postgresql/data
    - ./postgres/init-dbs.sh:/docker-entrypoint-initdb.d/init-dbs.sh:ro
```

- [ ] **Step 2: Mirror mount + required passwords on spike compose** (spike may omit Temporal vars only if script makes Temporal optional — prefer requiring Temporal vars always for one script, with defaults in compose).

- [ ] **Step 3: Commit**

```bash
git commit -m "refactor(infra): pass DB role secrets into Postgres init container"
```

---

### Task 3: Docs + `.env.example` + secret generator

**Files:**
- Modify: `deploy/docker/.env.example`
- Modify: `deploy/docker/README.md`
- Modify: `README.md` (Temporal/init mention)
- Modify: `scripts/windows/README.md` (password sync notes)
- Modify: `scripts/windows/generate-secrets.ps1`
- Modify: `docs/prd.md` (init path reference)

**Interfaces:**
- `generate-secrets.ps1 -SyncConfigs` → syncs **only** `seaweedfs/s3.json` secretKey (not SQL)
- Warnings that previously said “update init-dbs.sql” → “fresh volume picks up `.env` via init-dbs.sh”

- [ ] **Step 1: `.env.example`**

Replace “MUST match init-dbs.sql” with:

```dotenv
# App / analytics / service DB roles — consumed by postgres/init-dbs.sh on first boot.
# Changing these after pg_data exists requires ALTER ROLE or wiping the volume.
```

Ensure `TEMPORAL_DB_USER` / `TEMPORAL_DB_PASSWORD` remain listed.

- [ ] **Step 2: Update `generate-secrets.ps1`**

- Remove `$InitSqlPath` password rewrite / verification / `$roleMap` SQL sync.
- Change `-SyncConfigs` help text to S3-only (or keep name, document SQL no longer synced).
- Drop `$sqlNeedsSync` warnings about init-dbs.sql mismatch.
- Optionally add `TEMPORAL_DB_PASSWORD` to `$secretSpecs` (recommended).
- Keep backup of `.env` and `s3.json`; stop requiring/backing up SQL for sync.

- [ ] **Step 3: Update READMEs + PRD** paths from `init-dbs.sql` → `init-dbs.sh`; note first-boot-only behavior.

- [ ] **Step 4: Commit**

```bash
git commit -m "docs(infra): document env-driven Postgres init and update secret sync"
```

---

### Task 4: Verification

**Files:**
- Test: manual / scripted checks (no pytest for compose init)

- [ ] **Step 1: Static checks**

```bash
bash -n deploy/docker/postgres/init-dbs.sh
rg -n "init-dbs\\.sql|superset_dev_change_me|eaip_app_dev_change_me" deploy/docker scripts/windows docs/prd.md README.md || true
```

Expected: no remaining mounts of `init-dbs.sql`; demo passwords only in `.env.example` (and maybe docs examples), not in the init script.

- [ ] **Step 2: Optional compose smoke (if Docker available)**

Wipe only when user accepts data loss:

```bash
cd deploy/docker
docker compose --env-file .env up -d postgres
docker compose --env-file .env exec postgres \
  psql -U eaip_admin -d postgres -c "\\du"
```

Confirm roles exist; apps can auth with `.env` passwords.

- [ ] **Step 3: Final commit only if verification edits docs** — otherwise done after Task 3.

---

## Out of scope

- Rotating passwords on **existing** `pg_data` volumes automatically
- Parameterizing SeaweedFS `s3.json` the same way (still SyncConfigs / tracked demo secret)
- Changing Keycloak/LiteLLM/Superset connection string shapes
- Adding Temporal password rotation beyond first-boot env

## Self-review

1. Spec coverage: env source of truth, shell init, compose wiring, secret-script update, docs — all tasked.
2. No TBD placeholders in steps.
3. Env key names match existing `.env.example` / compose consumers (`EAIP_APP_PASSWORD`, `SUPERSET_DB_*`, etc.).
