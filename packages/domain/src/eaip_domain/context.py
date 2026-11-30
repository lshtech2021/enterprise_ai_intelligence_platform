"""Core security & provenance context (PRD §4.A)."""

from uuid import UUID

from pydantic import BaseModel, Field


class TenantContext(BaseModel):
    tenant_id: UUID
    workspace_id: UUID
    user_id: str
    # Normalized Keycloak groups / roles / synced external ACL IDs
    principals: list[str] = Field(min_length=1)
    delegated_token: str | None = None
    trace_id: str
