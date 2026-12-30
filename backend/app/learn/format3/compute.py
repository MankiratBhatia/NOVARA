"""The compute catalogue `compute_v2` (`contract_v2` sections 6.1 to 6.3).

`compute_v1` with the refusals and the `rrf` sums of DR-25, plus the functions of 6.2, the
counters of 6.2 and the trace states of 6.3. `run` does all three at once, so a trace can never
disagree with its record.

- Inputs are read as 64-bit floats; every sum of floats is `math.fsum`, except a BM25 score, which
  is added from left to right (6.2.1, DR-25). Decisions use unrounded values;
  `round_outputs` rounds what is shown.
- Anything that cannot be computed raises `ComputeError` (`record_invalid`): a missing or unknown
  key, a wrong shape, a value out of range, a result that is not finite.
- Nothing here is random: `hnsw_build_trace` draws from sha256 of its seed text.
- The keys of the HNSW `layers` are node ids written as text, because JSON has no other keys.

Dependency rule: standard library and `app.learn.compute` only.
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, get_args

from app.learn import compute as v1
from app.learn.compute import ComputeError, dot, softmax

COMPUTE_VERSION: Final = "compute_v2"
MAX_SPANS: Final = 10_000  # far above any lesson; keeps a typing error from filling the memory
MAX_TRACE: Final = 1_000_000  # numbers and texts in the states of one record, for the same reason

Vector = list[float]
Entry = tuple[float, int]  # (score or distance, id)
State = dict[str, Any]


def _size(value: Any) -> int:
    if isinstance(value, Mapping):
        return sum(map(_size, value.values()))
    return sum(map(_size, value)) if isinstance(value, list | tuple) else 1


class _States(list[State]):
    """The states of a trace as they are made; past `MAX_TRACE` it is refused at once."""

    def __init__(self) -> None:
        super().__init__()
        self._held = 0

    def append(self, state: State) -> None:
        self._held += _size(state)
        if self._held > MAX_TRACE:
            raise ComputeError(f"a trace of more than {MAX_TRACE} values")
        super().append(state)


@dataclass(frozen=True)
class Count:
    """One counter of a record (6.1)."""

    step: str
    unit: str
    value: int
    shape: str | None = None  # the fields of an entry, for `entries` only


@dataclass(frozen=True)
class Run:
    """What one record computes, unrounded. `states` is None when 6.3 defines no trace."""

    outputs: Any
    counters: tuple[Count, ...] = ()
    states: tuple[State, ...] | None = None


# ------------------------------------------------------------------------------ inputs
class _Inputs:
    """A record's inputs, read with checks; `done` refuses keys nobody asked for."""

    def __init__(self, inputs: Mapping[str, Any]) -> None:
        self._inputs = inputs
        self._read: set[str] = set()

    def _get(self, key: str, default: Any = None) -> Any:
        self._read.add(key)
        value = self._inputs.get(key, default)
        if value is None:
            raise ComputeError(f"{key} is missing")
        return value

    def done(self) -> None:
        extra = sorted(str(k) for k in set(self._inputs) - self._read)
        if extra:
            raise ComputeError(f"unknown inputs {extra}")

    def has(self, key: str) -> bool:
        self._read.add(key)
        return key in self._inputs

    def integer(self, key: str, smallest: int, default: int | None = None) -> int:
        return _integer(self._get(key, default), key, smallest)

    def number(self, key: str, default: float | None = None) -> float:
        return _number(self._get(key, default), key)

    def text(self, key: str, default: str | None = None) -> str:
        value = self._get(key, default)
        if not isinstance(value, str):
            raise ComputeError(f"{key} must be text")
        return value

    def choice(self, key: str, allowed: Sequence[str], default: str | None = None) -> str:
        value = self.text(key, default)
        if value not in allowed:
            raise ComputeError(f"{key} must be one of {list(allowed)}")
        return value

    def items(self, key: str, *, empty: bool = False) -> list[Any]:
        return _items(self._get(key), key, empty=empty)

    def vector(self, key: str) -> Vector:
        return _vector(self._get(key), key)

    def vectors(self, key: str) -> list[Vector]:
        return _vectors(self._get(key), key)

    def words(self, key: str) -> list[str]:
        return _words(self._get(key), key)


