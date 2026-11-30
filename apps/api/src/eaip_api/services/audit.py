"""Audit log writer."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from eaip_api.db.models import AuditLog
from eaip_domain.context import TenantContext


async def write_audit(
    session: AsyncSession,
    ctx: TenantContext,
    action: str,
    resource_type: str,
    resource_id: str | UUID,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an audit_logs row for the current tenant/user."""
    entry = AuditLog(
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        details=details or {},
    )
    session.add(entry)
    await session.flush()
    return entry
