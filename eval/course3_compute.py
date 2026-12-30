"""The evaluator's own `compute_v2` (`contract_v2` section 6): one entry point over the closed
forms, the search procedures and byte-pair encoding (6.2.5)."""

from __future__ import annotations

from collections import Counter

from eval.course3_compute_basic import BASIC
from eval.course3_compute_search import SEARCH
from eval.course3_records import (
    MAX_STATE_VALUES,
    Function,
    Inputs,
    Refused,
    Result,
    State,
    count_values,
    integer,
    items,
    only_keys,
    text,
    tidy,
)

CATALOGUE = "compute_v2"
Pair = tuple[str, str]

# ------------------------------------------------------------------ byte-pair encoding (6.2.5)


def _marker(inputs: Inputs, words: list[str]) -> str:
    marker = text(inputs.get("end_marker", "_"), "end_marker")
    if len(marker) != 1:
        raise Refused("end_marker: not one character")
    if any(not word or marker in word for word in words):
        raise Refused("a word is empty or holds the end marker")
    return marker


def _merged(symbols: list[str], pair: Pair) -> list[str]:
    """Left to right, without overlap."""
    out: list[str] = []
    at = 0
    while at < len(symbols):
        if tuple(symbols[at : at + 2]) == pair:
            out.append(pair[0] + pair[1])
            at += 2
        else:
            out.append(symbols[at])
            at += 1
    return out


def bpe_train_trace(inputs: Inputs) -> Result:
    only_keys(inputs, ("words", "merges"), ("end_marker",))
    listed = items(inputs["words"], "words")
    if any(not isinstance(entry, list) or len(entry) != 2 for entry in listed):
        raise Refused("words: not a list of [word, count]")
    names = [text(word, "words") for word, _ in listed]
    if len(set(names)) != len(names):
        raise Refused("words: a word is listed twice")
    counts = [integer({"count": count}, "count", 1) for _, count in listed]
    marker = _marker(inputs, names)
    words = [[*name, marker] for name in names]
    merges: list[State] = []
    states: list[State] = []
    for _ in range(integer(inputs, "merges", 1)):
        found: Counter[Pair] = Counter()
        for symbols, count in zip(words, counts, strict=True):
            for pair in zip(symbols, symbols[1:], strict=False):
                found[pair] += count
        if not found:
            break
        ranked = sorted(found.items(), key=lambda item: (-item[1], item[0]))
        best, times = ranked[0]
        words = [_merged(symbols, best) for symbols in words]
        merges.append({"pair": list(best), "count": times})
        states.append(
            {
                "pair_counts": [{"pair": list(pair), "count": c} for pair, c in ranked],
                "pair": list(best),
                "count": times,
                "words": _words(words, counts),
            }
        )
    return Result({"merges": merges, "words": _words(words, counts)}, states)


def _words(words: list[list[str]], counts: list[int]) -> list[State]:
    return [{"symbols": list(s), "count": c} for s, c in zip(words, counts, strict=True)]


def bpe_encode(inputs: Inputs) -> Result:
    only_keys(inputs, ("word", "merges"), ("end_marker",))
    word = text(inputs["word"], "word")
    symbols = [*word, _marker(inputs, [word])]
    merges = inputs["merges"]
    if not isinstance(merges, list):
        raise Refused("merges: not a list of pairs")
    states: list[State] = [{"symbols": symbols}]
    for entry in merges:
        if not isinstance(entry, list) or len(entry) != 2:
            raise Refused("merges: not a list of pairs")
        pair = (text(entry[0], "merges"), text(entry[1], "merges"))
        if "" in pair:
            raise Refused("merges: an empty text in a pair")
        after = _merged(symbols, pair)
        if after != symbols:
            symbols = after
            states.append({"pair": list(pair), "symbols": symbols})
    return Result({"tokens": symbols}, states)


# ------------------------------------------------------------------ the entry point

FUNCTIONS: dict[str, Function] = {
    **BASIC,
    **SEARCH,
    "bpe_train_trace": bpe_train_trace,
    "bpe_encode": bpe_encode,
}


def compute(function: str, inputs: Inputs) -> Result:
    """Outputs, states and counters of one record, unrounded; `Refused` when 6.1 refuses it."""
    if function not in FUNCTIONS:
        raise Refused(f"unknown function {function!r}")
    try:
        result = FUNCTIONS[function](inputs)
    except (OverflowError, ZeroDivisionError) as error:
        raise Refused(f"no finite result ({error})") from None
    outputs, states = tidy(result.outputs), tidy(result.states)
    if count_values(states) > MAX_STATE_VALUES:
        raise Refused("more than 1,000,000 values in the states")
    return Result(outputs, states, result.counters)
