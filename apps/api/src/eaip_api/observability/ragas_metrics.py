"""
Ragas-compatible retrieval metrics.

Uses a local, deterministic context-precision/recall scorer by default so CI
does not need an LLM. When the optional `ragas` package and an OpenAI-compatible
key are present, can also compute LLM-judged faithfulness.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetrievalMetricResult:
    context_precision: float
    context_recall: float
    faithfulness: float | None = None
    backend: str = "heuristic"


def _tokenize(text: str) -> set[str]:
    return {t for t in "".join(ch.lower() if ch.isalnum() else " " for ch in text).split() if len(t) > 1}


def heuristic_context_precision_recall(
    *,
    question: str,
    contexts: list[str],
    reference_hints: list[str],
) -> RetrievalMetricResult:
    """
    Hint-oriented precision/recall for golden eval without an LLM judge.

    - recall: fraction of hints found in the concatenated contexts
    - precision: fraction of contexts that contain at least one hint
      (falls back to lexical overlap with the question when no hints match)
    """
    if not reference_hints:
        return RetrievalMetricResult(context_precision=0.0, context_recall=0.0)
    blob = "\n".join(contexts).lower()
    hits = [h for h in reference_hints if h.lower() in blob]
    recall = len(hits) / len(reference_hints)

    if not contexts:
        return RetrievalMetricResult(context_precision=0.0, context_recall=recall)

    relevant = 0
    q_tokens = _tokenize(question)
    for ctx in contexts:
        low = ctx.lower()
        if any(h.lower() in low for h in reference_hints):
            relevant += 1
            continue
        overlap = len(q_tokens & _tokenize(ctx))
        if q_tokens and overlap / len(q_tokens) >= 0.25:
            relevant += 1
    precision = relevant / len(contexts)
    return RetrievalMetricResult(
        context_precision=precision,
        context_recall=recall,
        backend="heuristic",
    )


def compute_retrieval_metrics(
    *,
    question: str,
    contexts: list[str],
    reference_hints: list[str],
    answer: str | None = None,
) -> RetrievalMetricResult:
    """Prefer optional ragas LLM faithfulness; always compute heuristic P/R."""
    base = heuristic_context_precision_recall(
        question=question,
        contexts=contexts,
        reference_hints=reference_hints,
    )
    if not answer or not contexts:
        return base
    if not (os.environ.get("OPENAI_API_KEY") or os.environ.get("LLM_API_KEY")):
        return base
    try:
        from ragas import evaluate  # type: ignore[import-untyped]
        from ragas.metrics import faithfulness  # type: ignore[import-untyped]
        from datasets import Dataset  # type: ignore[import-untyped]

        ds = Dataset.from_dict(
            {
                "question": [question],
                "contexts": [contexts],
                "answer": [answer],
            }
        )
        result = evaluate(ds, metrics=[faithfulness])
        faith = float(result["faithfulness"][0])
        return RetrievalMetricResult(
            context_precision=base.context_precision,
            context_recall=base.context_recall,
            faithfulness=faith,
            backend="ragas",
        )
    except Exception:
        logger.debug("Optional ragas faithfulness skipped", exc_info=True)
        return base
