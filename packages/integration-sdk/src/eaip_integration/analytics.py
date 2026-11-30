"""AnalyticsProvider contract (PRD §4.C)."""

from typing import Any, Protocol

from pydantic import BaseModel

from eaip_domain.context import TenantContext


class MetricDefinition(BaseModel):
    name: str
    description: str
    sql_view: str
    dimensions: list[str]
    allowed_filters: list[str]


class AnalyticalQueryResult(BaseModel):
    validated_sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    execution_ms: int


class SupersetEmbedSession(BaseModel):
    dashboard_id: str
    guest_token: str
    expires_in_seconds: int


class AnalyticsProvider(Protocol):
    async def list_semantic_metrics(self, ctx: TenantContext) -> list[MetricDefinition]:
        """Returns only metrics/views authorized for this workspace."""
        ...

    async def execute_validated_sql(
        self, ctx: TenantContext, raw_sql: str, max_rows: int = 500
    ) -> AnalyticalQueryResult:
        """
        1. Parse SQL AST (sqlglot): allow SELECT only, allowlist curated views, inject LIMIT.
        2. Open read-only DB tx and execute `SET LOCAL app.tenant_id = :tenant_id`.
        3. Enforce statement_timeout (e.g., 10s).
        """
        ...

    async def mint_dashboard_guest_token(
        self, ctx: TenantContext, dashboard_id: str
    ) -> SupersetEmbedSession:
        """
        Calls Superset POST /api/v1/security/guest_token/ with dynamic RLS clause:
        rls=[{"clause": f"tenant_id = '{ctx.tenant_id}'"}]
        """
        ...
