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

create_owned_db_if_missing() {
  local dbname="$1"
  local owner="$2"
  "${psql_base[@]}" -d postgres <<EOSQL
SELECT 'CREATE DATABASE ${dbname} OWNER ${owner}'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '${dbname}')\\gexec
EOSQL
}

# ---------------------------------------------------------------------------
# Extensions on eaip_core (vector search + fuzzy text helpers)
# ---------------------------------------------------------------------------
"${psql_base[@]}" -d eaip_core <<'EOSQL'
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
EOSQL

# Application role: full DML on eaip_core (RLS policies applied later by migrations)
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

# ---------------------------------------------------------------------------
# Keycloak
# ---------------------------------------------------------------------------
create_login_role "$KC_DB_USER" KC_DB_PASSWORD
create_owned_db_if_missing "$KC_DB_USER" "$KC_DB_USER"
"${psql_base[@]}" -d postgres -c "GRANT ALL PRIVILEGES ON DATABASE ${KC_DB_USER} TO ${KC_DB_USER};"

# ---------------------------------------------------------------------------
# LiteLLM
# ---------------------------------------------------------------------------
create_login_role "$LITELLM_DB_USER" LITELLM_DB_PASSWORD
create_owned_db_if_missing "$LITELLM_DB_USER" "$LITELLM_DB_USER"
"${psql_base[@]}" -d postgres -c "GRANT ALL PRIVILEGES ON DATABASE ${LITELLM_DB_USER} TO ${LITELLM_DB_USER};"

# ---------------------------------------------------------------------------
# Superset
# ---------------------------------------------------------------------------
create_login_role "$SUPERSET_DB_USER" SUPERSET_DB_PASSWORD
create_owned_db_if_missing "$SUPERSET_DB_USER" "$SUPERSET_DB_USER"
"${psql_base[@]}" -d postgres -c "GRANT ALL PRIVILEGES ON DATABASE ${SUPERSET_DB_USER} TO ${SUPERSET_DB_USER};"

# ---------------------------------------------------------------------------
# Analytics warehouse + SELECT-only role (never grant eaip_core access)
# ---------------------------------------------------------------------------
create_login_role eaip_analytics_ro EAIP_RO_PASSWORD

"${psql_base[@]}" -d postgres <<EOSQL
SELECT format('CREATE DATABASE eaip_analytics OWNER %I', current_user)
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'eaip_analytics')\\gexec
EOSQL

"${psql_base[@]}" -d eaip_analytics <<'EOSQL'
GRANT CONNECT ON DATABASE eaip_analytics TO eaip_analytics_ro;
GRANT USAGE ON SCHEMA public TO eaip_analytics_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO eaip_analytics_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO eaip_analytics_ro;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA public FROM eaip_analytics_ro;
REVOKE CREATE ON SCHEMA public FROM eaip_analytics_ro;
EOSQL

# ---------------------------------------------------------------------------
# Temporal workflow DB (local compose auto-setup)
# ---------------------------------------------------------------------------
create_login_role "$TEMPORAL_DB_USER" TEMPORAL_DB_PASSWORD

create_owned_db_if_missing temporal "$TEMPORAL_DB_USER"
create_owned_db_if_missing temporal_visibility "$TEMPORAL_DB_USER"
