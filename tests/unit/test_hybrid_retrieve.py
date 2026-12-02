"""Hybrid vector + BM25 retrieve with RRF and document filters."""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from eaip_api.providers.docling_pgvector import DoclingPgVectorProvider
from eaip_api.settings import Settings
from eaip_domain.context import TenantContext


def _ctx() -> TenantContext:
    return TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="dev-user",
        principals=["user:dev-user", "workspace:ops"],
        trace_id="test-trace",
    )


class _Result:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


@pytest.mark.asyncio
async def test_hybrid_retrieve_rrf_ranks_bm25_hit_high() -> None:
    doc_id = uuid4()
    table_id = uuid4()
    neighbor_id = uuid4()

    other_id = uuid4()
    vector_rows = [
        {
            "document_id": doc_id,
            "chunk_id": neighbor_id,
            "document_title": "10-K",
            "page_number": 1,
            "section_path": "Other",
            "content": "general discussion of markets",
            "score": 0.9,
        },
        {
            "document_id": doc_id,
            "chunk_id": table_id,
            "document_title": "10-K",
            "page_number": 2,
            "section_path": "Item 8 > Net Sales",
            "content": "| Services (1) | 123,301 |",
            "score": 0.5,
        },
        {
            "document_id": doc_id,
            "chunk_id": other_id,
            "document_title": "10-K",
            "page_number": 3,
            "section_path": "Misc",
            "content": "unrelated footnote boilerplate",
            "score": 0.4,
        },
    ]
    # Exact line-item ranks first in BM25; semantic neighbor is buried.
    bm25_rows = [
        {
            "document_id": doc_id,
            "chunk_id": table_id,
            "document_title": "10-K",
            "page_number": 2,
            "section_path": "Item 8 > Net Sales",
            "content": "| Services (1) | 123,301 |",
            "score": 0.8,
        },
        {
            "document_id": doc_id,
            "chunk_id": other_id,
            "document_title": "10-K",
            "page_number": 3,
            "section_path": "Misc",
            "content": "unrelated footnote boilerplate",
            "score": 0.2,
        },
        {
            "document_id": doc_id,
            "chunk_id": neighbor_id,
            "document_title": "10-K",
            "page_number": 1,
            "section_path": "Other",
            "content": "general discussion of markets",
            "score": 0.1,
        },
    ]

    session = MagicMock()
    session.execute = AsyncMock(side_effect=[_Result(vector_rows), _Result(bm25_rows)])

    provider = DoclingPgVectorProvider(session, settings=Settings(), storage=MagicMock())
    provider._embed_texts = AsyncMock(return_value=[[0.1] * 8])  # type: ignore[method-assign]

    hits = await provider.retrieve(_ctx(), "Services 123,301 net sales", top_k=2)
    assert hits
    assert hits[0].chunk_id == table_id


@pytest.mark.asyncio
async def test_retrieve_honors_document_id_filter() -> None:
    session = MagicMock()
    session.execute = AsyncMock(return_value=_Result([]))
    provider = DoclingPgVectorProvider(session, settings=Settings(), storage=MagicMock())
    provider._embed_texts = AsyncMock(return_value=[[0.1] * 8])  # type: ignore[method-assign]

    doc_id = uuid4()
    await provider.retrieve(
        _ctx(),
        "query",
        top_k=5,
        filters={"document_id": doc_id},
    )

    # Both vector and bm25 queries should bind document_id
    assert session.execute.await_count == 2
    for call in session.execute.await_args_list:
        params = call.args[1] if len(call.args) > 1 else call.kwargs.get("parameters")
        # sqlalchemy text() execute uses second positional or params=
        bound = call.args[1] if len(call.args) > 1 else call.kwargs
        if not isinstance(bound, dict):
            bound = call.kwargs
        assert bound["document_id"] == str(doc_id)
