"""Docling + pgvector KnowledgeProvider implementation."""

from __future__ import annotations

import json
import logging
import time
from typing import Any
from uuid import UUID, uuid4

import httpx
from eaip_domain.context import TenantContext
from eaip_integration.knowledge import CitationChunk, DocumentIngestRequest
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession

from eaip_api.db.models import Document, DocumentChunk, DocumentPage
from eaip_api.observability.langfuse_client import trace_rag_retrieve
from eaip_api.providers.acl import build_retrieve_filter_clause
from eaip_api.providers.chunking import TextChunk, chunk_text
from eaip_api.providers.embeddings import embed_texts
from eaip_api.providers.rerank import rerank_documents
from eaip_api.providers.rrf import reciprocal_rank_fusion
from eaip_api.settings import Settings, get_settings
from eaip_api.storage.s3 import S3Storage

logger = logging.getLogger(__name__)


def _is_html_request(req: DocumentIngestRequest) -> bool:
    mime = (req.mime_type or "").lower()
    if "html" in mime:
        return True
    name = str(req.metadata.get("filename") or req.s3_uri or "").lower()
    return name.endswith(".htm") or name.endswith(".html")


def _with_document_filter(
    where_sql: str,
    params: dict[str, object],
    filters: dict[str, Any] | None,
) -> tuple[str, dict[str, object]]:
    if not filters:
        return where_sql, params
    document_id = filters.get("document_id")
    if document_id is None:
        return where_sql, params
    params = {**params, "document_id": str(document_id)}
    return f"{where_sql} AND c.document_id = CAST(:document_id AS uuid)", params


