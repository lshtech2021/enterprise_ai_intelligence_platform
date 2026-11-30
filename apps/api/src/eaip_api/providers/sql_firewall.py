"""Pure SQL AST firewall for AnalyticsProvider.execute_validated_sql (BI-02)."""

from __future__ import annotations

import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

FORBIDDEN_SCHEMAS = frozenset({"pg_catalog", "information_schema", "pg_toast"})
FORBIDDEN_KEYWORDS = frozenset(
    {
        "insert",
        "update",
        "delete",
        "drop",
        "create",
        "alter",
        "truncate",
        "copy",
        "grant",
        "revoke",
        "call",
        "do",
        "execute",
        "merge",
        "replace",
        "vacuum",
        "analyze",
        "reindex",
        "cluster",
        "refresh",
        "set",
        "reset",
        "show",
        "listen",
        "notify",
        "load",
        "security",
    }
)


class SqlFirewallError(ValueError):
    """Raised when SQL fails validation."""


def normalize_relation_name(table: exp.Table) -> str:
    """Return schema.table or table (lowercased) for allowlist checks."""
    name = table.name
    if not name:
        return ""
    schema = table.db or table.catalog
    if schema:
        return f"{schema}.{name}".lower()
    return name.lower()


def _relation_aliases(allowed: set[str]) -> set[str]:
    """Expand allowlist with unqualified names when schema-qualified entries exist."""
    out = {a.lower() for a in allowed}
    for item in list(out):
        if "." in item:
            out.add(item.split(".", 1)[1])
    return out


def extract_cte_names(expression: exp.Expression) -> set[str]:
    """CTE aliases are not physical tables and must be excluded from allowlist checks."""
    names: set[str] = set()
    for cte in expression.find_all(exp.CTE):
        alias = cte.alias
        if alias:
            names.add(str(alias).lower())
        # sqlglot may store alias on CTE.alias_or_name
        alias_or_name = getattr(cte, "alias_or_name", None)
        if alias_or_name:
            names.add(str(alias_or_name).lower())
    return names


def extract_table_names(expression: exp.Expression) -> set[str]:
    cte_names = extract_cte_names(expression)
    names: set[str] = set()
    for table in expression.find_all(exp.Table):
        rel = normalize_relation_name(table)
        if not rel:
            continue
        short = rel.split(".")[-1]
        if rel in cte_names or short in cte_names:
            continue
        names.add(rel)
    return names


def _reject_forbidden_nodes(expression: exp.Expression) -> None:
    # Reject DML / DDL / COPY / INTO / command-like nodes.
    forbidden_types = (
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Drop,
        exp.Create,
        exp.Alter,
        exp.Command,
        exp.Copy,
        exp.Grant,
        exp.TruncateTable,
        exp.Merge,
    )
    for node_type in forbidden_types:
        if expression.find(node_type):
            raise SqlFirewallError(f"Forbidden SQL construct: {node_type.__name__}")

    if expression.find(exp.Into):
        raise SqlFirewallError("SELECT INTO is not allowed")

    # Reject SELECT … INTO via properties when present.
    for select in expression.find_all(exp.Select):
        into = select.args.get("into")
        if into is not None:
            raise SqlFirewallError("SELECT INTO is not allowed")


def _reject_forbidden_schemas(expression: exp.Expression) -> None:
    for table in expression.find_all(exp.Table):
        schema = (table.db or table.catalog or "").lower()
        if schema in FORBIDDEN_SCHEMAS:
            raise SqlFirewallError(f"Access to schema '{schema}' is forbidden")
        # Bare pg_* system catalogs
        name = (table.name or "").lower()
        if name.startswith("pg_") and schema in {"", "pg_catalog"}:
            raise SqlFirewallError(f"Access to system catalog '{name}' is forbidden")


