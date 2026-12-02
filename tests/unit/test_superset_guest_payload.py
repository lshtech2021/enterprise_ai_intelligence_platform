"""Superset guest token payload includes allowed dataset ids when configured."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from eaip_api.providers.analytics import PostgresSupersetAnalyticsProvider
from eaip_api.settings import Settings
from eaip_domain.context import TenantContext


@pytest.mark.asyncio
async def test_guest_token_includes_dataset_resources() -> None:
    settings = Settings(
        fake_superset=False,
        superset_internal_url="http://superset:8088",
        superset_allowed_dataset_ids="11,22",
        superset_username="admin",
        superset_password="admin",
    )
    provider = PostgresSupersetAnalyticsProvider(settings=settings)
    ctx = TenantContext(
        tenant_id=uuid4(),
        workspace_id=uuid4(),
        user_id="analyst",
        principals=["user:analyst"],
        trace_id="t",
    )

    login_resp = MagicMock()
    login_resp.raise_for_status = MagicMock()
    login_resp.json.return_value = {"access_token": "svc"}

    guest_resp = MagicMock()
    guest_resp.raise_for_status = MagicMock()
    guest_resp.json.return_value = {"token": "guest-xyz"}

    client = AsyncMock()
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None
    client.post = AsyncMock(side_effect=[login_resp, guest_resp])

    with patch("eaip_api.providers.analytics.httpx.AsyncClient", return_value=client):
        session = await provider.mint_dashboard_guest_token(ctx, "42")

    assert session.guest_token == "guest-xyz"
    guest_call = client.post.await_args_list[1]
    payload = guest_call.kwargs["json"]
    assert payload["resources"][0] == {"type": "dashboard", "id": "42"}
    assert {"type": "dataset", "id": "11"} in payload["resources"]
    assert {"type": "dataset", "id": "22"} in payload["resources"]
    assert all("tenant_id" in row["clause"] for row in payload["rls"])
