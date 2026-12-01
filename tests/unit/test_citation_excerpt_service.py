"""Unit tests for citation excerpt lookup helpers."""

from __future__ import annotations

from uuid import uuid4

import pytest

from eaip_api.services.documents import DocumentService
from eaip_domain.context import TenantContext


@pytest.mark.asyncio
async def test_get_citation_excerpt_returns_none_for_missing_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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
    result = await service.get_citation_excerpt(ctx, uuid4(), page=1)
    assert result is None
