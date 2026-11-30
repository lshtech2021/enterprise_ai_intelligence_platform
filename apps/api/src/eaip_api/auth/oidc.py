"""OIDC JWT verification (Keycloak JWKS) and TenantContext construction."""

from __future__ import annotations

import os
from typing import Any
from uuid import UUID, uuid4

import httpx
from fastapi import Depends, HTTPException, Request, status
from jose import JWTError, jwk, jwt

from eaip_api.settings import Settings, get_settings
from eaip_domain.context import TenantContext

_jwks_cache: dict[str, Any] = {}


def auth_bypass_enabled(settings: Settings | None = None) -> bool:
    """True when debug mode or EAIP_AUTH_DISABLED allows header-based fake auth."""
    if settings is not None:
        return bool(settings.debug or settings.auth_disabled)
    cfg = get_settings()
    if cfg.debug or cfg.auth_disabled:
        return True
    flag = os.environ.get("EAIP_AUTH_DISABLED", "").strip().lower()
    return flag in {"1", "true", "yes", "on"}


def normalize_principals(
    groups: list[Any] | None,
    roles: list[Any] | None,
    user_id: str,
) -> list[str]:
    """Normalize Keycloak groups/roles to `group:…` strings and append `user:{sub}`."""
    principals: list[str] = []
    for raw in list(groups or []) + list(roles or []):
        value = str(raw).strip()
        if not value:
            continue
        if ":" in value:
            principals.append(value)
        else:
            principals.append(f"group:{value}")
    user_principal = f"user:{user_id}"
    if user_principal not in principals:
        principals.append(user_principal)
    seen: set[str] = set()
    ordered: list[str] = []
    for p in principals:
        if p not in seen:
            seen.add(p)
            ordered.append(p)
    return ordered


def build_tenant_context_from_headers(request: Request) -> TenantContext:
    """Build TenantContext from X-Tenant-Id / X-Workspace-Id / X-User-Id / X-Principals."""
    tenant_raw = request.headers.get("X-Tenant-Id")
    workspace_raw = request.headers.get("X-Workspace-Id")
    user_id = request.headers.get("X-User-Id")
    if not tenant_raw or not workspace_raw or not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Fake auth requires X-Tenant-Id, X-Workspace-Id, and X-User-Id",
        )
    principals_raw = request.headers.get("X-Principals", "")
    principals = [p.strip() for p in principals_raw.split(",") if p.strip()]
    if not principals:
        principals = [f"user:{user_id}"]
    elif f"user:{user_id}" not in principals:
        principals = [*principals, f"user:{user_id}"]
    trace_id = request.headers.get("X-Trace-Id") or uuid4().hex
    return TenantContext(
        tenant_id=UUID(tenant_raw),
        workspace_id=UUID(workspace_raw),
        user_id=user_id,
        principals=principals,
        trace_id=trace_id,
    )


async def fetch_jwks(issuer: str) -> dict[str, Any]:
    """Fetch and cache JWKS from `{issuer}/protocol/openid-connect/certs`."""
    cached = _jwks_cache.get(issuer)
    if cached is not None:
        return cached
    url = f"{issuer.rstrip('/')}/protocol/openid-connect/certs"
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(url)
        response.raise_for_status()
        payload = response.json()
    _jwks_cache[issuer] = payload
    return payload


def clear_jwks_cache() -> None:
    _jwks_cache.clear()


def _signing_key(token: str, jwks: dict[str, Any]) -> Any:
    header = jwt.get_unverified_header(token)
    kid = header.get("kid")
    keys = jwks.get("keys") or []
    for key_data in keys:
        if kid is None or key_data.get("kid") == kid:
            return jwk.construct(key_data)
    if keys:
        return jwk.construct(keys[0])
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No JWKS signing key available",
    )


async def verify_bearer_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify Bearer JWT against Keycloak JWKS; validate issuer and audience."""
    try:
        jwks = await fetch_jwks(settings.keycloak_issuer)
        key = _signing_key(token, jwks)
        return jwt.decode(
            token,
            key,
            algorithms=["RS256", "ES256", "ES384", "ES512"],
            audience=settings.keycloak_audience,
            issuer=settings.keycloak_issuer,
            options={"verify_aud": True, "verify_iss": True},
        )
    except HTTPException:
        raise
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"JWKS fetch failed: {exc}",
        ) from exc


def tenant_context_from_claims(
    claims: dict[str, Any],
    *,
    workspace_header: str | None = None,
    trace_header: str | None = None,
    delegated_token: str | None = None,
) -> TenantContext:
    """Map OIDC claims (+ optional workspace/trace headers) to TenantContext."""
    tenant_raw = claims.get("tenant_id") or claims.get("https://eaip/tenant_id")
    if not tenant_raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing tenant_id claim",
        )
    workspace_raw = claims.get("workspace_id") or workspace_header
    if not workspace_raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing workspace_id claim or X-Workspace-Id header",
        )
    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing sub claim",
        )
    groups = claims.get("groups")
    if groups is not None and not isinstance(groups, list):
        groups = [groups]
    realm_access = claims.get("realm_access") or {}
    roles = realm_access.get("roles") if isinstance(realm_access, dict) else None
    principals = normalize_principals(groups, roles, str(user_id))
    return TenantContext(
        tenant_id=UUID(str(tenant_raw)),
        workspace_id=UUID(str(workspace_raw)),
        user_id=str(user_id),
        principals=principals,
        delegated_token=delegated_token,
        trace_id=trace_header or uuid4().hex,
    )


async def get_tenant_context(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> TenantContext:
    """FastAPI dependency: OIDC Bearer JWT or (dev/test) header-based fake auth."""
    if auth_bypass_enabled(settings):
        return build_tenant_context_from_headers(request)

    auth = request.headers.get("Authorization")
    if not auth or not auth.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token",
        )
    token = auth.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty Bearer token",
        )
    claims = await verify_bearer_token(token, settings)
    return tenant_context_from_claims(
        claims,
        workspace_header=request.headers.get("X-Workspace-Id"),
        trace_header=request.headers.get("X-Trace-Id"),
        delegated_token=token,
    )
