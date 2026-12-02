"""AGENT-01: durable research_reports table with tenant RLS.

Revision ID: 003_research_reports
Revises: 002_analytics_views
Create Date: 2026-12-02
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "003_research_reports"
down_revision: Union[str, None] = "002_analytics_views"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_WORKSPACE_POLICY = """
tenant_id = current_setting('app.tenant_id', true)::uuid
AND workspace_id = current_setting('app.workspace_id', true)::uuid
"""


def upgrade() -> None:
    op.create_table(
        "research_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("title", sa.String(512), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("report", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("s3_uri", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_research_reports_tenant_id", "research_reports", ["tenant_id"])
    op.create_index(
        "ix_research_reports_workspace_id", "research_reports", ["workspace_id"]
    )
    op.create_index(
        "ix_research_reports_created_at",
        "research_reports",
        ["created_at"],
    )

    op.execute("ALTER TABLE research_reports ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE research_reports FORCE ROW LEVEL SECURITY")
    # Prefer tenant isolation; workspace filter is also applied in app queries.
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON research_reports
        FOR ALL
        USING (tenant_id = current_setting('app.tenant_id', true)::uuid)
        WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::uuid)
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON research_reports")
    op.drop_table("research_reports")
