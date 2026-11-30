"""Unit tests for TenantContext (PRD §4.A)."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from eaip_domain.context import TenantContext


def test_tenant_context_valid() -> None:
    ctx = TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="user-1",
        principals=["workspace:abc", "group:finance"],
        delegated_token=None,
        trace_id="trace-123",
    )
    assert ctx.user_id == "user-1"
    assert len(ctx.principals) == 2
    assert ctx.delegated_token is None


def test_tenant_context_requires_principals() -> None:
    with pytest.raises(ValidationError):
        TenantContext(
            tenant_id=uuid4(),
            workspace_id=uuid4(),
            user_id="user-1",
            principals=[],
            trace_id="trace-123",
        )


def test_tenant_context_with_delegated_token() -> None:
    ctx = TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="agent-bot",
        principals=["workspace:abc"],
        delegated_token="eyJhbGciOiJSUzI1NiJ9.example",
        trace_id="trace-456",
    )
    assert ctx.delegated_token is not None
