"""Docling failures must surface actionable reasons for HTML ingest."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import httpx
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


def _html_req() -> DocumentIngestRequest:
    return DocumentIngestRequest(
        document_id=uuid4(),
        version=1,
        s3_uri="s3://eaip-documents/t/w/d/filing.htm",
        mime_type="text/html",
        acl_principals=["user:dev-user"],
        metadata={"filename": "filing.htm"},
    )


class _FakeAsyncClient:
    def __init__(self, *args, **kwargs) -> None:
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, url: str):
        if url.endswith("/ready"):
            return httpx.Response(503, json={"detail": "Background queue processor is not running."})
        if url.endswith("/health"):
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(404)

    async def post(self, *args, **kwargs):
        raise AssertionError("convert must not run when readiness failed")


@pytest.mark.asyncio
async def test_html_ingest_includes_docling_ready_failure_reason() -> None:
    session = MagicMock()
    session.flush = AsyncMock()
    doc = SimpleNamespace(status="pending", metadata_={})
    session.get = AsyncMock(return_value=doc)
    storage = MagicMock()
    storage.get_bytes = MagicMock(return_value=b"<html></html>")

    provider = DoclingPgVectorProvider(
        session, settings=Settings(docling_base_url="http://docling.test"), storage=storage
    )

    with patch("eaip_api.providers.docling_pgvector.httpx.AsyncClient", _FakeAsyncClient):
        with pytest.raises(RuntimeError, match=r"Docling.*ready|queue processor|503") as exc:
            await provider.ingest_document(_ctx(), _html_req())
    assert "fallback" in str(exc.value).lower() or "HTML" in str(exc.value)
