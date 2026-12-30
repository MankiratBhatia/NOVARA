"""`compute_v2` against values and counts worked out by hand from `contract_v2` 6.1 to 6.3."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
from typing import Any

import pytest

from app.learn import compute as v1
from app.learn.compute import ComputeError
from app.learn.format3 import compute as v2
from app.learn.format3.compute import Run, round_outputs, run, uniform


def counts(result: Run) -> dict[str, int]:
    return {
        f"{c.step} {c.unit}" + (f" {c.shape}" if c.shape else ""): c.value for c in result.counters
    }


def states(result: Run) -> tuple[dict[str, Any], ...]:
    assert result.states is not None
    return result.states


# ------------------------------------------------------------------------- compute_v1 kept
V1_INPUTS: dict[str, dict[str, Any]] = {
    "dot": {"a": [1, 2], "b": [3, 4]},
    "norm": {"a": [3, 4]},
    "cosine": {"a": [1, 2], "b": [3, 4]},
    "bm25": {"query": ["a", "b"], "documents": [["a", "a"], ["b", "c", "d"], []]},
    "rrf": {"lists": [["x", "y"], ["y"], []]},
    "recall_at_k": {"ranking": ["a", "b"], "relevant": ["b"], "k": 1},
    "precision_at_k": {"ranking": ["a", "b"], "relevant": ["b"], "k": 2},
    "reciprocal_rank": {"ranking": ["a", "b"], "relevant": ["b"]},
    "ndcg_at_k": {"ranking": ["a", "b"], "relevant": ["b"], "k": 2},
    "chunk_spans": {"n": 10, "size": 4, "overlap": 1},
    "softmax": {"x": [1, 2, 3]},
    "attention_weights": {"q": [1, 0], "K": [[1, 0], [0, 1]]},
}


@pytest.mark.parametrize("function", sorted(V1_INPUTS))
def test_v1_functions_give_v1_outputs(function: str) -> None:
    inputs = V1_INPUTS[function]
    result = run(function, inputs)
    assert result.outputs == v1.evaluate(function, inputs)
    assert (result.counters != ()) == (function == "dot")
    assert (result.states is not None) == (
        function in {"cosine", "rrf", "softmax", "attention_weights"}
    )
    with pytest.raises(ComputeError):
        run(function, {**inputs, "extra": 1})


def test_the_catalogue() -> None:
    assert set(V1_INPUTS) < v2.FUNCTIONS
    assert len(v2.FUNCTIONS) == 12 + 14
    assert v2.TRACED < v2.FUNCTIONS and len(v2.TRACED) == 15
    assert v2.COMPUTE_VERSION == "compute_v2" and v1.COMPUTE_VERSION == "compute_v1"


def test_traces_of_v1_functions() -> None:
    cosine = run("cosine", {"a": [3, 4], "b": [4, 3]})
    assert states(cosine) == (
        {"products": [12.0, 12.0]},
        {"dot": 24.0},
        {"norm_a": 5.0, "norm_b": 5.0},
        {"cosine": 24 / 25},
    )
    softmax = run("softmax", {"x": [0, 0]})
    assert states(softmax) == (
        {"exponentials": [1.0, 1.0]},
        {"total": 2.0},
        {"probabilities": [0.5, 0.5]},
    )
    attention = run("attention_weights", {"q": [2, 0, 0, 0], "K": [[1, 0, 0, 0], [1, 1, 1, 1]]})
    assert states(attention) == ({"scores": [1.0, 1.0]}, {"weights": [0.5, 0.5]})
    rrf = run("rrf", {"lists": [["x", "y"], ["y"]], "k": 1})
    assert states(rrf) == (
        {
            "list": 0,
            "added": [
                {"id": "x", "rank": 1, "value": 1 / 2},
                {"id": "y", "rank": 2, "value": 1 / 3},
            ],
        },
        {"list": 1, "added": [{"id": "y", "rank": 1, "value": 1 / 2}]},
        {"totals": [{"id": "y", "score": 1 / 3 + 1 / 2}, {"id": "x", "score": 1 / 2}]},
    )


# --------------------------------------------------------------------------- closed forms
def test_mean_pool_and_normalise() -> None:
    pooled = run("mean_pool", {"tokens": [[1, 2], [3, 4], [100, 100]], "mask": [1, 1, 0]})
    assert pooled.outputs == {"pooled": [2.0, 3.0], "kept": 2}
    assert states(pooled) == ({"kept": 2}, {"sums": [4.0, 6.0]}, {"pooled": [2.0, 3.0]})
    assert run("mean_pool", {"tokens": [[1], [3]]}).outputs == {"pooled": [2.0], "kept": 2}
    unit = run("l2_normalize", {"a": [3, 4]})
    assert unit.outputs == {"norm": 5.0, "unit": [0.6, 0.8]}
    assert states(unit)[0] == {"squares": [9.0, 16.0]}


def test_distance_and_product_costs() -> None:
    distance = run("l2_distance", {"a": [1, 2, 3], "b": [1, 5, 7]})
    assert distance.outputs == {"squared": 25.0, "distance": 5.0}
    assert distance.states is None
    assert counts(distance) == {"query.score multiply_adds": 3}
    assert counts(run("dot", {"a": [1, 2], "b": [3, 4]})) == {"query.score multiply_adds": 2}


def test_sums_are_correctly_rounded() -> None:
    assert run("dot", {"a": [1e16, 1, -1e16], "b": [1, 1, 1]}).outputs == 1.0
    assert run("mean_pool", {"tokens": [[1e16], [2], [-1e16]]}).outputs["pooled"] == [2 / 3]


def test_info_nce() -> None:
    even = run("info_nce", {"scores": [[1, 1], [1, 1]], "tau": 0.5})
    assert even.outputs["logits"] == [[2.0, 2.0], [2.0, 2.0]]
    assert even.outputs["probabilities"] == [[0.5, 0.5], [0.5, 0.5]]
    assert even.outputs["row_losses"] == [math.log(2), math.log(2)]
    assert even.outputs["loss"] == pytest.approx(math.log(2))
    # (p - y) / (tau * B) = +-0.5 / (0.5 * 2)
    assert even.outputs["gradient"] == [[-0.5, 0.5], [0.5, -0.5]]
    assert [list(s) for s in states(even)] == [
        ["logits"],
        ["probabilities"],
        ["row_losses"],
        ["loss"],
        ["gradient"],
    ]


def test_the_info_nce_gradient_is_the_slope_of_its_loss() -> None:
    scores, step = [[0.3, -0.2, 0.9], [0.1, 0.5, 0.4]], 1e-6
    base: dict[str, Any] = {"tau": 0.7, "positives": [2, 0]}
    gradient = run("info_nce", {**base, "scores": scores}).outputs["gradient"]
    for r in range(2):
        for c in range(3):
            up, down = ([list(row) for row in scores] for _ in range(2))
            up[r][c] += step
            down[r][c] -= step
            high, low = (run("info_nce", {**base, "scores": s}).outputs["loss"] for s in (up, down))
            assert gradient[r][c] == pytest.approx((high - low) / (2 * step), abs=1e-6)


def test_bm25_terms_add_up_to_bm25() -> None:
    inputs = {
        "query": ["b", "a", "b", "zz"],
        "documents": [["a", "b", "b"], ["c"], ["a", "c", "a", "a"]],
        "k1": 1.2,
    }
    result = run("bm25_terms", inputs)
    out = result.outputs
    assert out["avgdl"] == 8 / 3
    assert [(t["term"], t["df"]) for t in out["terms"]] == [("b", 1), ("a", 2), ("zz", 0)]
    assert out["terms"][0]["idf"] == math.log(1 + 2.5 / 1.5)
    assert [d["score"] for d in out["documents"]] == v1.evaluate("bm25", inputs)
    assert [d["length"] for d in out["documents"]] == [3, 1, 4]
    assert [c["tf"] for c in out["documents"][0]["contributions"]] == [2, 1, 0]
    assert out["documents"][1]["contributions"][0]["value"] == 0.0
    found = states(result)
    assert found[0] == {"avgdl": 8 / 3} and list(found[1]) == ["term", "df", "idf"]
    assert found[4]["document"] == 0 and len(found) == 1 + 3 + 3


def test_costs() -> None:
    assert run("memory_bytes", {"n": 1000, "d": 384, "bytes_per_value": 4}).outputs == {
        "bytes": 1_536_000
    }
    cost = run("attention_cost", {"n": 10, "d": 8, "heads": 2, "bytes_per_value": 4})
    assert cost.outputs == {
        "score_entries": 200,
        "score_bytes": 800,
        "score_multiply_adds": 800,
        "combine_multiply_adds": 800,
    }
    assert cost.counters == () and cost.states is None


# --------------------------------------------------------------------------------- top k
def test_full_sort_by_hand() -> None:
    result = run(
        "topk_brute",
        {"query": [1], "vectors": [[3], [1], [2]], "k": 2, "variant": "full_sort"},
    )
    assert result.outputs == {
        "scores": [3.0, 1.0, 2.0],
        "top": [{"id": 0, "score": 3.0}, {"id": 2, "score": 2.0}],
    }
    # Width 1: 3 with 1; 2 is copied. Width 2: 2 with 3, then 2 with 1.
    assert counts(result) == {
        "query.result entries id,score": 2,
        "query.score distance_evaluations": 3,
        "query.score multiply_adds": 3,
        "query.score_buffer entries id,score": 3,
        "query.select scalar_comparisons": 3,
        "query.sort_auxiliary entries id,score": 3,
        "query.sorted_copy entries id,score": 3,
        "space.ids entries id": 3,
        "space.vectors bytes": 12,
    }
    assert [list(s) for s in states(result)] == [
        ["scores"],
        ["width", "entries"],
        ["width", "entries"],
        ["top"],
    ]
    assert [e["id"] for e in states(result)[1]["entries"]] == [0, 1, 2]
    assert [e["id"] for e in states(result)[2]["entries"]] == [0, 2, 1]


def test_heap_by_hand() -> None:
    result = run(
        "topk_brute",
        {"query": [1], "vectors": [[3], [1], [2], [0]], "k": 2, "variant": "heap"},
    )
    assert [e["id"] for e in result.outputs["top"]] == [0, 2]
    # Push 3; push 1 (1 comparison, swap); 2 beats 1 and stays above 3 (2); 0 loses (1).
    assert counts(result) == {
        "query.heap entries id,score": 2,
        "query.order_auxiliary entries id,score": 2,
        "query.order_copy entries id,score": 2,
        "query.order_result scalar_comparisons": 1,
        "query.result entries id,score": 2,
        "query.score distance_evaluations": 4,
        "query.score multiply_adds": 4,
        "query.select scalar_comparisons": 4,
        "space.ids entries id": 4,
        "space.vectors bytes": 16,
    }
    found = states(result)
    assert [s["action"] for s in found[:-1]] == ["push", "push", "replace", "skip"]
    assert [[e["id"] for e in s["heap"]] for s in found[:-1]] == [[0], [1, 0], [2, 0], [2, 0]]


def test_a_tie_costs_a_second_comparison_and_the_smaller_id_wins() -> None:
    for variant in ("full_sort", "heap"):
        inputs = {"query": [1], "vectors": [[5], [5]], "k": 1, "variant": variant}
        result = run("topk_brute", inputs)
        assert result.outputs["top"] == [{"id": 0, "score": 5.0}]
        assert counts(result)["query.select scalar_comparisons"] == 2


def test_both_variants_agree_with_a_full_sort() -> None:
    draw = random.Random(7)
    for _ in range(300):
        n, d = draw.randint(1, 14), draw.randint(1, 3)
        vectors = [[draw.randint(-2, 2) for _ in range(d)] for _ in range(n)]
        query = [draw.randint(-2, 2) for _ in range(d)]
        k, metric = draw.randint(1, n), draw.choice(["dot", "l2"])
        inputs = {"query": query, "vectors": vectors, "k": k, "metric": metric}
        score = {
            "dot": lambda v, q=query: sum(x * y for x, y in zip(v, q, strict=True)),
            "l2": lambda v, q=query: -sum((x - y) ** 2 for x, y in zip(v, q, strict=True)),
        }[metric]
        expected = sorted(range(n), key=lambda i: (-score(vectors[i]), i))[:k]
        for variant in ("full_sort", "heap"):
            result = run("topk_brute", {**inputs, "variant": variant})
            assert [e["id"] for e in result.outputs["top"]] == expected
            assert [e["score"] for e in result.outputs["top"]] == [
                score(vectors[i]) for i in expected
            ]


# ---------------------------------------------------------------------------------- HNSW
def flat_seed(n: int, m: int) -> str:
    """A seed that puts the first `n` nodes on layer 0."""
    for attempt in range(100_000):
        seed = f"flat-{attempt}"
        if all(uniform(seed, i) < 1 - 1 / m for i in range(n)):
            return seed
    raise AssertionError


def test_the_draw() -> None:
    digest = hashlib.sha256(b"seed:3").hexdigest()
    assert uniform("seed", 3) == (int(digest[:16], 16) >> 11) / 2**53
    assert uniform("seed", 3) != uniform("seed", 4)


def test_a_flat_index_by_hand() -> None:
    build = {
        "vectors": [[0], [1], [3]],
        "M": 4,
        "ef_construction": 10,
        "seed": flat_seed(3, 4),
    }
    result = run("hnsw_build_trace", build)
    assert result.outputs == {
        "levels": [0, 0, 0],
        "entry_point": 0,
        "layers": [{"0": [1, 2], "1": [0, 2], "2": [0, 1]}],
    }
    # Node 1: the entry point; visit 0. Node 2: the entry point and node 1; visit 0 and 1.
    assert counts(result) == {
        "build.search distance_evaluations": 3,
        "build.search node_visits": 3,
        "build.shrink distance_evaluations": 0,
        "space.levels entries level": 3,
        "space.links entries id": 6,
        "space.vectors bytes": 12,
    }
    assert states(result)[2] == {
        "id": 2,
        "level": 0,
        "links": [{"layer": 0, "to": [0, 1]}],
        "shrunk": [],
        "entry_point": 0,
    }
    search = run("hnsw_search_trace", {**build, "query": [3], "k": 1, "ef": 1})
    assert search.outputs == {"top": [{"id": 2, "distance": 0.0}]}
    # From 0: evaluate 1 and 2, visit 2, and stop at 1, farther than the one result.
    assert counts(search) == {
        "query.candidates entries distance,id": 2,
        "query.results entries distance,id": 1,
        "query.search distance_evaluations": 3,
        "query.search node_visits": 2,
        "query.visited entries id": 3,
    }
    assert states(search) == (
        {"entry_point": 0, "distance": 9.0},
        {
            "layer": 0,
            "node": 0,
            "evaluated": [{"id": 1, "distance": 4.0}, {"id": 2, "distance": 0.0}],
            "candidates": [{"id": 2, "distance": 0.0}, {"id": 1, "distance": 4.0}],
            "results": [{"id": 2, "distance": 0.0}],
        },
        {
            "layer": 0,
            "node": 2,
            "evaluated": [],
            "candidates": [{"id": 1, "distance": 4.0}],
            "results": [{"id": 2, "distance": 0.0}],
        },
    )


def layered_seed(levels: list[int]) -> str:
    """A seed that gives these levels, 0 or 1, when M = 2: level 1 is a draw in [1/2, 3/4)."""
    for attempt in range(100_000):
        seed = f"layered-{attempt}"
        draws = [uniform(seed, i) for i in range(len(levels))]
        if all(
            (0.5 <= u < 0.75) if level else u < 0.5 for u, level in zip(draws, levels, strict=True)
        ):
            return seed
    raise AssertionError


def test_two_layers_by_hand() -> None:
    build = {
        "vectors": [[0], [10], [4], [6]],
        "M": 2,
        "ef_construction": 10,
        "seed": layered_seed([0, 1, 0, 1]),
    }
    result = run("hnsw_build_trace", build)
    assert result.outputs == {
        "levels": [0, 1, 0, 1],
        "entry_point": 1,
        "layers": [
            {"0": [1, 2], "1": [0, 2, 3], "2": [0, 1, 3], "3": [1, 2]},
            {"1": [3], "3": [1]},
        ],
    }
    # Node 1: evaluates 0; visits 0. Node 2: evaluates 1 and 0; visits 1 above, then 1 and 0.
    # Node 3: evaluates 1, 0 and 2; visits 1 above, then 1, 2 and 0.
    found = counts(result)
    assert found["build.search distance_evaluations"] == 1 + 2 + 3
    assert found["build.search node_visits"] == 1 + 3 + 4
    assert found["build.shrink distance_evaluations"] == 0
    assert found["space.links entries id"] == 10 + 2
    assert [s["entry_point"] for s in states(result)] == [0, 1, 1, 1]
    assert states(result)[1]["links"] == [{"layer": 0, "to": [0]}]
    assert states(result)[3]["links"] == [{"layer": 1, "to": [1]}, {"layer": 0, "to": [1, 2]}]
    # From 1, layer 1: evaluate 3. From 3, layer 0: evaluate 1 and 2, then 0 from 2.
    search = run("hnsw_search_trace", {**build, "query": [1], "k": 1, "ef": 1})
    assert search.outputs == {"top": [{"id": 0, "distance": 1.0}]}
    assert [(s["layer"], s["node"]) for s in states(search)[1:]] == [
        (1, 1),
        (1, 3),
        (0, 3),
        (0, 2),
        (0, 0),
    ]
    assert counts(search) == {
        "query.candidates entries distance,id": 1,
        "query.results entries distance,id": 1,
        "query.search distance_evaluations": 5,
        "query.search node_visits": 5,
        "query.visited entries id": 4,
    }


def test_shrinking_by_hand() -> None:
    """With M = 2 a node keeps 4 links on layer 0. The point 1 is node 0's fifth, so node 0
    evaluates 5 distances and drops its farthest, node 4; node 4 keeps its own link."""
    build = {
        "vectors": [[0], [10], [-11], [12], [-13], [1]],
        "M": 2,
        "ef_construction": 10,
        "seed": flat_seed(6, 2),
    }
    result = run("hnsw_build_trace", build)
    assert result.outputs["layers"] == [
        {
            "0": [1, 2, 3, 5],
            "1": [0, 2, 3, 5],
            "2": [0, 1, 4],
            "3": [0, 1],
            "4": [0, 2],
            "5": [0, 1],
        }
    ]
    assert counts(result)["build.shrink distance_evaluations"] == 5
    assert states(result)[5]["shrunk"] == [{"layer": 0, "node": 0, "kept": [1, 2, 3, 5]}]


@pytest.mark.parametrize("metric", ["l2", "dot"])
@pytest.mark.parametrize("m", [2, 3, 5])
def test_an_index_keeps_its_limits_and_repeats(m: int, metric: str) -> None:
    draw = random.Random(m)
    vectors = [[draw.uniform(-1, 1) for _ in range(4)] for _ in range(80)]
    build = {
        "vectors": vectors,
        "M": m,
        "ef_construction": 12,
        "seed": "limits",
        "metric": metric,
    }
    result = run("hnsw_build_trace", build)
    layers, levels = result.outputs["layers"], result.outputs["levels"]
    assert len(layers) == max(levels) + 1 > 1  # more than one layer is tested
    assert levels[result.outputs["entry_point"]] == max(levels)
    for at, layer in enumerate(layers):
        assert sorted(map(int, layer)) == [i for i, level in enumerate(levels) if level >= at]
        for node, linked in layer.items():
            assert len(linked) <= (m if at else 2 * m)
            assert linked == sorted(set(linked)) and int(node) not in linked
            assert all(str(other) in layer for other in linked)
    assert counts(result)["build.shrink distance_evaluations"] > 0
    assert run("hnsw_build_trace", build) == result
    other = run("hnsw_build_trace", {**build, "seed": "another"})
    assert other.outputs != result.outputs
    query = {**build, "query": vectors[7], "k": 5, "ef": 80}
    search = run("hnsw_search_trace", query)
    assert run("hnsw_search_trace", query) == search
    top = [(e["distance"], e["id"]) for e in search.outputs["top"]]
    assert top == sorted(top) and len(top) == 5
    evaluated = sum(len(s["evaluated"]) for s in states(search)[1:])
    assert counts(search)["query.search distance_evaluations"] == evaluated + 1
    assert counts(search)["query.search node_visits"] == len(states(search)) - 1


def test_a_wide_search_of_a_whole_graph_is_exact() -> None:
    draw = random.Random(1)
    vectors = [[draw.uniform(-1, 1) for _ in range(3)] for _ in range(30)]
    build = {"vectors": vectors, "M": 30, "ef_construction": 30, "seed": "x"}
    for query in vectors[:5]:
        brute = run(
            "topk_brute",
            {"query": query, "vectors": vectors, "k": 4, "variant": "heap", "metric": "l2"},
        )
        found = run("hnsw_search_trace", {**build, "query": query, "k": 4, "ef": 30})
        assert [e["id"] for e in found.outputs["top"]] == [e["id"] for e in brute.outputs["top"]]


# --------------------------------------------------------------------------- IVF, PQ, BPE
def test_ivf_assign() -> None:
    result = run("ivf_assign", {"vectors": [[0], [5], [9]], "centroids": [[0], [10], [4]]})
    assert result.outputs == {"assignment": [0, 2, 1], "lists": [[0], [2], [1]]}
    assert counts(result) == {
        "build.assign distance_evaluations": 9,
        "build.assign multiply_adds": 9,
        "build.assign scalar_comparisons": 6,
        "space.centroids bytes": 12,
        "space.lists entries id": 3,
    }
    assert states(result)[1] == {"id": 1, "distances": [25.0, 25.0, 1.0], "centroid": 2}
    tie = run("ivf_assign", {"vectors": [[5]], "centroids": [[0], [10]]})
    assert tie.outputs["assignment"] == [0]


def test_pq_encode() -> None:
    result = run(
        "pq_encode",
        {
            "vectors": [[0, 1, 5, 5], [2, 2, 0, 1]],
            "codebooks": [[[0, 0], [2, 2], [9, 9]], [[0, 0], [5, 5], [9, 9]]],
        },
    )
    assert result.outputs == {
        "codes": [[0, 1], [1, 0]],
        "reconstructions": [[0.0, 0.0, 5.0, 5.0], [2.0, 2.0, 0.0, 0.0]],
        "squared_errors": [1.0, 1.0],
        "mean_squared_error": 1.0,
    }
    # N = 2, m = 2, K = 3, d = 4; two codes of 2 bits fit in 1 byte.
    assert counts(result) == {
        "build.encode distance_evaluations": 12,
        "build.encode multiply_adds": 24,
        "build.encode scalar_comparisons": 8,
        "space.codebooks bytes": 48,
        "space.codes bytes": 2,
    }
    assert states(result)[0] == {"id": 0, "codes": [0, 1], "squared_error": 1.0}


@pytest.mark.parametrize(("m", "size", "width"), [(1, 256, 1), (1, 257, 2), (3, 8, 2), (8, 2, 1)])
def test_the_bytes_of_a_code(m: int, size: int, width: int) -> None:
    books = [[[float(i)] for i in range(size)] for _ in range(m)]
    result = run("pq_encode", {"vectors": [[0.0] * m], "codebooks": books})
    assert counts(result)["space.codes bytes"] == width


def test_bpe_by_hand() -> None:
    result = run("bpe_train_trace", {"words": [["aaa", 2], ["ab", 3]], "merges": 2})
    # aa: 2 x 2 = 4; ab, b_: 3; a_: 2. Then `aaa_` is `aa a _`.
    first, second = states(result)
    assert first["pair_counts"] == [
        {"pair": ["a", "a"], "count": 4},
        {"pair": ["a", "b"], "count": 3},
        {"pair": ["b", "_"], "count": 3},
        {"pair": ["a", "_"], "count": 2},
    ]
    assert first["words"] == [
        {"symbols": ["aa", "a", "_"], "count": 2},
        {"symbols": ["a", "b", "_"], "count": 3},
    ]
    assert second["pair"] == ["a", "b"]  # ties with b_; the smaller pair wins
    assert result.outputs["merges"] == [
        {"pair": ["a", "a"], "count": 4},
        {"pair": ["a", "b"], "count": 3},
    ]
    assert result.counters == ()
    short = run("bpe_train_trace", {"words": [["a", 1]], "merges": 9})
    assert len(short.outputs["merges"]) == 1  # no pair is left


def test_bpe_encode() -> None:
    merges = [["a", "a"], ["x", "y"], ["aa", "_"]]
    result = run("bpe_encode", {"word": "aaaa", "merges": merges})
    assert result.outputs == {"tokens": ["aa", "aa_"]}
    assert states(result) == (
        {"symbols": ["a", "a", "a", "a", "_"]},
        {"pair": ["a", "a"], "symbols": ["aa", "aa", "_"]},
        {"pair": ["aa", "_"], "symbols": ["aa", "aa_"]},
    )
    assert run("bpe_encode", {"word": "a", "merges": [], "end_marker": "$"}).outputs == {
        "tokens": ["a", "$"]
    }


# ------------------------------------------------------------------------------ refusals
HNSW = {"vectors": [[0], [1]], "M": 2, "ef_construction": 1, "seed": "s"}
TOPK = {"query": [1], "vectors": [[1]], "k": 1, "variant": "heap"}


@pytest.mark.parametrize(
    ("function", "inputs"),
    [
        ("nothing", {}),
        ("mean_pool", {}),
        ("mean_pool", {"tokens": []}),
        ("mean_pool", {"tokens": [[1], [1, 2]]}),
        ("mean_pool", {"tokens": [[1]], "mask": [0]}),
        ("mean_pool", {"tokens": [[1]], "mask": [2]}),
        ("mean_pool", {"tokens": [[1]], "mask": [True]}),
        ("mean_pool", {"tokens": [[1]], "mask": [1, 1]}),
        ("mean_pool", {"tokens": [[1]], "mask": None}),
        ("mean_pool", {"tokens": [[1]], "other": 1}),
        ("l2_normalize", {"a": [0, 0]}),
        ("l2_normalize", {"a": [math.nan]}),
        ("l2_normalize", {"a": ["1"]}),
        ("l2_normalize", {"a": [10**400]}),
        ("l2_distance", {"a": [1], "b": [1, 2]}),
        ("l2_distance", {"a": [1e200], "b": [-1e200]}),
        ("dot", {"a": [math.inf], "b": [1]}),
        ("softmax", {"x": [math.nan, 1]}),
        ("rrf", {"lists": [["a"]], "k": -1}),
        ("rrf", {"lists": []}),
        ("rrf", {"lists": [["a", "b", "a"]]}),
        ("rrf", {"lists": [[1, "1"]]}),
        ("rrf", {"lists": [[True]]}),
        ("rrf", {"lists": [["a"]], "other": 1}),
        ("bm25", {"query": ["a"], "documents": []}),
        ("recall_at_k", {"ranking": ["a", "a"], "relevant": ["a"], "k": 1}),
        ("precision_at_k", {"ranking": ["a", "a"], "relevant": ["a"], "k": 1}),
        ("reciprocal_rank", {"ranking": [1, "1"], "relevant": ["1"]}),
        ("ndcg_at_k", {"ranking": ["a", "a"], "relevant": ["a"], "k": 1}),
        ("ndcg_at_k", {"ranking": ["a"], "relevant": ["a"], "k": -1}),
        ("bpe_train_trace", {"words": [], "merges": 1}),
        ("bpe_encode", {"word": "a", "merges": [["a", ""]]}),
        ("dot", {"a": [1], "b": [1], 1: 2, "x": 3}),
        ("chunk_spans", {"n": 10**12, "size": 1, "overlap": 0}),
        ("chunk_spans", {"n": 10**12, "size": 0, "overlap": 0}),
        ("info_nce", {"scores": [[1], [1]], "tau": 1}),
        ("info_nce", {"scores": [[1, 1]], "tau": 0}),
        ("info_nce", {"scores": [[1, 1]], "tau": 1, "positives": [2]}),
        ("info_nce", {"scores": [[1, 1]], "tau": 1, "positives": [0, 1]}),
        ("info_nce", {"scores": [[0, 1]], "tau": 1e-4}),
        ("bm25_terms", {"query": ["a"], "documents": []}),
        ("memory_bytes", {"n": 0, "d": 1, "bytes_per_value": 1}),
        ("memory_bytes", {"n": 1.0, "d": 1, "bytes_per_value": 1}),
        ("attention_cost", {"n": 1, "d": 3, "heads": 2, "bytes_per_value": 4}),
        ("topk_brute", {**TOPK, "k": 2}),
        ("topk_brute", {**TOPK, "k": 0}),
        ("topk_brute", {**TOPK, "variant": "quick"}),
        ("topk_brute", {**TOPK, "metric": "cosine"}),
        ("topk_brute", {**TOPK, "query": [1, 2]}),
        ("hnsw_build_trace", {**HNSW, "M": 1}),
        ("hnsw_build_trace", {**HNSW, "ef_construction": 0}),
        ("hnsw_build_trace", {**HNSW, "seed": 3}),
        ("hnsw_build_trace", {**HNSW, "query": [1]}),
        ("hnsw_search_trace", {**HNSW, "query": [1, 1], "k": 1, "ef": 1}),
        ("hnsw_search_trace", {**HNSW, "query": [1], "k": 1}),
        ("ivf_assign", {"vectors": [[1]], "centroids": [[1, 2]]}),
        ("pq_encode", {"vectors": [[1, 2, 3]], "codebooks": [[[1], [2]], [[1], [2]]]}),
        ("pq_encode", {"vectors": [[1]], "codebooks": [[[1]]]}),
        ("pq_encode", {"vectors": [[1, 2]], "codebooks": [[[1], [2]], [[1], [2], [3]]]}),
        ("bpe_train_trace", {"words": [["a", 1], ["a", 2]], "merges": 1}),
        ("bpe_train_trace", {"words": [["a_b", 1]], "merges": 1}),
        ("bpe_train_trace", {"words": [["a", 0]], "merges": 1}),
        ("bpe_train_trace", {"words": [["a", 1]], "merges": 1, "end_marker": "ab"}),
        ("bpe_encode", {"word": "", "merges": []}),
        ("bpe_encode", {"word": "a", "merges": [["a"]]}),
    ],
)
def test_a_record_that_cannot_be_computed_is_refused(function: str, inputs: dict[str, Any]) -> None:
    with pytest.raises(ComputeError):
        run(function, inputs)


def test_equal_fusion_scores_tie_whatever_the_order_of_the_lists() -> None:
    """DR-25: both documents have the same three ranks, in another order. Added one by one, as
    the lists come, their scores differ in the last bit."""

    def added(ranks: tuple[int, ...]) -> float:
        total = 0.0
        for rank in ranks:  # not `sum`, which corrects its rounding
            total += 1 / (60 + rank)
        return total

    ranks = next(
        (r, s)
        for r in itertools.permutations(range(1, 8), 3)
        for s in itertools.permutations(r)
        if added(r) < added(s) and all(x != y for x, y in zip(r, s, strict=True))
    )
    lists = []
    for at, (first, second) in enumerate(zip(*ranks, strict=True)):
        ranking = [f"z{at}{rank}" for rank in range(1, 8)]
        ranking[first - 1], ranking[second - 1] = "a", "b"
        lists.append(ranking)
    plain = [entry["id"] for entry in v1.evaluate("rrf", {"lists": lists})]
    assert plain.index("b") < plain.index("a")  # what format 2 does, and keeps
    outputs = run("rrf", {"lists": lists}).outputs
    assert [entry["id"] for entry in outputs[:2]] == ["a", "b"]
    assert outputs[0]["score"] == outputs[1]["score"]


def test_an_integer_id_is_its_text_and_relevant_is_a_set() -> None:
    assert [e["id"] for e in run("rrf", {"lists": [[1], ["1"]]}).outputs] == ["1"]
    inputs = {"ranking": [2, 1], "relevant": ["1", 1, "3"], "k": 2}
    assert run("recall_at_k", inputs).outputs == 1 / 2


def test_counters_are_sorted_and_everything_is_json() -> None:
    for function, inputs in (
        ("topk_brute", TOPK),
        ("hnsw_build_trace", HNSW),
        ("hnsw_search_trace", {**HNSW, "query": [1], "k": 1, "ef": 1}),
    ):
        result = run(function, inputs)
        keys = [(c.step, c.unit, c.shape or "") for c in result.counters]
        assert keys == sorted(keys)
        assert result.states is not None
        plain = [result.outputs, list(result.states)]
        assert json.loads(json.dumps(plain, allow_nan=False)) == plain


def test_rounding_shows_no_negative_zero() -> None:
    shown = round_outputs({"a": [-0.001, 1.26], "n": 3, "t": "x", "b": True}, 1)
    assert json.dumps(shown) == '{"a": [0.0, 1.3], "n": 3, "t": "x", "b": true}'


# ------------------------------------------------------------------------- limits (E5 review)
def test_a_number_no_float_can_hold_is_no_result() -> None:
    huge = {"n": 10**200, "d": 10**200, "bytes_per_value": 10**200}
    with pytest.raises(ComputeError, match="finite"):
        run("memory_bytes", huge)
    with pytest.raises(ComputeError, match="finite"):
        run("memory_bytes", {**huge, "n": 10**400})


def test_a_trace_has_a_limit_and_stops_there(monkeypatch: pytest.MonkeyPatch) -> None:
    vectors = [[float(i)] for i in range(400)]
    given = {"query": [0.0], "vectors": vectors, "metric": "l2", "variant": "heap"}
    monkeypatch.setattr("app.learn.format3.compute.MAX_TRACE", 5_000)
    assert run("topk_brute", {**given, "k": 2}).states
    with pytest.raises(ComputeError, match="more than"):
        run("topk_brute", {**given, "k": 400})
    monkeypatch.setattr("app.learn.format3.compute.MAX_TRACE", 3)
    with pytest.raises(ComputeError, match="more than"):  # a trace that is made in one go
        run("softmax", {"x": [1.0, 2.0]})
