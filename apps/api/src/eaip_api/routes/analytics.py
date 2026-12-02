"""Analytics metrics / SQL / Superset embed-token routes (BI-01 / BI-02)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from eaip_api.auth.oidc import get_tenant_context
from eaip_api.providers.analytics import PostgresSupersetAnalyticsProvider
from eaip_api.providers.sql_firewall import SqlFirewallError
from eaip_api.settings import Settings, get_settings
from eaip_domain.context import TenantContext
from eaip_integration.analytics import (
    AnalyticalQueryResult,
    MetricDefinition,
    SupersetEmbedSession,
)

router = APIRouter()


class SqlRequest(BaseModel):
    sql: str = Field(min_length=1, max_length=20_000)
    max_rows: int = Field(default=500, ge=1, le=5000)


def get_analytics_provider(
    settings: Settings = Depends(get_settings),
) -> PostgresSupersetAnalyticsProvider:
    return PostgresSupersetAnalyticsProvider(settings=settings)


@router.get("/api/v1/analytics/metrics", response_model=list[MetricDefinition])
async def list_metrics(
    ctx: TenantContext = Depends(get_tenant_context),
    provider: PostgresSupersetAnalyticsProvider = Depends(get_analytics_provider),
) -> list[MetricDefinition]:
    return await provider.list_semantic_metrics(ctx)


@router.post("/api/v1/analytics/sql", response_model=AnalyticalQueryResult)
async def execute_sql(
    body: SqlRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    provider: PostgresSupersetAnalyticsProvider = Depends(get_analytics_provider),
) -> AnalyticalQueryResult:
    try:
        return await provider.execute_validated_sql(ctx, body.sql, max_rows=body.max_rows)
    except SqlFirewallError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Analytics query failed: {exc}",
        ) from exc


class DashboardInfo(BaseModel):
    dashboard_id: str
    allowed_dataset_ids: list[str]


@router.get("/api/v1/analytics/dashboards/default", response_model=DashboardInfo)
async def default_dashboard(
    ctx: TenantContext = Depends(get_tenant_context),
    settings: Settings = Depends(get_settings),
) -> DashboardInfo:
    _ = ctx
    dataset_ids = [
        item.strip()
        for item in (settings.superset_allowed_dataset_ids or "").split(",")
        if item.strip()
    ]
    return DashboardInfo(
        dashboard_id=settings.superset_default_dashboard_id or "",
        allowed_dataset_ids=dataset_ids,
    )


@router.post(
    "/api/v1/analytics/dashboards/{dashboard_id}/embed-token",
    response_model=SupersetEmbedSession,
)
async def mint_embed_token(
    dashboard_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    provider: PostgresSupersetAnalyticsProvider = Depends(get_analytics_provider),
) -> SupersetEmbedSession:
    return await provider.mint_dashboard_guest_token(ctx, dashboard_id)
