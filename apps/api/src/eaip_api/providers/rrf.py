"""Reciprocal Rank Fusion helpers for hybrid retrieval."""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from typing import TypeVar

T = TypeVar("T", bound=Hashable)


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[T]],
    *,
    k: int = 60,
) -> list[tuple[T, float]]:
    """
    Fuse multiple ranked lists with RRF: score(d) = Σ 1/(k + rank).

    `rank` is 1-based within each list. Items missing from a list contribute 0.
    Returns (item, score) sorted by descending score; ties keep first-seen order.
    """
    if k < 1:
        raise ValueError("k must be >= 1")
    scores: dict[T, float] = {}
    order: list[T] = []
    for ranking in rankings:
        for idx, item in enumerate(ranking):
            if item not in scores:
                order.append(item)
                scores[item] = 0.0
            scores[item] += 1.0 / (k + idx + 1)
    ranked = sorted(order, key=lambda item: (-scores[item], order.index(item)))
    return [(item, scores[item]) for item in ranked]
