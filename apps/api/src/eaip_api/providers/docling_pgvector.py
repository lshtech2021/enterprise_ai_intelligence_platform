"""Docling + pgvector KnowledgeProvider implementation."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID, uuid4

import httpx
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession

from eaip_api.db.models import Document, DocumentChunk, DocumentPage
from eaip_api.providers.acl import build_retrieve_filter_clause

from eaip_api.providers.chunking import chunk_text
from eaip_api.providers.embeddings import fake_embed, should_use_fake_embeddings
from eaip_api.settings import Settings, get_settings
from eaip_api.storage.s3 import S3Storage
from eaip_domain.context import TenantContext
from eaip_integration.knowledge import CitationChunk, DocumentIngestRequest

logger = logging.getLogger(__name__)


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
            markdown = await self._extract_markdown(req)
            pages = self._pages_from_markdown(markdown)
            await self._replace_pages(ctx, req.document_id, pages)

            chunks = chunk_text(markdown)
            embeddings = await self._embed_texts([c.content for c in chunks])
            await self._replace_chunks(ctx, req, chunks, embeddings)

            doc.status = "ready"
            await self.session.flush()
        except Exception:
            doc.status = "failed"
            await self.session.flush()
            raise

        return job_id

    async def retrieve(
        self,
        ctx: TenantContext,
        query: str,
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[CitationChunk]:
        _ = filters  # reserved for future metadata filters
        where_sql, params = build_retrieve_filter_clause(ctx, alias="c")

        query_embedding: list[float] | None = None
        try:
            query_embedding = (await self._embed_texts([query]))[0]
        except Exception:
            logger.warning("Query embedding failed; falling back to BM25/tsvector", exc_info=True)

        if query_embedding is not None:
            emb_literal = _vector_literal(query_embedding)
            sql = text(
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
                LIMIT :top_k
                """
            )
            result = await self.session.execute(
                sql,
                {**params, "qemb": emb_literal, "top_k": top_k},
            )
        else:
            sql = text(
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
                LIMIT :top_k
                """
            )
            result = await self.session.execute(
                sql,
                {**params, "query": query, "top_k": top_k},
            )

        rows = result.mappings().all()
        return [
            CitationChunk(
                document_id=UUID(str(row["document_id"])),
                chunk_id=UUID(str(row["chunk_id"])),
                document_title=row["document_title"],
                page_number=row["page_number"],
                section_path=row["section_path"],
                content=row["content"],
                score=float(row["score"] or 0.0),
            )
            for row in rows
        ]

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

    async def _extract_markdown(self, req: DocumentIngestRequest) -> str:
        markdown = await self._try_docling(req)
        if markdown is not None:
            return markdown
        return self._offline_parse(req)

    async def _try_docling(self, req: DocumentIngestRequest) -> str | None:
        base = self.settings.docling_base_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                # Probe availability; if unreachable, offline mode.
                probe = await client.get(f"{base}/health")
                if probe.status_code >= 400:
                    return None
                key = S3Storage.key_from_uri(req.s3_uri)
                payload_bytes = self.storage.get_bytes(key)
                files = {"files": (key.split("/")[-1], payload_bytes, req.mime_type)}
                response = await client.post(
                    f"{base}/v1/convert/file", files=files, timeout=120.0
                )
                if response.status_code >= 400:
                    logger.info("docling-serve convert failed: %s", response.status_code)
                    return None
                data = response.json()
                md = (
                    data.get("document", {}).get("md_content")
                    or data.get("md_content")
                    or data.get("markdown")
                )
                return str(md) if md else None
        except Exception:
            logger.debug("docling-serve unavailable; using offline parse", exc_info=True)
            return None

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
    ) -> None:
        await self.session.execute(
            delete(DocumentPage).where(DocumentPage.document_id == document_id)
        )
        for page_number, content_md in pages:
            self.session.add(
                DocumentPage(
                    document_id=document_id,
                    tenant_id=ctx.tenant_id,
                    page_number=page_number,
                    content_md=content_md,
                )
            )
        await self.session.flush()

    async def _replace_chunks(
        self,
        ctx: TenantContext,
        req: DocumentIngestRequest,
        chunks: list[Any],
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
                    "section_path": None,
                    "content": chunk.content,
                    "embedding": emb_literal,
                    "acl_principals": req.acl_principals,
                },
            )
        await self.session.flush()

    async def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if should_use_fake_embeddings(self.settings):
            return [fake_embed(t) for t in texts]

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self.settings.litellm_base_url.rstrip('/')}/embeddings",
                headers={"Authorization": f"Bearer {self.settings.litellm_api_key}"},
                json={"model": "text-embedding-3-small", "input": texts},
            )
            response.raise_for_status()
            payload = response.json()
            data = sorted(payload["data"], key=lambda row: row["index"])
            return [list(row["embedding"]) for row in data]


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{float(v):.8f}" for v in values) + "]"
