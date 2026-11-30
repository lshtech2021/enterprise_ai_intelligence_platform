"""Unit tests for retrieve ACL principal-overlap filter (INGEST-01)."""

from uuid import uuid4

from eaip_api.providers.acl import (
    RETRIEVE_FILTER_SQL,
    build_retrieve_filter_clause,
    principals_overlap,
    retrieve_filter_sql,
)
from eaip_domain.context import TenantContext


def _ctx(*principals: str) -> TenantContext:
    return TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="u1",
        principals=list(principals),
        trace_id="t1",
    )


def test_principals_overlap_null_acl_is_open() -> None:
    assert principals_overlap(None, ["group:finance"]) is True


def test_principals_overlap_intersection() -> None:
    assert principals_overlap(["group:finance", "group:legal"], ["group:finance"]) is True
    assert principals_overlap(["group:legal"], ["group:finance"]) is False


def test_retrieve_filter_sql_includes_overlap_operator() -> None:
    clause = retrieve_filter_sql()
    assert "tenant_id" in clause
    assert "workspace_id" in clause
    assert "acl_principals" in clause
    assert "&&" in clause
    assert "CAST(:principals AS text[])" in clause
    assert clause == RETRIEVE_FILTER_SQL


def test_build_retrieve_filter_clause_params() -> None:
    ctx = _ctx("group:finance", "user:u1")
    sql, params = build_retrieve_filter_clause(ctx, alias="c")
    assert "c.tenant_id" in sql
    assert "c.workspace_id" in sql
    assert "c.acl_principals &&" in sql
    assert params["tenant_id"] == str(ctx.tenant_id)
    assert params["workspace_id"] == str(ctx.workspace_id)
    assert params["principals"] == ["group:finance", "user:u1"]
