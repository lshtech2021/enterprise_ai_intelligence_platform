"""Agent research report routes (AGENT-01)."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from eaip_agent.graph import ResearchReportGraph, report_to_markdown
from eaip_api.auth.oidc import get_tenant_context
from eaip_api.db.models import ResearchReport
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


class StoredReportOut(BaseModel):
    id: str
    question: str
    title: str | None = None
    summary: str | None = None
    report: dict[str, Any]
    s3_uri: str | None = None
    created_at: datetime
    user_id: str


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
    report_id = uuid4()

    s3_uri: str | None = None
    try:
        storage = S3Storage(settings)
        key = f"reports/{ctx.tenant_id}/{report_id}.md"
        md = report_to_markdown(report)
        s3_uri = storage.upload_bytes(
            key, md.encode("utf-8"), content_type="text/markdown"
        )
    except Exception as exc:  # noqa: BLE001 — S3 optional in tests
        logger.info("Skipping report S3 upload: %s", exc)

    row = ResearchReport(
        id=report_id,
        tenant_id=ctx.tenant_id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user_id,
        question=body.question,
        title=str(report.get("title") or "") or None,
        summary=str(report.get("summary") or "") or None,
        report={**report, "question": body.question},
        s3_uri=s3_uri,
    )
    session.add(row)

    await write_audit(
        session,
        ctx,
        action="agent.research",
        resource_type="report",
        resource_id=str(report_id),
        details={
            "question": body.question,
            "title": report.get("title"),
            "citation_count": len(report.get("citations") or []),
        },
    )

    return ResearchResponse(
        report_id=str(report_id),
        report={**report, "question": body.question},
        s3_uri=s3_uri,
    )


@router.get("/api/v1/agent/reports", response_model=list[StoredReportOut])
async def list_reports(
    ctx: TenantContext = Depends(get_tenant_context),
    session: AsyncSession = Depends(get_db),
    limit: int = 50,
) -> list[StoredReportOut]:
    result = await session.execute(
        select(ResearchReport)
        .where(
            ResearchReport.tenant_id == ctx.tenant_id,
            ResearchReport.workspace_id == ctx.workspace_id,
        )
        .order_by(ResearchReport.created_at.desc())
        .limit(min(max(limit, 1), 100))
    )
    rows = result.scalars().all()
    return [
        StoredReportOut(
            id=str(r.id),
            question=r.question,
            title=r.title,
            summary=r.summary,
            report=r.report,
            s3_uri=r.s3_uri,
            created_at=r.created_at,
            user_id=r.user_id,
        )
        for r in rows
    ]


@router.get("/api/v1/agent/reports/{report_id}", response_model=StoredReportOut)
async def get_report(
    report_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    session: AsyncSession = Depends(get_db),
) -> StoredReportOut:
    row = await session.get(ResearchReport, report_id)
    if (
        row is None
        or row.tenant_id != ctx.tenant_id
        or row.workspace_id != ctx.workspace_id
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return StoredReportOut(
        id=str(row.id),
        question=row.question,
        title=row.title,
        summary=row.summary,
        report=row.report,
        s3_uri=row.s3_uri,
        created_at=row.created_at,
        user_id=row.user_id,
    )
