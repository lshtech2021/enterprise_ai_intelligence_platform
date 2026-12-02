"""Re-ingest failed/pending documents without re-uploading bytes."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from eaip_api.services.documents import DocumentService
from eaip_api.settings import Settings
from eaip_domain.context import TenantContext


def _ctx() -> TenantContext:
    return TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="dev-user",
        principals=["user:dev-user"],
        trace_id="test-trace",
    )


@pytest.mark.asyncio
async def test_reingest_failed_document_queues_job() -> None:
    ctx = _ctx()
    doc_id = uuid4()
    doc = SimpleNamespace(
        id=doc_id,
        tenant_id=ctx.tenant_id,
        workspace_id=ctx.workspace_id,
        status="failed",
        version=1,
        s3_uri="s3://eaip-documents/t/w/d/filing.htm",
        mime_type="text/html",
        acl_principals=list(ctx.principals),
        metadata_={"filename": "filing.htm", "ingest_error": "Docling down"},
    )
    session = MagicMock()
    session.get = AsyncMock(return_value=doc)
    session.flush = AsyncMock()
    session.refresh = AsyncMock()

    service = DocumentService(
        session,
        settings=Settings(async_ingest=True, temporal_host="", valkey_url=""),
        storage=MagicMock(),
    )
    out_doc, job_id, req = await service.prepare_reingest(ctx, doc_id)

    assert out_doc.status == "pending"
    assert "ingest_error" not in (out_doc.metadata_ or {})
    assert job_id
    assert req.document_id == doc_id
    assert req.s3_uri == doc.s3_uri
    assert req.mime_type == "text/html"


@pytest.mark.asyncio
async def test_reingest_rejects_ready_document() -> None:
    ctx = _ctx()
    doc_id = uuid4()
    doc = SimpleNamespace(
        id=doc_id,
        tenant_id=ctx.tenant_id,
        workspace_id=ctx.workspace_id,
        status="ready",
        version=1,
        s3_uri="s3://eaip-documents/t/w/d/memo.txt",
        mime_type="text/plain",
        acl_principals=list(ctx.principals),
        metadata_={},
    )
    session = MagicMock()
    session.get = AsyncMock(return_value=doc)

    service = DocumentService(
        session,
        settings=Settings(async_ingest=True, valkey_url=""),
        storage=MagicMock(),
    )
    with pytest.raises(ValueError, match="failed|pending"):
        await service.prepare_reingest(ctx, doc_id)


@pytest.mark.asyncio
async def test_reingest_missing_document() -> None:
    ctx = _ctx()
    session = MagicMock()
    session.get = AsyncMock(return_value=None)
    service = DocumentService(
        session,
        settings=Settings(async_ingest=True, valkey_url=""),
        storage=MagicMock(),
    )
    with pytest.raises(LookupError):
        await service.prepare_reingest(ctx, uuid4())
