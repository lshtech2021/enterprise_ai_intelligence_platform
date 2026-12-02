"""LangGraph ResearchReportGraph: retrieve → optional SQL → synthesize → verify citations."""

from __future__ import annotations

import json
import logging
from typing import Any, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from eaip_agent.cite_text import citation_quote_from_content
from eaip_agent.llm import chat_completion, should_use_fake_llm
from eaip_agent.metrics_select import select_metric_for_question
from eaip_domain.context import TenantContext
from eaip_integration.knowledge import CitationChunk, KnowledgeProvider

logger = logging.getLogger(__name__)

EVIDENCE_CONTENT_MAX = 1500


class ResearchReportState(TypedDict, total=False):
    question: str
    # Serialized TenantContext fields (LangGraph state must be JSON-friendly).
    tenant_id: str
    workspace_id: str
    user_id: str
    principals: list[str]
    trace_id: str
    retrieved_chunks: list[dict[str, Any]]
    sql_result: dict[str, Any] | None
    draft_report: dict[str, Any]
    citations: list[dict[str, Any]]
    final_report: dict[str, Any]


def _ctx_from_state(state: ResearchReportState) -> TenantContext:
    return TenantContext(
        tenant_id=UUID(state["tenant_id"]),
        workspace_id=UUID(state["workspace_id"]),
        user_id=state["user_id"],
        principals=list(state.get("principals") or ["user:unknown"]),
        trace_id=state.get("trace_id") or "agent",
    )


def _chunk_to_dict(chunk: CitationChunk) -> dict[str, Any]:
    return {
        "document_id": str(chunk.document_id),
        "chunk_id": str(chunk.chunk_id),
        "document_title": chunk.document_title,
        "page_number": chunk.page_number,
        "section_path": chunk.section_path,
        "content": chunk.content,
        "score": chunk.score,
        "bbox": chunk.bbox,
    }


def _citation_from_chunk(chunk: dict[str, Any]) -> dict[str, Any]:
    quote = citation_quote_from_content(chunk.get("content"), max_len=280)
    return {
        "document_id": chunk["document_id"],
        "chunk_id": chunk["chunk_id"],
        "page_number": chunk.get("page_number"),
        "quote": quote,
        "document_title": chunk.get("document_title") or "",
    }


