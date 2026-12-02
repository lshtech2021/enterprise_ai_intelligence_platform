"""Heuristic Ragas-compatible retrieval metrics (no LLM required)."""

from __future__ import annotations

from eaip_api.observability.ragas_metrics import (
    compute_retrieval_metrics,
    heuristic_context_precision_recall,
)


def test_heuristic_precision_recall_basic() -> None:
    result = heuristic_context_precision_recall(
        question="What was revenue in 2023?",
        contexts=[
            "Total revenue was $1.2B in 2023.",
            "Unrelated HR policy text.",
        ],
        reference_hints=["$1.2B", "2023"],
    )
    assert result.backend == "heuristic"
    assert result.context_recall == 1.0
    assert result.context_precision == 0.5
    assert result.faithfulness is None


def test_heuristic_empty_hints() -> None:
    result = heuristic_context_precision_recall(
        question="anything",
        contexts=["ctx"],
        reference_hints=[],
    )
    assert result.context_precision == 0.0
    assert result.context_recall == 0.0


def test_compute_retrieval_metrics_skips_ragas_without_llm_key(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    result = compute_retrieval_metrics(
        question="revenue?",
        contexts=["Revenue grew to $50M."],
        reference_hints=["$50M"],
        answer="Revenue was $50M.",
    )
    assert result.backend == "heuristic"
    assert result.faithfulness is None
    assert result.context_recall == 1.0
