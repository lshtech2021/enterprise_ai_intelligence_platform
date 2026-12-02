"""Ingestion failures must surface the original error, not a masked flush error."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from eaip_api.providers.docling_pgvector import DoclingPgVectorProvider
from eaip_api.settings import Settings
from eaip_domain.context import TenantContext
from eaip_integration.knowledge import DocumentIngestRequest


async def test_ingest_failure_does_not_flush_failed_status() -> None:
    session = MagicMock()
    session.flush = AsyncMock()
    session.get = AsyncMock(return_value=SimpleNamespace(status="pending", metadata_={}))

    provider = DoclingPgVectorProvider(session, settings=Settings(), storage=MagicMock())
    provider._extract_markdown = AsyncMock(return_value=("some text", "offline", {}))  # type: ignore[method-assign]
    provider._replace_pages = AsyncMock()  # type: ignore[method-assign]
    provider._embed_texts = AsyncMock(side_effect=RuntimeError("embedding failed"))  # type: ignore[method-assign]

    ctx = TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="dev-user",
        principals=["user:dev-user"],
        trace_id="test-trace",
    )
    req = DocumentIngestRequest(
        document_id=uuid4(),
        version=1,
        s3_uri="s3://eaip-documents/test/doc",
        mime_type="text/plain",
        acl_principals=["user:dev-user"],
    )

    with pytest.raises(RuntimeError, match="embedding failed"):
        await provider.ingest_document(ctx, req)

    # Only the initial "processing" flush. A second flush on the failed
    # transaction would mask the original error with InFailedSQLTransactionError.
    assert session.flush.await_count == 1
