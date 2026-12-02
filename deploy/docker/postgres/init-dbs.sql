-- EAIP multi-DB bootstrap (runs once on empty PG data volume).
-- Passwords MUST match deploy/docker/.env.example defaults.
--
-- Demo passwords (change for non-local):
--   keycloak           / keycloak_dev_change_me
--   litellm            / litellm_dev_change_me
--   superset           / superset_dev_change_me
--   eaip_app           / eaip_app_dev_change_me
--   eaip_analytics_ro  / eaip_ro_dev_change_me
--
-- POSTGRES_DB=eaip_core is already created by the image entrypoint.

-- ---------------------------------------------------------------------------
-- Extensions on eaip_core (vector search + fuzzy text helpers)
-- ---------------------------------------------------------------------------
\connect eaip_core

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Application role: full DML on eaip_core (RLS policies applied later by migrations)
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'eaip_app') THEN
    CREATE ROLE eaip_app LOGIN PASSWORD 'eaip_app_dev_change_me';
  END IF;
END
$$;

GRANT CONNECT ON DATABASE eaip_core TO eaip_app;
GRANT CREATE ON DATABASE eaip_core TO eaip_app;  -- migrations create the analytics schema
GRANT USAGE, CREATE ON SCHEMA public TO eaip_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE, TRIGGER ON TABLES TO eaip_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO eaip_app;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO eaip_app;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO eaip_app;

-- ---------------------------------------------------------------------------
-- Keycloak
-- ---------------------------------------------------------------------------
\connect postgres

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'keycloak') THEN
    CREATE ROLE keycloak LOGIN PASSWORD 'keycloak_dev_change_me';
  END IF;
END
$$;

SELECT 'CREATE DATABASE keycloak OWNER keycloak'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'keycloak')\gexec

GRANT ALL PRIVILEGES ON DATABASE keycloak TO keycloak;

-- ---------------------------------------------------------------------------
-- LiteLLM
-- ---------------------------------------------------------------------------
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'litellm') THEN
    CREATE ROLE litellm LOGIN PASSWORD 'litellm_dev_change_me';
  END IF;
END
$$;

SELECT 'CREATE DATABASE litellm OWNER litellm'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'litellm')\gexec

GRANT ALL PRIVILEGES ON DATABASE litellm TO litellm;

-- ---------------------------------------------------------------------------
-- Superset
-- ---------------------------------------------------------------------------
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'superset') THEN
    CREATE ROLE superset LOGIN PASSWORD 'superset_dev_change_me';
  END IF;
END
$$;

SELECT 'CREATE DATABASE superset OWNER superset'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'superset')\gexec

GRANT ALL PRIVILEGES ON DATABASE superset TO superset;

-- ---------------------------------------------------------------------------
-- Analytics warehouse + SELECT-only role (never grant eaip_core access)
-- ---------------------------------------------------------------------------
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'eaip_analytics_ro') THEN
    CREATE ROLE eaip_analytics_ro LOGIN PASSWORD 'eaip_ro_dev_change_me';
  END IF;
END
$$;

SELECT format('CREATE DATABASE eaip_analytics OWNER %I', current_user)
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'eaip_analytics')\gexec

\connect eaip_analytics

GRANT CONNECT ON DATABASE eaip_analytics TO eaip_analytics_ro;
GRANT USAGE ON SCHEMA public TO eaip_analytics_ro;
-- Future curated views/tables: SELECT only (no INSERT/UPDATE/DELETE/DDL)
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO eaip_analytics_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO eaip_analytics_ro;

-- Explicitly revoke any accidental write privileges
REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA public FROM eaip_analytics_ro;
REVOKE CREATE ON SCHEMA public FROM eaip_analytics_ro;

-- ---------------------------------------------------------------------------
-- Temporal workflow DB (local compose auto-setup)
-- ---------------------------------------------------------------------------
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'temporal') THEN
    CREATE ROLE temporal LOGIN PASSWORD 'temporal';
  END IF;
END
$$;

SELECT format('CREATE DATABASE temporal OWNER %I', 'temporal')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'temporal')\gexec

SELECT format('CREATE DATABASE temporal_visibility OWNER %I', 'temporal')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'temporal_visibility')\gexec
