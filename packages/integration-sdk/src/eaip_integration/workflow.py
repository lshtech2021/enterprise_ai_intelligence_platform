"""WorkflowProvider contract (PRD §4.D)."""

from typing import Any, Protocol
from uuid import UUID

from pydantic import BaseModel

from eaip_domain.context import TenantContext


class WorkflowTriggerResult(BaseModel):
    run_id: str
    status: str


class WorkflowProvider(Protocol):
    async def start_workflow(
        self,
        ctx: TenantContext,
        workflow_name: str,
        idempotency_key: str,
        payload: dict[str, Any],
    ) -> WorkflowTriggerResult:
        ...

    async def submit_human_approval(
        self,
        ctx: TenantContext,
        run_id: str,
        approval_id: UUID,
        approved: bool,
        comment: str | None = None,
    ) -> None:
        """Signals paused workflow (e.g., Temporal signal) with audited approver identity."""
        ...