def _integer(value: Any, key: str, smallest: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < smallest:
        raise ComputeError(f"{key} must be an integer >= {smallest}")
    return int(value)


def _number(value: Any, key: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ComputeError(f"{key} must be a number")
    return float(value)


def _items(value: Any, key: str, *, empty: bool = False) -> list[Any]:
    if not isinstance(value, list) or not (value or empty):
        raise ComputeError(f"{key} must be a {'' if empty else 'non-empty '}list")
    return value


def _vector(value: Any, key: str) -> Vector:
    return [_number(v, key) for v in _items(value, key)]


def _vectors(value: Any, key: str) -> list[Vector]:
    found = [_vector(v, key) for v in _items(value, key)]
    _same_length(key, *found)
    return found


def _words(value: Any, key: str) -> list[str]:
    if any(not isinstance(v, str) for v in _items(value, key, empty=True)):
        raise ComputeError(f"{key} must be a list of tokens")
    return list(value)


def _same_length(key: str, *vectors: Vector) -> None:
    if len({len(v) for v in vectors}) > 1:
        raise ComputeError(f"{key}: vectors of unequal length")


def _finite(value: Any) -> bool:
    """Whether every number is one a float can hold: they are compared, and drawn, as floats."""
    if isinstance(value, int | float):
        try:
            return math.isfinite(value)
        except OverflowError:
            return False
    if isinstance(value, Mapping):
        return all(_finite(v) for v in value.values())
    if isinstance(value, list | tuple):
        return all(_finite(v) for v in value)
    return True


# ---------------------------------------------------------------------------- arithmetic
def sq(a: Sequence[float], b: Sequence[float]) -> float:
    """The squared Euclidean distance (6.1)."""
    if len(a) != len(b):
        raise ComputeError("vectors of unequal length")
    return math.fsum((x - y) * (x - y) for x, y in zip(a, b, strict=True))


def _distance(metric: str) -> Callable[[Sequence[float], Sequence[float]], float]:
    # `0.0 -` and not a minus sign: a zero product is the distance 0, never -0.
    return sq if metric == "l2" else lambda a, b: 0.0 - dot(a, b)


def _product_cost(d: int) -> tuple[Count, ...]:
    return (Count("query.score", "multiply_adds", d),)


# ------------------------------------------------------- traces of compute_v1's functions
def _dot(i: _Inputs) -> Run:
    a, b = i.vector("a"), i.vector("b")
    return Run(dot(a, b), _product_cost(len(a)))


def _cosine(i: _Inputs) -> Run:
    a, b = i.vector("a"), i.vector("b")
    value = v1.cosine(a, b)
    return Run(
        value,
        states=(
            {"products": [x * y for x, y in zip(a, b, strict=True)]},
            {"dot": dot(a, b)},
            {"norm_a": v1.norm(a), "norm_b": v1.norm(b)},
            {"cosine": value},
        ),
    )


def _softmax_states(x: Vector) -> tuple[State, ...]:
    top = max(x)
    exponentials = [math.exp(v - top) for v in x]
    return (
        {"exponentials": exponentials},
        {"total": math.fsum(exponentials)},
        {"probabilities": softmax(x)},
    )


def _softmax(i: _Inputs) -> Run:
    x = i.vector("x")
    return Run(softmax(x), states=_softmax_states(x))


def _attention_weights(i: _Inputs) -> Run:
    q, keys = i.vector("q"), i.vectors("K")
    weights = v1.attention_weights(q, keys)
    scores = [dot(q, key) / math.sqrt(len(q)) for key in keys]
    return Run(weights, states=({"scores": scores}, {"weights": weights}))


def _rrf(i: _Inputs) -> Run:
    lists = [_ranking(ranking, "lists") for ranking in i.items("lists")]
    k = i.number("k", v1.RRF_K)
    shares: dict[str, list[float]] = {}
    for ranking in lists:
        for rank, item in enumerate(ranking, start=1):
            shares.setdefault(item, []).append(1.0 / (k + rank))
    # Not `v1.rrf`: added one by one, equal scores can differ in the last bit and lose their tie.
    scores = {item: math.fsum(values) for item, values in shares.items()}
    ordered = sorted(scores.items(), key=lambda entry: (-entry[1], entry[0]))
    totals = [{"id": item, "score": score} for item, score in ordered]
    states: list[State] = [
        {
            "list": at,
            "added": [
                {"id": item, "rank": rank, "value": 1.0 / (k + rank)}
                for rank, item in enumerate(ranking, start=1)
            ],
        }
        for at, ranking in enumerate(lists)
    ]
    return Run(totals, states=(*states, {"totals": totals}))


def _ranking(value: Any, key: str) -> list[str]:
    """Ids as texts, an integer as its decimal text; none may occur twice (DR-25)."""
    found = _ids(value, key)
    if len(set(found)) != len(found):
        raise ComputeError(f"{key} must not hold an id twice")
    return found


def _ids(value: Any, key: str) -> list[str]:
    found = _items(value, key, empty=True)
    if any(isinstance(v, bool) or not isinstance(v, str | int) for v in found):
        raise ComputeError(f"{key} must hold ids")
    return [str(v) for v in found]


def _check_v1_inputs(function: str, inputs: Mapping[str, Any]) -> None:
    """What `compute_v1` accepts and format 3 refuses (DR-25)."""
    if function == "bm25":
        _items(inputs.get("documents"), "documents")
    elif function in _RANKING_METRICS:
        _ranking(inputs.get("ranking"), "ranking")
        _ids(inputs.get("relevant"), "relevant")


# -------------------------------------------------------------------- closed forms (6.2.1)
def _mean_pool(i: _Inputs) -> Run:
    tokens = i.vectors("tokens")
    mask = [1] * len(tokens)
    if i.has("mask"):
        mask = [_integer(m, "mask", 0) for m in i.items("mask")]
    if len(mask) != len(tokens) or max(mask) != 1:
        raise ComputeError("mask must hold a 0 or 1 per token, and one 1 at least")
    chosen = [t for t, m in zip(tokens, mask, strict=True) if m]
    kept = len(chosen)
    sums = [math.fsum(column) for column in zip(*chosen, strict=True)]
    pooled = [s / kept for s in sums]
    return Run(
        {"pooled": pooled, "kept": kept},
        states=({"kept": kept}, {"sums": sums}, {"pooled": pooled}),
    )


def _l2_normalize(i: _Inputs) -> Run:
    a = i.vector("a")
    norm = v1.norm(a)
    if norm == 0.0:
        raise ComputeError("a zero vector has no direction")
    unit = [x / norm for x in a]
    return Run(
        {"norm": norm, "unit": unit},
        states=({"squares": [x * x for x in a]}, {"norm": norm}, {"unit": unit}),
    )


def _l2_distance(i: _Inputs) -> Run:
    a, b = i.vector("a"), i.vector("b")
    squared = sq(a, b)
    return Run({"squared": squared, "distance": math.sqrt(squared)}, _product_cost(len(a)))


def _info_nce(i: _Inputs) -> Run:
    scores, tau = i.vectors("scores"), i.number("tau")
    rows, columns = len(scores), len(scores[0])
    if tau <= 0:
        raise ComputeError("tau must be positive")
    positives = list(range(rows))
    if i.has("positives"):
        positives = [_integer(p, "positives", 0) for p in i.items("positives")]
    if len(positives) != rows or max(positives) >= columns:
        raise ComputeError("positives must name one column per row")
    logits = [[s / tau for s in row] for row in scores]
    probabilities = [softmax(row) for row in logits]
    # `0.0 -`: a loss of zero is 0, never -0.
    losses = [0.0 - math.log(p[at]) for p, at in zip(probabilities, positives, strict=True)]
    loss = math.fsum(losses) / rows
    gradient = [
        [(p - (1.0 if column == at else 0.0)) / (tau * rows) for column, p in enumerate(row)]
        for row, at in zip(probabilities, positives, strict=True)
    ]
    steps = {
        "logits": logits,
        "probabilities": probabilities,
        "row_losses": losses,
        "loss": loss,
        "gradient": gradient,
    }
    return Run(steps, states=tuple({name: value} for name, value in steps.items()))


def _bm25_terms(i: _Inputs) -> Run:
    query = i.words("query")
    documents = [_words(d, "documents") for d in i.items("documents")]
    k1, b = i.number("k1", v1.BM25_K1), i.number("b", v1.BM25_B)
    n_docs = len(documents)
    counts = [Counter(d) for d in documents]
    avgdl = sum(len(d) for d in documents) / n_docs
    terms: list[State] = []
    for term in dict.fromkeys(query):
        df = sum(1 for c in counts if term in c)
        terms.append(
            {"term": term, "df": df, "idf": math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))}
        )
    shown: list[State] = []
    for document, tf in zip(documents, counts, strict=True):
        contributions: list[State] = []
        score = 0.0
        for entry in terms:
            f, value = tf.get(entry["term"], 0), 0.0
            if f:  # the summand of `bm25`, operation by operation
                scale = f + k1 * (1.0 - b + b * len(document) / avgdl)
                value = entry["idf"] * f * (k1 + 1.0) / scale
            contributions.append({"term": entry["term"], "tf": f, "value": value})
            score += value
        shown.append({"length": len(document), "contributions": contributions, "score": score})
    states: list[State] = [
        {"document": at, "contributions": d["contributions"], "score": d["score"]}
        for at, d in enumerate(shown)
    ]
    return Run(
        {"avgdl": avgdl, "terms": terms, "documents": shown},
        states=({"avgdl": avgdl}, *terms, *states),
    )


