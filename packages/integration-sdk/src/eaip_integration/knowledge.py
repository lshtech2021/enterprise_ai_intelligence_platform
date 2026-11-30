"""KnowledgeProvider contract (PRD §4.B)."""

from typing import Any, Protocol
from uuid import UUID

from pydantic import BaseModel

from eaip_domain.context import TenantContext


class DocumentIngestRequest(BaseModel):
    document_id: UUID  # Owned by EAIP Core, never third-party ID
    version: int
    s3_uri: str  # SeaweedFS / S3 canonical path
    mime_type: str
    acl_principals: list[str]  # e.g., ["workspace:123", "group:finance"]
    metadata: dict[str, Any] = {}


class CitationChunk(BaseModel):
    document_id: UUID
    chunk_id: UUID
    document_title: str
    page_number: int | None
    section_path: str | None
    content: str
    score: float
    bbox: dict[str, float] | None = None  # Page bounding box for PDF highlight


class KnowledgeProvider(Protocol):
    async def ingest_document(
        self, ctx: TenantContext, req: DocumentIngestRequest
    ) -> str:
        """Returns external job_id; emits completion event with normalized pages/chunks."""
        ...

    async def retrieve(
        self,
        ctx: TenantContext,
        query: str,
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[CitationChunk]:
        """MUST pre-filter by ctx.tenant_id, ctx.workspace_id, and ctx.principals."""
        ...

    async def delete_document(self, ctx: TenantContext, document_id: UUID) -> None:
        ...
