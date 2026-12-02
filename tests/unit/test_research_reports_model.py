"""Research report model fields for durable storage."""

from eaip_api.db.models import ResearchReport


def test_research_report_tablename() -> None:
    assert ResearchReport.__tablename__ == "research_reports"
    cols = {c.name for c in ResearchReport.__table__.columns}
    assert {"id", "tenant_id", "workspace_id", "question", "report", "s3_uri"} <= cols