def _memory_bytes(i: _Inputs) -> Run:
    return Run({"bytes": i.integer("n", 1) * i.integer("d", 1) * i.integer("bytes_per_value", 1)})


def _attention_cost(i: _Inputs) -> Run:
    n, d, heads = i.integer("n", 1), i.integer("d", 1), i.integer("heads", 1, 1)
    if d % heads:
        raise ComputeError("heads must divide d")
    entries = heads * n * n
    return Run(
        {
            "score_entries": entries,
            "score_bytes": entries * i.integer("bytes_per_value", 1),
            "score_multiply_adds": n * n * d,
            "combine_multiply_adds": n * n * d,
        }
    )


# ----------------------------------------------------------------------- top k (6.2.2)
class _Comparer:
    """Compares (score, id) entries and counts scalar comparisons: one, or two on equal scores."""

    def __init__(self) -> None:
        self.count = 0

    def before(self, a: Entry, b: Entry) -> bool:
        """Whether `a` comes first: the higher score, then the smaller id."""
        if a[0] != b[0]:
            self.count += 1
            return a[0] > b[0]
        self.count += 2
        return a[1] < b[1]


def _merge(left: list[Entry], right: list[Entry], compare: _Comparer) -> list[Entry]:
    merged: list[Entry] = []
    i = j = 0
    while i < len(left) and j < len(right):
        if compare.before(right[j], left[i]):
            merged.append(right[j])
            j += 1
        else:
            merged.append(left[i])
            i += 1
    return merged + left[i:] + right[j:]


