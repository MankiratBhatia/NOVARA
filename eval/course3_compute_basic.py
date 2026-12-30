"""`compute_v2`: `compute_v1`'s functions as `contract_v1` section 6 and C8 define them, under
the arithmetic of `contract_v2` 6.1, and the closed forms of 6.2.1.

Every sum of floats is the correctly rounded one, in `compute_v1`'s functions too; the one exception
is a BM25 score, the left-to-right sum of 6.2.1 (DR-25).
"""

from __future__ import annotations

import math
from typing import Any

from eval.course3_records import (
    Function,
    Inputs,
    Refused,
    Result,
    State,
    Vector,
    exponentials,
    fdot,
    fsq,
    fsum,
    integer,
    items,
    number,
    only_keys,
    softmax,
    sorted_counts,
    texts,
    vector,
    vectors,
)

MAX_CHUNK_STEPS = 10_000  # DR-16


def _pair(inputs: Inputs) -> tuple[Vector, Vector]:
    only_keys(inputs, ("a", "b"))
    a = vector(inputs["a"], "a")
    return a, vector(inputs["b"], "b", len(a))


# ------------------------------------------------------------------ vectors


def dot(inputs: Inputs) -> Result:
    a, b = _pair(inputs)
    return Result(
        fdot(a, b), counters=sorted_counts({("query.score", "multiply_adds", None): len(a)})
    )


def norm(inputs: Inputs) -> Result:
    only_keys(inputs, ("a",))
    a = vector(inputs["a"], "a")
    return Result(math.sqrt(fdot(a, a)))


def cosine(inputs: Inputs) -> Result:
    a, b = _pair(inputs)
    together, norm_a, norm_b = fdot(a, b), math.sqrt(fdot(a, a)), math.sqrt(fdot(b, b))
    if norm_a == 0 or norm_b == 0:
        raise Refused("a zero vector")
    out = together / (norm_a * norm_b)
    states: list[State] = [
        {"products": [x * y for x, y in zip(a, b, strict=True)]},
        {"dot": together},
        {"norm_a": norm_a, "norm_b": norm_b},
        {"cosine": out},
    ]
    return Result(out, states)


def l2_normalize(inputs: Inputs) -> Result:
    only_keys(inputs, ("a",))
    a = vector(inputs["a"], "a")
    length = math.sqrt(fdot(a, a))
    if length == 0:
        raise Refused("a zero vector")
    unit = [x / length for x in a]
    states: list[State] = [{"squares": [x * x for x in a]}, {"norm": length}, {"unit": unit}]
    return Result({"norm": length, "unit": unit}, states)


def l2_distance(inputs: Inputs) -> Result:
    a, b = _pair(inputs)
    squared = fsq(a, b)
    return Result(
        {"squared": squared, "distance": math.sqrt(squared)},
        counters=sorted_counts({("query.score", "multiply_adds", None): len(a)}),
    )


def mean_pool(inputs: Inputs) -> Result:
    only_keys(inputs, ("tokens",), ("mask",))
    tokens = vectors(inputs["tokens"], "tokens")
    mask = vector(inputs.get("mask", [1] * len(tokens)), "mask", len(tokens))
    if any(m not in (0, 1) for m in mask):
        raise Refused("mask: not zeros and ones")
    rows = [row for row, m in zip(tokens, mask, strict=True) if m == 1]
    if not rows:
        raise Refused("mask: keeps nothing")
    sums = [fsum(column) for column in zip(*rows, strict=True)]
    pooled = [s / len(rows) for s in sums]
    states: list[State] = [{"kept": len(rows)}, {"sums": sums}, {"pooled": pooled}]
    return Result({"pooled": pooled, "kept": len(rows)}, states)


# ------------------------------------------------------------------ softmax and the loss


def softmax_(inputs: Inputs) -> Result:
    only_keys(inputs, ("x",))
    x = vector(inputs["x"], "x")
    raised, out = exponentials(x), softmax(x)
    states: list[State] = [
        {"exponentials": raised},
        {"total": fsum(raised)},
        {"probabilities": out},
    ]
    return Result(out, states)


def attention_weights(inputs: Inputs) -> Result:
    only_keys(inputs, ("q", "K"))
    q = vector(inputs["q"], "q")
    keys = vectors(inputs["K"], "K", len(q))
    scores = [fdot(q, key) / math.sqrt(len(q)) for key in keys]
    weights = softmax(scores)
    return Result(weights, [{"scores": scores}, {"weights": weights}])