def report_to_markdown(report: dict[str, Any]) -> str:
    """Render structured report dict as markdown for S3 persistence."""
    lines = [
        f"# {report.get('title') or 'Research Report'}",
        "",
        report.get("summary") or "",
        "",
    ]
    for section in report.get("sections") or []:
        heading = section.get("heading") or "Section"
        body = section.get("body") or ""
        lines.extend([f"## {heading}", "", body, ""])
    citations = report.get("citations") or []
    if citations:
        lines.extend(["## Citations", ""])
        for i, cit in enumerate(citations, start=1):
            title = cit.get("document_title") or cit.get("document_id")
            page = cit.get("page_number")
            page_bit = f", p.{page}" if page is not None else ""
            quote = cit.get("quote") or ""
            lines.append(f"{i}. **{title}**{page_bit} (`{cit.get('chunk_id')}`)")
            if quote:
                lines.append(f"   > {quote}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


class ResearchReportGraph:
    """Compiles and runs the research report LangGraph."""

    def __init__(
        self,
        knowledge: KnowledgeProvider,
        analytics: Any | None = None,
        *,
        llm_api_base: str = "http://localhost:4000",
        llm_api_key: str = "",
        llm_model: str = "gpt-4o-mini",
        llm_thinking: str | None = None,
        fake_llm: bool | None = None,
        # Back-compat aliases
        litellm_base_url: str | None = None,
        litellm_api_key: str | None = None,
        model: str | None = None,
        top_k: int = 12,
    ) -> None:
        self.knowledge = knowledge
        self.analytics = analytics
        self.llm_api_base = litellm_base_url or llm_api_base
        self.llm_api_key = litellm_api_key if litellm_api_key is not None else llm_api_key
        self.llm_model = model or llm_model
        self.llm_thinking = llm_thinking
        self.fake_llm = fake_llm
        self.top_k = top_k
        self._graph = self._build()

    def _build(self):
        graph: StateGraph = StateGraph(ResearchReportState)
        graph.add_node("retrieve_docs", self.retrieve_docs)
        graph.add_node("optional_sql", self.optional_sql)
        graph.add_node("synthesize", self.synthesize)
        graph.add_node("verify_citations", self.verify_citations)
        graph.add_edge(START, "retrieve_docs")
        graph.add_edge("retrieve_docs", "optional_sql")
        graph.add_edge("optional_sql", "synthesize")
        graph.add_edge("synthesize", "verify_citations")
        graph.add_edge("verify_citations", END)
        return graph.compile()

    async def retrieve_docs(self, state: ResearchReportState) -> dict[str, Any]:
        ctx = _ctx_from_state(state)
        chunks = await self.knowledge.retrieve(ctx, state["question"], top_k=self.top_k)
        return {"retrieved_chunks": [_chunk_to_dict(c) for c in chunks]}

    async def optional_sql(self, state: ResearchReportState) -> dict[str, Any]:
        if self.analytics is None:
            return {"sql_result": None}
        ctx = _ctx_from_state(state)
        # Select an allowlisted metric from the question; skip quietly on errors.
        try:
            metrics = await self.analytics.list_semantic_metrics(ctx)
            metric = select_metric_for_question(state["question"], metrics)
            if metric is None:
                return {"sql_result": None}
            sql = f"SELECT * FROM {metric.sql_view}"
            result = await self.analytics.execute_validated_sql(ctx, sql, max_rows=50)
            return {
                "sql_result": {
                    "metric": metric.name,
                    "validated_sql": result.validated_sql,
                    "columns": result.columns,
                    "rows": result.rows,
                    "row_count": result.row_count,
                    "truncated": result.truncated,
                    "execution_ms": result.execution_ms,
                }
            }
        except Exception as exc:  # noqa: BLE001 — optional path must not fail the graph
            logger.info("optional_sql skipped: %s", exc)
            return {"sql_result": None}

    async def synthesize(self, state: ResearchReportState) -> dict[str, Any]:
        chunks = state.get("retrieved_chunks") or []
        citations = [_citation_from_chunk(c) for c in chunks]
        evidence = [
            {
                "chunk_id": c["chunk_id"],
                "document_title": c.get("document_title"),
                "page_number": c.get("page_number"),
                "content": (c.get("content") or "")[:EVIDENCE_CONTENT_MAX],
            }
            for c in chunks
        ]
        sql_result = state.get("sql_result")
        use_fake = should_use_fake_llm(
            api_key=self.llm_api_key,
            fake_flag=self.fake_llm,
        )
        if use_fake:
            draft = self._template_report(state["question"], evidence, citations, sql_result)
        else:
            draft = await self._llm_report(
                state["question"],
                evidence,
                citations,
                sql_result,
                user_id=state.get("user_id") or "unknown",
                tenant_id=state.get("tenant_id") or "",
                trace_id=state.get("trace_id") or "agent",
            )
        draft.setdefault("citations", citations)
        return {"draft_report": draft, "citations": citations}

    async def verify_citations(self, state: ResearchReportState) -> dict[str, Any]:
        retrieved = state.get("retrieved_chunks") or []
        valid_ids = {str(c["chunk_id"]) for c in retrieved}
        draft = dict(state.get("draft_report") or {})
        raw_citations = list(draft.get("citations") or state.get("citations") or [])
        verified: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for cit in raw_citations:
            cid = str(cit.get("chunk_id") or "")
            if cid and cid in valid_ids and cid not in seen_ids:
                seen_ids.add(cid)
                # Prefer canonical fields from retrieved chunk when available.
                match = next((c for c in retrieved if str(c["chunk_id"]) == cid), None)
                if match is not None:
                    verified.append(_citation_from_chunk(match))
                else:
                    verified.append(cit)
        draft["citations"] = verified
        draft.setdefault("title", "Research Report")
        draft.setdefault("summary", "")
        draft.setdefault("sections", [])
        return {"citations": verified, "final_report": draft}

    def _template_report(
        self,
        question: str,
        evidence: list[dict[str, Any]],
        citations: list[dict[str, Any]],
        sql_result: dict[str, Any] | None,
    ) -> dict[str, Any]:
        bullets = []
        for item in evidence[:5]:
            title = item.get("document_title") or "Document"
            snippet = (item.get("content") or "").strip().replace("\n", " ")
            bullets.append(f"- [{title}] {snippet[:200]}")
        body = "\n".join(bullets) if bullets else "_No document evidence retrieved._"
        sections: list[dict[str, str]] = [
            {"heading": "Question", "body": question},
            {"heading": "Document evidence", "body": body},
        ]
        if sql_result and sql_result.get("rows") is not None:
            sections.append(
                {
                    "heading": "Analytical metrics",
                    "body": (
                        f"SQL `{sql_result.get('validated_sql')}` returned "
                        f"{sql_result.get('row_count', 0)} row(s)."
                    ),
                }
            )
        return {
            "title": f"Research: {question[:80]}",
            "summary": "Template synthesis (fake LLM) over retrieved chunks and optional SQL.",
            "sections": sections,
            "citations": citations,
        }

    async def _llm_report(
        self,
        question: str,
        evidence: list[dict[str, Any]],
        citations: list[dict[str, Any]],
        sql_result: dict[str, Any] | None,
        *,
        user_id: str,
        tenant_id: str,
        trace_id: str,
    ) -> dict[str, Any]:
        prompt = {
            "question": question,
            "evidence": evidence,
            "sql_result": sql_result,
            "instruction": (
                "Return a JSON object with keys title, summary, sections "
                "(list of {heading, body}), and citations "
                "(list of {document_id, chunk_id, page_number, quote, document_title}). "
                "Only cite chunk_ids present in evidence, and use each chunk_id at most once."
            ),
        }
        content = await chat_completion(
            [
                {
                    "role": "system",
                    "content": "You write cited research reports as JSON only.",
                },
                {"role": "user", "content": json.dumps(prompt)},
            ],
            base_url=self.llm_api_base,
            api_key=self.llm_api_key,
            model=self.llm_model,
            thinking=self.llm_thinking,
            fake=False,
            user=user_id,
            metadata={"tenant_id": tenant_id, "trace_id": trace_id},
        )
        try:
            parsed = json.loads(content)
            if isinstance(parsed, dict):
                parsed.setdefault("citations", citations)
                return parsed
        except json.JSONDecodeError:
            logger.warning("LLM returned non-JSON; falling back to template")
        return self._template_report(question, evidence, citations, sql_result)

    async def ainvoke(self, ctx: TenantContext, question: str) -> dict[str, Any]:
        initial: ResearchReportState = {
            "question": question,
            "tenant_id": str(ctx.tenant_id),
            "workspace_id": str(ctx.workspace_id),
            "user_id": ctx.user_id,
            "principals": list(ctx.principals),
            "trace_id": ctx.trace_id,
            "retrieved_chunks": [],
            "sql_result": None,
            "draft_report": {},
            "citations": [],
            "final_report": {},
        }
        result = await self._graph.ainvoke(initial)
        return result.get("final_report") or {}


async def run_research_report(
    ctx: TenantContext,
    question: str,
    knowledge: KnowledgeProvider,
    analytics: Any | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Convenience wrapper around ResearchReportGraph.ainvoke."""
    graph = ResearchReportGraph(knowledge, analytics, **kwargs)
    return await graph.ainvoke(ctx, question)
