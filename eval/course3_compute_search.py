"""`compute_v2`: top-k search, HNSW, IVF assignment and PQ encoding (`contract_v2` 6.2.2 to
6.2.4), with their trace states (6.3) and counters.

Counters are counted while the procedure runs, not computed from a formula, wherever the
procedure is one of comparing or evaluating; the closed counts of 6.2 are checked in the tests.
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from eval.course3_records import (
    BYTES_PER_VALUE,
    Function,
    Inputs,
    Refused,
    Result,
    State,
    Vector,
    choice,
    fdot,
    fsq,
    fsum,
    integer,
    only_keys,
    sorted_counts,
    text,
    vector,
    vectors,
)

Counts = Counter[tuple[str, str, str | None]]

# ------------------------------------------------------------------ top-k (6.2.2)

Scored = tuple[int, float]  # id, score


class _Comparer:
    """Compares (score, id) entries and counts the scalar comparisons."""

    def __init__(self) -> None:
        self.count = 0

    def before(self, a: Scored, b: Scored) -> bool:
        """Higher score first, then smaller id."""
        self.count += 1
        if a[1] != b[1]:
            return a[1] > b[1]
        self.count += 1
        return a[0] < b[0]


def _merge(left: list[Scored], right: list[Scored], comparer: _Comparer) -> list[Scored]:
    out: list[Scored] = []
    i = j = 0
    while i < len(left) and j < len(right):
        if comparer.before(right[j], left[i]):
            out.append(right[j])
            j += 1
        else:
            out.append(left[i])
            i += 1
    return out + left[i:] + right[j:]


def _merge_sort(entries: list[Scored], comparer: _Comparer) -> list[tuple[int, list[Scored]]]:
    """The width and the entries after each pass."""
    passes = []
    width = 1
    while width < len(entries):
        merged: list[Scored] = []
        for start in range(0, len(entries), 2 * width):
            middle = start + width
            merged += _merge(entries[start:middle], entries[middle : middle + width], comparer)
        entries = merged
        passes.append((width, entries))
        width *= 2
    return passes


def _push(heap: list[Scored], entry: Scored, comparer: _Comparer) -> None:
    heap.append(entry)
    j = len(heap) - 1
    while j > 0:
        up = (j - 1) // 2
        if not comparer.before(heap[up], heap[j]):  # the new one is not worse than its parent
            return
        heap[up], heap[j] = heap[j], heap[up]
        j = up


def _replace_worst(heap: list[Scored], entry: Scored, comparer: _Comparer) -> None:
    heap[0] = entry
    j = 0
    while 2 * j + 1 < len(heap):
        child = 2 * j + 1
        if child + 1 < len(heap) and comparer.before(heap[child], heap[child + 1]):
            child += 1  # the worse of the two
        if not comparer.before(heap[j], heap[child]):
            return
        heap[j], heap[child] = heap[child], heap[j]
        j = child


def _shown(entries: Sequence[Scored]) -> list[State]:
    return [{"id": i, "score": s} for i, s in entries]


def topk_brute(inputs: Inputs) -> Result:
    only_keys(inputs, ("query", "vectors", "k", "variant"), ("metric",))
    query = vector(inputs["query"], "query")
    rows = vectors(inputs["vectors"], "vectors", len(query))
    n, d = len(rows), len(query)
    k = integer(inputs, "k", 1, n)
    variant = choice(inputs, "variant", ("full_sort", "heap"))
    metric = choice(inputs, "metric", ("dot", "l2"), "dot")
    counts: Counts = Counter()
    scores: Vector = []
    for row in rows:
        scores.append(fdot(query, row) if metric == "dot" else -fsq(query, row))
        counts["query.score", "distance_evaluations", None] += 1
        counts["query.score", "multiply_adds", None] += d
    entries = list(enumerate(scores))
    select = _Comparer()
    states: list[State] = []
    if variant == "full_sort":
        states.append({"scores": scores})
        for width, after in _merge_sort(entries, select):
            entries = after
            states.append({"width": width, "entries": _shown(after)})
        for step in ("query.score_buffer", "query.sorted_copy", "query.sort_auxiliary"):
            counts[step, "entries", "id,score"] = n
    else:
        heap: list[Scored] = []
        peak = 0
        for entry in entries:
            if len(heap) < k:
                _push(heap, entry, select)
                action = "push"
            elif select.before(entry, heap[0]):
                _replace_worst(heap, entry, select)
                action = "replace"
            else:
                action = "skip"
            peak = max(peak, len(heap))
            states.append(
                {"id": entry[0], "score": entry[1], "action": action, "heap": _shown(heap)}
            )
        order = _Comparer()
        passes = _merge_sort(heap, order)
        entries = passes[-1][1] if passes else heap
        counts["query.order_result", "scalar_comparisons", None] = order.count
        counts["query.heap", "entries", "id,score"] = peak
        for step in ("query.order_copy", "query.order_auxiliary"):
            counts[step, "entries", "id,score"] = k
    top = _shown(entries[:k])
    states.append({"top": top})
    counts["query.select", "scalar_comparisons", None] = select.count
    counts["query.result", "entries", "id,score"] = k
    counts["space.vectors", "bytes", None] = BYTES_PER_VALUE * n * d
    counts["space.ids", "entries", "id"] = n
    return Result({"scores": scores, "top": top}, states, sorted_counts(counts))


# ------------------------------------------------------------------ HNSW (6.2.3)

Near = tuple[float, int]  # distance, id: compared in that order


def draw(seed: str, i: int) -> float:
    """u(s, i) of 6.1."""
    digest = hashlib.sha256(f"{seed}:{i}".encode()).digest()
    return (int.from_bytes(digest[:8], "big") >> 11) / 2**53


def _distance(metric: str) -> Callable[[Vector, Vector], float]:
    return fsq if metric == "l2" else (lambda a, b: -fdot(a, b))


@dataclass
class _Index:
    vectors: list[Vector]
    m: int
    ef_construction: int
    seed: str
    metric: str
    layers: list[dict[int, set[int]]] = field(default_factory=list)
    levels: list[int] = field(default_factory=list)
    entry_point: int = 0
    counts: Counts = field(default_factory=Counter)
    states: list[State] = field(default_factory=list)

    def near(self, q: Vector, node: int, step: str) -> Near:
        self.counts[step, "distance_evaluations", None] += 1
        return _distance(self.metric)(q, self.vectors[node]), node

    def search_layer(
        self, q: Vector, entries: list[Near], ef: int, layer: int, step: str
    ) -> list[Near]:
        visited = {node for _, node in entries}
        candidates, results = sorted(entries), sorted(entries)
        self.peak(visited, candidates, results)
        while candidates:
            nearest = candidates.pop(0)
            if nearest > results[-1]:
                break
            self.counts[step, "node_visits", None] += 1
            evaluated: list[Near] = []
            for node in sorted(self.layers[layer][nearest[1]] - visited):
                visited.add(node)
                entry = self.near(q, node, step)
                evaluated.append(entry)
                if len(results) < ef or entry < results[-1]:
                    candidates = sorted([*candidates, entry])
                    results = sorted([*results, entry])[:ef]
                self.peak(visited, candidates, results)
            if step == "query.search":
                self.states.append(
                    {
                        "layer": layer,
                        "node": nearest[1],
                        "evaluated": _placed(evaluated),
                        "candidates": _placed(candidates),
                        "results": _placed(results),
                    }
                )
        return results

    def peak(self, visited: set[int], candidates: list[Near], results: list[Near]) -> None:
        sizes = (
            ("query.visited", "id", len(visited)),
            ("query.candidates", "distance,id", len(candidates)),
            ("query.results", "distance,id", len(results)),
        )
        for step, shape, size in sizes:
            key = (step, "entries", shape)
            self.counts[key] = max(self.counts[key], size)

    def insert(self, node: int) -> None:
        level = math.floor(-math.log(1 - draw(self.seed, node)) * (1 / math.log(self.m)))
        self.levels.append(level)
        q = self.vectors[node]
        top = len(self.layers) - 1
        links: list[State] = []
        shrunk: list[State] = []
        if self.layers:
            nearest = [self.near(q, self.entry_point, "build.search")]
            for layer in range(top, level, -1):
                nearest = self.search_layer(q, nearest, 1, layer, "build.search")
            for layer in range(min(top, level), -1, -1):
                nearest = self.search_layer(q, nearest, self.ef_construction, layer, "build.search")
                chosen = [other for _, other in nearest[: self.m]]
                self.layers[layer][node] = set(chosen)
                links.append({"layer": layer, "to": sorted(chosen)})
                for other in chosen:
                    self.layers[layer][other].add(node)
                    kept = self.shrink(other, layer)
                    if kept is not None:
                        shrunk.append({"layer": layer, "node": other, "kept": kept})
        for _ in range(top + 1, level + 1):
            self.layers.append({node: set()})
        if level > top:
            self.entry_point = node
        self.states.append(
            {
                "id": node,
                "level": level,
                "links": links,
                "shrunk": shrunk,
                "entry_point": self.entry_point,
            }
        )

    def shrink(self, node: int, layer: int) -> list[int] | None:
        links = self.layers[layer][node]
        limit = 2 * self.m if layer == 0 else self.m
        if len(links) <= limit:
            return None
        measured = sorted(
            self.near(self.vectors[node], other, "build.shrink") for other in sorted(links)
        )
        kept = sorted(other for _, other in measured[:limit])
        self.layers[layer][node] = set(kept)
        return kept


def _placed(entries: Sequence[Near]) -> list[State]:
    return [{"id": node, "distance": distance} for distance, node in entries]


_BUILD = ("vectors", "M", "ef_construction", "seed")


def _built(inputs: Inputs) -> _Index:
    index = _Index(
        vectors(inputs["vectors"], "vectors"),
        integer(inputs, "M", 2),
        integer(inputs, "ef_construction", 1),
        text(inputs["seed"], "seed"),
        choice(inputs, "metric", ("l2", "dot"), "l2"),
    )
    for node in range(len(index.vectors)):
        index.insert(node)
    return index


def hnsw_build_trace(inputs: Inputs) -> Result:
    only_keys(inputs, _BUILD, ("metric",))
    index = _built(inputs)
    n, d = len(index.vectors), len(index.vectors[0])
    counts: Counts = Counter()
    for step, unit in (
        ("build.search", "distance_evaluations"),
        ("build.search", "node_visits"),
        ("build.shrink", "distance_evaluations"),
    ):
        counts[step, unit, None] = index.counts[step, unit, None]
    counts["space.vectors", "bytes", None] = BYTES_PER_VALUE * n * d
    counts["space.links", "entries", "id"] = sum(
        len(links) for layer in index.layers for links in layer.values()
    )
    counts["space.levels", "entries", "level"] = n
    outputs = {
        "levels": index.levels,
        "entry_point": index.entry_point,
        "layers": [
            {str(node): sorted(layer[node]) for node in sorted(layer)} for layer in index.layers
        ],
    }
    return Result(outputs, index.states, sorted_counts(counts))


def hnsw_search_trace(inputs: Inputs) -> Result:
    only_keys(inputs, (*_BUILD, "query", "k", "ef"), ("metric",))
    index = _built(inputs)
    q = vector(inputs["query"], "query", len(index.vectors[0]))
    k, ef = integer(inputs, "k", 1), integer(inputs, "ef", 1)
    index.counts, index.states = Counter(), []  # the build is not counted
    first = index.near(q, index.entry_point, "query.search")
    index.states.append({"entry_point": first[1], "distance": first[0]})
    nearest = [first]
    for layer in range(len(index.layers) - 1, 0, -1):
        nearest = index.search_layer(q, nearest, 1, layer, "query.search")
    nearest = index.search_layer(q, nearest, max(ef, k), 0, "query.search")
    return Result({"top": _placed(nearest[:k])}, index.states, sorted_counts(index.counts))


# ------------------------------------------------------------------ IVF and PQ (6.2.4)


def _nearest(distances: Sequence[float], count: Callable[[], None]) -> int:
    """Scanned by id; a later one wins only if strictly nearer."""
    best = 0
    for i in range(1, len(distances)):
        count()
        if distances[i] < distances[best]:
            best = i
    return best


def ivf_assign(inputs: Inputs) -> Result:
    only_keys(inputs, ("vectors", "centroids"), ("metric",))
    rows = vectors(inputs["vectors"], "vectors")
    d = len(rows[0])
    centroids = vectors(inputs["centroids"], "centroids", d)
    distance = _distance(choice(inputs, "metric", ("l2", "dot"), "l2"))
    counts: Counts = Counter()
    counts["build.assign", "scalar_comparisons", None] = 0

    def compared() -> None:
        counts["build.assign", "scalar_comparisons", None] += 1

    assignment: list[int] = []
    lists: list[list[int]] = [[] for _ in centroids]
    states: list[State] = []
    for i, row in enumerate(rows):
        distances = [distance(row, c) for c in centroids]
        counts["build.assign", "distance_evaluations", None] += len(distances)
        counts["build.assign", "multiply_adds", None] += len(distances) * d
        nearest = _nearest(distances, compared)
        assignment.append(nearest)
        lists[nearest].append(i)
        states.append({"id": i, "distances": distances, "centroid": nearest})
    counts["space.centroids", "bytes", None] = BYTES_PER_VALUE * len(centroids) * d
    counts["space.lists", "entries", "id"] = sum(len(ids) for ids in lists)
    return Result({"assignment": assignment, "lists": lists}, states, sorted_counts(counts))


def pq_encode(inputs: Inputs) -> Result:
    only_keys(inputs, ("vectors", "codebooks"))
    rows = vectors(inputs["vectors"], "vectors")
    n, d = len(rows), len(rows[0])
    listed: Any = inputs["codebooks"]
    if not isinstance(listed, list) or not listed or d % len(listed):
        raise Refused("codebooks: their number does not divide d")
    m, width = len(listed), d // len(listed)
    books = [vectors(book, "codebooks", width) for book in listed]
    size = len(books[0])
    if size < 2 or any(len(book) != size for book in books):
        raise Refused("codebooks: not of one size, at least 2")
    counts: Counts = Counter()

    def compared() -> None:
        counts["build.encode", "scalar_comparisons", None] += 1

    codes: list[list[int]] = []
    reconstructions: list[Vector] = []
    errors: Vector = []
    for row in rows:
        chosen: list[int] = []
        rebuilt: Vector = []
        for j, book in enumerate(books):
            part = row[j * width : (j + 1) * width]
            counts["build.encode", "distance_evaluations", None] += size
            counts["build.encode", "multiply_adds", None] += size * width
            code = _nearest([fsq(part, word) for word in book], compared)
            chosen.append(code)
            rebuilt += book[code]
        codes.append(chosen)
        reconstructions.append(rebuilt)
        errors.append(fsq(row, rebuilt))
    bits = (size - 1).bit_length()  # ceil(log2 K)
    counts["space.codes", "bytes", None] = n * ((m * bits + 7) // 8)
    counts["space.codebooks", "bytes", None] = BYTES_PER_VALUE * size * d
    outputs = {
        "codes": codes,
        "reconstructions": reconstructions,
        "squared_errors": errors,
        "mean_squared_error": fsum(errors) / n,
    }
    states: list[State] = [
        {"id": i, "codes": c, "squared_error": e}
        for i, (c, e) in enumerate(zip(codes, errors, strict=True))
    ]
    return Result(outputs, states, sorted_counts(counts))


SEARCH: dict[str, Function] = {
    "topk_brute": topk_brute,
    "hnsw_build_trace": hnsw_build_trace,
    "hnsw_search_trace": hnsw_search_trace,
    "ivf_assign": ivf_assign,
    "pq_encode": pq_encode,
}
