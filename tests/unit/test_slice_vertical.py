"""SLICE-01 contract tests: agent + analytics + report shape for the vertical slice."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from eaip_agent.graph import ResearchReportGraph
from eaip_api.main import create_app
from eaip_api.providers.sql_firewall import validate_and_rewrite_sql
from eaip_domain.context import TenantContext
from eaip_integration.analytics import (
    AnalyticalQueryResult,
    MetricDefinition,
    SupersetEmbedSession,
)
from eaip_integration.knowledge import CitationChunk, DocumentIngestRequest


class _FakeKnowledge:
    def __init__(self, chunks: list[CitationChunk]) -> None:
        self.chunks = chunks

    async def ingest_document(self, ctx: TenantContext, req: DocumentIngestRequest) -> str:
        return "job-fake"

    async def retrieve(
        self,
        ctx: TenantContext,
        query: str,
        top_k: int = 10,
        filters: dict | None = None,
    ) -> list[CitationChunk]:
        return self.chunks[:top_k]

    async def delete_document(self, ctx: TenantContext, document_id: UUID) -> None:
        return None


class _FakeAnalytics:
    async def list_semantic_metrics(self, ctx: TenantContext) -> list[MetricDefinition]:
        return [
            MetricDefinition(
                name="revenue_daily",
                description="Daily revenue",
                sql_view="analytics.vw_revenue_daily",
                dimensions=["metric_date"],
                allowed_filters=["tenant_id"],
            )
        ]

    async def execute_validated_sql(
        self, ctx: TenantContext, raw_sql: str, max_rows: int = 500
    ) -> AnalyticalQueryResult:
        validated = validate_and_rewrite_sql(
            raw_sql,
            {"analytics.vw_revenue_daily", "vw_revenue_daily"},
            max_rows=max_rows,
        )
        return AnalyticalQueryResult(
            validated_sql=validated,
            columns=["metric_date", "revenue"],
            rows=[{"metric_date": "2024-01-01", "revenue": 1000}],
            row_count=1,
            truncated=False,
            execution_ms=1,
        )

    async def mint_dashboard_guest_token(
        self, ctx: TenantContext, dashboard_id: str
    ) -> SupersetEmbedSession:
        return SupersetEmbedSession(
            dashboard_id=dashboard_id,
            guest_token="fake.guest.token",
            expires_in_seconds=300,
        )


@pytest.fixture
def ctx() -> TenantContext:
    return TenantContext(
        tenant_id=UUID("00000000-0000-4000-8000-000000000001"),
        workspace_id=UUID("00000000-0000-4000-8000-0000000000a1"),
        user_id="dev-user",
        principals=["workspace:ops", "group:analysts", "user:dev-user"],
        trace_id="slice-test",
    )


@pytest.mark.asyncio
async def test_slice_research_combines_docs_and_sql(ctx: TenantContext) -> None:
    doc_id = uuid4()
    chunk_id = uuid4()
    knowledge = _FakeKnowledge(
        [
            CitationChunk(
                document_id=doc_id,
                chunk_id=chunk_id,
                document_title="Q3 Ops Memo",
                page_number=2,
                section_path="Fill Rate",
                content="Warehouse fill rate dropped due to carrier delays.",
                score=0.91,
            )
        ]
    )
    graph = ResearchReportGraph(
        knowledge=knowledge,
        analytics=_FakeAnalytics(),
        fake_llm=True,
    )
    report = await graph.ainvoke(ctx, "Why did warehouse fill rate drop in Q3?")

    assert report["title"]
    assert report["summary"]
    assert any(s.get("heading") == "Analytical metrics" for s in report["sections"])
    assert report["citations"]
    assert report["citations"][0]["chunk_id"] == str(chunk_id)
    assert report["citations"][0]["page_number"] == 2
    assert "carrier delays" in report["citations"][0]["quote"]


def test_health_and_openapi_include_slice_routes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EAIP_AUTH_DISABLED", "1")
    monkeypatch.setenv("EAIP_FAKE_SUPERSET", "1")
    monkeypatch.setenv("EAIP_FAKE_LLM", "1")
    from eaip_api.settings import get_settings

    get_settings.cache_clear()
    client = TestClient(create_app())
    assert client.get("/health").json()["status"] == "ok"
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/documents/upload" in paths
    assert "/api/v1/agent/research" in paths
    assert "/api/v1/analytics/dashboards/{dashboard_id}/embed-token" in paths
    assert "/api/v1/analytics/metrics" in paths
    get_settings.cache_clear()


def test_embed_token_with_dev_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EAIP_AUTH_DISABLED", "1")
    monkeypatch.setenv("EAIP_FAKE_SUPERSET", "1")
    from eaip_api.settings import get_settings

    get_settings.cache_clear()
    client = TestClient(create_app())
    headers = {
        "X-Tenant-Id": "00000000-0000-4000-8000-000000000001",
        "X-Workspace-Id": "00000000-0000-4000-8000-0000000000a1",
        "X-User-Id": "dev-user",
        "X-Principals": "workspace:ops,group:analysts",
    }
    res = client.post("/api/v1/analytics/dashboards/eaip-ops-kpis/embed-token", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["dashboard_id"] == "eaip-ops-kpis"
    assert body["guest_token"]
    assert body["expires_in_seconds"] == 300
    get_settings.cache_clear()
