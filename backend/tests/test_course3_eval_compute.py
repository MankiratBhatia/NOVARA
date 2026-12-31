"""The course evaluator's own `compute_v2` (contract_v2 section 6; protocol 6.2.3; DR-15, DR-16,
DR-23). Every counter is compared with a count made by hand, with the count written beside it."""

from __future__ import annotations

import hashlib
import math
import random
from typing import Any

import pytest
from eval.course3_compute import FUNCTIONS, compute
from eval.course3_compute_search import draw
from eval.course3_records import Refused, Result, count_values, shown
from eval.course3_rows import Variable, evaluate, grid, parse_exact


def counts(result: Result) -> dict[tuple[str, str], int]:
    return {(c.step, c.unit): c.value for c in result.counters}


def ids(entries: list[dict[str, Any]]) -> list[int]:
    return [entry["id"] for entry in entries]


def top_k(scores: list[float], k: int, variant: str, **more: Any) -> Result:
    """One-dimensional vectors under the query [1], so each vector's value is its score."""
    inputs = {"query": [1], "vectors": [[s] for s in scores], "k": k, "variant": variant, **more}
    return compute("topk_brute", inputs)


# ------------------------------------------------------------------ the catalogue


def test_the_catalogue_is_the_contracts() -> None:
    v1 = """dot norm cosine bm25 rrf recall_at_k precision_at_k reciprocal_rank ndcg_at_k
        chunk_spans softmax attention_weights"""
    added = """mean_pool l2_normalize l2_distance info_nce bm25_terms memory_bytes attention_cost
        topk_brute hnsw_build_trace hnsw_search_trace ivf_assign pq_encode bpe_train_trace
        bpe_encode"""
    assert set(FUNCTIONS) == set(v1.split()) | set(added.split())


# ------------------------------------------------------------------ top-k: full sort


def test_full_sort_by_hand() -> None:
    """Scores 1, 3, 2. Width 1: 3 against 1 (1 comparison), then 2 has no partner. Width 2:
    [3, 1] with [2]: 2 against 3 takes 3, 2 against 1 takes 2, then 1 is copied (2). Total 3."""
    result = top_k([1, 3, 2], 2, "full_sort")
    assert result.outputs == {
        "scores": [1, 3, 2],
        "top": [{"id": 1, "score": 3}, {"id": 2, "score": 2}],
    }
    assert [(s["width"], ids(s["entries"])) for s in result.states[1:-1]] == [
        (1, [1, 0, 2]),
        (2, [1, 2, 0]),
    ]
    assert result.states[0] == {"scores": [1, 3, 2]}
    assert result.states[-1] == {"top": result.outputs["top"]}
    # N = 3, d = 1, k = 2; the contract's table, sorted by step then unit.
    assert [(c.step, c.unit, c.shape, c.value) for c in result.counters] == [
        ("query.result", "entries", "id,score", 2),
        ("query.score", "distance_evaluations", None, 3),
        ("query.score", "multiply_adds", None, 3),
        ("query.score_buffer", "entries", "id,score", 3),
        ("query.select", "scalar_comparisons", None, 3),
        ("query.sort_auxiliary", "entries", "id,score", 3),
        ("query.sorted_copy", "entries", "id,score", 3),
        ("space.ids", "entries", "id", 3),
        ("space.vectors", "bytes", None, 12),
    ]


def test_ties_cost_a_second_comparison() -> None:
    """Four equal scores: every entry comparison costs 2. Width 1: two merges of one comparison
    each. Width 2: [0, 1] with [2, 3]: 2 against 0, 2 against 1, then the right run is copied.
    4 entry comparisons, 8 scalar ones. In the order of ids already, so nothing moves."""
    result = top_k([5, 5, 5, 5], 4, "full_sort")
    assert counts(result)["query.select", "scalar_comparisons"] == 8
    assert ids(result.outputs["top"]) == [0, 1, 2, 3]


# ------------------------------------------------------------------ top-k: heap


def test_heap_by_hand() -> None:
    """Scores 1, 2, 3, 0 with k = 2.
    id 0: pushed, no parent (0). id 1: pushed, 2 is not worse than its parent 1 (1).
    id 2: 3 beats entry 0 (1); it replaces it; the one child, 2, is worse than 3 (1): swap.
    id 3: 0 does not beat entry 0, which is 2 (1). Selection: 4.
    Ordering the two held entries, [2, 3]: one merge, one comparison."""
    result = top_k([1, 2, 3, 0], 2, "heap")
    assert [(s["id"], s["action"], ids(s["heap"])) for s in result.states[:-1]] == [
        (0, "push", [0]),
        (1, "push", [0, 1]),
        (2, "replace", [1, 2]),
        (3, "skip", [1, 2]),
    ]
    assert ids(result.outputs["top"]) == [2, 1]
    found = counts(result)
    assert found["query.select", "scalar_comparisons"] == 4
    assert found["query.order_result", "scalar_comparisons"] == 1
    exact = ("query.heap", "query.order_copy", "query.order_auxiliary", "query.result")
    assert [found[step, "entries"] for step in exact] == [2, 2, 2, 2]
    assert not [key for key in found if "score_buffer" in key[0] or "sort" in key[0]]


