import pytest
from eaip_api.auth.token_exchange import exchange_delegated_token
from eaip_api.settings import Settings


@pytest.mark.asyncio
async def test_token_exchange_skips_when_unconfigured() -> None:
    settings = Settings(
        keycloak_exchange_client_id="",
        keycloak_exchange_client_secret="",
    )
    result = await exchange_delegated_token(
        subject_token="abc",
        settings=settings,
    )
    assert result is None
