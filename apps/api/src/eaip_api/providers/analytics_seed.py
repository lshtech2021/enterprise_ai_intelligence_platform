"""Apply analytics schema / views / RLS seed for local single-DB mode."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

_SEED_SQL = (
    Path(__file__).resolve().parents[5] / "deploy" / "docker" / "postgres" / "analytics-seed.sql"
)


def _load_seed_sql() -> str:
    path = _SEED_SQL
    if not path.is_file():
        alt = Path("deploy/docker/postgres/analytics-seed.sql")
        path = alt if alt.is_file() else path
    return path.read_text(encoding="utf-8")


async def apply_analytics_seed(
    session: AsyncSession | AsyncEngine,
    *,
    sample_tenant_id: UUID | None = None,
) -> None:
    """
    Create schema analytics + fact/views + RLS in the connected database.

    When sample_tenant_id is provided, upserts a few demo KPI rows.
    """
    sql = _load_seed_sql()
    if isinstance(session, AsyncSession):
        for stmt in _split_sql(sql):
            await session.execute(text(stmt))
        if sample_tenant_id is not None:
            await _insert_sample(session, sample_tenant_id)
        await session.commit()
    else:
        async with session.begin() as conn:
            for stmt in _split_sql(sql):
                await conn.execute(text(stmt))
            if sample_tenant_id is not None:
                await _insert_sample_conn(conn, sample_tenant_id)


def _split_sql(sql: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    for line in sql.splitlines():
        if line.strip().startswith("--"):
            continue
        buf.append(line)
        if line.rstrip().endswith(";"):
            chunk = "\n".join(buf).strip()
            if chunk:
                parts.append(chunk)
            buf = []
    trailing = "\n".join(buf).strip()
    if trailing:
        parts.append(trailing)
    return parts


async def _insert_sample(session: AsyncSession, tenant_id: UUID) -> None:
    await session.execute(
        text(
            """
            INSERT INTO analytics.fact_ops_kpis (tenant_id, metric_date, revenue, incidents)
            VALUES
              (:tid, CURRENT_DATE - 2, 1000.00, 1),
              (:tid, CURRENT_DATE - 1, 1200.50, 0),
              (:tid, CURRENT_DATE, 980.25, 2)
            ON CONFLICT (tenant_id, metric_date) DO UPDATE
            SET revenue = EXCLUDED.revenue, incidents = EXCLUDED.incidents
            """
        ),
        {"tid": tenant_id},
    )


async def _insert_sample_conn(conn, tenant_id: UUID) -> None:
    await conn.execute(
        text(
            """
            INSERT INTO analytics.fact_ops_kpis (tenant_id, metric_date, revenue, incidents)
            VALUES
              (:tid, CURRENT_DATE - 2, 1000.00, 1),
              (:tid, CURRENT_DATE - 1, 1200.50, 0),
              (:tid, CURRENT_DATE, 980.25, 2)
            ON CONFLICT (tenant_id, metric_date) DO UPDATE
            SET revenue = EXCLUDED.revenue, incidents = EXCLUDED.incidents
            """
        ),
        {"tid": tenant_id},
    )