def test_heap_sifts_down_through_the_worse_child() -> None:
    """Scores 1, 2, 3, 4 with k = 3. Pushes of 2 and 3 compare once each with the parent 1 (2).
    4 beats 1 (1); its children 2 and 3 are compared (1), the worse, 2, is worse than 4 (1): swap.
    Selection: 5. The heap is [2, 4, 3]. Ordering it: 4 against 2 (1); then [4, 2] with [3]:
    3 against 4 (1), 3 against 2 (1). Ordering: 3."""
    result = top_k([1, 2, 3, 4], 3, "heap")
    assert ids(result.states[3]["heap"]) == [1, 3, 2]
    found = counts(result)
    assert found["query.select", "scalar_comparisons"] == 5
    assert found["query.order_result", "scalar_comparisons"] == 3
    assert ids(result.outputs["top"]) == [3, 2, 1]


def test_a_push_climbs_level_by_level() -> None:
    """Scores 4, 3, 2, 1, k = 4: each push is the worst so far and climbs to the root: 1 level
    for ids 1 and 2, 2 levels for id 3. Selection: 1 + 1 + 2 = 4."""
    result = top_k([4, 3, 2, 1], 4, "heap")
    assert counts(result)["query.select", "scalar_comparisons"] == 4
    assert result.states[3]["heap"][0]["id"] == 3


def test_an_ascending_input_at_k_equal_n_costs_n_minus_1() -> None:
    """DR-9's correction: nothing is replaced, and each push but the first compares once."""
    result = top_k([float(i) for i in range(16)], 16, "heap")
    assert counts(result)["query.select", "scalar_comparisons"] == 15


def test_both_variants_agree_with_sorting_and_their_exact_rows_hold_on_a_grid() -> None:
    """The closed counts of contract 6.2.2's table, at every point of the grid of 6.2.4, for a
    random input and an input of equal scores."""
    rows = {
        "full_sort": {
            ("query.score", "multiply_adds"): "N*d",
            ("query.score", "distance_evaluations"): "N",
            ("query.score_buffer", "entries"): "N",
            ("query.sorted_copy", "entries"): "N",
            ("query.sort_auxiliary", "entries"): "N",
            ("query.result", "entries"): "k",
            ("space.vectors", "bytes"): "4*N*d",
            ("space.ids", "entries"): "N",
        },
        "heap": {
            ("query.score", "multiply_adds"): "N*d",
            ("query.score", "distance_evaluations"): "N",
            ("query.heap", "entries"): "k",
            ("query.order_copy", "entries"): "k",
            ("query.order_auxiliary", "entries"): "k",
            ("query.result", "entries"): "k",
            ("space.vectors", "bytes"): "4*N*d",
            ("space.ids", "entries"): "N",
        },
    }
    rng = random.Random(20261214)
    for point in grid([Variable("N"), Variable("d"), Variable("k", 1, "N")]):
        n, d, k = point["N"], point["d"], point["k"]
        query = [rng.uniform(-1, 1) for _ in range(d)]
        drawn = [[rng.uniform(-1, 1) for _ in range(d)] for _ in range(n)]
        for given in (drawn, [drawn[0]] * n):
            for variant, exact in rows.items():
                inputs = {"query": query, "vectors": given, "k": k, "variant": variant}
                result = compute("topk_brute", inputs)
                scores = result.outputs["scores"]
                best = sorted(range(n), key=lambda i: (-scores[i], i))[:k]  # noqa: B023
                assert ids(result.outputs["top"]) == best
                found = counts(result)
                for key, text in exact.items():
                    assert found[key] == evaluate(parse_exact(text), point), (variant, key, point)


def test_l2_scores() -> None:
    """Under the query 1: -(1-1)^2 = 0 (shown as 0.0, never -0.0), -(1-3)^2 = -4."""
    result = top_k([1, 3], 1, "heap", metric="l2")
    assert result.outputs["scores"] == [0.0, -4.0]
    assert math.copysign(1, result.outputs["scores"][0]) == 1


# ------------------------------------------------------------------ HNSW

FLAT, TALL, UPPER = "s175", "s112", "s600"  # seeds chosen for their levels, checked below


def build(vectors: list[list[float]], seed: str, **more: Any) -> Result:
    inputs = {"vectors": vectors, "M": 2, "ef_construction": 2, "seed": seed, **more}
    return compute("hnsw_build_trace", inputs)


