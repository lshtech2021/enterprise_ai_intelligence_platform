-- Analytics curated objects for local/dev (single-DB mode on eaip_core).
-- Production uses a dedicated eaip_analytics database with the same logical views.
-- Apply via: apps/api eaip_api.providers.analytics_seed.apply_analytics_seed()
-- or include from Postgres init scripts.

CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS analytics.fact_ops_kpis (
    tenant_id UUID NOT NULL,
    metric_date DATE NOT NULL,
    revenue NUMERIC(18, 2) NOT NULL DEFAULT 0,
    incidents INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant_id, metric_date)
);

CREATE OR REPLACE VIEW analytics.vw_revenue_daily AS
SELECT
    tenant_id,
    metric_date,
    revenue
FROM analytics.fact_ops_kpis;

CREATE OR REPLACE VIEW analytics.vw_incident_rate AS
SELECT
    tenant_id,
    metric_date,
    incidents AS incident_count
FROM analytics.fact_ops_kpis;

ALTER TABLE analytics.fact_ops_kpis ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics.fact_ops_kpis FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS fact_ops_kpis_tenant_isolation ON analytics.fact_ops_kpis;
CREATE POLICY fact_ops_kpis_tenant_isolation ON analytics.fact_ops_kpis
    FOR ALL
    USING (tenant_id = current_setting('app.tenant_id', true)::uuid)
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::uuid);

-- Sample seed rows (idempotent upserts for demo tenants are left to the applicator).