def _reject_multiple_statements(raw_sql: str) -> None:
    stripped = raw_sql.strip().rstrip(";")
    # Heuristic: another statement after semicolon (ignoring trailing).
    if ";" in stripped:
        raise SqlFirewallError("Multiple SQL statements are not allowed")


def _reject_keyword_smuggling(raw_sql: str) -> None:
    # Catch COPY / DDL that sqlglot may treat as Command with opaque text.
    tokens = re.findall(r"[A-Za-z_]+", raw_sql.lower())
    if not tokens:
        raise SqlFirewallError("Empty SQL")
    first = tokens[0]
    if first in FORBIDDEN_KEYWORDS and first not in {"with", "select", "table", "values"}:
        # WITH / SELECT are fine; TABLE alone is odd but handled by AST.
        if first != "with":
            raise SqlFirewallError(f"Statement type '{first.upper()}' is not allowed")


def force_limit(expression: exp.Expression, max_rows: int) -> exp.Expression:
    """Ensure the outer SELECT has LIMIT <= max_rows."""
    if max_rows < 1:
        raise SqlFirewallError("max_rows must be >= 1")

    root = expression
    # Unwrap WITH … SELECT
    select = root
    if isinstance(root, exp.With):
        select = root.this
    if not isinstance(select, exp.Select):
        # Subquery / Union: wrap
        wrapped = exp.select("*").from_(exp.Subquery(this=root, alias="q"))
        wrapped = wrapped.limit(max_rows)
        return wrapped

    existing = select.args.get("limit")
    if existing is None:
        return select.limit(max_rows)

    # Parse existing limit literal if possible.
    limit_expr = existing.expression if isinstance(existing, exp.Limit) else existing
    try:
        current = int(limit_expr.this if hasattr(limit_expr, "this") else limit_expr)
    except (TypeError, ValueError, AttributeError):
        return select.limit(max_rows)

    if current > max_rows:
        select.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
    return select if not isinstance(root, exp.With) else root


def validate_and_rewrite_sql(
    raw_sql: str,
    allowed_tables: set[str],
    max_rows: int = 500,
) -> str:
    """
    Parse SQL (postgres dialect), enforce SELECT-only allowlist, inject LIMIT.

    Returns the rewritten SQL string.
    """
    if not raw_sql or not raw_sql.strip():
        raise SqlFirewallError("Empty SQL")

    _reject_multiple_statements(raw_sql)
    _reject_keyword_smuggling(raw_sql)

    try:
        expressions = sqlglot.parse(raw_sql, read="postgres")
    except ParseError as exc:
        raise SqlFirewallError(f"SQL parse error: {exc}") from exc

    if not expressions or expressions[0] is None:
        raise SqlFirewallError("SQL parse produced no expression")
    if len(expressions) > 1:
        raise SqlFirewallError("Multiple SQL statements are not allowed")

    expression = expressions[0]

    # Must be Select or With(Select)
    root = expression
    if isinstance(root, exp.With):
        if not isinstance(root.this, (exp.Select, exp.Union)):
            raise SqlFirewallError("Only SELECT statements are allowed")
    elif isinstance(root, exp.Union):
        pass
    elif isinstance(root, exp.Select):
        pass
    else:
        raise SqlFirewallError(
            f"Only SELECT statements are allowed (got {type(root).__name__})"
        )

    _reject_forbidden_nodes(expression)
    _reject_forbidden_schemas(expression)

    allow = _relation_aliases(allowed_tables)
    used = extract_table_names(expression)
    if not used:
        raise SqlFirewallError("SQL must reference at least one allowlisted table/view")

    for name in used:
        short = name.split(".")[-1]
        if name not in allow and short not in allow:
            raise SqlFirewallError(f"Table/view '{name}' is not allowlisted")
        schema = name.split(".")[0] if "." in name else ""
        if schema in FORBIDDEN_SCHEMAS:
            raise SqlFirewallError(f"Access to schema '{schema}' is forbidden")

    rewritten = force_limit(expression, max_rows)
    return rewritten.sql(dialect="postgres")
