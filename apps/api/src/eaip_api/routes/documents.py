"""Document upload / list / status / delete and knowledge retrieve routes."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from eaip_api.auth.oidc import get_tenant_context
from eaip_api.db.session import apply_tenant_gucs, get_db
from eaip_api.services.documents import DocumentService
from eaip_api.settings import Settings, get_settings
from eaip_api.storage.s3 import S3Storage
from eaip_domain.context import TenantContext
from eaip_integration.knowledge import DocumentIngestRequest

router = APIRouter()


class DocumentOut(BaseModel):
    id: UUID
    title: str
    mime_type: str
    status: str
    version: int
    s3_uri: str
    workspace_id: UUID
    acl_principals: list[str] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    model_config = {"from_attributes": True}


class UploadResponse(BaseModel):
    document: DocumentOut
    job_id: str


class RetrieveRequest(BaseModel):
    query: str
    top_k: int = Field(default=10, ge=1, le=100)


class CitationOut(BaseModel):
    document_id: UUID
    chunk_id: UUID
    document_title: str
    page_number: int | None
    section_path: str | None
    content: str
    score: float
    bbox: dict[str, float] | None = None


def get_document_service(
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentService:
    storage = S3Storage(settings)
    return DocumentService(session=session, storage=storage, settings=settings)


def _document_out(doc: Any) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        title=doc.title,
        mime_type=doc.mime_type,
        status=doc.status,
        version=doc.version,
        s3_uri=doc.s3_uri,
        workspace_id=doc.workspace_id,
        acl_principals=doc.acl_principals,
        metadata=doc.metadata_ or {},
    )


@router.post("/api/v1/documents/upload", response_model=UploadResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(get_tenant_context),
    service: DocumentService = Depends(get_document_service),
    settings: Settings = Depends(get_settings),
) -> UploadResponse:
    content = await file.read()
    mime_type = file.content_type or "application/octet-stream"
    filename = file.filename or "upload.bin"
    doc, job_id = await service.upload(
        ctx,
        filename=filename,
        content=content,
        mime_type=mime_type,
        metadata={"filename": filename},
    )
    if settings.async_ingest:
        # BackgroundTasks run before the request-scoped session's post-yield
        # commit. Persist the Document row first so ingest (new session /
        # Temporal worker) can see it under RLS.
        await service.session.commit()
        await apply_tenant_gucs(service.session, ctx)
        req = DocumentIngestRequest(
            document_id=doc.id,
            version=doc.version,
            s3_uri=doc.s3_uri,
            mime_type=doc.mime_type,
            acl_principals=list(doc.acl_principals or ctx.principals),
            metadata={"filename": filename},
        )
        _schedule_async_ingest(
            background_tasks=background_tasks,
            service=service,
            settings=settings,
            ctx=ctx,
            doc=doc,
            job_id=job_id,
            req=req,
            filename=filename,
        )
    return UploadResponse(document=_document_out(doc), job_id=job_id)


def _schedule_async_ingest(
    *,
    background_tasks: BackgroundTasks,
    service: DocumentService,
    settings: Settings,
    ctx: TenantContext,
    doc: Any,
    job_id: str,
    req: DocumentIngestRequest,
    filename: str,
) -> None:
    use_temporal = bool(
        settings.temporal_ingest and (settings.temporal_host or "").strip()
    )
    if use_temporal:
        from eaip_api.providers.workflow import get_workflow_provider

        provider = get_workflow_provider(settings)
        background_tasks.add_task(
            provider.start_workflow,
            ctx,
            "DocumentIngestWorkflow",
            f"ingest:{doc.id}:{job_id}",
            {
                "document_id": str(doc.id),
                "job_id": job_id,
                "s3_uri": doc.s3_uri,
                "mime_type": doc.mime_type,
                "acl_principals": list(doc.acl_principals or ctx.principals),
                "filename": filename,
            },
        )
    else:
        background_tasks.add_task(
            service.process_ingest_job,
            ctx,
            document_id=doc.id,
            job_id=job_id,
            req=req,
        )


@router.post(
    "/api/v1/documents/{document_id}/reingest",
    response_model=UploadResponse,
)
async def reingest_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    ctx: TenantContext = Depends(get_tenant_context),
    service: DocumentService = Depends(get_document_service),
    settings: Settings = Depends(get_settings),
) -> UploadResponse:
    try:
        doc, job_id, req = await service.prepare_reingest(ctx, document_id)
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
        ) from None
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from None

    filename = str((doc.metadata_ or {}).get("filename") or "upload.bin")
    if settings.async_ingest:
        await service.session.commit()
        await apply_tenant_gucs(service.session, ctx)
        _schedule_async_ingest(
            background_tasks=background_tasks,
            service=service,
            settings=settings,
            ctx=ctx,
            doc=doc,
            job_id=job_id,
            req=req,
            filename=filename,
        )
    else:
        await service.provider.ingest_document(ctx, req)
        await service.session.refresh(doc)
    return UploadResponse(document=_document_out(doc), job_id=job_id)


class IngestJobOut(BaseModel):
    job_id: str
    status: str
    document_id: str | None = None
    error: str | None = None


@router.get("/api/v1/documents/jobs/{job_id}", response_model=IngestJobOut)
async def get_ingest_job(
    job_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    service: DocumentService = Depends(get_document_service),
) -> IngestJobOut:
    _ = ctx
    payload = service.get_ingest_job(job_id) or {"status": "unknown"}
    return IngestJobOut(
        job_id=job_id,
        status=str(payload.get("status") or "unknown"),
        document_id=payload.get("document_id"),
        error=payload.get("error"),
    )


@router.get("/api/v1/documents", response_model=list[DocumentOut])
async def list_documents(
    ctx: TenantContext = Depends(get_tenant_context),
    service: DocumentService = Depends(get_document_service),
) -> list[DocumentOut]:
    docs = await service.list_documents(ctx)
    return [_document_out(d) for d in docs]


class CitationExcerptOut(BaseModel):
    document_id: UUID
    document_title: str
    page_number: int | None = None
    chunk_id: UUID | None = None
    section_path: str | None = None
    content: str
    page_content: str | None = None


@router.get("/api/v1/documents/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    service: DocumentService = Depends(get_document_service),
) -> DocumentOut:
    doc = await service.get_document(ctx, document_id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return _document_out(doc)


@router.get(
    "/api/v1/documents/{document_id}/excerpt",
    response_model=CitationExcerptOut,
)
async def get_document_excerpt(
    document_id: UUID,
    page: int | None = None,
    chunk_id: UUID | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    service: DocumentService = Depends(get_document_service),
) -> CitationExcerptOut:
    excerpt = await service.get_citation_excerpt(
        ctx,
        document_id,
        page=page,
        chunk_id=chunk_id,
    )
    if excerpt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return CitationExcerptOut(**excerpt)


@router.get("/api/v1/documents/{document_id}/content")
async def get_document_content(
    document_id: UUID,
    download: bool = False,
    ctx: TenantContext = Depends(get_tenant_context),
    service: DocumentService = Depends(get_document_service),
) -> Response:
    """Stream the original uploaded file for inline preview (or forced download)."""
    payload = await service.get_document_content(ctx, document_id)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    disposition = "attachment" if download else "inline"
    filename = str(payload["filename"]).replace('"', "")
    return Response(
        content=payload["data"],
        media_type=str(payload["mime_type"]),
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "Cache-Control": "private, max-age=60",
            "X-Document-Title": str(payload["title"]),
        },
    )


@router.delete("/api/v1/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    service: DocumentService = Depends(get_document_service),
) -> None:
    deleted = await service.delete_document(ctx, document_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")


@router.post("/api/v1/knowledge/retrieve", response_model=list[CitationOut])
async def retrieve_knowledge(
    body: RetrieveRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    service: DocumentService = Depends(get_document_service),
) -> list[CitationOut]:
    chunks = await service.retrieve(ctx, body.query, top_k=body.top_k)
    return [
        CitationOut(
            document_id=c.document_id,
            chunk_id=c.chunk_id,
            document_title=c.document_title,
            page_number=c.page_number,
            section_path=c.section_path,
            content=c.content,
            score=c.score,
            bbox=c.bbox,
        )
        for c in chunks
    ]
