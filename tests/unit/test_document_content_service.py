"""Unit tests for authenticated document content loading."""

from __future__ import annotations

from uuid import uuid4

import pytest

from eaip_api.services.documents import DocumentService
from eaip_domain.context import TenantContext


class _Doc:
    def __init__(self) -> None:
        self.id = uuid4()
        self.tenant_id = uuid4()
        self.workspace_id = uuid4()
        self.title = "Ops Memo"
        self.s3_uri = "s3://eaip-documents/t/w/d/memo.pdf"
        self.mime_type = "application/pdf"


@pytest.mark.asyncio
async def test_get_document_content_returns_none_when_missing() -> None:
    class _FakeSession:
        async def get(self, *_args, **_kwargs):
            return None

    service = DocumentService(session=_FakeSession())  # type: ignore[arg-type]
    ctx = TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="tester",
        principals=["user:tester"],
        trace_id="t",
    )
    assert await service.get_document_content(ctx, uuid4()) is None


@pytest.mark.asyncio
async def test_get_document_content_loads_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = _Doc()

    class _FakeSession:
        async def get(self, *_args, **_kwargs):
            return doc

    class _FakeStorage:
        def get_object(self, key: str) -> tuple[bytes, str | None]:
            assert key.endswith("memo.pdf")
            return b"%PDF-1.4", "application/pdf"

    service = DocumentService(session=_FakeSession())  # type: ignore[arg-type]
    service.storage = _FakeStorage()  # type: ignore[assignment]
    ctx = TenantContext(
        tenant_id=doc.tenant_id,
        workspace_id=doc.workspace_id,
        user_id="tester",
        principals=["user:tester"],
        trace_id="t",
    )
    payload = await service.get_document_content(ctx, doc.id)
    assert payload is not None
    assert payload["data"].startswith(b"%PDF")
    assert payload["mime_type"] == "application/pdf"
    assert payload["filename"] == "memo.pdf"
