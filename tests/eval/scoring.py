"""EVAL-01 scorecard + Langfuse/Ragas hooks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from eaip_api.observability.langfuse_client import record_eval_score
from eaip_api.observability.ragas_metrics import compute_retrieval_metrics


@dataclass
class EvalScorecard:
    citation_total: int = 0
    citation_passed: int = 0
    leak_total: int = 0
    leak_failed: int = 0
    citation_failures: list[str] = field(default_factory=list)
    leak_failures: list[str] = field(default_factory=list)
    context_precision_sum: float = 0.0
    context_recall_sum: float = 0.0
    ragas_samples: int = 0

    @property
    def citation_precision(self) -> float:
        """Fraction of citation questions with correct hint hits (precision-like)."""
        if self.citation_total == 0:
            return 0.0
        return self.citation_passed / self.citation_total

    @property
    def leak_pass_rate(self) -> float:
        if self.leak_total == 0:
            return 1.0
        return (self.leak_total - self.leak_failed) / self.leak_total

    @property
    def mean_context_precision(self) -> float:
        if self.ragas_samples == 0:
            return 0.0
        return self.context_precision_sum / self.ragas_samples

    @property
    def mean_context_recall(self) -> float:
        if self.ragas_samples == 0:
            return 0.0
        return self.context_recall_sum / self.ragas_samples


def hint_hit(retrieved_text: str, hints: list[str]) -> bool:
    """Pass when every expected hint appears in retrieved titles/content (case-insensitive)."""
    hay = retrieved_text.lower()
    return all(hint.lower() in hay for hint in hints)


def record_langfuse(
    name: str,
    item_id: str,
    ok: bool,
    *,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Record an eval outcome in Langfuse when configured; otherwise no-op."""
    record_eval_score(
        name=name,
        item_id=item_id,
        value=1.0 if ok else 0.0,
        comment="pass" if ok else "fail",
        metadata=metadata,
    )


# Back-compat alias used by older tests / docs.
record_langfuse_noop = record_langfuse


def score_retrieval(
    scorecard: EvalScorecard,
    *,
    question: str,
    contexts: list[str],
    hints: list[str],
    item_id: str,
) -> None:
    """Accumulate Ragas-style retrieval metrics and emit Langfuse scores."""
    metrics = compute_retrieval_metrics(
        question=question,
        contexts=contexts,
        reference_hints=hints,
    )
    scorecard.ragas_samples += 1
    scorecard.context_precision_sum += metrics.context_precision
    scorecard.context_recall_sum += metrics.context_recall
    record_eval_score(
        name="context_precision",
        item_id=item_id,
        value=metrics.context_precision,
        metadata={"backend": metrics.backend},
    )
    record_eval_score(
        name="context_recall",
        item_id=item_id,
        value=metrics.context_recall,
        metadata={"backend": metrics.backend},
    )
