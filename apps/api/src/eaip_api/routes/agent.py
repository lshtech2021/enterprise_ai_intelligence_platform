"""Agent research report routes (AGENT-01)."""

from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from eaip_agent.graph import ResearchReportGraph, report_to_markdown
from eaip_api.auth.oidc import get_tenant_context
from eaip_api.db.session import get_db
from eaip_api.providers.analytics import PostgresSupersetAnalyticsProvider
from eaip_api.providers.docling_pgvector import DoclingPgVectorProvider
from eaip_api.services.audit import write_audit
from eaip_api.settings import Settings, get_settings
from eaip_api.storage.s3 import S3Storage
from eaip_domain.context import TenantContext

logger = logging.getLogger(__name__)

router = APIRouter()


class ResearchRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)


class ResearchResponse(BaseModel):
    report_id: str
    report: dict[str, Any]
    s3_uri: str | None = None


def _build_graph(
    session: AsyncSession,
    settings: Settings,
) -> ResearchReportGraph:
    knowledge = DoclingPgVectorProvider(session=session, settings=settings)
    analytics = PostgresSupersetAnalyticsProvider(settings=settings)
    return ResearchReportGraph(
        knowledge=knowledge,
        analytics=analytics,
        llm_api_base=settings.llm_api_base,
        llm_api_key=settings.llm_api_key,
        llm_model=settings.llm_model,
        llm_thinking=settings.llm_thinking,
        fake_llm=settings.fake_llm if settings.fake_llm else None,
    )


@router.post("/api/v1/agent/research", response_model=ResearchResponse)
async def run_research(
    body: ResearchRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchResponse:
    graph = _build_graph(session, settings)
    report = await graph.ainvoke(ctx, body.question)
    report_id = str(uuid4())

    await write_audit(
        session,
        ctx,
        action="agent.research",
        resource_type="report",
        resource_id=report_id,
        details={
            "question": body.question,
            "title": report.get("title"),
            "citation_count": len(report.get("citations") or []),
            "report": report,
        },
    )

    s3_uri: str | None = None
    try:
        storage = S3Storage(settings)
        key = f"reports/{ctx.tenant_id}/{report_id}.md"
        md = report_to_markdown(report)
        s3_uri = storage.upload_bytes(key, md.encode("utf-8"), content_type="text/markdown")
    except Exception as exc:  # noqa: BLE001 — S3 optional in tests
        logger.info("Skipping report S3 upload: %s", exc)

    return ResearchResponse(report_id=report_id, report=report, s3_uri=s3_uri)