def info_nce(inputs: Inputs) -> Result:
    only_keys(inputs, ("scores", "tau"), ("positives",))
    scores = vectors(inputs["scores"], "scores")
    rows, columns = len(scores), len(scores[0])
    tau = number(inputs["tau"], "tau")
    if tau <= 0:
        raise Refused("tau: not positive")
    positives = inputs.get("positives", list(range(rows)))
    if not isinstance(positives, list) or len(positives) != rows:
        raise Refused("positives: not one per row")
    for p in positives:
        if isinstance(p, bool) or not isinstance(p, int) or not 0 <= p < columns:
            raise Refused("positives: not a column")
    logits = [[s / tau for s in row] for row in scores]
    probabilities = [softmax(row) for row in logits]
    chosen = [row[p] for row, p in zip(probabilities, positives, strict=True)]
    if 0.0 in chosen:
        raise Refused("a loss that is not finite")
    row_losses = [-math.log(p) for p in chosen]
    loss = fsum(row_losses) / rows
    gradient = [
        [(p - (1 if j == positive else 0)) / (tau * rows) for j, p in enumerate(row)]
        for row, positive in zip(probabilities, positives, strict=True)
    ]
    out: dict[str, Any] = {
        "logits": logits,
        "probabilities": probabilities,
        "row_losses": row_losses,
        "loss": loss,
        "gradient": gradient,
    }
    return Result(out, [{key: value} for key, value in out.items()])


# ------------------------------------------------------------------ BM25


def _bm25_parts(inputs: Inputs) -> dict[str, Any]:
    only_keys(inputs, ("query", "documents"), ("k1", "b"))
    terms = list(dict.fromkeys(texts(inputs["query"], "query")))
    documents = [texts(d, "documents") for d in items(inputs["documents"], "documents")]
    k1, b = number(inputs.get("k1", 1.5), "k1"), number(inputs.get("b", 0.75), "b")
    n = len(documents)
    avgdl = sum(len(d) for d in documents) / n
    held = [sum(1 for d in documents if term in d) for term in terms]
    idf = [math.log(1 + (n - df + 0.5) / (df + 0.5)) for df in held]
    rows = []
    for document in documents:
        contributions, score = [], 0.0
        for term, weight in zip(terms, idf, strict=True):
            tf = document.count(term)
            value = 0.0
            if tf:
                below = tf + k1 * (1 - b + b * len(document) / avgdl)
                value = weight * tf * (k1 + 1) / below
            contributions.append({"term": term, "tf": tf, "value": value})
            score += value  # left to right, not fsum (6.2.1)
        rows.append({"length": len(document), "contributions": contributions, "score": score})
    return {
        "avgdl": avgdl,
        "terms": [
            {"term": t, "df": df, "idf": w} for t, df, w in zip(terms, held, idf, strict=True)
        ],
        "documents": rows,
    }


def bm25(inputs: Inputs) -> Result:
    return Result([row["score"] for row in _bm25_parts(inputs)["documents"]])


def bm25_terms(inputs: Inputs) -> Result:
    out = _bm25_parts(inputs)
    states: list[State] = [{"avgdl": out["avgdl"]}, *(dict(t) for t in out["terms"])]
    states += [
        {"document": i, "contributions": row["contributions"], "score": row["score"]}
        for i, row in enumerate(out["documents"])
    ]
    return Result(out, states)


# ------------------------------------------------------------------ rankings


def _ids(value: Any, name: str) -> list[str]:
    """Ids are texts, and an integer is read as its decimal text (DR-25)."""
    if not isinstance(value, list):
        raise Refused(f"{name}: not a list of ids")
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (str, int)):
            raise Refused(f"{name}: an id is a text or an integer")
    return [str(item) for item in value]


def _ranked(value: Any, name: str) -> list[str]:
    ids = _ids(value, name)
    if len(set(ids)) != len(ids):
        raise Refused(f"{name}: an id is ranked twice")
    return ids


