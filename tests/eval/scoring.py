"""Lightweight ragas-style metrics stub for EVAL-01 (no Langfuse required)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EvalScorecard:
    citation_total: int = 0
    citation_passed: int = 0
    leak_total: int = 0
    leak_failed: int = 0
    citation_failures: list[str] = field(default_factory=list)
    leak_failures: list[str] = field(default_factory=list)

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


def hint_hit(retrieved_text: str, hints: list[str]) -> bool:
    """Pass when every expected hint appears in retrieved titles/content (case-insensitive)."""
    hay = retrieved_text.lower()
    return all(hint.lower() in hay for hint in hints)


def record_langfuse_noop(*_args, **_kwargs) -> None:
    """Optional Langfuse hook — no-op so CI does not require observability credentials."""
    return None
