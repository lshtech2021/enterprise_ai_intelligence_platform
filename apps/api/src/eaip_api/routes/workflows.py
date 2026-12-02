"""Workflow trigger / approval routes (Temporal or in-memory)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from eaip_api.auth.oidc import get_tenant_context
from eaip_api.providers.workflow import get_workflow_provider
from eaip_api.settings import Settings, get_settings
from eaip_domain.context import TenantContext
from eaip_integration.workflow import WorkflowTriggerResult

router = APIRouter()


class StartWorkflowRequest(BaseModel):
    workflow_name: str = Field(min_length=1, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=256)
    payload: dict[str, Any] = Field(default_factory=dict)


class ApprovalRequest(BaseModel):
    approval_id: UUID
    approved: bool
    comment: str | None = None


@router.post("/api/v1/workflows/start", response_model=WorkflowTriggerResult)
async def start_workflow(
    body: StartWorkflowRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    settings: Settings = Depends(get_settings),
) -> WorkflowTriggerResult:
    provider = get_workflow_provider(settings)
    return await provider.start_workflow(
        ctx,
        body.workflow_name,
        body.idempotency_key,
        body.payload,
    )


@router.post("/api/v1/workflows/{run_id}/approvals")
async def submit_approval(
    run_id: str,
    body: ApprovalRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    provider = get_workflow_provider(settings)
    try:
        await provider.submit_human_approval(
            ctx,
            run_id,
            body.approval_id,
            body.approved,
            body.comment,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"status": "ok", "run_id": run_id}
