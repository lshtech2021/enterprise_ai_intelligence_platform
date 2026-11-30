"""ACL filter helpers for knowledge retrieval."""

from __future__ import annotations

from uuid import UUID

from eaip_domain.context import TenantContext


def retrieve_filter_sql(alias: str = "") -> str:
    """
    SQL WHERE fragment enforcing tenant_id, workspace_id, and ACL principal overlap.

    Uses PostgreSQL array overlap (`&&`) so rows are visible when
    `acl_principals` is NULL or intersects the caller's principals.
    """
    prefix = f"{alias}." if alias else ""
    return (
        f"{prefix}tenant_id = :tenant_id "
        f"AND {prefix}workspace_id = :workspace_id "
        f"AND ({prefix}acl_principals IS NULL "
        f"OR {prefix}acl_principals && CAST(:principals AS text[]))"
    )


# Stable export for tests / callers that expect a constant clause shape.
RETRIEVE_FILTER_SQL = retrieve_filter_sql()


def principals_overlap(
    acl_principals: list[str] | None,
    ctx_principals: list[str],
) -> bool:
    """True when ACL is open (NULL) or shares at least one principal with ctx."""
    if acl_principals is None:
        return True
    return bool(set(acl_principals) & set(ctx_principals))


def build_retrieve_filter_clause(
    ctx: TenantContext,
    *,
    alias: str = "",
) -> tuple[str, dict[str, object]]:
    """Return SQL WHERE fragment and bind params for hybrid retrieve pre-filter."""
    params: dict[str, object] = {
        "tenant_id": str(ctx.tenant_id) if isinstance(ctx.tenant_id, UUID) else ctx.tenant_id,
        "workspace_id": (
            str(ctx.workspace_id) if isinstance(ctx.workspace_id, UUID) else ctx.workspace_id
        ),
        "principals": list(ctx.principals),
    }
    return retrieve_filter_sql(alias), params
