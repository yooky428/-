from app.rag.fusion import reciprocal_rank_fusion


def test_rrf_rewards_items_ranked_by_multiple_lists() -> None:
    fused = reciprocal_rank_fusion(
        [
            ["a", "b", "c"],
            ["b", "d", "a"],
        ],
        k=60,
    )
    assert set(fused) == {"a", "b", "c", "d"}
    assert fused["b"] > fused["a"] > fused["c"]
    assert fused["b"] == 1 / 62 + 1 / 61


def test_rrf_ignores_duplicates_within_one_list() -> None:
    fused = reciprocal_rank_fusion([["a", "a", "b"]], k=60)
    assert fused["a"] == 1 / 61
    assert fused["b"] == 1 / 63