def test_the_draw_and_the_levels() -> None:
    """u = (first 8 bytes of sha256, shifted right by 11) / 2^53. With M = 2 the level is
    floor(-log2(1 - u)): 0 below u = 1/2, 1 below 3/4."""
    digest = hashlib.sha256(b"s112:0").hexdigest()
    assert draw("s112", 0) == (int(digest[:16], 16) // 2048) / 9007199254740992
    assert all(draw(FLAT, i) < 0.5 for i in range(6))
    assert 0.5 <= draw(TALL, 0) < 0.75 and draw(TALL, 1) < 0.5 and 0.5 <= draw(TALL, 2) < 0.75
    assert all(0.5 <= draw(UPPER, i) < 0.75 for i in range(4))


def test_hnsw_build_on_one_layer_by_hand() -> None:
    """Points 0, 1, 3, all on layer 0.
    id 1: the entry point's distance (1 evaluation); visit 0, which has no links (1 visit).
    id 2: the entry point's (1); visit 0, evaluate 1 (1); visit 1, all seen. 2 visits.
    Evaluations 3, visits 3. Links 0-1, 2-1, 2-0, both ways: 6. No node is over 4 links."""
    result = build([[0], [1], [3]], FLAT)
    assert result.outputs == {
        "levels": [0, 0, 0],
        "entry_point": 0,
        "layers": [{"0": [1, 2], "1": [0, 2], "2": [0, 1]}],
    }
    assert counts(result) == {
        ("build.search", "distance_evaluations"): 3,
        ("build.search", "node_visits"): 3,
        ("build.shrink", "distance_evaluations"): 0,
        ("space.vectors", "bytes"): 12,
        ("space.links", "entries"): 6,
        ("space.levels", "entries"): 3,
    }
    assert result.states[0] == {"id": 0, "level": 0, "links": [], "shrunk": [], "entry_point": 0}
    assert result.states[2]["links"] == [{"layer": 0, "to": [0, 1]}]


def test_hnsw_search_on_one_layer_by_hand() -> None:
    """Query 2.9 in the graph above, k = ef = 1. The entry point's distance, 8.41 (1). Visit 0:
    evaluate 1 (3.61, nearer: kept) and 2 (0.01, nearer: kept). Visit 2: nothing new. Next is 1,
    farther than the one result: stop. 3 evaluations, 2 visits, 3 seen; at most 2 candidates
    (after evaluating 2) and 1 result."""
    inputs = {"vectors": [[0], [1], [3]], "M": 2, "ef_construction": 2, "seed": FLAT}
    result = compute("hnsw_search_trace", {**inputs, "query": [2.9], "k": 1, "ef": 1})
    assert ids(result.outputs["top"]) == [2]
    assert counts(result) == {
        ("query.search", "distance_evaluations"): 3,
        ("query.search", "node_visits"): 2,
        ("query.visited", "entries"): 3,
        ("query.candidates", "entries"): 2,
        ("query.results", "entries"): 1,
    }
    assert result.states[0]["entry_point"] == 0
    assert [(s["layer"], s["node"], ids(s["evaluated"])) for s in result.states[1:]] == [
        (0, 0, [1, 2]),
        (0, 2, []),
    ]
    assert ids(result.states[1]["candidates"]) == [2, 1]  # nearest first
    # k above ef widens the last search, and more than there are nodes returns them all.
    every = compute("hnsw_search_trace", {**inputs, "query": [2.9], "k": 9, "ef": 1})
    assert ids(every.outputs["top"]) == [2, 1, 0]


def test_hnsw_shrinking_by_hand() -> None:
    """A hub at the origin and five unit vectors, M = 2, so at most 4 links on layer 0. Squared
    distances: 1 to the hub, 2 between units; ties go to the smaller id. Each new unit links to
    the hub and unit 1 (id 0 and id 1), unit 1 to the hub alone.
    Evaluations at insertion of ids 1 to 5: the entry point, then the hub's other links:
    1, 2, 3, 4, 5 = 15. Visits: 1, then the hub and unit 1 each time: 1 + 4 * 2 = 9.
    Only id 5 takes the hub (links 1..5) and unit 1 (links 0, 2..5) to 5 links: 5 + 5 = 10
    evaluations; both drop id 5, which keeps its own two links.
    Links left: 4 + 4 + 2 + 2 + 2 + 2 = 16."""
    units = [[float(i == j) for j in range(5)] for i in range(5)]
    result = build([[0.0] * 5, *units], FLAT)
    found = counts(result)
    assert found["build.search", "distance_evaluations"] == 15
    assert found["build.search", "node_visits"] == 9
    assert found["build.shrink", "distance_evaluations"] == 10
    assert found["space.links", "entries"] == 16
    assert result.states[5]["shrunk"] == [
        {"layer": 0, "node": 0, "kept": [1, 2, 3, 4]},
        {"layer": 0, "node": 1, "kept": [0, 2, 3, 4]},
    ]
    assert result.outputs["layers"][0]["5"] == [0, 1]


def test_hnsw_with_two_layers_by_hand() -> None:
    """Points 0, 1, 3 with levels 1, 0, 1.
    id 1 (level 0): the entry point (1 evaluation); layer 1: visit 0; layer 0: visit 0. 2 visits.
    id 2 (level 1): the entry point (1); layer 1: visit 0, link to it; layer 0: visit 0,
    evaluate 1 (1), visit 1. 3 visits. Total 3 evaluations, 5 visits.
    Links: 6 on layer 0, 2 on layer 1.
    Search for 2.9, k = ef = 1: the entry point (1); layer 1: visit 0, evaluate 2 (1), visit 2;
    layer 0 from 2: visit it, evaluate 0 and 1 (2), neither nearer. 4 evaluations, 3 visits.
    Seen: 2 on layer 1, 3 on layer 0; the larger counts."""
    points = [[0], [1], [3]]
    result = build(points, TALL)
    assert result.outputs["levels"] == [1, 0, 1]
    assert result.outputs["layers"][1] == {"0": [2], "2": [0]}
    found = counts(result)
    assert found["build.search", "distance_evaluations"] == 3
    assert found["build.search", "node_visits"] == 5
    assert found["space.links", "entries"] == 8
    assert result.states[0]["links"] == []  # a layer the node creates has no entry (DR-15)
    assert result.states[1]["links"] == [{"layer": 0, "to": [0]}]
    assert result.states[2]["links"] == [{"layer": 1, "to": [0]}, {"layer": 0, "to": [0, 1]}]
    inputs = {"vectors": points, "M": 2, "ef_construction": 2, "seed": TALL}
    search = compute("hnsw_search_trace", {**inputs, "query": [2.9], "k": 1, "ef": 1})
    assert counts(search) == {
        ("query.search", "distance_evaluations"): 4,
        ("query.search", "node_visits"): 3,
        ("query.visited", "entries"): 3,
        ("query.candidates", "entries"): 1,
        ("query.results", "entries"): 1,
    }


def test_hnsw_shrinks_nearest_neighbour_first() -> None:
    """The hub and units of the test above, but id 5 is (0.9, 0, 0, 0, 0): 0.01 from unit 1, 0.81
    from the hub, 1.81 from the rest. Its neighbours, nearest first, are 1 then 0, and each goes
    from 4 links to 5. Unit 1 has 5 at 0.01, 0 at 1, then 2, 3, 4 at 2: it drops 4. The hub has 5
    at 0.81, then 1, 2, 3, 4 at 1: it drops 4. So the new, larger id stays in both."""
    units = [[float(i == j) for j in range(5)] for i in range(4)]
    result = build([[0.0] * 5, *units, [0.9, 0, 0, 0, 0]], FLAT)
    assert result.states[5]["links"] == [{"layer": 0, "to": [0, 1]}]
    assert result.states[5]["shrunk"] == [
        {"layer": 0, "node": 1, "kept": [0, 2, 3, 5]},
        {"layer": 0, "node": 0, "kept": [1, 2, 3, 5]},
    ]
    # One way only: 4 keeps its links to the two that dropped it.
    assert result.outputs["layers"][0]["4"] == [0, 1]


def test_hnsw_upper_layer_limit_by_hand() -> None:
    """A hub and three units, all of level 1, M = 2: at most 2 links on layer 1, 4 on layer 0.
    id 1: the entry point (1 evaluation); visit 0 on each layer (2 visits).
    id 2: the entry point (1); layer 1: visit 0, evaluate 1 (1), visit 1. Both results go down to
    layer 0, where nothing is left to evaluate: visit 0 and 1. 2 evaluations, 4 visits. (With one
    result passed down there would be 3 evaluations.)
    id 3: the entry point (1); layer 1: visit 0, evaluate 1 and 2 (2), visit 1; layer 0 from both:
    visit 0, evaluate 2 (1), visit 1. 4 evaluations, 4 visits.
    Evaluations 7, visits 10. On layer 1 the hub (links 1, 2, 3) and unit 1 (0, 2, 3) are over 2:
    3 + 3 = 6 evaluations; both drop 3. On layer 0 they have 3 links, under 4.
    Links: layer 1: 2 + 2 + 2 + 2 = 8; layer 0: 3 + 3 + 2 + 2 = 10."""
    result = build([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], UPPER)
    assert result.states[3]["shrunk"] == [
        {"layer": 1, "node": 0, "kept": [1, 2]},
        {"layer": 1, "node": 1, "kept": [0, 2]},
    ]
    assert result.outputs["layers"] == [
        {"0": [1, 2, 3], "1": [0, 2, 3], "2": [0, 1], "3": [0, 1]},
        {"0": [1, 2], "1": [0, 2], "2": [0, 1], "3": [0, 1]},
    ]
    found = counts(result)
    assert found["build.search", "distance_evaluations"] == 7
    assert found["build.search", "node_visits"] == 10
    assert found["build.shrink", "distance_evaluations"] == 6
    assert found["space.links", "entries"] == 18


def test_hnsw_search_with_the_dot_metric() -> None:
    """Points 1, 2, 3 under the query 1: distances -1, -2, -3, so 3 is nearest. With +dot, or
    with l2, the answer would be id 0."""
    inputs = {"vectors": [[1], [2], [3]], "M": 2, "ef_construction": 2, "seed": FLAT}
    search = {**inputs, "query": [1], "k": 2, "ef": 1}
    result = compute("hnsw_search_trace", {**search, "metric": "dot"})
    assert result.outputs == {"top": [{"id": 2, "distance": -3}, {"id": 1, "distance": -2}]}
    assert result.states[0] == {"entry_point": 0, "distance": -1}
    assert ids(compute("hnsw_search_trace", search).outputs["top"]) == [0, 1]


def test_a_higher_node_becomes_the_entry_point() -> None:
    """Find a seed whose second node is above the first: its state names itself (DR-15)."""
    seed = next(s for s in map(str, range(99)) if draw(s, 0) < 0.5 <= draw(s, 1))
    result = build([[0], [1]], seed, metric="dot")
    assert [s["entry_point"] for s in result.states] == [0, 1]
    assert result.outputs["entry_point"] == 1


# ------------------------------------------------------------------ IVF and PQ


def test_ivf_assign_by_hand() -> None:
    """N = 3, C = 2, d = 2: 6 evaluations, 12 multiply-adds, 3 * 1 comparisons, 4*2*2 bytes, 3
    ids. The second vector is as near to both centroids: the first one keeps it."""
    result = compute(
        "ivf_assign", {"vectors": [[0, 0], [1, 0], [2, 0]], "centroids": [[0, 0], [2, 0]]}
    )
    assert result.outputs == {"assignment": [0, 0, 1], "lists": [[0, 1], [2]]}
    assert result.states[1] == {"id": 1, "distances": [1, 1], "centroid": 0}
    assert counts(result) == {
        ("build.assign", "distance_evaluations"): 6,
        ("build.assign", "multiply_adds"): 12,
        ("build.assign", "scalar_comparisons"): 3,
        ("space.centroids", "bytes"): 16,
        ("space.lists", "entries"): 3,
    }


def test_ivf_assign_with_the_dot_metric() -> None:
    """(1, 0) with centroids (1, 0) and (3, 0): distances -1 and -3, so the second. With +dot, or
    with l2, it would be the first."""
    inputs = {"vectors": [[1, 0]], "centroids": [[1, 0], [3, 0]]}
    result = compute("ivf_assign", {**inputs, "metric": "dot"})
    assert result.outputs == {"assignment": [1], "lists": [[], [0]]}
    assert result.states == [{"id": 0, "distances": [-1, -3], "centroid": 1}]
    assert compute("ivf_assign", inputs).outputs["assignment"] == [0]


def test_pq_encode_by_hand() -> None:
    """N = 2, d = 4, m = 2, K = 3: 2*2*3 = 12 evaluations on parts of length 2, so 24
    multiply-adds; 2*2*2 = 8 comparisons; ceil(log2 3) = 2 bits a code, 4 bits a vector, so 1
    byte each; codebooks 4*3*4 = 48 bytes. Errors: 0 for the first vector; 1 for the second,
    whose last part [0, 1] is as near to [0, 0] as to [0, 2] and [1, 1], and takes the first."""
    book = [[0, 0], [1, 1], [0, 2]]
    result = compute(
        "pq_encode", {"vectors": [[1, 1, 0, 2], [0, 0, 0, 1]], "codebooks": [book, book]}
    )
    assert result.outputs == {
        "codes": [[1, 2], [0, 0]],
        "reconstructions": [[1, 1, 0, 2], [0, 0, 0, 0]],
        "squared_errors": [0, 1],
        "mean_squared_error": 0.5,
    }
    assert counts(result) == {
        ("build.encode", "distance_evaluations"): 12,
        ("build.encode", "multiply_adds"): 24,
        ("build.encode", "scalar_comparisons"): 8,
        ("space.codes", "bytes"): 2,
        ("space.codebooks", "bytes"): 48,
    }
    assert result.states[1] == {"id": 1, "codes": [0, 0], "squared_error": 1}


# ------------------------------------------------------------------ closed forms and v1


def test_vector_functions_by_hand() -> None:
    a, b = [3, 4], [4, 3]
    assert compute("dot", {"a": a, "b": b}).outputs == 24
    assert counts(compute("dot", {"a": a, "b": b})) == {("query.score", "multiply_adds"): 2}
    assert compute("norm", {"a": a}).outputs == 5
    cosine = compute("cosine", {"a": a, "b": b})
    assert cosine.outputs == 24 / 25
    assert cosine.states == [
        {"products": [12, 12]},
        {"dot": 24},
        {"norm_a": 5, "norm_b": 5},
        {"cosine": 24 / 25},
    ]
    distance = compute("l2_distance", {"a": [0, 0], "b": a})
    assert distance.outputs == {"squared": 25, "distance": 5}
    assert counts(distance) == {("query.score", "multiply_adds"): 2}
    unit = compute("l2_normalize", {"a": a})
    assert unit.outputs == {"norm": 5, "unit": [0.6, 0.8]}
    assert unit.states == [{"squares": [9, 16]}, {"norm": 5}, {"unit": [0.6, 0.8]}]
    pooled = compute("mean_pool", {"tokens": [[1, 2], [3, 6], [9, 9]], "mask": [1, 1, 0]})
    assert pooled.outputs == {"pooled": [2, 4], "kept": 2}
    assert pooled.states == [{"kept": 2}, {"sums": [4, 8]}, {"pooled": [2, 4]}]


def test_sums_are_correctly_rounded() -> None:
    """0.1 ten times is 1.0 by the correctly rounded sum, 0.9999999999999999 left to right."""
    assert compute("dot", {"a": [0.1] * 10, "b": [1] * 10}).outputs == 1.0


def test_softmax_attention_and_info_nce_by_hand() -> None:
    result = compute("softmax", {"x": [7, 7]})
    assert result.outputs == [0.5, 0.5]
    assert result.states == [{"exponentials": [1, 1]}, {"total": 2}, {"probabilities": [0.5, 0.5]}]
    # q . k = 2 and 2, over sqrt(4) = 1 each.
    weights = compute("attention_weights", {"q": [1, 1, 1, 1], "K": [[2, 0, 0, 0], [0, 2, 0, 0]]})
    assert weights.states == [{"scores": [1, 1]}, {"weights": [0.5, 0.5]}]
    # Equal scores: p = 1/2, each loss ln 2; gradient (1/2 - 1) / (2 * 2) = -1/8 at the positive.
    loss = compute("info_nce", {"scores": [[1, 1], [1, 1]], "tau": 2, "positives": [1, 0]})
    assert loss.outputs["loss"] == pytest.approx(math.log(2), abs=1e-15)
    assert loss.outputs["gradient"] == [[0.125, -0.125], [-0.125, 0.125]]
    assert [list(state) for state in loss.states] == [[key] for key in loss.outputs]
    # One column: p = 1 and the loss is -ln 1, shown as 0.0 (DR-15).
    single = compute("info_nce", {"scores": [[3]], "tau": 1})
    assert math.copysign(1, single.outputs["loss"]) == 1


def test_bm25_by_hand() -> None:
    """Two documents of lengths 2 and 2, so |d| / avgdl = 1 and the length factor is k1.
    "a" is in both: idf = ln(1 + 0.5/2.5) = ln 1.2. "b" is in one: ln(1 + 1.5/1.5) = ln 2.
    With tf 1 a summand is idf * 2.5 / 2.5 = idf; with tf 2 it is idf * 2 * 2.5 / 3.5."""
    inputs = {"query": ["a", "b", "a"], "documents": [["a", "b"], ["a", "a"]]}
    result = compute("bm25_terms", inputs)
    assert result.outputs["avgdl"] == 2
    assert [(t["term"], t["df"]) for t in result.outputs["terms"]] == [("a", 2), ("b", 1)]
    first, second = result.outputs["documents"]
    assert first["score"] == pytest.approx(math.log(1.2) + math.log(2), abs=1e-12)
    assert second["score"] == pytest.approx(math.log(1.2) * 5 / 3.5, abs=1e-12)
    assert second["contributions"][1] == {"term": "b", "tf": 0, "value": 0}
    assert compute("bm25", inputs).outputs == [first["score"], second["score"]]
    assert list(result.states[0]) == ["avgdl"] and result.states[3]["document"] == 0
    assert not result.counters


def test_bm25_with_documents_of_unequal_length_by_hand() -> None:
    """Lengths 1 and 3, avgdl 2, each with "a" once; idf = ln(1 + 0.5/2.5) = ln 1.2.
    Defaults k1 = 1.5, b = 0.75: the divisors are 1 + 1.5 * (0.25 + 0.75 * 1/2) = 1.9375 and
    1 + 1.5 * (0.25 + 0.75 * 3/2) = 3.0625, under 1 * 2.5.
    k1 = 2, b = 0.5: 1 + 2 * (0.5 + 0.5 * 1/2) = 2.5 and 1 + 2 * (0.5 + 0.5 * 3/2) = 3.5,
    under 1 * 3."""
    inputs = {"query": ["a"], "documents": [["a"], ["a", "b", "b"]]}
    idf = math.log(1.2)
    default = compute("bm25", inputs).outputs
    assert default == pytest.approx([idf * 2.5 / 1.9375, idf * 2.5 / 3.0625], abs=1e-12)
    given = compute("bm25", {**inputs, "k1": 2, "b": 0.5}).outputs
    assert given == pytest.approx([idf * 3 / 2.5, idf * 3 / 3.5], abs=1e-12)
    parts = compute("bm25_terms", {**inputs, "k1": 2, "b": 0.5}).outputs
    assert [row["length"] for row in parts["documents"]] == [1, 3]
    assert [row["score"] for row in parts["documents"]] == given


def test_rankings_by_hand() -> None:
    # "x": 1/61 + 1/62. "y": 1/62 + 1/61, the same, so the tie goes to the smaller text.
    fused = compute("rrf", {"lists": [["y", "x"], ["x", "y"]]})
    assert ids(fused.outputs) == ["x", "y"]
    assert fused.states[0]["added"][0] == {"id": "y", "rank": 1, "value": 1 / 61}
    given = {"ranking": ["a", "b", "c"], "relevant": ["c", "b", "z"]}
    assert compute("recall_at_k", {**given, "k": 2}).outputs == 1 / 3
    assert compute("precision_at_k", {**given, "k": 2}).outputs == 1 / 2
    assert compute("reciprocal_rank", given).outputs == 1 / 2
    # Gain at rank 2 only: 1/log2(3), over the ideal 1 + 1/log2(3).
    gain = 1 / math.log2(3)
    assert compute("ndcg_at_k", {**given, "k": 2}).outputs == pytest.approx(gain / (1 + gain))
    assert compute("ndcg_at_k", {**given, "k": 1}).outputs == 0


def test_a_bm25_score_stays_a_left_to_right_sum() -> None:
    """DR-25's one exception, on a document where the two sums differ in the last place."""
    inputs = {"query": ["a", "b", "c"], "documents": [["a"], ["a"], ["a", "b", "c"]]}
    last = compute("bm25_terms", inputs).outputs["documents"][2]
    first, second, third = (c["value"] for c in last["contributions"])
    assert last["score"] == (first + second) + third != math.fsum([first, second, third])
    assert compute("bm25", inputs).outputs[2] == last["score"]


def test_rrf_gives_lists_of_id_and_score() -> None:
    """DR-25. k = 1: "a" is first in both lists, 1/2 + 1/2 = 1; "b" is second in one, 1/3."""
    fused = compute("rrf", {"lists": [["a", "b"], ["a"]], "k": 1})
    assert fused.outputs == [{"id": "a", "score": 1.0}, {"id": "b", "score": 1 / 3}]
    assert fused.states[-1] == {"totals": fused.outputs}
    # A list may rank nothing; only `lists` itself may not be empty.
    assert compute("rrf", {"lists": [[], ["a"]], "k": 1}).outputs == [{"id": "a", "score": 0.5}]


def test_a_fusion_tie_is_not_decided_by_rounding() -> None:
    """k = 0. "x" has ranks 3, 4, 5 and "y" 4, 5, 3: both total 1/3 + 1/4 + 1/5 = 47/60, so "x"
    comes first. Added left to right as floats, "y" would be larger by one unit in the last
    place."""
    assert 1 / 3 + 1 / 4 + 1 / 5 < 1 / 4 + 1 / 5 + 1 / 3
    lists = [["p", "q", "x", "y"], ["p", "q", "r", "x", "y"], ["p", "q", "y", "r", "x"]]
    totals = {t["id"]: t["score"] for t in compute("rrf", {"lists": lists, "k": 0}).outputs}
    assert totals["x"] == totals["y"] == 47 / 60
    assert list(totals).index("x") < list(totals).index("y")


def test_an_integer_id_is_its_decimal_text() -> None:
    """DR-25: 1 and "1" are one id, 1 and "01" are two."""
    fused = compute("rrf", {"lists": [[1, 10], ["1", "2"]], "k": 1})
    assert fused.outputs[0] == {"id": "1", "score": 1.0}
    assert ids(fused.outputs) == ["1", "10", "2"]  # 1/3 each: "10" is before "2" as a text
    assert ids(fused.states[0]["added"]) == ["1", "10"]
    assert len(compute("rrf", {"lists": [[1, "01"]]}).outputs) == 2
    given = {"ranking": [7, "8"], "relevant": ["7", 8, "9", 9]}  # three relevant ids
    assert compute("recall_at_k", {**given, "k": 2}).outputs == 2 / 3
    assert compute("precision_at_k", {**given, "k": 1}).outputs == 1
    assert compute("reciprocal_rank", {"ranking": ["a", 8], "relevant": ["8"]}).outputs == 1 / 2
    # Every place of the top 2 is relevant, as in the ideal ranking.
    assert compute("ndcg_at_k", {**given, "k": 2}).outputs == 1


def test_the_top_0_and_an_empty_ranking_are_allowed() -> None:
    for function in ("recall_at_k", "ndcg_at_k"):
        assert compute(function, {"ranking": ["a"], "relevant": ["a"], "k": 0}).outputs == 0
        assert compute(function, {"ranking": [], "relevant": ["a"], "k": 1}).outputs == 0


def test_closed_counts_by_hand() -> None:
    spans = compute("chunk_spans", {"n": 10, "size": 4, "overlap": 1}).outputs
    assert spans == {"spans": [[0, 4], [3, 7], [6, 10]], "count": 3}
    cost = compute("attention_cost", {"n": 3, "d": 4, "heads": 2, "bytes_per_value": 4}).outputs
    assert cost == {
        "score_entries": 18,  # 2 * 3^2
        "score_bytes": 72,
        "score_multiply_adds": 36,  # 3^2 * 4
        "combine_multiply_adds": 36,
    }
    memory = compute("memory_bytes", {"n": 1_000_000, "d": 384, "bytes_per_value": 4}).outputs
    assert memory == {"bytes": 1_536_000_000}


# ------------------------------------------------------------------ byte-pair encoding


def test_bpe_training_by_hand() -> None:
    """ "aaab" twice and "ab" once, with the marker: a a a b _ and a b _.
    Pairs: (a, a) at two positions, twice: 4; (a, b) 2 + 1 = 3; (b, _) 3. Merge (a, a), left to
    right without overlap: aa a b _. Then (a, b) 3 and (b, _) 3 tie; (a, b) comes first."""
    result = compute("bpe_train_trace", {"words": [["aaab", 2], ["ab", 1]], "merges": 2})
    assert result.states[0]["pair_counts"] == [
        {"pair": ["a", "a"], "count": 4},
        {"pair": ["a", "b"], "count": 3},
        {"pair": ["b", "_"], "count": 3},
    ]
    assert result.outputs == {
        "merges": [{"pair": ["a", "a"], "count": 4}, {"pair": ["a", "b"], "count": 3}],
        "words": [
            {"symbols": ["aa", "ab", "_"], "count": 2},
            {"symbols": ["ab", "_"], "count": 1},
        ],
    }
    # "ab": two merges join everything; the third finds no pair and training stops.
    short = compute("bpe_train_trace", {"words": [["ab", 1]], "merges": 10**9})
    assert len(short.outputs["merges"]) == 2


def test_bpe_encoding_by_hand() -> None:
    merges = [["a", "a"], ["b", "c"], ["a", "b"]]
    result = compute("bpe_encode", {"word": "aaab", "merges": merges})
    assert result.outputs == {"tokens": ["aa", "ab", "_"]}
    assert result.states == [
        {"symbols": ["a", "a", "a", "b", "_"]},
        {"pair": ["a", "a"], "symbols": ["aa", "a", "b", "_"]},
        {"pair": ["a", "b"], "symbols": ["aa", "ab", "_"]},  # (b, c) changed nothing
    ]


def test_rounding_to_the_declared_precision_makes_no_negative_zero() -> None:
    """DR-15: -0.001 to two decimals is "0.0", not "-0.0"; integers and texts are left alone."""
    result = compute("l2_normalize", {"a": [-0.001, 1]})
    assert result.outputs["unit"][0] < 0
    rounded = shown(result.outputs, 2)
    assert str(rounded["unit"]) == "[0.0, 1.0]"
    assert shown({"x": [-1.236, 7, "a"]}, 2) == {"x": [-1.24, 7, "a"]}


# ------------------------------------------------------------------ refusals

HNSW = {"vectors": [[0], [1]], "M": 2, "ef_construction": 1, "seed": "s"}
TOPK = {"query": [1], "vectors": [[1], [2]], "k": 1, "variant": "heap"}


@pytest.mark.parametrize(
    ("function", "inputs"),
    [
        ("sort", {}),
        ("dot", {"a": [1]}),
        ("dot", {"a": [1], "b": [1], "c": 1}),
        ("dot", {"a": [1], "b": [1, 2]}),
        ("dot", {"a": [], "b": []}),
        ("dot", {"a": [True], "b": [1]}),
        ("dot", {"a": [float("nan")], "b": [1]}),
        ("dot", {"a": [10**400], "b": [1]}),
        ("dot", {"a": [1e200], "b": [1e200]}),  # not finite
        ("dot", {"a": [1e200, 1e200], "b": [1e200, -1e200]}),  # infinity minus infinity
        ("cosine", {"a": [0, 0], "b": [1, 1]}),
        ("l2_normalize", {"a": [0]}),
        ("mean_pool", {"tokens": [[1]], "mask": [0]}),
        ("mean_pool", {"tokens": [[1]], "mask": [2]}),
        ("info_nce", {"scores": [[1], [1]], "tau": 1}),  # row 1 has no column 1
        ("info_nce", {"scores": [[1]], "tau": 0}),
        ("info_nce", {"scores": [[0, 1e6]], "tau": 1}),  # the loss is not finite
        ("bm25_terms", {"query": ["a"], "documents": []}),
        ("bm25", {"query": ["a"], "documents": []}),
        ("bm25", {"query": [1], "documents": [["1"]]}),  # a token is a text
        ("bm25", {"query": ["1"], "documents": [[1]]}),
        ("rrf", {"lists": [["a"]], "k": -1}),  # 1/0
        ("rrf", {"lists": []}),
        ("rrf", {"lists": [["a", "b", "a"]]}),
        ("rrf", {"lists": [["a"], [1, "1"]]}),
        ("rrf", {"lists": [[1.0]]}),
        ("rrf", {"lists": [[True]]}),
        ("recall_at_k", {"ranking": ["a", "a"], "relevant": ["a"], "k": 1}),
        ("precision_at_k", {"ranking": [1, "1"], "relevant": ["1"], "k": 1}),
        ("reciprocal_rank", {"ranking": ["a", "b", "b"], "relevant": ["a"]}),
        ("ndcg_at_k", {"ranking": ["a", "a"], "relevant": ["a"], "k": 1}),
        ("recall_at_k", {"ranking": ["a"], "relevant": ["a"], "k": -1}),
        ("ndcg_at_k", {"ranking": ["a"], "relevant": ["a"], "k": -1}),
        ("recall_at_k", {"ranking": ["a"], "relevant": [], "k": 1}),
        ("precision_at_k", {"ranking": ["a"], "relevant": ["a"], "k": 0}),
        ("chunk_spans", {"n": 5, "size": 2, "overlap": 2}),
        ("chunk_spans", {"n": 10_001, "size": 1, "overlap": 0}),
        ("memory_bytes", {"n": 0, "d": 1, "bytes_per_value": 1}),
        ("attention_cost", {"n": 1, "d": 4, "heads": 3, "bytes_per_value": 1}),
        ("topk_brute", {**TOPK, "k": 3}),
        ("topk_brute", {**TOPK, "variant": "quick"}),
        ("topk_brute", {**TOPK, "vectors": [[1], [2, 3]]}),
        ("hnsw_build_trace", {**HNSW, "M": 1}),
        ("hnsw_build_trace", {**HNSW, "seed": 7}),
        ("hnsw_search_trace", {**HNSW, "query": [1, 2], "k": 1, "ef": 1}),
        ("ivf_assign", {"vectors": [[1]], "centroids": []}),
        ("pq_encode", {"vectors": [[1, 2, 3]], "codebooks": [[[1], [2]], [[1], [2]]]}),
        ("pq_encode", {"vectors": [[1]], "codebooks": [[[1]]]}),
        ("bpe_train_trace", {"words": [], "merges": 1}),
        ("bpe_train_trace", {"words": [["", 1]], "merges": 1}),
        ("bpe_train_trace", {"words": [["a_", 1]], "merges": 1}),
        ("bpe_train_trace", {"words": [["a", 1], ["a", 2]], "merges": 1}),
        ("bpe_train_trace", {"words": [["a", 0]], "merges": 1}),
        ("bpe_encode", {"word": "", "merges": []}),
        ("bpe_encode", {"word": "a", "merges": [["", "a"]]}),
        ("bpe_encode", {"word": "a", "merges": [["a", "_"], ["a", ""]]}),
        ("bpe_encode", {"word": "a", "merges": [], "end_marker": "__"}),
    ],
)
def test_refused_records(function: str, inputs: dict[str, Any]) -> None:
    with pytest.raises(Refused):
        compute(function, inputs)


def test_the_limit_on_states(monkeypatch: pytest.MonkeyPatch) -> None:
    """DR-23: numbers and texts in the values count, keys do not. Softmax of two numbers has
    2 + 1 + 2 = 5."""
    assert count_values(compute("softmax", {"x": [1, 2]}).states) == 5
    monkeypatch.setattr("eval.course3_compute.MAX_STATE_VALUES", 5)
    compute("softmax", {"x": [1, 2]})
    monkeypatch.setattr("eval.course3_compute.MAX_STATE_VALUES", 4)
    with pytest.raises(Refused):
        compute("softmax", {"x": [1, 2]})


def test_ten_thousand_chunk_steps_are_allowed() -> None:
    assert compute("chunk_spans", {"n": 10_000, "size": 1, "overlap": 0}).outputs["count"] == 10_000
