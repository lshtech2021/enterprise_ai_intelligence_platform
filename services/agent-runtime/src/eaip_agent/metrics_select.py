"""Pick an allowlisted metric view from the research question text."""

from __future__ import annotations

from typing import Protocol


class MetricLike(Protocol):
    name: str
    description: str
    sql_view: str


KEYWORD_HINTS: dict[str, tuple[str, ...]] = {
    "revenue_daily": ("revenue", "sales", "income", "arr", "gross"),
    "incident_rate": ("incident", "outage", "delay", "dock", "failure", "error rate"),
    "ops_kpis": ("kpi", "throughput", "ops", "operational", "warehouse"),
}


def select_metric_for_question(
    question: str,
    metrics: list[MetricLike],
) -> MetricLike | None:
    if not metrics:
        return None
    q = question.lower()
    by_name = {m.name.lower(): m for m in metrics}
    scored: list[tuple[int, MetricLike]] = []
    for name, hints in KEYWORD_HINTS.items():
        metric = by_name.get(name)
        if metric is None:
            continue
        score = sum(1 for h in hints if h in q)
        # Also match metric name / description tokens.
        score += sum(1 for token in name.replace("_", " ").split() if token and token in q)
        if score:
            scored.append((score, metric))
    if scored:
        scored.sort(key=lambda item: (-item[0], item[1].name))
        return scored[0][1]
    # Fallback: first catalog metric (stable allowlist probe).
    return metrics[0]