class DoclingPgVectorProvider:
    """KnowledgeProvider: Docling (or offline text) → chunk → embed → pgvector/tsvector."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings | None = None,
        storage: S3Storage | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.storage = storage or S3Storage(self.settings)

    async def ingest_document(
        self, ctx: TenantContext, req: DocumentIngestRequest
    ) -> str:
        job_id = str(uuid4())
        doc = await self.session.get(Document, req.document_id)
        if doc is None:
            raise ValueError(f"Document {req.document_id} not found")

        doc.status = "processing"
        meta = dict(doc.metadata_ or {})
        meta["ingest_job_id"] = job_id
        doc.metadata_ = meta
        await self.session.flush()

        try:
            markdown, parser, page_bboxes = await self._extract_markdown(req)
            meta = dict(doc.metadata_ or {})
            meta["ingest_parser"] = parser
            doc.metadata_ = meta

            pages = self._pages_from_markdown(markdown)
            await self._replace_pages(ctx, req.document_id, pages, page_bboxes=page_bboxes)

            chunks = chunk_text(
                markdown,
                chunk_size=self.settings.chunk_size,
                overlap=self.settings.chunk_overlap,
            )
            # Prefix section path into stored content for embedding + BM25 signal.
            stored = [_store_chunk(c) for c in chunks]
            embeddings = await self._embed_texts([c.content for c in stored])
            await self._replace_chunks(ctx, req, stored, embeddings)

            doc.status = "ready"
            await self.session.flush()
        except Exception:
            # The request-scoped transaction is rolled back by get_db_session.
            # Updating status here would fail on an aborted transaction (e.g. a
            # SQL error) and mask the original exception, so log and re-raise.
            logger.exception("Document ingestion failed for %s", req.document_id)
            raise

        return job_id

    async def retrieve(
        self,
        ctx: TenantContext,
        query: str,
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[CitationChunk]:
        t0 = time.perf_counter()
        stages: dict[str, Any] = {}
        where_sql, params = build_retrieve_filter_clause(ctx, alias="c")
        where_sql, params = _with_document_filter(where_sql, params, filters)

        candidate_limit = max(
            top_k * self.settings.retrieve_candidate_multiplier,
            24,
        )

        query_embedding: list[float] | None = None
        t_embed = time.perf_counter()
        try:
            query_embedding = (await self._embed_texts([query]))[0]
            stages["embed"] = {
                "duration_ms": round((time.perf_counter() - t_embed) * 1000, 2),
                "ok": True,
            }
        except Exception:
            logger.warning(
                "Query embedding failed; falling back to BM25/tsvector only",
                exc_info=True,
            )
            stages["embed"] = {
                "duration_ms": round((time.perf_counter() - t_embed) * 1000, 2),
                "ok": False,
            }

        vector_rows: list[dict[str, Any]] = []
        t_vector = time.perf_counter()
        if query_embedding is not None:
            emb_literal = _vector_literal(query_embedding)
            vector_sql = text(
                f"""
                SELECT
                    c.document_id,
                    c.chunk_id,
                    d.title AS document_title,
                    c.page_number,
                    c.section_path,
                    c.content,
                    (1.0 / (1.0 + (c.embedding <=> CAST(:qemb AS vector)))) AS score
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE {where_sql}
                  AND c.embedding IS NOT NULL
                ORDER BY c.embedding <=> CAST(:qemb AS vector)
                LIMIT :limit
                """
            )
            vector_result = await self.session.execute(
                vector_sql,
                {**params, "qemb": emb_literal, "limit": candidate_limit},
            )
            vector_rows = [dict(row) for row in vector_result.mappings().all()]
        stages["vector"] = {
            "duration_ms": round((time.perf_counter() - t_vector) * 1000, 2),
            "candidates": len(vector_rows),
        }

        t_bm25 = time.perf_counter()
        bm25_sql = text(
            f"""
            SELECT
                c.document_id,
                c.chunk_id,
                d.title AS document_title,
                c.page_number,
                c.section_path,
                c.content,
                ts_rank(c.content_tsv, plainto_tsquery('english', :query)) AS score
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE {where_sql}
            ORDER BY ts_rank(c.content_tsv, plainto_tsquery('english', :query)) DESC
            LIMIT :limit
            """
        )
        bm25_result = await self.session.execute(
            bm25_sql,
            {**params, "query": query, "limit": candidate_limit},
        )
        bm25_rows = [dict(row) for row in bm25_result.mappings().all()]
        stages["bm25"] = {
            "duration_ms": round((time.perf_counter() - t_bm25) * 1000, 2),
            "candidates": len(bm25_rows),
        }

        by_id: dict[str, dict[str, Any]] = {}
        for row in vector_rows + bm25_rows:
            cid = str(row["chunk_id"])
            if cid not in by_id:
                by_id[cid] = row

        t_rrf = time.perf_counter()
        if query_embedding is None:
            ranked_ids = [str(r["chunk_id"]) for r in bm25_rows]
            fused = [(cid, float(by_id[cid].get("score") or 0.0)) for cid in ranked_ids]
        else:
            fused = reciprocal_rank_fusion(
                [
                    [str(r["chunk_id"]) for r in vector_rows],
                    [str(r["chunk_id"]) for r in bm25_rows],
                ],
                k=self.settings.retrieve_rrf_k,
            )
        stages["rrf"] = {
            "duration_ms": round((time.perf_counter() - t_rrf) * 1000, 2),
            "candidates": len(fused),
        }

        pool_n = max(top_k, self.settings.rerank_candidates)
        pool = fused[:pool_n]
        ranked = pool
        rerank_applied = False
        rerank_fallback: str | None = None

        t_rerank = time.perf_counter()
        if self.settings.rerank_enabled and pool:
            docs = [str(by_id[cid].get("content") or "") for cid, _ in pool]
            reranked = await rerank_documents(
                query,
                docs,
                top_n=top_k,
                settings=self.settings,
            )
            if reranked is None:
                rerank_fallback = "error_or_disabled"
            else:
                rerank_applied = True
                ranked = []
                for idx, score in reranked:
                    cid, _prev = pool[idx]
                    ranked.append((cid, float(score)))
        stages["rerank"] = {
            "duration_ms": round((time.perf_counter() - t_rerank) * 1000, 2),
            "enabled": self.settings.rerank_enabled,
            "applied": rerank_applied,
            "fallback": rerank_fallback,
            "model": self.settings.rerank_model if self.settings.rerank_enabled else None,
            "candidates_in": len(pool),
        }

        out: list[CitationChunk] = []
        for chunk_id, score in ranked[:top_k]:
            row = by_id[chunk_id]
            out.append(
                CitationChunk(
                    document_id=UUID(str(row["document_id"])),
                    chunk_id=UUID(str(row["chunk_id"])),
                    document_title=row["document_title"],
                    page_number=row["page_number"],
                    section_path=row["section_path"],
                    content=row["content"],
                    score=float(score),
                )
            )

        total_ms = round((time.perf_counter() - t0) * 1000, 2)
        stages["total"] = {
            "duration_ms": total_ms,
            "returned": len(out),
            "top_k": top_k,
        }
        log_payload = {
            "event": "rag.retrieve",
            "trace_id": ctx.trace_id,
            "tenant_id": str(ctx.tenant_id),
            "workspace_id": str(ctx.workspace_id),
            "top_k": top_k,
            "rerank_enabled": self.settings.rerank_enabled,
            "rerank_applied": rerank_applied,
            "hits": len(out),
            "stages": stages,
        }
        logger.info("%s", json.dumps(log_payload, default=str))
        trace_rag_retrieve(
            user_id=ctx.user_id,
            trace_id=ctx.trace_id,
            metadata={
                "tenant_id": str(ctx.tenant_id),
                "workspace_id": str(ctx.workspace_id),
                "top_k": top_k,
                "rerank_enabled": self.settings.rerank_enabled,
                "rerank_applied": rerank_applied,
                "rerank_model": self.settings.rerank_model,
            },
            stages=stages,
            input_query=query,
            output_hits=[
                {
                    "chunk_id": str(c.chunk_id),
                    "document_id": str(c.document_id),
                    "score": c.score,
                    "page_number": c.page_number,
                }
                for c in out
            ],
        )
        return out

    async def delete_document(self, ctx: TenantContext, document_id: UUID) -> None:
        doc = await self.session.get(Document, document_id)
        if doc is None:
            return
        if doc.tenant_id != ctx.tenant_id:
            raise PermissionError("Document tenant mismatch")

        await self.session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        await self.session.execute(
            delete(DocumentPage).where(DocumentPage.document_id == document_id)
        )
        try:
            key = S3Storage.key_from_uri(doc.s3_uri)
            self.storage.delete_object(key)
        except Exception:
            logger.warning("Failed to delete S3 object for %s", document_id, exc_info=True)

        await self.session.execute(delete(Document).where(Document.id == document_id))
        await self.session.flush()

    async def _extract_markdown(
        self, req: DocumentIngestRequest
    ) -> tuple[str, str, dict[int, dict[str, float]]]:
        result, err = await self._try_docling(req)
        if result is not None:
            markdown, page_bboxes = result
            return markdown, "docling", page_bboxes
        if _is_html_request(req):
            detail = err or "docling-serve unavailable"
            raise RuntimeError(
                "Docling conversion required for HTML/HTM filings; "
                f"refusing raw XBRL/HTML offline fallback ({detail})"
            )
        return self._offline_parse(req), "offline", {}

    async def _try_docling(
        self, req: DocumentIngestRequest
    ) -> tuple[tuple[str, dict[int, dict[str, float]]] | None, str | None]:
        """Return ((markdown, bboxes), None) on success, else (None, reason)."""
        base = self.settings.docling_base_url.rstrip("/")
        convert_timeout = float(self.settings.docling_timeout_seconds)
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                # Prefer /ready (models + queue/worker). Fall back to /health
                # for older images that lack readiness.
                ready = await client.get(f"{base}/ready")
                if ready.status_code == 404:
                    ready = await client.get(f"{base}/health")
                if ready.status_code >= 400:
                    body = (ready.text or "")[:300]
                    reason = (
                        f"docling not ready at {base}/ready "
                        f"(HTTP {ready.status_code}): {body}"
                    )
                    logger.warning("%s", reason)
                    return None, reason

                key = S3Storage.key_from_uri(req.s3_uri)
                payload_bytes = self.storage.get_bytes(key)
                filename = key.split("/")[-1] or "upload.bin"
                files = {"files": (filename, payload_bytes, req.mime_type)}
                response = await client.post(
                    f"{base}/v1/convert/file",
                    files=files,
                    data={"to_formats": "md"},
                    timeout=convert_timeout,
                )
                if response.status_code >= 400:
                    body = (response.text or "")[:300]
                    reason = (
                        f"docling convert failed HTTP {response.status_code}: {body}"
                    )
                    logger.warning("%s", reason)
                    return None, reason
                data = response.json()
                status = str(data.get("status") or "").lower()
                if status in {"failure", "failed", "error"}:
                    errors = data.get("errors") or []
                    reason = f"docling convert status={status}: {errors!r}"
                    logger.warning("%s", reason)
                    return None, reason
                md = (
                    data.get("document", {}).get("md_content")
                    or data.get("md_content")
                    or data.get("markdown")
                )
                if not md:
                    reason = "docling convert returned empty markdown"
                    logger.warning("%s", reason)
                    return None, reason
                return (str(md), _page_bboxes_from_docling(data)), None
        except Exception as exc:
            reason = f"docling-serve unreachable at {base}: {exc}"
            logger.warning("%s", reason, exc_info=True)
            return None, reason

    def _offline_parse(self, req: DocumentIngestRequest) -> str:
        key = S3Storage.key_from_uri(req.s3_uri)
        raw = self.storage.get_bytes(key)
        return raw.decode("utf-8", errors="replace")

    @staticmethod
    def _pages_from_markdown(markdown: str) -> list[tuple[int, str]]:
        from eaip_api.providers.chunking import split_pages

        pages = split_pages(markdown)
        result: list[tuple[int, str]] = []
        for idx, (page_number, content) in enumerate(pages, start=1):
            result.append((page_number or idx, content))
        return result

    async def _replace_pages(
        self,
        ctx: TenantContext,
        document_id: UUID,
        pages: list[tuple[int, str]],
        page_bboxes: dict[int, dict[str, float]] | None = None,
    ) -> None:
        await self.session.execute(
            delete(DocumentPage).where(DocumentPage.document_id == document_id)
        )
        bboxes = page_bboxes or {}
        for page_number, content_md in pages:
            self.session.add(
                DocumentPage(
                    document_id=document_id,
                    tenant_id=ctx.tenant_id,
                    page_number=page_number,
                    content_md=content_md,
                    bbox=bboxes.get(page_number),
                )
            )
        await self.session.flush()

    async def _replace_chunks(
        self,
        ctx: TenantContext,
        req: DocumentIngestRequest,
        chunks: list[TextChunk],
        embeddings: list[list[float]],
    ) -> None:
        await self.session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == req.document_id)
        )
        await self.session.flush()

        for chunk, embedding in zip(chunks, embeddings, strict=True):
            chunk_uuid = uuid4()
            row_id = uuid4()
            emb_literal = _vector_literal(embedding)
            await self.session.execute(
                text(
                    """
                    INSERT INTO document_chunks (
                        id, document_id, tenant_id, workspace_id, chunk_id,
                        page_number, section_path, content, embedding,
                        content_tsv, acl_principals
                    ) VALUES (
                        CAST(:id AS uuid), CAST(:document_id AS uuid),
                        CAST(:tenant_id AS uuid), CAST(:workspace_id AS uuid),
                        CAST(:chunk_id AS uuid),
                        :page_number, :section_path, :content,
                        CAST(:embedding AS vector),
                        to_tsvector('english', :content),
                        CAST(:acl_principals AS text[])
                    )
                    """
                ),
                {
                    "id": str(row_id),
                    "document_id": str(req.document_id),
                    "tenant_id": str(ctx.tenant_id),
                    "workspace_id": str(ctx.workspace_id),
                    "chunk_id": str(chunk_uuid),
                    "page_number": chunk.page_number,
                    "section_path": chunk.section_path,
                    "content": chunk.content,
                    "embedding": emb_literal,
                    "acl_principals": req.acl_principals,
                },
            )
        await self.session.flush()

    async def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        return await embed_texts(texts, settings=self.settings)


def _store_chunk(chunk: TextChunk) -> TextChunk:
    """Persist section_path both as a column and as an embedding/BM25 prefix."""
    content = chunk.content
    if chunk.section_path:
        prefix = f"[{chunk.section_path}]\n"
        if not content.startswith(prefix):
            content = prefix + content
    return TextChunk(
        content=content,
        page_number=chunk.page_number,
        section_path=chunk.section_path,
    )


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{float(v):.8f}" for v in values) + "]"


def _page_bboxes_from_docling(data: dict[str, Any]) -> dict[int, dict[str, float]]:
    """Best-effort page bbox map from Docling JSON (when layout is present)."""
    out: dict[int, dict[str, float]] = {}
    document = data.get("document") if isinstance(data.get("document"), dict) else {}
    pages = (
        document.get("pages")
        or data.get("pages")
        or []
    )
    if not isinstance(pages, list):
        return out
    for idx, page in enumerate(pages, start=1):
        if not isinstance(page, dict):
            continue
        page_no = int(page.get("page_no") or page.get("page") or idx)
        bbox = page.get("bbox") or page.get("size") or page.get("prov")
        if isinstance(bbox, dict):
            cleaned: dict[str, float] = {}
            for key in ("l", "t", "r", "b", "x", "y", "width", "height", "w", "h"):
                if key in bbox and isinstance(bbox[key], (int, float)):
                    cleaned[key] = float(bbox[key])
            if cleaned:
                out[page_no] = cleaned
    return out
