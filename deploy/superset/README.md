# Superset KPI dashboard bootstrap (BI-01)

## Metadata database

Compose builds the image from `deploy/superset/Dockerfile` (the upstream image
does not include a PostgreSQL driver) and mounts `superset_config.py`, which
reads `SQLALCHEMY_DATABASE_URI` from the container environment. Initialize the
PostgreSQL metadata schema once:

```bash
cd deploy/docker
docker compose -f docker-compose.yml --env-file .env build superset
docker compose -f docker-compose.yml --env-file .env run --rm superset superset db upgrade
docker compose -f docker-compose.yml --env-file .env run --rm superset superset init
```

Curated analytics views live in `eaip_core` schema `analytics` (see Alembic
`002_analytics_views` and `deploy/docker/postgres/analytics-seed.sql`).

For a working embedded KPI slice:

1. Start the stack and open Superset at `http://localhost:8088` (admin/admin by default).
2. Add a Postgres database connection to `eaip_core` (or `eaip_analytics` if you
   mirrored the views there). Prefer the `eaip_analytics_ro` role.
3. Create datasets for:
   - `analytics.vw_revenue_daily`
   - `analytics.vw_incident_rate`
4. Build a dashboard (charts for daily revenue + incident rate) and note its
   numeric dashboard id from the URL (`/superset/dashboard/<id>/`).
5. Note each dataset id from **Data → Datasets**.
6. Set in API / compose env:

```bash
SUPERSET_DEFAULT_DASHBOARD_ID=<dashboard_id>
SUPERSET_ALLOWED_DATASET_IDS=<dataset_id_1>,<dataset_id_2>
EAIP_FAKE_SUPERSET=0
NEXT_PUBLIC_SUPERSET_URL=http://localhost:8088
NEXT_PUBLIC_SUPERSET_DASHBOARD_ID=<dashboard_id>
```

Guest tokens minted by EAIP Core bind `rls` (`tenant_id = …`) and the allowed
dataset ids so the iframe cannot request arbitrary datasets.
