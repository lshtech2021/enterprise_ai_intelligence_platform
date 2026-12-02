"""Postgres + Superset AnalyticsProvider implementation (BI-01 / BI-02)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
import yaml
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from eaip_api.providers.sql_firewall import SqlFirewallError, validate_and_rewrite_sql
from eaip_api.settings import Settings, get_settings
from eaip_domain.context import TenantContext
from eaip_integration.analytics import (
    AnalyticalQueryResult,
    MetricDefinition,
    SupersetEmbedSession,
)

logger = logging.getLogger(__name__)

# Repo-root-relative default for metrics catalog.
_DEFAULT_METRICS = (
    Path(__file__).resolve().parents[5] / "deploy" / "analytics" / "metrics.yaml"
)


def should_use_fake_superset(settings: Settings | None = None) -> bool:
    cfg = settings or get_settings()
    if cfg.fake_superset:
        return True
    flag = os.environ.get("EAIP_FAKE_SUPERSET", "").strip().lower()
    return flag in {"1", "true", "yes", "on"}


@lru_cache
def load_metrics_catalog(path: str | None = None) -> list[MetricDefinition]:
    catalog_path = Path(path) if path else _DEFAULT_METRICS
    if not catalog_path.is_file():
        # Fallback relative to CWD (editable installs / tests).
        alt = Path("deploy/analytics/metrics.yaml")
        catalog_path = alt if alt.is_file() else catalog_path
    data = yaml.safe_load(catalog_path.read_text(encoding="utf-8")) or {}
    metrics: list[MetricDefinition] = []
    for item in data.get("metrics") or []:
        metrics.append(
            MetricDefinition(
                name=item["name"],
                description=item.get("description") or "",
                sql_view=item["sql_view"],
                dimensions=list(item.get("dimensions") or []),
                allowed_filters=list(item.get("allowed_filters") or []),
            )
        )
    return metrics


def allowed_tables_from_metrics(metrics: list[MetricDefinition]) -> set[str]:
    return {m.sql_view.lower() for m in metrics}


def mint_fake_guest_token(dashboard_id: str, tenant_id: str, secret: str) -> str:
    """Return a signed-looking opaque token string for local/dev without Superset."""
    payload = f"{dashboard_id}:{tenant_id}:{int(time.time())}"
    sig = hmac.new(
        secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:32]
    body = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")
    return f"eaip.fake.{body}.{sig}"


class PostgresSupersetAnalyticsProvider:
    """AnalyticsProvider backed by YAML metrics + RO Postgres + Superset guest tokens."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        metrics_path: str | None = None,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.metrics_path = metrics_path
        self._session_factory = session_factory
        self._engine = None

    def _metrics(self) -> list[MetricDefinition]:
        path = self.metrics_path or self.settings.metrics_catalog_path
        # Clear cache when path differs across calls in tests.
        return load_metrics_catalog(path)

    def _ro_session_factory(self) -> async_sessionmaker[AsyncSession]:
        if self._session_factory is not None:
            return self._session_factory
        if self._engine is None:
            # Prefer analytical_ro_url; fall back to core DB for single-DB local mode.
            url = self.settings.analytical_ro_url or self.settings.database_url
            if self.settings.analytics_use_core_db:
                url = self.settings.database_url
            self._engine = create_async_engine(url, pool_pre_ping=True)
            self._session_factory = async_sessionmaker(
                self._engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
            )
        return self._session_factory

    async def list_semantic_metrics(self, ctx: TenantContext) -> list[MetricDefinition]:
        _ = ctx  # Authorization can filter later; catalog is workspace-shared for now.
        return list(self._metrics())

    async def execute_validated_sql(
        self, ctx: TenantContext, raw_sql: str, max_rows: int = 500
    ) -> AnalyticalQueryResult:
        allowed = allowed_tables_from_metrics(self._metrics())
        try:
            validated = validate_and_rewrite_sql(raw_sql, allowed, max_rows=max_rows)
        except SqlFirewallError:
            raise

        started = time.perf_counter()
        factory = self._ro_session_factory()
        async with factory() as session:
            async with session.begin():
                tenant_id = str(ctx.tenant_id).replace("'", "''")
                timeout_ms = int(self.settings.analytics_statement_timeout_ms)
                await session.execute(text(f"SET LOCAL app.tenant_id = '{tenant_id}'"))
                await session.execute(
                    text(f"SET LOCAL statement_timeout = '{timeout_ms}'")
                )
                result = await session.execute(text(validated))
                columns = list(result.keys())
                # Fetch max_rows + 1 to detect truncation after LIMIT rewrite.
                raw_rows = result.fetchmany(max_rows + 1)
                truncated = len(raw_rows) > max_rows
                raw_rows = raw_rows[:max_rows]
                rows: list[dict[str, Any]] = [
                    {col: _jsonable(val) for col, val in zip(columns, row, strict=True)}
                    for row in raw_rows
                ]

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return AnalyticalQueryResult(
            validated_sql=validated,
            columns=columns,
            rows=rows,
            row_count=len(rows),
            truncated=truncated,
            execution_ms=elapsed_ms,
        )

    async def mint_dashboard_guest_token(
        self, ctx: TenantContext, dashboard_id: str
    ) -> SupersetEmbedSession:
        if should_use_fake_superset(self.settings):
            token = mint_fake_guest_token(
                dashboard_id,
                str(ctx.tenant_id),
                self.settings.superset_guest_secret,
            )
            return SupersetEmbedSession(
                dashboard_id=dashboard_id,
                guest_token=token,
                expires_in_seconds=300,
            )

        base = self.settings.superset_internal_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Login for access token (service account).
                login = await client.post(
                    f"{base}/api/v1/security/login",
                    json={
                        "username": self.settings.superset_username,
                        "password": self.settings.superset_password,
                        "provider": "db",
                        "refresh": True,
                    },
                )
                login.raise_for_status()
                access = login.json().get("access_token")
                dataset_ids = [
                    item.strip()
                    for item in (self.settings.superset_allowed_dataset_ids or "").split(",")
                    if item.strip()
                ]
                guest_payload: dict[str, Any] = {
                    "resources": [{"type": "dashboard", "id": dashboard_id}],
                    "rls": [{"clause": f"tenant_id = '{ctx.tenant_id}'"}],
                    "user": {
                        "username": ctx.user_id,
                        "first_name": ctx.user_id,
                        "last_name": "eaip",
                    },
                }
                if dataset_ids:
                    # PRD §5.3: bind allowed_dataset_ids so clients cannot widen scope.
                    guest_payload["rls"] = [
                        {
                            "clause": f"tenant_id = '{ctx.tenant_id}'",
                            "dataset": int(ds_id) if ds_id.isdigit() else ds_id,
                        }
                        for ds_id in dataset_ids
                    ]
                    guest_payload["resources"].extend(
                        {"type": "dataset", "id": ds_id} for ds_id in dataset_ids
                    )
                guest = await client.post(
                    f"{base}/api/v1/security/guest_token/",
                    headers={"Authorization": f"Bearer {access}"},
                    json=guest_payload,
                )
                guest.raise_for_status()
                token = guest.json().get("token") or guest.json().get("guest_token")
                if not token:
                    raise RuntimeError("Superset guest_token response missing token")
                return SupersetEmbedSession(
                    dashboard_id=dashboard_id,
                    guest_token=str(token),
                    expires_in_seconds=300,
                )
        except Exception as exc:  # noqa: BLE001
            if should_use_fake_superset(self.settings):
                logger.warning(
                    "Superset unavailable (%s); returning fake guest token", exc
                )
                token = mint_fake_guest_token(
                    dashboard_id,
                    str(ctx.tenant_id),
                    self.settings.superset_guest_secret,
                )
                return SupersetEmbedSession(
                    dashboard_id=dashboard_id,
                    guest_token=token,
                    expires_in_seconds=300,
                )
            raise


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


# Allow tests to clear metrics cache.
def clear_metrics_cache() -> None:
    load_metrics_catalog.cache_clear()
