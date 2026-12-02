from types import SimpleNamespace

from eaip_agent.metrics_select import select_metric_for_question


def test_selects_incident_metric_from_question() -> None:
    metrics = [
        SimpleNamespace(name="revenue_daily", description="", sql_view="analytics.vw_revenue_daily"),
        SimpleNamespace(name="incident_rate", description="", sql_view="analytics.vw_incident_rate"),
    ]
    chosen = select_metric_for_question("Why did dock delays and incidents spike?", metrics)
    assert chosen is not None
    assert chosen.name == "incident_rate"


def test_falls_back_to_first_metric() -> None:
    metrics = [
        SimpleNamespace(name="revenue_daily", description="", sql_view="analytics.vw_revenue_daily"),
    ]
    chosen = select_metric_for_question("Tell me something unrelated", metrics)
    assert chosen is not None
    assert chosen.name == "revenue_daily"
