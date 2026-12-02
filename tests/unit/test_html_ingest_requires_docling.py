"""HTML/HTM ingest must not silently fall back to raw XBRL/HTML."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from eaip_api.providers.docling_pgvector import DoclingPgVectorProvider
from eaip_api.settings import Settings
from eaip_domain.context import TenantContext
from eaip_integration.knowledge import DocumentIngestRequest


def _ctx() -> TenantContext:
    return TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="dev-user",
        principals=["user:dev-user"],
        trace_id="test-trace",
    )


@pytest.mark.asyncio
async def test_html_ingest_fails_when_docling_unavailable() -> None:
    session = MagicMock()
    session.flush = AsyncMock()
    doc = SimpleNamespace(status="pending", metadata_={})
    session.get = AsyncMock(return_value=doc)

    provider = DoclingPgVectorProvider(session, settings=Settings(), storage=MagicMock())
    provider._try_docling = AsyncMock(return_value=(None, "unreachable"))  # type: ignore[method-assign]

    req = DocumentIngestRequest(
        document_id=uuid4(),
        version=1,
        s3_uri="s3://eaip-documents/tenant/aapl-20260926.htm",
        mime_type="text/html",
        acl_principals=["user:dev-user"],
        metadata={"filename": "aapl-20260926.htm"},
    )

    with pytest.raises(RuntimeError, match="Docling"):
        await provider.ingest_document(_ctx(), req)


@pytest.mark.asyncio
async def test_plain_text_still_allows_offline_parse() -> None:
    session = MagicMock()
    session.flush = AsyncMock()
    doc = SimpleNamespace(status="pending", metadata_={})
    session.get = AsyncMock(return_value=doc)

    provider = DoclingPgVectorProvider(session, settings=Settings(), storage=MagicMock())
    provider._try_docling = AsyncMock(return_value=(None, "unreachable"))  # type: ignore[method-assign]
    provider._offline_parse = MagicMock(return_value="plain memo text")  # type: ignore[method-assign]
    provider._replace_pages = AsyncMock()  # type: ignore[method-assign]
    provider._embed_texts = AsyncMock(return_value=[[0.1] * 8])  # type: ignore[method-assign]
    provider._replace_chunks = AsyncMock()  # type: ignore[method-assign]

    req = DocumentIngestRequest(
        document_id=uuid4(),
        version=1,
        s3_uri="s3://eaip-documents/tenant/memo.txt",
        mime_type="text/plain",
        acl_principals=["user:dev-user"],
    )

    job_id = await provider.ingest_document(_ctx(), req)
    assert job_id
    assert doc.metadata_.get("ingest_parser") == "offline"
    assert doc.status == "ready"


@pytest.mark.asyncio
async def test_docling_success_records_parser_metadata() -> None:
    session = MagicMock()
    session.flush = AsyncMock()
    doc = SimpleNamespace(status="pending", metadata_={})
    session.get = AsyncMock(return_value=doc)

    provider = DoclingPgVectorProvider(session, settings=Settings(), storage=MagicMock())
    provider._try_docling = AsyncMock(
        return_value=(("# Item 8\n\nHello", {}), None)
    )  # type: ignore[method-assign]
    provider._replace_pages = AsyncMock()  # type: ignore[method-assign]
    provider._embed_texts = AsyncMock(return_value=[[0.1] * 8])  # type: ignore[method-assign]
    provider._replace_chunks = AsyncMock()  # type: ignore[method-assign]

    req = DocumentIngestRequest(
        document_id=uuid4(),
        version=1,
        s3_uri="s3://eaip-documents/tenant/aapl.htm",
        mime_type="text/html",
        acl_principals=["user:dev-user"],
    )

    await provider.ingest_document(_ctx(), req)
    assert doc.metadata_.get("ingest_parser") == "docling"
