"""Workspace listing for authenticated tenants (UI-01)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from eaip_api.auth.oidc import get_tenant_context
from eaip_api.db.models import Tenant, Workspace
from eaip_api.db.session import get_db
from eaip_domain.context import TenantContext

router = APIRouter()


class WorkspaceOut(BaseModel):
    id: UUID
    name: str
    tenant_id: UUID


@router.get("/api/v1/workspaces", response_model=list[WorkspaceOut])
async def list_workspaces(
    ctx: TenantContext = Depends(get_tenant_context),
    session: AsyncSession = Depends(get_db),
) -> list[WorkspaceOut]:
    """Return workspaces for the caller's tenant; ensure current workspace exists."""
    tenant = await session.get(Tenant, ctx.tenant_id)
    if tenant is None:
        session.add(Tenant(id=ctx.tenant_id, name=f"Tenant {ctx.tenant_id}"))
        await session.flush()

    result = await session.execute(
        select(Workspace)
        .where(Workspace.tenant_id == ctx.tenant_id)
        .order_by(Workspace.name)
    )
    rows = list(result.scalars().all())

    if not any(w.id == ctx.workspace_id for w in rows):
        ws = Workspace(
            id=ctx.workspace_id,
            tenant_id=ctx.tenant_id,
            name=f"Workspace {str(ctx.workspace_id)[:8]}",
        )
        session.add(ws)
        await session.flush()
        rows.append(ws)

    return [
        WorkspaceOut(id=w.id, name=w.name, tenant_id=w.tenant_id) for w in rows
    ]
