"""WorkflowProvider factory: Temporal when host set, else in-memory."""

from __future__ import annotations

from uuid import uuid4

import pytest

from eaip_api.providers.workflow import (
    InMemoryWorkflowProvider,
    TemporalWorkflowProvider,
    clear_workflow_runs,
    get_workflow_provider,
)
from eaip_api.settings import Settings
from eaip_domain.context import TenantContext


def _ctx() -> TenantContext:
    return TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="user-1",
        principals=["workspace:a"],
        trace_id="trace-1",
    )


def test_factory_defaults_to_in_memory() -> None:
    provider = get_workflow_provider(Settings(temporal_host=""))
    assert isinstance(provider, InMemoryWorkflowProvider)


def test_factory_temporal_when_host_set() -> None:
    provider = get_workflow_provider(Settings(temporal_host="temporal:7233"))
    assert isinstance(provider, TemporalWorkflowProvider)


@pytest.mark.asyncio
async def test_in_memory_start_and_approval_idempotent() -> None:
    clear_workflow_runs()
    provider = InMemoryWorkflowProvider()
    ctx = _ctx()
    first = await provider.start_workflow(
        ctx, "DocumentIngestWorkflow", "key-1", {"document_id": "d1"}
    )
    second = await provider.start_workflow(
        ctx, "DocumentIngestWorkflow", "key-1", {"document_id": "d1"}
    )
    assert first.run_id == second.run_id
    assert first.status == "running"

    approval_id = uuid4()
    await provider.submit_human_approval(
        ctx, first.run_id, approval_id, approved=True, comment="ok"
    )
    with pytest.raises(KeyError):
        await provider.submit_human_approval(
            ctx, "missing", approval_id, approved=False
        )
