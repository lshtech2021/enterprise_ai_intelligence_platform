"""Unit tests for fake-auth header → TenantContext (SEC-01)."""

from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from eaip_api.auth.oidc import (
    auth_bypass_enabled,
    build_tenant_context_from_headers,
    normalize_principals,
    tenant_context_from_claims,
)
from eaip_api.settings import Settings


def _request(headers: dict[str, str]) -> Request:
    raw = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in headers.items()]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": raw,
        "client": ("127.0.0.1", 123),
        "server": ("test", 80),
    }
    return Request(scope)


def test_fake_auth_builds_tenant_context() -> None:
    tenant_id = uuid4()
    workspace_id = uuid4()
    request = _request(
        {
            "X-Tenant-Id": str(tenant_id),
            "X-Workspace-Id": str(workspace_id),
            "X-User-Id": "alice",
            "X-Principals": "group:finance,workspace:ops",
            "X-Trace-Id": "trace-abc",
        }
    )
    ctx = build_tenant_context_from_headers(request)
    assert ctx.tenant_id == tenant_id
    assert ctx.workspace_id == workspace_id
    assert ctx.user_id == "alice"
    assert ctx.principals == ["group:finance", "workspace:ops", "user:alice"]
    assert ctx.trace_id == "trace-abc"


def test_fake_auth_defaults_user_principal_and_trace() -> None:
    tenant_id = uuid4()
    workspace_id = uuid4()
    request = _request(
        {
            "X-Tenant-Id": str(tenant_id),
            "X-Workspace-Id": str(workspace_id),
            "X-User-Id": "bob",
        }
    )
    ctx = build_tenant_context_from_headers(request)
    assert ctx.principals == ["user:bob"]
    assert len(ctx.trace_id) == 32


def test_fake_auth_requires_headers() -> None:
    request = _request({"X-User-Id": "only-user"})
    with pytest.raises(HTTPException) as exc:
        build_tenant_context_from_headers(request)
    assert exc.value.status_code == 401


def test_normalize_principals() -> None:
    principals = normalize_principals(["finance", "group:legal"], ["admin"], "u-1")
    assert principals == ["group:finance", "group:legal", "group:admin", "user:u-1"]


def test_tenant_context_from_claims_custom_claim() -> None:
    tenant_id = uuid4()
    workspace_id = uuid4()
    ctx = tenant_context_from_claims(
        {
            "https://eaip/tenant_id": str(tenant_id),
            "sub": "carol",
            "groups": ["finance"],
            "realm_access": {"roles": ["analyst"]},
        },
        workspace_header=str(workspace_id),
        trace_header="tr-1",
    )
    assert ctx.tenant_id == UUID(str(tenant_id))
    assert ctx.workspace_id == workspace_id
    assert "group:finance" in ctx.principals
    assert "group:analyst" in ctx.principals
    assert "user:carol" in ctx.principals
    assert ctx.trace_id == "tr-1"


def test_auth_bypass_from_settings() -> None:
    assert auth_bypass_enabled(Settings(debug=True)) is True
    assert auth_bypass_enabled(Settings(auth_disabled=True)) is True
    assert auth_bypass_enabled(Settings(debug=False, auth_disabled=False)) is False
