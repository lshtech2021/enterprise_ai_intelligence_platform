"""Unit tests for Reciprocal Rank Fusion."""

from eaip_api.providers.rrf import reciprocal_rank_fusion


def test_rrf_prefers_items_ranked_high_in_both_lists() -> None:
    vector = ["a", "b", "c"]
    bm25 = ["c", "a", "d"]
    fused = reciprocal_rank_fusion([vector, bm25], k=60)
    ids = [item for item, _ in fused]
    # a appears high in both → should beat b and d
    assert ids[0] in {"a", "c"}
    assert set(ids) == {"a", "b", "c", "d"}


def test_rrf_keyword_list_can_surface_exact_match() -> None:
    # Semantic neighbor ranks first in vector, exact table chunk first in BM25.
    vector = ["semantic_neighbor", "table_chunk", "other"]
    bm25 = ["table_chunk", "other", "semantic_neighbor"]
    fused = reciprocal_rank_fusion([vector, bm25], k=60)
    assert fused[0][0] == "table_chunk"