def rrf(inputs: Inputs) -> Result:
    only_keys(inputs, ("lists",), ("k",))
    k = number(inputs.get("k", 60), "k")
    added: dict[str, list[float]] = {}
    states: list[State] = []
    for i, ranked in enumerate(items(inputs["lists"], "lists")):
        rows = []
        for rank, item in enumerate(_ranked(ranked, "lists"), start=1):
            value = 1 / (k + rank)
            added.setdefault(item, []).append(value)
            rows.append({"id": item, "rank": rank, "value": value})
        states.append({"list": i, "added": rows})
    scores = {item: fsum(values) for item, values in added.items()}
    totals = [
        {"id": item, "score": scores[item]}
        for item in sorted(scores, key=lambda x: (-scores[x], x))
    ]
    return Result(totals, [*states, {"totals": totals}])


def _ranking(inputs: Inputs, *more: str) -> tuple[list[str], set[str]]:
    only_keys(inputs, ("ranking", "relevant", *more))
    return _ranked(inputs["ranking"], "ranking"), set(_ids(inputs["relevant"], "relevant"))


def recall_at_k(inputs: Inputs) -> Result:
    ranking, relevant = _ranking(inputs, "k")
    k = integer(inputs, "k", 0)
    if not relevant:
        raise Refused("nothing is relevant")
    return Result(len(relevant & set(ranking[:k])) / len(relevant))


def precision_at_k(inputs: Inputs) -> Result:
    ranking, relevant = _ranking(inputs, "k")
    k = integer(inputs, "k", 1)
    return Result(len(relevant & set(ranking[:k])) / k)


def reciprocal_rank(inputs: Inputs) -> Result:
    ranking, relevant = _ranking(inputs)
    ranks = (rank for rank, item in enumerate(ranking, start=1) if item in relevant)
    first = next(ranks, None)
    return Result(1 / first if first else 0.0)


def ndcg_at_k(inputs: Inputs) -> Result:
    ranking, relevant = _ranking(inputs, "k")
    k = integer(inputs, "k", 0)
    gains = [1 / math.log2(i + 1) for i, x in enumerate(ranking[:k], start=1) if x in relevant]
    if not gains:
        return Result(0.0)
    ideal = [1 / math.log2(i + 1) for i in range(1, min(k, len(relevant)) + 1)]
    return Result(fsum(gains) / fsum(ideal))


# ------------------------------------------------------------------ counting


def chunk_spans(inputs: Inputs) -> Result:
    only_keys(inputs, ("n", "size", "overlap"))
    n, size = integer(inputs, "n", 0), integer(inputs, "size", 1)
    step = size - integer(inputs, "overlap", 0, size - 1)
    if n // step > MAX_CHUNK_STEPS:
        raise Refused("more than 10,000 steps")
    spans = [[0, min(size, n)]]
    while spans[-1][1] < n:
        start = spans[-1][0] + step
        spans.append([start, min(start + size, n)])
    return Result({"spans": spans, "count": len(spans)})


def memory_bytes(inputs: Inputs) -> Result:
    names = ("n", "d", "bytes_per_value")
    only_keys(inputs, names)
    return Result({"bytes": math.prod(integer(inputs, name, 1) for name in names)})


def attention_cost(inputs: Inputs) -> Result:
    only_keys(inputs, ("n", "d", "bytes_per_value"), ("heads",))
    n, d = integer(inputs, "n", 1), integer(inputs, "d", 1)
    width = integer(inputs, "bytes_per_value", 1)
    heads = integer({"heads": 1, **inputs}, "heads", 1)
    if d % heads:
        raise Refused("heads: does not divide d")
    entries = heads * n * n
    return Result(
        {
            "score_entries": entries,
            "score_bytes": entries * width,
            "score_multiply_adds": n * n * d,
            "combine_multiply_adds": n * n * d,
        }
    )


BASIC: dict[str, Function] = {
    "dot": dot,
    "norm": norm,
    "cosine": cosine,
    "bm25": bm25,
    "rrf": rrf,
    "recall_at_k": recall_at_k,
    "precision_at_k": precision_at_k,
    "reciprocal_rank": reciprocal_rank,
    "ndcg_at_k": ndcg_at_k,
    "chunk_spans": chunk_spans,
    "softmax": softmax_,
    "attention_weights": attention_weights,
    "mean_pool": mean_pool,
    "l2_normalize": l2_normalize,
    "l2_distance": l2_distance,
    "info_nce": info_nce,
    "bm25_terms": bm25_terms,
    "memory_bytes": memory_bytes,
    "attention_cost": attention_cost,
}
