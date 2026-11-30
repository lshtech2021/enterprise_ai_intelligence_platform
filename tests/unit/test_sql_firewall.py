"""Unit tests for AnalyticsProvider SQL AST firewall (BI-02)."""

import pytest

from eaip_api.providers.sql_firewall import SqlFirewallError, validate_and_rewrite_sql

ALLOWED = {
    "analytics.vw_revenue_daily",
    "analytics.vw_incident_rate",
    "analytics.fact_ops_kpis",
}


def test_allow_select_from_vw_revenue_daily() -> None:
    sql = validate_and_rewrite_sql(
        "SELECT metric_date, revenue FROM analytics.vw_revenue_daily",
        ALLOWED,
        max_rows=100,
    )
    assert "vw_revenue_daily" in sql.lower()
    assert "limit" in sql.lower()
    assert "100" in sql


def test_allow_unqualified_view_when_catalog_is_qualified() -> None:
    sql = validate_and_rewrite_sql(
        "SELECT * FROM vw_revenue_daily WHERE revenue > 0",
        ALLOWED,
        max_rows=50,
    )
    assert "vw_revenue_daily" in sql.lower()
    assert "limit 50" in sql.lower()


def test_reject_delete() -> None:
    with pytest.raises(SqlFirewallError, match="not allowed|Forbidden"):
        validate_and_rewrite_sql("DELETE FROM analytics.vw_revenue_daily", ALLOWED)


def test_reject_update() -> None:
    with pytest.raises(SqlFirewallError):
        validate_and_rewrite_sql(
            "UPDATE analytics.fact_ops_kpis SET revenue = 0",
            ALLOWED,
        )


def test_reject_drop() -> None:
    with pytest.raises(SqlFirewallError):
        validate_and_rewrite_sql("DROP TABLE analytics.fact_ops_kpis", ALLOWED)


def test_reject_insert() -> None:
    with pytest.raises(SqlFirewallError):
        validate_and_rewrite_sql(
            "INSERT INTO analytics.fact_ops_kpis (tenant_id, metric_date) VALUES (NULL, NULL)",
            ALLOWED,
        )


def test_reject_pg_catalog() -> None:
    with pytest.raises(SqlFirewallError, match="forbidden|not allowlisted"):
        validate_and_rewrite_sql("SELECT * FROM pg_catalog.pg_tables", ALLOWED)


def test_reject_information_schema() -> None:
    with pytest.raises(SqlFirewallError, match="forbidden|not allowlisted"):
        validate_and_rewrite_sql(
            "SELECT * FROM information_schema.tables",
            ALLOWED,
        )


def test_reject_unknown_table() -> None:
    with pytest.raises(SqlFirewallError, match="not allowlisted"):
        validate_and_rewrite_sql("SELECT * FROM analytics.secret_table", ALLOWED)


def test_reject_copy() -> None:
    with pytest.raises(SqlFirewallError):
        validate_and_rewrite_sql("COPY analytics.fact_ops_kpis TO STDOUT", ALLOWED)


def test_reject_select_into() -> None:
    with pytest.raises(SqlFirewallError):
        validate_and_rewrite_sql(
            "SELECT * INTO tmp_x FROM analytics.vw_revenue_daily",
            ALLOWED,
        )


def test_reject_multiple_statements() -> None:
    with pytest.raises(SqlFirewallError, match="Multiple"):
        validate_and_rewrite_sql(
            "SELECT * FROM analytics.vw_revenue_daily; SELECT 1",
            ALLOWED,
        )


def test_limit_injection_when_missing() -> None:
    sql = validate_and_rewrite_sql(
        "SELECT revenue FROM analytics.vw_revenue_daily",
        ALLOWED,
        max_rows=25,
    )
    assert "limit 25" in sql.lower()


def test_limit_capped_when_too_large() -> None:
    sql = validate_and_rewrite_sql(
        "SELECT revenue FROM analytics.vw_revenue_daily LIMIT 9999",
        ALLOWED,
        max_rows=100,
    )
    assert "limit 100" in sql.lower()
    assert "9999" not in sql


def test_limit_preserved_when_smaller() -> None:
    sql = validate_and_rewrite_sql(
        "SELECT revenue FROM analytics.vw_revenue_daily LIMIT 10",
        ALLOWED,
        max_rows=100,
    )
    assert "limit 10" in sql.lower()


def test_with_cte_allowed_on_allowlisted() -> None:
    sql = validate_and_rewrite_sql(
        """
        WITH recent AS (
          SELECT * FROM analytics.vw_revenue_daily
        )
        SELECT * FROM recent
        """,
        ALLOWED,
        max_rows=40,
    )
    assert "limit" in sql.lower()


def test_reject_empty() -> None:
    with pytest.raises(SqlFirewallError, match="Empty"):
        validate_and_rewrite_sql("   ", ALLOWED)
