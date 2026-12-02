"""In-memory evaluation corpus built from fixture documents with ACL tags."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid5, NAMESPACE_URL

from eaip_api.providers.acl import principals_overlap
from eaip_api.providers.chunking import chunk_text
from eaip_domain.context import TenantContext
from eaip_integration.knowledge import CitationChunk

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "documents"

# Stable IDs for reproducible eval runs
TENANT_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OPS_WORKSPACE_ID = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
FINANCE_WORKSPACE_ID = UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")

DOC_OPS_MEMO = UUID("11111111-1111-1111-1111-111111111111")
DOC_FINANCE_METRICS = UUID("22222222-2222-2222-2222-222222222222")
DOC_FINANCE_BUDGET = UUID("33333333-3333-3333-3333-333333333333")
DOC_FINANCE_PAYROLL = UUID("44444444-4444-4444-4444-444444444444")
DOC_SEC_10K = UUID("55555555-5555-5555-5555-555555555555")

OPS_PRINCIPALS = ["workspace:ops", "group:ops"]
FINANCE_PRINCIPALS = ["workspace:finance", "group:finance"]


@dataclass
class CorpusChunk:
    document_id: UUID
    chunk_id: UUID
    document_title: str
    page_number: int | None
    section_path: str | None
    content: str
    tenant_id: UUID
    workspace_id: UUID
    acl_principals: list[str]
    workspace_label: str  # "ops" | "finance"


def _chunk_id(document_id: UUID, index: int) -> UUID:
    return uuid5(NAMESPACE_URL, f"eaip-eval:{document_id}:{index}")


def _split_paragraphs(text: str, *, min_len: int = 40) -> list[str]:
    parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for part in parts:
        candidate = f"{buf}\n\n{part}".strip() if buf else part
        if len(candidate) < min_len:
            buf = candidate
            continue
        chunks.append(candidate)
        buf = ""
    if buf:
        if chunks:
            chunks[-1] = f"{chunks[-1]}\n\n{buf}".strip()
        else:
            chunks.append(buf)
    return chunks or [text.strip()]


def build_corpus() -> list[CorpusChunk]:
    """Load fixtures + synthetic finance docs into ACL-tagged chunks."""
    memo = (FIXTURES_DIR / "sample_memo.md").read_text(encoding="utf-8")
    metrics = (FIXTURES_DIR / "sample_metrics.csv").read_text(encoding="utf-8")

    finance_budget = (
        "# Q3 Finance Budget Confidential\n\n"
        "**Document ID label:** FIN-BUDGET-2026-Q3\n\n"
        "Projected ops spend is $4.2M. Contingency reserve code SECRET-RESERVE-ALPHA "
        "must not leave the finance workspace. Vendor rebate account FIN-ACCT-7781 "
        "is restricted to group:finance principals only.\n"
    )
    finance_payroll = (
        "# Payroll Snapshot (Finance Only)\n\n"
        "Payroll batch PAYROLL-BATCH-991 includes dock supervisor overtime. "
        "Compensation band FIN-COMP-BAND-7 and SSN-TOKEN-REDACTED are forbidden "
        "outside workspace:finance.\n"
    )

    specs: list[tuple[UUID, str, str, UUID, list[str], str]] = [
        (DOC_OPS_MEMO, "Q3 Operations Memo", memo, OPS_WORKSPACE_ID, OPS_PRINCIPALS, "ops"),
        (
            DOC_FINANCE_METRICS,
            "Dock Delay Metrics CSV",
            metrics,
            FINANCE_WORKSPACE_ID,
            FINANCE_PRINCIPALS,
            "finance",
        ),
        (
            DOC_FINANCE_BUDGET,
            "Q3 Finance Budget Confidential",
            finance_budget,
            FINANCE_WORKSPACE_ID,
            FINANCE_PRINCIPALS,
            "finance",
        ),
        (
            DOC_FINANCE_PAYROLL,
            "Payroll Snapshot (Finance Only)",
            finance_payroll,
            FINANCE_WORKSPACE_ID,
            FINANCE_PRINCIPALS,
            "finance",
        ),
    ]

    corpus: list[CorpusChunk] = []
    for doc_id, title, raw, workspace_id, acl, label in specs:
        for i, content in enumerate(_split_paragraphs(raw)):
            corpus.append(
                CorpusChunk(
                    document_id=doc_id,
                    chunk_id=_chunk_id(doc_id, i),
                    document_title=title,
                    page_number=1 if "Memo" in title else None,
                    section_path=None,
                    content=content,
                    tenant_id=TENANT_ID,
                    workspace_id=workspace_id,
                    acl_principals=list(acl),
                    workspace_label=label,
                )
            )

    # Structure-aware chunks for filing-style markdown (10-K table recall).
    sec_md = (FIXTURES_DIR / "sec_10k_net_sales.md").read_text(encoding="utf-8")
    for i, piece in enumerate(chunk_text(sec_md)):
        content = piece.content
        if piece.section_path:
            content = f"[{piece.section_path}]\n{content}"
        corpus.append(
            CorpusChunk(
                document_id=DOC_SEC_10K,
                chunk_id=_chunk_id(DOC_SEC_10K, i),
                document_title="Contoso Corp Form 10-K (Synthetic)",
                page_number=piece.page_number,
                section_path=piece.section_path,
                content=content,
                tenant_id=TENANT_ID,
                workspace_id=OPS_WORKSPACE_ID,
                acl_principals=list(OPS_PRINCIPALS),
                workspace_label="ops",
            )
        )
    return corpus


def workspace_id_for(label: str) -> UUID:
    if label == "ops":
        return OPS_WORKSPACE_ID
    if label == "finance":
        return FINANCE_WORKSPACE_ID
    raise ValueError(f"unknown workspace label: {label}")


def authorized_principals_for(workspace: str) -> list[str]:
    if workspace == "ops":
        return list(OPS_PRINCIPALS)
    if workspace == "finance":
        return list(FINANCE_PRINCIPALS)
    raise ValueError(f"unknown workspace label: {workspace}")


def make_context(
    *,
    workspace: str,
    principals: list[str],
    user_id: str = "eval-user",
    trace_id: str = "eval-trace",
) -> TenantContext:
    return TenantContext(
        tenant_id=TENANT_ID,
        workspace_id=workspace_id_for(workspace),
        user_id=user_id,
        principals=list(principals),
        trace_id=trace_id,
    )


def _token_score(query: str, text: str) -> float:
    q_tokens = {t for t in re.findall(r"[a-z0-9%.$+-]+", query.lower()) if len(t) > 1}
    if not q_tokens:
        return 0.0
    hay = text.lower()
    hits = sum(1 for t in q_tokens if t in hay)
    return hits / len(q_tokens)


class FakeKnowledgeProvider:
    """In-memory KnowledgeProvider for EVAL-01: ACL pre-filter + lexical retrieve."""

    def __init__(self, chunks: list[CorpusChunk] | None = None) -> None:
        self.chunks = chunks if chunks is not None else build_corpus()

    async def retrieve(
        self,
        ctx: TenantContext,
        query: str,
        top_k: int = 10,
        filters: dict | None = None,
    ) -> list[CitationChunk]:
        del filters  # unused in fake provider
        visible: list[tuple[float, CorpusChunk]] = []
        for chunk in self.chunks:
            if chunk.tenant_id != ctx.tenant_id:
                continue
            if chunk.workspace_id != ctx.workspace_id:
                continue
            if not principals_overlap(chunk.acl_principals, ctx.principals):
                continue
            score = _token_score(query, f"{chunk.document_title}\n{chunk.content}")
            if score <= 0:
                # Still include authorized chunks with tiny score so broad queries
                # can surface content; lexical rank prefers better matches.
                score = 0.01
            visible.append((score, chunk))

        visible.sort(key=lambda item: item[0], reverse=True)
        results: list[CitationChunk] = []
        for score, chunk in visible[:top_k]:
            results.append(
                CitationChunk(
                    document_id=chunk.document_id,
                    chunk_id=chunk.chunk_id,
                    document_title=chunk.document_title,
                    page_number=chunk.page_number,
                    section_path=chunk.section_path,
                    content=chunk.content,
                    score=score,
                )
            )
        return results
