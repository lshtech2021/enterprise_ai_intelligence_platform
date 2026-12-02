"""Temporal workflow + activities for async document ingest."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

from eaip_api.db.session import AsyncSessionLocal, apply_tenant_gucs
from eaip_api.providers.docling_pgvector import DoclingPgVectorProvider
from eaip_api.providers.ingest_queue import set_job_status
from eaip_api.settings import get_settings
from eaip_api.storage.s3 import S3Storage
from eaip_domain.context import TenantContext
from eaip_integration.knowledge import DocumentIngestRequest

try:
    from temporalio import activity, workflow
except ImportError:  # pragma: no cover - optional dependency
    activity = None  # type: ignore[assignment]
    workflow = None  # type: ignore[assignment]


@dataclass
class IngestWorkflowInput:
    document_id: str
    job_id: str
    s3_uri: str
    mime_type: str
    acl_principals: list[str]
    tenant_id: str
    workspace_id: str
    user_id: str
    principals: list[str]
    trace_id: str
    filename: str = ""


if activity is not None:

    @activity.defn(name="ingest_document_activity")
    async def ingest_document_activity(payload: dict[str, Any]) -> dict[str, Any]:
        settings = get_settings()
        document_id = UUID(payload["document_id"])
        job_id = payload["job_id"]
        ctx = TenantContext(
            tenant_id=UUID(payload["tenant_id"]),
            workspace_id=UUID(payload["workspace_id"]),
            user_id=payload["user_id"],
            principals=list(payload.get("principals") or []),
            trace_id=payload.get("trace_id") or "temporal",
        )
        req = DocumentIngestRequest(
            document_id=document_id,
            version=1,
            s3_uri=payload["s3_uri"],
            mime_type=payload["mime_type"],
            acl_principals=list(payload.get("acl_principals") or ctx.principals),
            metadata={"filename": payload.get("filename") or ""},
        )
        set_job_status(
            job_id, status="processing", document_id=document_id, settings=settings
        )
        session = AsyncSessionLocal()
        try:
            await apply_tenant_gucs(session, ctx)
            provider = DoclingPgVectorProvider(
                session, settings, S3Storage(settings)
            )
            await provider.ingest_document(ctx, req)
            await session.commit()
            set_job_status(
                job_id, status="ready", document_id=document_id, settings=settings
            )
            return {"status": "ready", "document_id": str(document_id)}
        except Exception as exc:
            await session.rollback()
            set_job_status(
                job_id,
                status="failed",
                document_id=document_id,
                error=str(exc)[:500],
                settings=settings,
            )
            raise
        finally:
            await session.close()


if workflow is not None:

    @workflow.defn(name="DocumentIngestWorkflow")
    class DocumentIngestWorkflow:
        def __init__(self) -> None:
            self._approval: dict[str, Any] | None = None

        @workflow.signal(name="human_approval")
        def human_approval(self, payload: dict[str, Any]) -> None:
            self._approval = payload

        @workflow.run
        async def run(self, payload: dict[str, Any]) -> dict[str, Any]:
            return await workflow.execute_activity(
                "ingest_document_activity",
                payload,
                start_to_close_timeout=timedelta(minutes=30),
            )
