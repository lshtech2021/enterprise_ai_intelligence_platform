"""Document upload / list / status / delete service."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from eaip_api.db.models import Document, DocumentChunk, DocumentPage
from eaip_api.db.session import AsyncSessionLocal, apply_tenant_gucs
from eaip_api.providers.docling_pgvector import DoclingPgVectorProvider
from eaip_api.providers.ingest_queue import get_job_status, set_job_status
from eaip_api.services.audit import write_audit
from eaip_api.settings import Settings, get_settings
from eaip_api.storage.s3 import S3Storage
from eaip_domain.context import TenantContext
from eaip_integration.knowledge import CitationChunk, DocumentIngestRequest, KnowledgeProvider

logger = logging.getLogger(__name__)


class DocumentService:
    """Creates Document rows and delegates ingest/retrieve/delete to KnowledgeProvider."""

    def __init__(
        self,
        session: AsyncSession,
        provider: KnowledgeProvider | None = None,
        storage: S3Storage | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.storage = storage or S3Storage(self.settings)
        self.provider = provider or DoclingPgVectorProvider(
            session, self.settings, self.storage
        )

    async def upload(
        self,
        ctx: TenantContext,
        *,
        filename: str,
        content: bytes,
        mime_type: str,
        acl_principals: list[str] | None = None,
        title: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[Document, str]:
        document_id = uuid4()
        acl = list(acl_principals) if acl_principals else list(ctx.principals)
        key = f"{ctx.tenant_id}/{ctx.workspace_id}/{document_id}/{filename}"
        self.storage.ensure_bucket()
        s3_uri = self.storage.upload_bytes(key, content, content_type=mime_type)

        doc = Document(
            id=document_id,
            tenant_id=ctx.tenant_id,
            workspace_id=ctx.workspace_id,
            title=title or filename,
            s3_uri=s3_uri,
            mime_type=mime_type,
            version=1,
            status="pending",
            acl_principals=acl,
            metadata_=metadata or {},
        )
        self.session.add(doc)
        await self.session.flush()

        job_id = str(uuid4())
        meta = dict(doc.metadata_ or {})
        meta["ingest_job_id"] = job_id
        meta["filename"] = filename
        doc.metadata_ = meta

        await write_audit(
            self.session,
            ctx,
            action="document.upload",
            resource_type="document",
            resource_id=document_id,
            details={
                "filename": filename,
                "mime_type": mime_type,
                "s3_uri": s3_uri,
                "ingest_job_id": job_id,
            },
        )

        req = DocumentIngestRequest(
            document_id=document_id,
            version=1,
            s3_uri=s3_uri,
            mime_type=mime_type,
            acl_principals=acl,
            metadata={**(metadata or {}), "filename": filename},
        )

        if self.settings.async_ingest:
            set_job_status(
                job_id,
                status="queued",
                document_id=document_id,
                settings=self.settings,
            )
            # Caller schedules process_ingest_job via BackgroundTasks after commit.
            doc.status = "pending"
            await self.session.flush()
            await self.session.refresh(doc)
            return doc, job_id

        job_id = await self.provider.ingest_document(ctx, req)
        await self.session.refresh(doc)
        return doc, job_id

    async def process_ingest_job(
        self,
        ctx: TenantContext,
        *,
        document_id: UUID,
        job_id: str,
        req: DocumentIngestRequest,
    ) -> None:
        """Run Docling→chunk→embed in a fresh DB session (background worker)."""
        set_job_status(
            job_id,
            status="processing",
            document_id=document_id,
            settings=self.settings,
        )
        session = AsyncSessionLocal()
        try:
            await apply_tenant_gucs(session, ctx)
            provider = DoclingPgVectorProvider(session, self.settings, self.storage)
            await provider.ingest_document(ctx, req)
            await session.commit()
            set_job_status(
                job_id,
                status="ready",
                document_id=document_id,
                settings=self.settings,
            )
        except Exception as exc:
            await session.rollback()
            logger.exception("Background ingest failed for %s", document_id)
            # Best-effort mark document failed in a new session.
            fail_session = AsyncSessionLocal()
            try:
                await apply_tenant_gucs(fail_session, ctx)
                doc = await fail_session.get(Document, document_id)
                if doc is not None:
                    doc.status = "failed"
                    meta = dict(doc.metadata_ or {})
                    meta["ingest_error"] = str(exc)[:500]
                    doc.metadata_ = meta
                    await fail_session.commit()
            except Exception:
                await fail_session.rollback()
                logger.exception("Failed to mark document %s as failed", document_id)
            finally:
                await fail_session.close()
            set_job_status(
                job_id,
                status="failed",
                document_id=document_id,
                error=str(exc)[:500],
                settings=self.settings,
            )
        finally:
            await session.close()

    def get_ingest_job(self, job_id: str) -> dict[str, Any] | None:
        return get_job_status(job_id, settings=self.settings)

    async def prepare_reingest(
        self,
        ctx: TenantContext,
        document_id: UUID,
    ) -> tuple[Document, str, DocumentIngestRequest]:
        """
        Reset a failed/pending document and build an ingest request for the
        existing S3 object. Caller commits then schedules BackgroundTasks.
        """
        doc = await self.get_document(ctx, document_id)
        if doc is None:
            raise LookupError(f"Document {document_id} not found")
        status = (doc.status or "").lower()
        if status not in {"failed", "pending"}:
            raise ValueError(
                f"Re-ingest allowed only for failed or pending documents "
                f"(status={doc.status!r})"
            )

        job_id = str(uuid4())
        meta = dict(doc.metadata_ or {})
        meta["ingest_job_id"] = job_id
        meta.pop("ingest_error", None)
        filename = str(meta.get("filename") or S3Storage.filename_from_uri(doc.s3_uri))
        meta["filename"] = filename
        doc.metadata_ = meta
        doc.status = "pending"
        await self.session.flush()
        await self.session.refresh(doc)

        set_job_status(
            job_id,
            status="queued",
            document_id=document_id,
            settings=self.settings,
        )
        req = DocumentIngestRequest(
            document_id=document_id,
            version=doc.version,
            s3_uri=doc.s3_uri,
            mime_type=doc.mime_type,
            acl_principals=list(doc.acl_principals or ctx.principals),
            metadata={"filename": filename},
        )
        return doc, job_id, req

    async def list_documents(self, ctx: TenantContext) -> list[Document]:
        result = await self.session.execute(
            select(Document)
            .where(
                Document.tenant_id == ctx.tenant_id,
                Document.workspace_id == ctx.workspace_id,
            )
            .order_by(Document.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_document(self, ctx: TenantContext, document_id: UUID) -> Document | None:
        doc = await self.session.get(Document, document_id)
        if doc is None:
            return None
        if doc.tenant_id != ctx.tenant_id or doc.workspace_id != ctx.workspace_id:
            return None
        return doc

    async def delete_document(self, ctx: TenantContext, document_id: UUID) -> bool:
        doc = await self.get_document(ctx, document_id)
        if doc is None:
            return False
        await self.provider.delete_document(ctx, document_id)
        await write_audit(
            self.session,
            ctx,
            action="document.delete",
            resource_type="document",
            resource_id=document_id,
        )
        return True

    async def retrieve(
        self,
        ctx: TenantContext,
        query: str,
        top_k: int = 10,
    ) -> list[CitationChunk]:
        chunks = await self.provider.retrieve(ctx, query, top_k=top_k)
        await write_audit(
            self.session,
            ctx,
            action="knowledge.retrieve",
            resource_type="knowledge",
            resource_id=ctx.workspace_id,
            details={"query": query, "top_k": top_k, "hits": len(chunks)},
        )
        return chunks

    async def get_document_content(
        self,
        ctx: TenantContext,
        document_id: UUID,
    ) -> dict[str, Any] | None:
        """Load original file bytes for authenticated inline preview/download."""
        doc = await self.get_document(ctx, document_id)
        if doc is None:
            return None
        key = S3Storage.key_from_uri(doc.s3_uri)
        data, stored_type = self.storage.get_object(key)
        content_type = doc.mime_type or stored_type or "application/octet-stream"
        filename = S3Storage.filename_from_uri(doc.s3_uri)
        return {
            "document_id": doc.id,
            "title": doc.title,
            "filename": filename,
            "mime_type": content_type,
            "data": data,
        }

    async def get_citation_excerpt(
        self,
        ctx: TenantContext,
        document_id: UUID,
        *,
        page: int | None = None,
        chunk_id: UUID | None = None,
    ) -> dict[str, Any] | None:
        """Return the cited chunk/page text for deep-linking from research reports."""
        doc = await self.get_document(ctx, document_id)
        if doc is None:
            return None

        chunk: DocumentChunk | None = None
        if chunk_id is not None:
            result = await self.session.execute(
                select(DocumentChunk).where(
                    DocumentChunk.document_id == document_id,
                    DocumentChunk.tenant_id == ctx.tenant_id,
                    DocumentChunk.chunk_id == chunk_id,
                )
            )
            chunk = result.scalar_one_or_none()
            if chunk is None:
                # Older rows may store the primary key in the link.
                chunk = await self.session.get(DocumentChunk, chunk_id)
                if chunk is not None and (
                    chunk.document_id != document_id or chunk.tenant_id != ctx.tenant_id
                ):
                    chunk = None

        if chunk is None and page is not None:
            result = await self.session.execute(
                select(DocumentChunk)
                .where(
                    DocumentChunk.document_id == document_id,
                    DocumentChunk.tenant_id == ctx.tenant_id,
                    DocumentChunk.page_number == page,
                )
                .order_by(DocumentChunk.id)
                .limit(1)
            )
            chunk = result.scalar_one_or_none()

        page_content: str | None = None
        page_number = page if page is not None else (chunk.page_number if chunk else None)
        if page_number is not None:
            page_result = await self.session.execute(
                select(DocumentPage).where(
                    DocumentPage.document_id == document_id,
                    DocumentPage.tenant_id == ctx.tenant_id,
                    DocumentPage.page_number == page_number,
                )
            )
            page_row = page_result.scalar_one_or_none()
            if page_row is not None and page_row.content_md:
                page_content = page_row.content_md

        content = (chunk.content if chunk and chunk.content else None) or page_content
        if not content:
            return {
                "document_id": doc.id,
                "document_title": doc.title,
                "page_number": page_number,
                "chunk_id": chunk.chunk_id if chunk else None,
                "section_path": chunk.section_path if chunk else None,
                "content": "",
                "page_content": page_content,
            }

        return {
            "document_id": doc.id,
            "document_title": doc.title,
            "page_number": page_number,
            "chunk_id": chunk.chunk_id if chunk else None,
            "section_path": chunk.section_path if chunk else None,
            "content": content,
            "page_content": page_content,
        }
