"""Async SQLAlchemy engine and tenant-scoped session dependency."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from eaip_api.auth.oidc import get_tenant_context
from eaip_api.settings import get_settings
from eaip_domain.context import TenantContext

_settings = get_settings()
engine = create_async_engine(_settings.database_url, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


def _escape_setting(value: str) -> str:
    return value.replace("'", "''")


async def apply_tenant_gucs(session: AsyncSession, ctx: TenantContext) -> None:
    """SET LOCAL app.tenant_id / app.principals for RLS policies."""
    tenant_id = _escape_setting(str(ctx.tenant_id))
    principals = _escape_setting(",".join(ctx.principals))
    await session.execute(text(f"SET LOCAL app.tenant_id = '{tenant_id}'"))
    await session.execute(text(f"SET LOCAL app.principals = '{principals}'"))


async def get_db_session(ctx: TenantContext) -> AsyncGenerator[AsyncSession, None]:
    """Open an AsyncSession, inject tenant GUCs, yield, then commit/rollback."""
    session = AsyncSessionLocal()
    try:
        await apply_tenant_gucs(session, ctx)
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def get_db(
    ctx: TenantContext = Depends(get_tenant_context),
) -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: tenant-aware DB session."""
    async for session in get_db_session(ctx):
        yield session
