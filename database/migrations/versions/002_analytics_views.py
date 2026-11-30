"""BI-01: analytics schema, fact_ops_kpis, curated views + RLS (local single-DB).

Revision ID: 002_analytics_views
Revises: 001_core_schema_rls
Create Date: 2026-11-30

Note: Production may host equivalent objects in a dedicated eaip_analytics DB.
This migration creates schema `analytics` inside eaip_core for local/dev so one
DATABASE_URL works in tests.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "002_analytics_views"
down_revision: Union[str, None] = "001_core_schema_rls"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS analytics")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS analytics.fact_ops_kpis (
            tenant_id UUID NOT NULL,
            metric_date DATE NOT NULL,
            revenue NUMERIC(18, 2) NOT NULL DEFAULT 0,
            incidents INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (tenant_id, metric_date)
        )
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.vw_revenue_daily AS
        SELECT tenant_id, metric_date, revenue
        FROM analytics.fact_ops_kpis
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.vw_incident_rate AS
        SELECT tenant_id, metric_date, incidents AS incident_count
        FROM analytics.fact_ops_kpis
        """
    )
    op.execute("ALTER TABLE analytics.fact_ops_kpis ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE analytics.fact_ops_kpis FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS fact_ops_kpis_tenant_isolation ON analytics.fact_ops_kpis")
    op.execute(
        """
        CREATE POLICY fact_ops_kpis_tenant_isolation ON analytics.fact_ops_kpis
            FOR ALL
            USING (tenant_id = current_setting('app.tenant_id', true)::uuid)
            WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::uuid)
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS fact_ops_kpis_tenant_isolation ON analytics.fact_ops_kpis")
    op.execute("DROP VIEW IF EXISTS analytics.vw_incident_rate")
    op.execute("DROP VIEW IF EXISTS analytics.vw_revenue_daily")
    op.execute("DROP TABLE IF EXISTS analytics.fact_ops_kpis")
    op.execute("DROP SCHEMA IF EXISTS analytics CASCADE")
