"""Practice items (`contract_v2` section 6.4): their form, their numbers and made-up results.

Each check returns `(rule, the text that failed)`, or None; the text is empty when the fault is the
item's as a whole. The rule is the specific one where the contract
names one, and `practice_invalid` for a fault of the item's own form (owner, 2026-12-29).

Dependency rule: `app.learn.*` and the standard library only.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from fractions import Fraction

from app.learn.format3.credits import find_names
from app.learn.format3.models import Exercise, FileSentence, Practice, Quiz, SymbolEntry
from app.learn.format3.records import Pool
from app.learn.format3.symbolic import (
    Problem,
    expressions_problem,
    literal_tokens,
    literals,
    number,
    numbers_in,
)
from app.learn.sentences import split_sentences
from app.learn.spans import number_tokens
from app.learn.verify import Detector, NameLists

_NO_NAMES = Detector(NameLists((), (), (), (), ()))


def one_sentence(text: str) -> bool:
    return len(split_sentences(text)) == 1


def form_problem(item: Practice, notation: Sequence[SymbolEntry]) -> Problem | None:
    if isinstance(item, Quiz):
        right = sum(o.correct for o in item.options)
        wrong = len(item.options) - right
        if not 3 <= len(item.options) <= 5:
            return "practice_invalid", ""
        if right < 1 or wrong < 1 or (right > 1 and not item.multi_select):
            return "practice_invalid", ""
        for option in item.options:
            if not one_sentence(option.why.text):
                return "practice_invalid", option.why.text
    if isinstance(item, Exercise):
        if len(item.solution) < 2:
            return "practice_invalid", ""
        written = [s.expression for s in item.solution if s.expression is not None]
        derives = item.exercise_type == "derivation"
        if derives != (item.final is not None):
            return "practice_invalid", ""
        if derives and item.solution[-1].expression is None:
            return "practice_invalid", ""
        final = (item.final, item.symbols) if item.final is not None else None
        return expressions_problem(written, item.symbols, notation, final=final)
    return None


def number_problem(item: Practice, pools: Sequence[Pool]) -> Problem | None:
    """Every number is a record's, or a given in the place its role allows."""
    question = [s.text for s in _question(item)]
    traps = [o.text.text for o in item.options if not o.correct] if isinstance(item, Quiz) else []
    given = {number(str(g.value)) for g in item.givens if g.role == "given"}
    distractors = {number(str(g.value)) for g in item.givens if g.role == "distractor"}
    if not given <= _all(question):
        return "practice_invalid", ""
    if not distractors <= _all(traps):
        return "practice_invalid", ""
    expressions: list[str] = []
    if isinstance(item, Exercise):
        expressions = [s.expression for s in item.solution if s.expression is not None]
        expressions += [item.final] if item.final is not None else []
        if item.exercise_type == "derivation":  # 3.7 applies
            given |= {n for e in expressions for n in literals(e)}
    trap_ids = {id(o.text) for o in item.options if not o.correct} if isinstance(item, Quiz) else ()
    elsewhere = [s.text for s in item.written() if id(s) not in trap_ids] + item.strings()
    for texts, allowed in ((elsewhere, given), (traps, given | distractors)):
        for text in texts:
            for token in number_tokens(text):
                if number(token) not in allowed and not any(pool.has(token) for pool in pools):
                    return "uncomputed_number", text
    for expression in expressions:
        for token in literal_tokens(expression, subscripts=False):
            if number(token) not in given and not any(pool.has(token) for pool in pools):
                return "uncomputed_number", expression
    for text in elsewhere:
        if distractors & numbers_in(text):
            return "practice_invalid", text
    return None


def _question(item: Practice) -> list[FileSentence]:
    if isinstance(item, Quiz):
        return [item.question]
    return list(item.written()[: len(getattr(item, "prompt", ())) or 1])


def _all(texts: Iterable[str]) -> set[Fraction]:
    return {n for text in texts for n in numbers_in(text)}


def looks_like_a_result(
    texts: Sequence[str], detector: Detector, credited: Collection[str]
) -> str | None:
    """A sentence with a percentage, a unit or a metric beside a number, in an item that also
    names a credited thing or a paper's: a made-up result, whoever is credited."""
    named = any(
        find_names(text, credited)
        or any(
            pattern.search(text)
            for pattern in (
                *detector.authors,
                *detector.methods,
                *detector.datasets,
                *detector.papers,
            )
        )
        for text in texts
    )
    for text in texts if named else ():
        if (_NO_NAMES.research_item(text) or 0) >= 3:
            return text
    return None
