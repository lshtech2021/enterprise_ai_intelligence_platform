"""Unit tests for fake Superset guest tokens (BI-01)."""

from uuid import uuid4

import pytest

from eaip_api.providers.analytics import (
    PostgresSupersetAnalyticsProvider,
    mint_fake_guest_token,
    should_use_fake_superset,
)
from eaip_api.settings import Settings
from eaip_domain.context import TenantContext


def _ctx() -> TenantContext:
    return TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="analyst-1",
        principals=["user:analyst-1"],
        trace_id="trace-guest",
    )


def test_mint_fake_guest_token_shape() -> None:
    token = mint_fake_guest_token("dash-1", str(uuid4()), "secret")
    assert token.startswith("eaip.fake.")
    parts = token.split(".")
    assert len(parts) >= 4


@pytest.mark.asyncio
async def test_provider_returns_fake_token_when_flag_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EAIP_FAKE_SUPERSET", "1")
    settings = Settings(fake_superset=True, superset_guest_secret="test-secret")
    provider = PostgresSupersetAnalyticsProvider(settings=settings)
    ctx = _ctx()
    session = await provider.mint_dashboard_guest_token(ctx, "ops-kpi")
    assert session.dashboard_id == "ops-kpi"
    assert session.expires_in_seconds == 300
    assert session.guest_token.startswith("eaip.fake.")


def test_should_use_fake_superset_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EAIP_FAKE_SUPERSET", "true")
    assert should_use_fake_superset(Settings()) is True
    monkeypatch.delenv("EAIP_FAKE_SUPERSET", raising=False)
    assert should_use_fake_superset(Settings(fake_superset=False)) is False
