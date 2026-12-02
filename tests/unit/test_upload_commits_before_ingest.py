"""Async ingest must commit the document before BackgroundTasks run."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks

from eaip_api.routes.documents import upload_document
from eaip_api.settings import Settings
from eaip_domain.context import TenantContext


@pytest.mark.asyncio
async def test_upload_commits_before_scheduling_background_ingest() -> None:
    """
    FastAPI runs BackgroundTasks before request-scoped session post-yield commit.
    Without an explicit commit here, process_ingest_job opens a new session and
    cannot see the document (ValueError: Document … not found).
    """
    order: list[str] = []

    tenant_id = uuid4()
    workspace_id = uuid4()
    doc_id = uuid4()
    ctx = TenantContext(
        tenant_id=tenant_id,
        workspace_id=workspace_id,
        user_id="user-1",
        principals=[f"workspace:{workspace_id}"],
        trace_id="trace-1",
    )

    session = MagicMock()
    session.commit = AsyncMock(side_effect=lambda: order.append("commit"))
    session.execute = AsyncMock()

    doc = SimpleNamespace(
        id=doc_id,
        title="f.pdf",
        mime_type="application/pdf",
        status="pending",
        version=1,
        s3_uri="s3://bucket/f.pdf",
        workspace_id=workspace_id,
        acl_principals=list(ctx.principals),
        metadata_={"filename": "f.pdf"},
    )

    service = MagicMock()
    service.session = session
    service.upload = AsyncMock(return_value=(doc, "job-1"))
    service.process_ingest_job = AsyncMock()

    background = BackgroundTasks()
    original_add = background.add_task

    def tracking_add_task(*args, **kwargs):
        order.append("add_task")
        return original_add(*args, **kwargs)

    background.add_task = tracking_add_task  # type: ignore[method-assign]

    file = MagicMock()
    file.read = AsyncMock(return_value=b"%PDF-1.4")
    file.content_type = "application/pdf"
    file.filename = "f.pdf"

    settings = Settings(
        async_ingest=True,
        temporal_host="",
        temporal_ingest=False,
    )

    await upload_document(
        background_tasks=background,
        file=file,
        ctx=ctx,
        service=service,
        settings=settings,
    )

    assert order == ["commit", "add_task"], (
        "document row must be committed before BackgroundTasks are scheduled"
    )
