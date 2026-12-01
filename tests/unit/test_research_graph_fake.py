"""Unit tests for ResearchReportGraph with fake LLM + fake knowledge (AGENT-01)."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest

from eaip_agent.graph import ResearchReportGraph
from eaip_domain.context import TenantContext
from eaip_integration.knowledge import CitationChunk, DocumentIngestRequest


class FakeKnowledge:
    def __init__(self, chunks: list[CitationChunk]) -> None:
        self.chunks = chunks

    async def ingest_document(self, ctx: TenantContext, req: DocumentIngestRequest) -> str:
        return "job"

    async def retrieve(
        self,
        ctx: TenantContext,
        query: str,
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[CitationChunk]:
        return self.chunks[:top_k]

    async def delete_document(self, ctx: TenantContext, document_id: Any) -> None:
        return None


def _ctx() -> TenantContext:
    return TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="u-agent",
        principals=["user:u-agent", "workspace:w1"],
        trace_id="trace-agent",
    )


@pytest.mark.asyncio
async def test_graph_produces_cited_report(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EAIP_FAKE_LLM", "1")
    doc_id = uuid4()
    chunk_id = uuid4()
    chunks = [
        CitationChunk(
            document_id=doc_id,
            chunk_id=chunk_id,
            document_title="Ops Memo",
            page_number=3,
            section_path="2.1",
            content="Revenue dipped after the outage in region west.",
            score=0.91,
        )
    ]
    graph = ResearchReportGraph(
        knowledge=FakeKnowledge(chunks),
        analytics=None,
        fake_llm=True,
    )
    report = await graph.ainvoke(_ctx(), "Why did revenue drop?")
    assert report["title"]
    assert report["summary"]
    assert report["sections"]
    assert len(report["citations"]) == 1
    cit = report["citations"][0]
    assert cit["chunk_id"] == str(chunk_id)
    assert cit["document_id"] == str(doc_id)
    assert cit["page_number"] == 3
    assert "Revenue dipped" in cit["quote"]


@pytest.mark.asyncio
async def test_citation_verification_drops_hallucinated_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EAIP_FAKE_LLM", "1")
    real_chunk = uuid4()
    fake_chunk = uuid4()
    chunks = [
        CitationChunk(
            document_id=uuid4(),
            chunk_id=real_chunk,
            document_title="Policy",
            page_number=1,
            section_path=None,
            content="Authorized access only.",
            score=0.8,
        )
    ]
    graph = ResearchReportGraph(
        knowledge=FakeKnowledge(chunks),
        analytics=None,
        fake_llm=True,
    )

    # Inject a hallucinated citation into draft via a patched synthesize path.
    original_synthesize = graph.synthesize

    async def synthesize_with_hallucination(state):
        out = await original_synthesize(state)
        draft = dict(out["draft_report"])
        draft["citations"] = list(draft.get("citations") or []) + [
            {
                "document_id": str(uuid4()),
                "chunk_id": str(fake_chunk),
                "page_number": 99,
                "quote": "hallucinated",
                "document_title": "Nope",
            }
        ]
        return {"draft_report": draft, "citations": draft["citations"]}

    graph.synthesize = synthesize_with_hallucination  # type: ignore[method-assign]
    # Rebuild graph so node binding picks up the patched method.
    graph._graph = graph._build()

    report = await graph.ainvoke(_ctx(), "What is the policy?")
    ids = {c["chunk_id"] for c in report["citations"]}
    assert str(real_chunk) in ids
    assert str(fake_chunk) not in ids


@pytest.mark.asyncio
async def test_citation_verification_deduplicates_repeated_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EAIP_FAKE_LLM", "1")
    doc_id = uuid4()
    chunk_id = uuid4()
    chunks = [
        CitationChunk(
            document_id=doc_id,
            chunk_id=chunk_id,
            document_title="10-K",
            page_number=None,
            section_path=None,
            content="Total net sales were $478,834 million.",
            score=0.95,
        )
    ]
    graph = ResearchReportGraph(
        knowledge=FakeKnowledge(chunks),
        analytics=None,
        fake_llm=True,
    )

    original_synthesize = graph.synthesize

    async def synthesize_with_duplicate(state):
        out = await original_synthesize(state)
        draft = dict(out["draft_report"])
        citations = list(draft.get("citations") or [])
        draft["citations"] = citations + citations
        return {"draft_report": draft, "citations": draft["citations"]}

    graph.synthesize = synthesize_with_duplicate  # type: ignore[method-assign]
    graph._graph = graph._build()

    report = await graph.ainvoke(_ctx(), "What were total net sales?")
    assert len(report["citations"]) == 1
    assert report["citations"][0]["chunk_id"] == str(chunk_id)
