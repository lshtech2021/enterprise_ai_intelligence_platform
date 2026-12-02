"""WorkflowProvider: Temporal when configured, else in-memory (tests/dev)."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID, uuid4

from eaip_api.settings import Settings, get_settings
from eaip_domain.context import TenantContext
from eaip_integration.workflow import WorkflowTriggerResult

logger = logging.getLogger(__name__)

# In-memory run registry for local/dev and unit tests.
_RUNS: dict[str, dict[str, Any]] = {}
_IDEMPOTENCY: dict[str, str] = {}


def clear_workflow_runs() -> None:
    _RUNS.clear()
    _IDEMPOTENCY.clear()


def list_workflow_runs() -> list[dict[str, Any]]:
    return list(_RUNS.values())


class InMemoryWorkflowProvider:
    """Records workflow starts in-memory; implements WorkflowProvider Protocol."""

    async def start_workflow(
        self,
        ctx: TenantContext,
        workflow_name: str,
        idempotency_key: str,
        payload: dict[str, Any],
    ) -> WorkflowTriggerResult:
        existing = _IDEMPOTENCY.get(idempotency_key)
        if existing and existing in _RUNS:
            run = _RUNS[existing]
            return WorkflowTriggerResult(run_id=run["run_id"], status=run["status"])

        run_id = str(uuid4())
        record = {
            "run_id": run_id,
            "status": "running",
            "workflow_name": workflow_name,
            "idempotency_key": idempotency_key,
            "tenant_id": str(ctx.tenant_id),
            "workspace_id": str(ctx.workspace_id),
            "user_id": ctx.user_id,
            "payload": payload,
            "approvals": [],
        }
        _RUNS[run_id] = record
        _IDEMPOTENCY[idempotency_key] = run_id
        return WorkflowTriggerResult(run_id=run_id, status="running")

    async def submit_human_approval(
        self,
        ctx: TenantContext,
        run_id: str,
        approval_id: UUID,
        approved: bool,
        comment: str | None = None,
    ) -> None:
        run = _RUNS.get(run_id)
        if run is None:
            raise KeyError(f"Unknown workflow run_id={run_id}")
        run["approvals"].append(
            {
                "approval_id": str(approval_id),
                "approved": approved,
                "comment": comment,
                "user_id": ctx.user_id,
            }
        )
        run["status"] = "approved" if approved else "rejected"


class TemporalWorkflowProvider:
    """Starts workflows on a Temporal cluster via the temporalio SDK."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _client_kwargs(self) -> dict[str, Any]:
        return {
            "target_host": self.settings.temporal_host,
            "namespace": self.settings.temporal_namespace,
        }

    async def start_workflow(
        self,
        ctx: TenantContext,
        workflow_name: str,
        idempotency_key: str,
        payload: dict[str, Any],
    ) -> WorkflowTriggerResult:
        try:
            from temporalio.client import Client  # type: ignore[import-untyped]
        except ImportError as exc:
            raise RuntimeError(
                "temporalio is not installed; pip install 'eaip[workflow]'"
            ) from exc

        client = await Client.connect(**self._client_kwargs())
        handle = await client.start_workflow(
            workflow_name,
            {
                **payload,
                "tenant_id": str(ctx.tenant_id),
                "workspace_id": str(ctx.workspace_id),
                "user_id": ctx.user_id,
                "principals": list(ctx.principals),
                "trace_id": ctx.trace_id,
            },
            id=idempotency_key,
            task_queue=self.settings.temporal_task_queue,
        )
        return WorkflowTriggerResult(run_id=handle.id, status="running")

    async def submit_human_approval(
        self,
        ctx: TenantContext,
        run_id: str,
        approval_id: UUID,
        approved: bool,
        comment: str | None = None,
    ) -> None:
        try:
            from temporalio.client import Client  # type: ignore[import-untyped]
        except ImportError as exc:
            raise RuntimeError(
                "temporalio is not installed; pip install 'eaip[workflow]'"
            ) from exc

        client = await Client.connect(**self._client_kwargs())
        handle = client.get_workflow_handle(run_id)
        await handle.signal(
            "human_approval",
            {
                "approval_id": str(approval_id),
                "approved": approved,
                "comment": comment,
                "user_id": ctx.user_id,
            },
        )


def get_workflow_provider(settings: Settings | None = None) -> Any:
    """Temporal when TEMPORAL_HOST is set; otherwise in-memory."""
    cfg = settings or get_settings()
    host = (cfg.temporal_host or "").strip()
    if host:
        return TemporalWorkflowProvider(cfg)
    return InMemoryWorkflowProvider()
