"""Workspace list ensures tenant/workspace rows exist for the caller."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from eaip_api.routes.workspaces import list_workspaces
from eaip_domain.context import TenantContext


@pytest.mark.asyncio
async def test_list_workspaces_creates_missing_workspace() -> None:
    tenant_id = uuid4()
    workspace_id = uuid4()
    ctx = TenantContext(
        tenant_id=tenant_id,
        workspace_id=workspace_id,
        user_id="dev-user",
        principals=["user:dev-user"],
        trace_id="t",
    )

    session = MagicMock()
    session.get = AsyncMock(return_value=None)
    session.add = MagicMock()
    session.flush = AsyncMock()

    empty = MagicMock()
    empty.scalars.return_value.all.return_value = []
    session.execute = AsyncMock(return_value=empty)

    # After flush, second path appends the created workspace via local list
    rows = await list_workspaces(ctx=ctx, session=session)
    assert any(r.id == workspace_id for r in rows)
    assert session.add.call_count >= 2  # tenant + workspace
