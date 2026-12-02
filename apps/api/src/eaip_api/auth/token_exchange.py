"""Keycloak OAuth2 Token Exchange helper for delegated agent calls (SEC-01)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from eaip_api.settings import Settings, get_settings

logger = logging.getLogger(__name__)


async def exchange_delegated_token(
    *,
    subject_token: str,
    audience: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    """
    Exchange a user access token for a delegated token (RFC 8693).

    Returns token payload dict or None when exchange is unavailable/disabled.
    """
    cfg = settings or get_settings()
    issuer = cfg.keycloak_issuer.rstrip("/")
    client_id = (cfg.keycloak_exchange_client_id or "").strip()
    client_secret = (cfg.keycloak_exchange_client_secret or "").strip()
    if not client_id or not client_secret:
        logger.debug("Token exchange skipped: exchange client not configured")
        return None

    token_url = f"{issuer}/protocol/openid-connect/token"
    data = {
        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
        "client_id": client_id,
        "client_secret": client_secret,
        "subject_token": subject_token,
        "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "requested_token_type": "urn:ietf:params:oauth:token-type:access_token",
    }
    if audience:
        data["audience"] = audience

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(token_url, data=data)
            if response.status_code >= 400:
                logger.info("Token exchange failed: %s", response.status_code)
                return None
            return response.json()
    except Exception:
        logger.debug("Token exchange request failed", exc_info=True)
        return None