def _merge_sort(entries: list[Entry], compare: _Comparer) -> tuple[list[Entry], list[State]]:
    """Bottom-up merge sort; also each pass as `{width, entries}`."""
    passes: list[State] = []
    width = 1
    while width < len(entries):
        merged: list[Entry] = []
        for start in range(0, len(entries), 2 * width):
            middle = start + width
            merged += _merge(entries[start:middle], entries[middle : middle + width], compare)
        entries = merged
        passes.append({"width": width, "entries": _scored(entries)})
        width *= 2
    return entries, passes


def _scored(entries: Sequence[Entry]) -> list[State]:
    return [{"id": i, "score": score} for score, i in entries]


def _sift_up(heap: list[Entry], compare: _Comparer) -> None:
    at = len(heap) - 1
    while at and compare.before(heap[(at - 1) // 2], heap[at]):  # worse than its parent
        parent = (at - 1) // 2
        heap[at], heap[parent] = heap[parent], heap[at]
        at = parent


def _sift_down(heap: list[Entry], compare: _Comparer) -> None:
    at = 0
    while (child := 2 * at + 1) < len(heap):
        if child + 1 < len(heap) and compare.before(heap[child], heap[child + 1]):
            child += 1
        if not compare.before(heap[at], heap[child]):
            return
        heap[at], heap[child] = heap[child], heap[at]
        at = child


def _topk_brute(i: _Inputs) -> Run:
    query, vectors = i.vector("query"), i.vectors("vectors")
    n, d, k = len(vectors), len(query), i.integer("k", 1)
    variant = i.choice("variant", ("full_sort", "heap"))
    metric = i.choice("metric", ("dot", "l2"), "dot")
    if k > n:
        raise ComputeError("k is larger than the number of vectors")
    _same_length("vectors", query, vectors[0])
    scores = [dot(query, v) if metric == "dot" else 0.0 - sq(query, v) for v in vectors]
    shape = "id,score"
    counters = [
        Count("query.score", "multiply_adds", n * d),
        Count("query.score", "distance_evaluations", n),
        Count("query.result", "entries", k, shape),
        Count("space.vectors", "bytes", 4 * n * d),
        Count("space.ids", "entries", n, "id"),
    ]
    states: list[State]
    select = _Comparer()
    if variant == "full_sort":
        ordered, passes = _merge_sort([(s, at) for at, s in enumerate(scores)], select)
        top = _scored(ordered[:k])
        states = [{"scores": scores}, *passes]
        for step in ("query.score_buffer", "query.sorted_copy", "query.sort_auxiliary"):
            counters.append(Count(step, "entries", n, shape))
    else:
        heap: list[Entry] = []
        states = _States()
        for at, score in enumerate(scores):
            action = "skip"
            if len(heap) < k:
                action = "push"
                heap.append((score, at))
                _sift_up(heap, select)
            elif select.before((score, at), heap[0]):
                action = "replace"
                heap[0] = (score, at)
                _sift_down(heap, select)
            states.append({"id": at, "score": score, "action": action, "heap": _scored(heap)})
        order = _Comparer()
        top = _scored(_merge_sort(heap, order)[0])
        counters.append(Count("query.order_result", "scalar_comparisons", order.count))
        for step in ("query.order_copy", "query.order_auxiliary", "query.heap"):
            counters.append(Count(step, "entries", k, shape))
    counters.append(Count("query.select", "scalar_comparisons", select.count))
    return Run({"scores": scores, "top": top}, tuple(counters), (*states, {"top": top}))


# ------------------------------------------------------------------------- HNSW (6.2.3)
def uniform(seed: str, index: int) -> float:
    """The draw `u(seed, index)` in [0, 1) of 6.1, the same in every language."""
    digest = hashlib.sha256(f"{seed}:{index}".encode()).digest()
    return float((int.from_bytes(digest[:8], "big") >> 11) / 2**53)


@dataclass
class _Search:
    """What searching counts, over every layer it touches."""

    evaluations: int = 0
    visits: int = 0
    visited: int = 0  # peaks of one layer
    candidates: int = 0
    results: int = 0
    states: list[State] = field(default_factory=_States)

    def sizes(self, candidates: list[Entry], results: list[Entry]) -> None:
        self.candidates = max(self.candidates, len(candidates))
        self.results = max(self.results, len(results))


def _near(entries: Sequence[Entry]) -> list[State]:
    return [{"id": i, "distance": distance} for distance, i in entries]


class _Graph:
    """A small HNSW index, built as 6.2.3 declares. Entries are (distance, id), so tuples
    compare as the contract orders them."""

    def __init__(self, i: _Inputs) -> None:
        self.vectors = i.vectors("vectors")
        self.m = i.integer("M", 2)
        self.ef_construction = i.integer("ef_construction", 1)
        self.seed = i.text("seed")
        self.distance = _distance(i.choice("metric", ("l2", "dot"), "l2"))
        self.layers: list[dict[int, list[int]]] = []
        self.levels: list[int] = []
        self.entry = 0
        self.search = _Search()  # of the build
        self.shrink_evaluations = 0
        self.states: list[State] = _States()
        for node in range(len(self.vectors)):
            self._insert(node)

    def _to(self, query: Vector, node: int, search: _Search) -> Entry:
        search.evaluations += 1
        return (self.distance(query, self.vectors[node]), node)

    def _search_layer(
        self, query: Vector, entries: list[Entry], ef: int, layer: int, search: _Search
    ) -> list[Entry]:
        visited = {node for _, node in entries}
        candidates, results = sorted(entries), sorted(entries)
        search.sizes(candidates, results)
        while candidates:
            nearest = candidates.pop(0)
            if nearest > results[-1]:
                break
            search.visits += 1
            evaluated: list[Entry] = []
            for node in self.layers[layer][nearest[1]]:
                if node in visited:
                    continue
                visited.add(node)
                entry = self._to(query, node, search)
                evaluated.append(entry)
                if len(results) < ef or entry < results[-1]:
                    candidates = sorted([*candidates, entry])
                    results = sorted([*results, entry])[:ef]
                search.sizes(candidates, results)
            search.states.append(
                {
                    "layer": layer,
                    "node": nearest[1],
                    "evaluated": _near(evaluated),
                    "candidates": _near(candidates),
                    "results": _near(results),
                }
            )
        search.visited = max(search.visited, len(visited))
        return results

    def _insert(self, node: int) -> None:
        level = math.floor(-math.log(1.0 - uniform(self.seed, node)) * (1.0 / math.log(self.m)))
        top = len(self.layers) - 1
        links: list[State] = []
        shrunk: list[State] = []
        if node:
            vector = self.vectors[node]
            results = [self._to(vector, self.entry, self.search)]
            for layer in range(top, level, -1):
                results = self._search_layer(vector, results, 1, layer, self.search)
            for layer in range(min(top, level), -1, -1):
                results = self._search_layer(
                    vector, results, self.ef_construction, layer, self.search
                )
                chosen = [other for _, other in results[: self.m]]
                self.layers[layer][node] = sorted(chosen)
                links.append({"layer": layer, "to": sorted(chosen)})
                limit = self.m if layer else 2 * self.m
                for other in chosen:
                    linked = sorted([*self.layers[layer][other], node])
                    if len(linked) > limit:
                        linked = self._nearest_links(other, linked, limit)
                        shrunk.append({"layer": layer, "node": other, "kept": linked})
                    self.layers[layer][other] = linked
        for _ in range(top, level):
            self.layers.append({node: []})
        if level > top:
            self.entry = node
        self.levels.append(level)
        self.states.append(
            {
                "id": node,
                "level": level,
                "links": links,
                "shrunk": shrunk,
                "entry_point": self.entry,
            }
        )

    def _nearest_links(self, node: int, linked: list[int], limit: int) -> list[int]:
        self.shrink_evaluations += len(linked)
        near = sorted((self.distance(self.vectors[node], self.vectors[o]), o) for o in linked)
        return sorted(other for _, other in near[:limit])


def _hnsw_build_trace(i: _Inputs) -> Run:
    graph = _Graph(i)
    n, d = len(graph.vectors), len(graph.vectors[0])
    links = sum(len(linked) for layer in graph.layers for linked in layer.values())
    return Run(
        {
            "levels": graph.levels,
            "entry_point": graph.entry,
            "layers": [
                {str(node): linked for node, linked in sorted(layer.items())}
                for layer in graph.layers
            ],
        },
        (
            Count("build.search", "distance_evaluations", graph.search.evaluations),
            Count("build.search", "node_visits", graph.search.visits),
            Count("build.shrink", "distance_evaluations", graph.shrink_evaluations),
            Count("space.vectors", "bytes", 4 * n * d),
            Count("space.links", "entries", links, "id"),
            Count("space.levels", "entries", n, "level"),
        ),
        tuple(graph.states),
    )


def _hnsw_search_trace(i: _Inputs) -> Run:
    graph = _Graph(i)
    query, k, ef = i.vector("query"), i.integer("k", 1), i.integer("ef", 1)
    _same_length("query", query, graph.vectors[0])
    search = _Search()
    results = [graph._to(query, graph.entry, search)]
    search.states.append({"entry_point": graph.entry, "distance": results[0][0]})
    for layer in range(len(graph.layers) - 1, 0, -1):
        results = graph._search_layer(query, results, 1, layer, search)
    results = graph._search_layer(query, results, max(ef, k), 0, search)
    return Run(
        {"top": _near(results[:k])},
        (
            Count("query.search", "distance_evaluations", search.evaluations),
            Count("query.search", "node_visits", search.visits),
            Count("query.visited", "entries", search.visited, "id"),
            Count("query.candidates", "entries", search.candidates, "distance,id"),
            Count("query.results", "entries", search.results, "distance,id"),
        ),
        tuple(search.states),
    )


# -------------------------------------------------------------- IVF and PQ encoding (6.2.4)
def _ivf_assign(i: _Inputs) -> Run:
    vectors, centroids = i.vectors("vectors"), i.vectors("centroids")
    distance = _distance(i.choice("metric", ("l2", "dot"), "l2"))
    n, c, d = len(vectors), len(centroids), len(vectors[0])
    _same_length("centroids", vectors[0], centroids[0])
    states: list[State] = _States()
    lists: list[list[int]] = [[] for _ in centroids]
    for at, vector in enumerate(vectors):
        distances = [distance(vector, centroid) for centroid in centroids]
        nearest = distances.index(min(distances))  # the first of equal distances
        lists[nearest].append(at)
        states.append({"id": at, "distances": distances, "centroid": nearest})
    return Run(
        {"assignment": [s["centroid"] for s in states], "lists": lists},
        (
            Count("build.assign", "distance_evaluations", n * c),
            Count("build.assign", "multiply_adds", n * c * d),
            Count("build.assign", "scalar_comparisons", n * (c - 1)),
            Count("space.centroids", "bytes", 4 * c * d),
            Count("space.lists", "entries", n, "id"),
        ),
        tuple(states),
    )


def _pq_encode(i: _Inputs) -> Run:
    vectors = i.vectors("vectors")
    books = [_vectors(book, "codebooks") for book in i.items("codebooks")]
    n, d, m, size = len(vectors), len(vectors[0]), len(books), len(books[0])
    if d % m or size < 2 or any(len(b) != size or len(b[0]) != d // m for b in books):
        raise ComputeError("codebooks must be m books of K >= 2 vectors of length d/m")
    states: list[State] = _States()
    reconstructions: list[Vector] = []
    for at, vector in enumerate(vectors):
        codes: list[int] = []
        rebuilt: Vector = []
        for part, book in enumerate(books):
            piece = vector[part * (d // m) : (part + 1) * (d // m)]
            distances = [sq(piece, word) for word in book]
            codes.append(distances.index(min(distances)))
            rebuilt += book[codes[-1]]
        reconstructions.append(rebuilt)
        states.append({"id": at, "codes": codes, "squared_error": sq(vector, rebuilt)})
    errors = [s["squared_error"] for s in states]
    code_bytes = -(-m * (size - 1).bit_length() // 8)  # ceil(m * ceil(log2 K) / 8)
    return Run(
        {
            "codes": [s["codes"] for s in states],
            "reconstructions": reconstructions,
            "squared_errors": errors,
            "mean_squared_error": math.fsum(errors) / n,
        },
        (
            Count("build.encode", "distance_evaluations", n * m * size),
            Count("build.encode", "multiply_adds", n * size * d),
            Count("build.encode", "scalar_comparisons", n * m * (size - 1)),
            Count("space.codes", "bytes", n * code_bytes),
            Count("space.codebooks", "bytes", 4 * size * d),
        ),
        tuple(states),
    )


# --------------------------------------------------------------- byte-pair encoding (6.2.5)
def _marker(i: _Inputs, words: Sequence[str]) -> str:
    marker = i.text("end_marker", "_")
    if len(marker) != 1 or any(marker in word for word in words):
        raise ComputeError("end_marker must be one character that no word holds")
    return marker


def _merge_pair(symbols: list[str], pair: tuple[str, str]) -> list[str]:
    """Replace `pair` from left to right, without overlap."""
    merged: list[str] = []
    at = 0
    while at < len(symbols):
        if tuple(symbols[at : at + 2]) == pair:
            merged.append(pair[0] + pair[1])
            at += 2
        else:
            merged.append(symbols[at])
            at += 1
    return merged


def _bpe_train_trace(i: _Inputs) -> Run:
    counts: dict[str, int] = {}
    for item in i.items("words"):
        if not isinstance(item, list) or len(item) != 2 or not isinstance(item[0], str):
            raise ComputeError("words must hold [word, count] pairs")
        if not item[0] or item[0] in counts:
            raise ComputeError("words must be distinct and not empty")
        counts[item[0]] = _integer(item[1], "words", 1)
    limit, marker = i.integer("merges", 1), _marker(i, list(counts))
    words = [([*word, marker], count) for word, count in counts.items()]

    def shown() -> list[State]:
        return [{"symbols": symbols, "count": count} for symbols, count in words]

    merges: list[State] = []
    states: list[State] = _States()
    for _ in range(limit):
        pairs: Counter[tuple[str, str]] = Counter()
        for symbols, count in words:
            for pair in zip(symbols, symbols[1:], strict=False):
                pairs[pair] += count
        if not pairs:
            break
        ranked = sorted(pairs.items(), key=lambda item: (-item[1], item[0]))
        best, count = ranked[0]
        words = [(_merge_pair(symbols, best), c) for symbols, c in words]
        merges.append({"pair": list(best), "count": count})
        states.append(
            {
                "pair_counts": [{"pair": list(p), "count": c} for p, c in ranked],
                "pair": list(best),
                "count": count,
                "words": shown(),
            }
        )
    return Run({"merges": merges, "words": shown()}, states=tuple(states))


def _bpe_encode(i: _Inputs) -> Run:
    word = i.text("word")
    if not word:
        raise ComputeError("word is empty")
    symbols = [*word, _marker(i, [word])]
    states: list[State] = _States()
    states.append({"symbols": symbols})
    for item in i.items("merges", empty=True):
        pair = _words(item, "merges")
        if len(pair) != 2 or not all(pair):
            raise ComputeError("merges must hold pairs of symbols")
        merged = _merge_pair(symbols, (pair[0], pair[1]))
        if merged != symbols:
            symbols = merged
            states.append({"pair": pair, "symbols": symbols})
    return Run({"tokens": symbols}, states=tuple(states))


# ------------------------------------------------------------------------------ dispatch
_ADDED: Final[Mapping[str, Callable[[_Inputs], Run]]] = {
    "mean_pool": _mean_pool,
    "l2_normalize": _l2_normalize,
    "l2_distance": _l2_distance,
    "info_nce": _info_nce,
    "bm25_terms": _bm25_terms,
    "memory_bytes": _memory_bytes,
    "attention_cost": _attention_cost,
    "topk_brute": _topk_brute,
    "hnsw_build_trace": _hnsw_build_trace,
    "hnsw_search_trace": _hnsw_search_trace,
    "ivf_assign": _ivf_assign,
    "pq_encode": _pq_encode,
    "bpe_train_trace": _bpe_train_trace,
    "bpe_encode": _bpe_encode,
}
# Functions of `compute_v1` that gain counters or a trace; the outputs stay `compute_v1`'s, but
# for `rrf` (DR-25).
_EXTENDED: Final[Mapping[str, Callable[[_Inputs], Run]]] = {
    "dot": _dot,
    "cosine": _cosine,
    "softmax": _softmax,
    "attention_weights": _attention_weights,
    "rrf": _rrf,
}
_RANKING_METRICS: Final = frozenset(
    {"recall_at_k", "precision_at_k", "reciprocal_rank", "ndcg_at_k"}
)
FUNCTIONS: Final[frozenset[str]] = frozenset(get_args(v1.ComputeFunction)) | set(_ADDED)
TRACED: Final[frozenset[str]] = (
    frozenset(_ADDED) - {"l2_distance", "memory_bytes", "attention_cost"}
) | (frozenset(_EXTENDED) - {"dot"})


def _check_spans(inputs: Mapping[str, Any]) -> None:
    """`chunk_spans` alone turns a small input into an output of any size."""
    values = [inputs.get(key) for key in ("n", "size", "overlap")]
    integers = [v for v in values if isinstance(v, int)]
    if len(integers) < 3:
        return  # `compute_v1` refuses it
    n, size, overlap = integers
    if size > overlap and n // (size - overlap) > MAX_SPANS:
        raise ComputeError("too many spans")


def run(function: str, inputs: Mapping[str, Any]) -> Run:
    """Compute one record. Raises `ComputeError` when it cannot be computed exactly as asked."""
    if function not in FUNCTIONS:
        raise ComputeError(f"unknown compute function {function!r}")
    if any(not isinstance(key, str) for key in inputs):
        raise ComputeError("input names must be text")
    if not _finite(inputs):
        raise ComputeError("inputs must be finite")
    if function == "chunk_spans":
        _check_spans(inputs)
    _check_v1_inputs(function, inputs)
    own = function in _ADDED or function == "rrf"
    try:
        outputs = None if own else v1.evaluate(function, inputs)
        extended = _ADDED.get(function) or _EXTENDED.get(function)
        if extended is None:
            result = Run(outputs)
        else:
            reader = _Inputs(inputs)
            result = extended(reader)
            reader.done()
            if outputs is not None:
                result = Run(outputs, result.counters, result.states)
    except ComputeError:
        raise
    except (ArithmeticError, ValueError) as exc:  # overflow, log of 0, division by 0
        raise ComputeError(f"{function} has no finite result: {exc}") from exc
    if not _finite(result.outputs) or not _finite(result.states):
        raise ComputeError(f"{function} has no finite result")
    if _size(result.states or ()) > MAX_TRACE:  # the traces that are not made one by one
        raise ComputeError(f"a trace of more than {MAX_TRACE} values")
    counters = sorted(result.counters, key=lambda c: (c.step, c.unit, c.shape or ""))
    return Run(result.outputs, tuple(counters), result.states)


def round_outputs(value: Any, precision: int) -> Any:
    """`compute_v1`'s rounding, for outputs and states, with -0.0 shown as 0.0."""
    rounded = v1.round_outputs(value, precision)

    def plain(item: Any) -> Any:
        if isinstance(item, float):
            return item + 0.0
        if isinstance(item, list | tuple):
            return [plain(v) for v in item]
        if isinstance(item, dict):
            return {k: plain(v) for k, v in item.items()}
        return item

    return plain(rounded)
