"""Smoke tests that integration contracts import and validate models."""

from uuid import uuid4

from eaip_domain.context import TenantContext
from eaip_integration.analytics import AnalyticalQueryResult, MetricDefinition, SupersetEmbedSession
from eaip_integration.knowledge import CitationChunk, DocumentIngestRequest
from eaip_integration.workflow import WorkflowTriggerResult


def _ctx() -> TenantContext:
    return TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="u1",
        principals=["workspace:1"],
        trace_id="t1",
    )


def test_document_ingest_request() -> None:
    req = DocumentIngestRequest(
        document_id=uuid4(),
        version=1,
        s3_uri="s3://eaip-documents/t/doc.pdf",
        mime_type="application/pdf",
        acl_principals=["workspace:1"],
    )
    assert req.metadata == {}
    assert _ctx().tenant_id


def test_citation_chunk() -> None:
    chunk = CitationChunk(
        document_id=uuid4(),
        chunk_id=uuid4(),
        document_title="Report",
        page_number=2,
        section_path="1.2",
        content="hello",
        score=0.9,
    )
    assert chunk.bbox is None


def test_analytics_models() -> None:
    metric = MetricDefinition(
        name="revenue",
        description="Monthly revenue",
        sql_view="v_revenue",
        dimensions=["month"],
        allowed_filters=["region"],
    )
    result = AnalyticalQueryResult(
        validated_sql="SELECT 1",
        columns=["n"],
        rows=[{"n": 1}],
        row_count=1,
        truncated=False,
        execution_ms=3,
    )
    session = SupersetEmbedSession(
        dashboard_id="d1",
        guest_token="tok",
        expires_in_seconds=300,
    )
    assert metric.name == "revenue"
    assert result.row_count == 1
    assert session.expires_in_seconds == 300


def test_workflow_trigger_result() -> None:
    result = WorkflowTriggerResult(run_id="run-1", status="running")
    assert result.status == "running"
