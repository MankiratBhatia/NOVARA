"""The verifier of course format 3 (`contract_v2` sections 5, 6.4, 7 and 8). Texts are made up.

`CASES` has, for every rule id of 5.12, a lesson that triggers it and a near miss that does not.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, get_args

import pytest

from app.learn.format3.log import Rule
from app.learn.verify import CheckOutcome, SentenceCheck
from tests.learn_v2_lesson import (
    LONG,
    OTHER,
    REFERENCE,
    block,
    code,
    complexity,
    derivation,
    disagreement,
    draft,
    dropped,
    exercise,
    finding,
    formula,
    other_finding,
    prose,
    quiz,
    quote,
    record,
    research,
    row,
    scope,
    shown,
    table,
    verify,
)
from tests.learn_v2_world import PAPER, RECORD

B1 = prose("b1")
CREDIT = {"name": "GripLoop", "source": PAPER}
SUPPORTS = [{"block": "b2", "sentence": "s", "relation": "supports"}]
COPIED = " ".join(REFERENCE.split()[:12]) + "."


def verdict(kind: str, passage: int | None = None) -> dict[str, Any]:
    check = SentenceCheck(verdict=kind, passage_id=passage)  # type: ignore[arg-type]
    return {"outcome": CheckOutcome(teaching={("b1", 0): check})}


def lesson(*blocks: dict[str, Any], **options: Any) -> tuple[Any, ...]:
    return blocks, options


def example(caption: str, **more: Any) -> dict[str, Any]:
    return block("x1", "example", "example", records=[record(**more)], sentences=[caption])


LOOSE = [quote("Loops beat the bare rope on slip.")]
QUOTES = [research(f"p{i}", t) for i, t in enumerate(("A wet rope slips.", "A dry rope holds."))]
STEPS = [{"sentence": "Fold."}, {"sentence": "Add.", "expression": "x + x"}]
X = [{"symbol": "x", "meaning": "a length"}]
FINAL = {"exercise_type": "derivation", "symbols": X, "solution": STEPS}

CASES: dict[str, tuple[Any, Any]] = {
    "span": (
        lesson(B1, research("p1", char_start=0)),
        lesson(B1, research("p1")),
    ),
    "quote_length": (
        lesson(B1, research("p1", LONG, **quote(LONG, 4), sentences=["A loop."])),
        lesson(B1, research("p1")),
    ),
    "quote_boundary": (
        lesson(B1, research("p1", "wet rope slips.")),
        lesson(B1, research("p1", "A wet rope slips.")),
    ),
    "quote_cap": (
        lesson(B1, finding(), *QUOTES, finding("f3")),
        lesson(B1, finding(), *QUOTES),
    ),
    "unknown_paper": (
        lesson(B1, research("p1", paper_id="2101.09999")),
        lesson(B1, research("p1")),
    ),
    "unknown_passage": (
        lesson(B1, research("p1", passage_id=77)),
        lesson(B1, research("p1")),
    ),
    "number": (
        lesson(B1, finding(result="Loops beat the bare rope by 3.")),
        lesson(B1, finding(result="Loops beat the bare rope.")),
    ),
    "name": (
        lesson(B1, finding(result="Loops beat the Bowline.")),
        lesson(B1, finding(result="Loops beat the bare rope.")),
    ),
    "comparative": (
        lesson(B1, research("p1", sentences=["A wet rope slips more."])),
        lesson(B1, research("p1", sentences=["A wet rope slips."])),
    ),
    "research_in_teaching": (
        lesson(prose("b1", "GripLoop holds.")),
        lesson(prose("b1", "GripLoop holds."), credits=[CREDIT]),
    ),
    "copied_wording": (
        lesson(prose("b1", COPIED)),
        lesson(prose("b1", "A rope is made of yarn.")),
    ),
    "plain_text": (lesson(prose("b1", "A <b>loop</b>.")), lesson(prose("b1", "A loop."))),
    "computed_value": (
        lesson(example("The product is 12.", outputs=12)),
        lesson(example("The product is 11.", outputs=11)),
    ),
    "uncomputed_number": (lesson(example("It is 13.")), lesson(example("It is 11."))),
    "checker_not_supported": (
        lesson(B1, **verdict("does_not_support")),
        lesson(B1, **verdict("supports", 3)),
    ),
    "checker_contradicted": (
        lesson(B1, **verdict("contradicts")),
        lesson(B1, **verdict("supports", 3)),
    ),
    "checker_not_stated": (
        lesson(B1, research("p1"), outcome=CheckOutcome(not_stated=frozenset({("p1", 0)}))),
        lesson(B1, research("p1"), outcome=CheckOutcome(not_stated=frozenset({("p1", 1)}))),
    ),
    "not_allow_listed": (
        lesson(B1, **verdict("supports", 3), allowed=(8,)),
        lesson(B1, **verdict("supports", 3)),
    ),
    "not_retrieved": (
        lesson(B1, **verdict("supports", 1)),
        lesson(B1, **verdict("supports", 3)),
    ),
    "support_consulted": (lesson(B1), lesson(B1, **verdict("supports", 3))),
    "unsupported_general": (
        lesson(prose("b1", "Loops usually hold.")),
        lesson(prose("b1", "How many loops hold?")),
    ),
    "unattributed_research": (
        lesson(prose("b1", "Researchers pull loops.")),
        lesson(prose("b1", "Sailors pull loops.")),
    ),
    "unlinked_research": (
        lesson(B1, research("p1", links=[])),
        lesson(B1, research("p1")),
    ),
    "synthesis_links": (
        lesson(B1, finding(), other_finding(paper_id=PAPER, quotes=LOOSE), disagreement()),
        lesson(B1, finding(), other_finding(), disagreement()),
    ),
    "finding_fields": (
        lesson(B1, finding(setup={"metric": "grip", "compared": ["bare rope"]})),
        lesson(B1, finding(setup={"metric": "slip", "compared": ["bare rope"]})),
    ),
    "complexity_invalid": (
        lesson(complexity(row("r1", "floor(log(n - 1, 2))"))),
        lesson(complexity(row("r1", "floor(log(n, 2))"))),
    ),
    "expression_invalid": (
        lesson(formula(expression="y = 2 x")),
        lesson(formula(expression="y = 2 * x")),
    ),
    "undeclared_symbol": (
        lesson(formula(expression="y = 2 * z")),
        lesson(formula(expression="y = 2 * t")),  # in the notation table
    ),
    "final_form": (
        lesson(formula(), derivation("y = 3 * x")),
        lesson(formula(), derivation("y = x * 2")),
    ),
    "code_invalid": (
        lesson(code("k1", "import os")),
        lesson(code("k1", "def tie(rope):", "    return rope")),
    ),
    "pseudocode_open": (
        lesson(code("k1", "def tie(rope):", "    return pull(rope)")),
        lesson(
            code("k0", "def pull(rope):", "    return rope"),
            code("k1", "def tie(rope):", "    return pull(rope)"),
        ),
    ),
    "writer_credit": (
        lesson(B1, credits=[{**CREDIT, "line": None}]),
        lesson(B1, credits=[CREDIT]),
    ),
    "credit_unresolved": (
        lesson(prose("b1", "Tightloop holds."), credits=[{**CREDIT, "source": "2101.09999"}]),
        lesson(prose("b1", "GripLoop holds."), credits=[CREDIT]),
    ),
    "credit_name_absent": (
        lesson(prose("b1", "Tightloop holds."), credits=[{**CREDIT, "name": "Tightloop"}]),
        lesson(prose("b1", "GripLoop holds."), credits=[CREDIT]),
    ),
    "practice_invalid": (
        lesson(quiz(options=quiz()["options"][:2])),
        lesson(quiz()),
    ),
    "record_invalid": (
        lesson(example("A product.", inputs={"a": [1], "b": [3, 4]})),
        lesson(example("A product.")),
    ),
    "block_incomplete": (
        lesson(block("s1", "steps", sentences=["Loops usually hold.", "Pull it."])),
        lesson(block("s1", "steps", sentences=["Make a loop.", "Pull it."])),
    ),
}


@pytest.mark.parametrize("rule", get_args(Rule))
def test_every_rule_fires_and_has_a_near_miss(rule: str) -> None:
    (blocks, options), (near, near_options) = CASES[rule]
    assert rule in {e.rule for e in verify(*blocks, **options).log}
    fine = verify(*near, **near_options)
    assert rule not in {e.rule for e in fine.log}
    if rule != "support_consulted":
        assert dropped(fine) == []  # nothing else goes wrong in the near miss either


# ------------------------------------------------------------------- what the log records
def test_the_log_says_where_a_sentence_was_and_what_a_link_said() -> None:
    link = {"block": "b1", "sentence": "s", "relation": "qualifies"}
    text = {"text": "Loops usually hold.", "sid": "s"}
    done = verify(prose("b1", "A loop.", text), research("p1", links=[link]))
    entries = [e for e in done.log if e.rule != "support_consulted"]
    assert [(e.block_id, e.original, e.rule, e.position) for e in entries] == [
        ("b1", "Loops usually hold.", "unsupported_general", 1),
        ("p1", "b1.s qualifies", "unlinked_research", None),
        ("p1", "A wet rope slips.", "unlinked_research", 0),
    ]
    assert shown(done) == {"b1": ["A loop."]}


def test_a_dropped_row_is_logged_as_canonical_json() -> None:
    done = verify(complexity(row("r1"), row("r2", "n +")))
    (entry,) = [e for e in done.log if e.rule == "complexity_invalid"]
    assert entry.original == (
        '{"component":"work","expression":"n +","form":"exact","id":"r2",'
        '"step":"query.wrap","unit":"scalar_writes"}'
    )
    assert list(done.by_id["c1"].rows) == ["r1"]


def test_a_credit_that_fails_is_logged_even_when_its_name_is_not_used() -> None:
    done = verify(B1, credits=[{**CREDIT, "source": "2101.09999"}])
    assert dropped(done) == [("", "credit_unresolved")]


# ------------------------------------------------------------------------- the order (5.11)
@pytest.mark.parametrize(
    ("text", "rule"),
    [
        ("In 2021 researchers usually pull loops.", "research_in_teaching"),
        ("Researchers usually pull loops.", "unattributed_research"),
        (f"Researchers say {COPIED}", "copied_wording"),
        ("Tightloop is [usually] pulled.", "plain_text"),
        ("In 2021 Tightloop won.", "credit_name_absent"),
    ],
)
def test_the_first_failure_wins(text: str, rule: str) -> None:
    done = verify(prose("b1", text), credits=[{**CREDIT, "name": "Tightloop"}])
    assert ("b1", rule) in dropped(done)
    assert len([d for d in dropped(done) if d[0] == "b1"]) == 1


def test_a_step_ends_for_the_whole_lesson_before_the_next_begins() -> None:
    blocks = (
        prose("b1", "In 2021."),
        research("p1", char_start=0),
        prose("b2", "Tightloop holds."),
        quiz(question="A <b>?"),
    )
    done = verify(*blocks, credits=[{**CREDIT, "name": "Tightloop"}])
    rules = [rule for block_id, rule in dropped(done) if block_id]
    assert [r for r in rules if r != "block_incomplete"] == [
        "plain_text",
        "credit_name_absent",
        "span",
        "research_in_teaching",
    ]


def test_a_round_of_step_seven_goes_from_links_to_code() -> None:
    text = {"text": "Papers differ.", "synthesis": True, "links": []}
    link = {"block": "m1", "sentence": None, "relation": "illustrates"}
    done = verify(
        code("k1", "def tie(rope):", "    return pull(rope)"),
        prose("b1", "Loops usually hold."),
        prose("b2", text),
        formula(expression="y = 2 x"),
        research("p1", links=[link]),
    )
    order = list(dict.fromkeys(d for d in dropped(done) if d[0] != "m1"))
    assert order == [
        ("p1", "unlinked_research"),
        ("b2", "synthesis_links"),
        ("b1", "unsupported_general"),
        ("k1", "pseudocode_open"),
    ]


def test_strings_are_read_before_the_sentences_of_their_block() -> None:
    symbols = [{"symbol": s, "meaning": m} for s, m in (("x", "in 2021"), ("y", "a length"))]
    done = verify(formula(symbols=symbols, sentences=["Researchers fold it."]))
    assert dropped(done) == [("m1", "research_in_teaching"), ("m1", "block_incomplete")]


def test_a_quote_lost_late_does_not_bring_back_one_the_cap_dropped() -> None:
    gone = research("p3", links=[{"block": "b2", "sentence": None, "relation": "illustrates"}])
    blocks = (B1, prose("b2", "Loops usually hold."), gone, *QUOTES, finding())
    done = verify(*blocks)
    assert set(shown(done)) == {"b1", "p0", "p1"}
    assert ("f1", "quote_cap") in dropped(done)


def test_drops_are_followed_until_nothing_changes() -> None:
    """A hedge loses its only support, whose own target went with a table's source."""
    first = prose("b1", {"text": "Loops usually hold.", "sid": "s"})
    second = prose("b2", {"text": "Knots usually hold.", "sid": "s"})
    chain = (
        first,
        second,
        prose("b3"),
        research("p1", links=[{"block": "b1", "sentence": "s", "relation": "qualifies"}]),
        finding(links=[{"block": "b1", "sentence": "s", "relation": "illustrates"}]),
        research("p2", links=[{"block": "b2", "sentence": "s", "relation": "supports"}]),
        table(links=[{"block": "b3", "sentence": None, "relation": "illustrates"}]),
    )
    done = verify(*chain)
    assert set(shown(done)) == {"b2", "b3", "p2"}
    order = [d for d in dropped(done) if d[1] != "block_incomplete"]
    assert order[0] == ("b1", "unsupported_general")
    assert {b for b, _ in order[1:]} == {"p1", "f1"}
    assert ("t1", "block_incomplete") in dropped(done)


def test_step_seven_repeats_for_code_that_an_earlier_block_defined() -> None:
    done = verify(
        code("k0", "def pull(rope):", "    return tug(rope)"),
        code("k1", "def tie(rope):", "    return pull(rope)"),
        complexity(code_block={"block": "k1", "function": "tie"}),
        research("p1", links=[{"block": "c1", "sentence": None, "relation": "illustrates"}]),
    )
    assert shown(done) == {}
    assert dropped(done) == [
        ("k0", "pseudocode_open"),
        ("k1", "pseudocode_open"),
        ("c1", "block_incomplete"),
        ("c1", "block_incomplete"),
        ("p1", "unlinked_research"),
        ("p1", "unlinked_research"),
    ]


def test_functions_of_a_prerequisite_lesson_close_a_block() -> None:
    earlier = {"library/ropes": {"a1": frozenset({"pull"})}}
    blocks = (
        code("k1", "def tie(rope):", "    return pull(rope)"),
        complexity(code_block={"block": "library/ropes#a1", "function": "pull"}),
    )
    assert dropped(verify(*blocks, within=scope(functions=earlier))) == []
    assert set(shown(verify(*blocks))) == set()
    wrong = complexity(code_block={"block": "library/ropes#a1", "function": "tug"})
    assert dropped(verify(wrong, within=scope(functions=earlier)))[0][1] == "complexity_invalid"


# ------------------------------------------------------------------- what falls together
@pytest.mark.parametrize(
    ("written", "kept"),
    [
        (block("w", "steps", sentences=["Loops usually hold.", "Pull."]), False),
        (prose("w", "Loops usually hold.", "Pull."), True),
        (quiz("w", question="Do loops usually hold?"), False),
        (block("w", "misconception", belief="Loops always hold.", correction="No."), False),
        (
            block(
                "w",
                "comparison",
                header=["Knot", "Grip"],
                rows=[{"label": "Loop", "cells": ["Often firm"]}],
            ),
            False,
        ),
        (
            block(
                "w",
                "diagram",
                diagram_type="flow",
                nodes=[{"id": "a", "text": "Loop"}, {"id": "b", "text": "Often a hook"}],
            ),
            False,
        ),
        (finding("w", sentences=["Loops beat the Bowline."]), True),
        (finding("w", investigated="The Bowline."), False),
        (
            finding(
                "w",
                quotes=[
                    quote("Loops beat the bare rope on slip."),
                    {**quote("A wet rope slips."), "char_start": 1},
                ],
            ),
            False,
        ),
    ],
)
def test_a_block_that_cannot_lose_a_part_falls_whole(written: dict[str, Any], kept: bool) -> None:
    done = verify(B1, written)
    assert dropped(done)
    assert ("w" in shown(done)) == kept


def test_a_complexity_block_loses_rows_and_falls_with_the_last() -> None:
    dead = {"id": "r2", "step": "query.pull", "component": "work"}
    rows = (row("r1"), {**dead, "not_applicable": "It usually is not pulled."})
    done = verify(complexity(*rows))
    assert list(done.by_id["c1"].rows) == ["r1"]
    assert shown(verify(complexity(row("r1", "z")))) == {}
    total = row("r3", "2 * n", step="query.total", total_of=["r1", "r2"])
    texts = verify(complexity(row("r1"), row("r2", "z"), total))
    assert [d[1] for d in dropped(texts)] == ["complexity_invalid"] * 2


# ------------------------------------------------------------------------- hedges (5.3)
@pytest.mark.parametrize(
    ("claim", "role", "relation", "sid", "kept"),
    [
        ("Loops usually hold.", "result", "supports", "s", True),
        ("Loops usually hold.", "result", "supports", None, False),
        ("Loops usually hold.", "result", "illustrates", "s", False),
        ("Loops usually hold.", "question", "supports", "s", False),
    ],
)
def test_only_a_supporting_link_to_the_sentence_carries_a_hedge(
    claim: str, role: str, relation: str, sid: str | None, kept: bool
) -> None:
    link = {"block": "b2", "sentence": sid, "relation": relation}
    part = "R8" if role == "question" else "R4"
    done = verify(
        prose("b2", "A loop.", {"text": claim, "sid": "s"}),
        finding(role=role, part=part, links=[link]),
    )
    assert (claim in shown(done)["b2"]) == kept
    # A link goes when its block may not say that, and when its sentence is gone.
    assert ("f1" in shown(done)) == (kept or sid is None)


def test_the_other_ways_to_say_a_general_thing() -> None:
    general = "Loops usually hold."
    thumb = block("b1", "prose", "rule_of_thumb", sentences=[general])
    assert dropped(verify(thumb)) == []
    assert shown(verify(prose("b1", general), **verdict("supports", 3))) == {"b1": [general]}
    plain = {"text": "Loops hold.", "claim_class": "empirical"}
    assert dropped(verify(prose("b1", plain))) == [("b1", "unsupported_general")]
    both = {"text": general, "synthesis": True, "links": ["f1", "f2"]}
    assert dropped(verify(B1, prose("b2", both), finding(), other_finding())) == []


def test_code_lines_may_use_a_hedge_word_as_a_name() -> None:
    kept = code("k1", "def tie(xs):", "    best = max(xs)", "    return best")
    assert dropped(verify(kept)) == []
    reason = {"tie": {"none": "It usually is glue."}}
    done = verify({**kept, "implements": reason})
    assert dropped(done) == [("k1", "unsupported_general")]
    assert dropped(verify(code("k1", "def f(x):", "    return 2021")))[0][1] == (
        "research_in_teaching"
    )


# --------------------------------------------------------------------- credits (5.1, 8)
def test_a_credit_exempts_only_where_its_name_stands() -> None:
    done = verify(prose("b1", "GripLoop is by Ada Quill.", "Ada Quill."), credits=[CREDIT])
    assert shown(done) == {"b1": ["GripLoop is by Ada Quill."]}
    about = block("a1", "prose", "about", section="header", sentences=["We like GripLoop."])
    assert dropped(verify(about, credits=[CREDIT])) == [("a1", "research_in_teaching")]
    answer = quiz(question="What is GripLoop?")
    assert dropped(verify(answer, credits=[CREDIT])) == []
    assert dropped(verify(answer))[0] == ("q1", "research_in_teaching")


def test_a_record_s_authors_and_title_count_as_names() -> None:
    credit = {"name": "Oldknot", "source": RECORD}
    done = verify(prose("b1", "Oldknot is by Cy Marsh.", "Cy Marsh ties."), credits=[credit])
    assert shown(done) == {"b1": ["Oldknot is by Cy Marsh."]}


def test_a_follows_credit_goes_with_its_block() -> None:
    credit = {**CREDIT, "relation": "follows", "block": "b2"}
    done = verify(B1, prose("b2"), credits=[credit])
    assert [c.entry.name for c in done.credits] == ["GripLoop"]
    done = verify(B1, prose("b2", "In 2021."), credits=[credit])
    assert done.credits == []


# ------------------------------------------------------------------------ practice (6.4)
def options(*texts: str, why: str = "It grips.") -> list[dict[str, Any]]:
    return [{"text": t, "correct": i == 0, "why": why} for i, t in enumerate(texts)]


THIRDS = {"function": "softmax", "inputs": {"x": [0, 0, 0]}, "precision": 2}
ELEVEN = [{"value": 11, "role": "distractor"}]
GIVEN = [{"value": 7, "role": "given"}]
TRAP = [{"value": 9, "role": "distractor"}]


@pytest.mark.parametrize(
    ("item", "rule"),
    [
        (quiz(options=options("a", "b", "c"), question="Of 7?", givens=GIVEN), None),
        (quiz(options=options("7", "b", "c"), givens=GIVEN), "practice_invalid"),
        (quiz(options=options("7", "b", "c")), "uncomputed_number"),
        (quiz(options=options("11", "b", "c"), records=[record()]), None),
        (quiz(options=options("a", "9", "c"), givens=TRAP), None),
        (quiz(options=options("0.33", "b", "c"), records=[THIRDS]), None),
        (quiz(options=options("0.34", "b", "c"), records=[THIRDS]), "uncomputed_number"),
        # A distractor that is also the computed answer.
        (
            quiz(options=options("11", "11", "c"), givens=ELEVEN, records=[record()]),
            "practice_invalid",
        ),
        (quiz(options=options("9", "b", "c"), givens=TRAP), "practice_invalid"),
        (quiz(options=options("a", "9", "c", why="Not 9."), givens=TRAP), "uncomputed_number"),
        (quiz(options=options("a", "b", "c", "d", "e", "f")), "practice_invalid"),
        (quiz(options=options("a", "b", "c", why="It grips. It holds.")), "practice_invalid"),
        (
            quiz(options=[{**o, "correct": True} for o in options("a", "b", "c")]),
            "practice_invalid",
        ),
        (exercise(), None),
        (exercise(solution=[{"sentence": "Add."}]), "practice_invalid"),
        (exercise(final="x"), "practice_invalid"),
        (exercise(**FINAL), "practice_invalid"),
        (exercise(**FINAL, final="2 * x"), None),
        (exercise(**FINAL, final="3 * x"), "final_form"),
        (exercise(**FINAL, final="2 x"), "expression_invalid"),
        (exercise(**{**FINAL, "exercise_type": "problem"}), None),
        (
            exercise(symbols=X, solution=[*STEPS, {"sentence": "So.", "expression": "2 * x"}]),
            "uncomputed_number",
        ),
        (
            exercise(symbols=X, solution=[*STEPS, {"sentence": "So.", "expression": "x_1"}]),
            None,
        ),
    ],
)
def test_the_form_and_the_numbers_of_practice(item: dict[str, Any], rule: str | None) -> None:
    found = {r for _, r in dropped(verify(item)) if r != "block_incomplete"}
    assert found == (set() if rule is None else {rule})


@pytest.mark.parametrize(
    ("question", "rule"),
    [
        ("GripLoop has 11% slip?", "research_in_teaching"),
        ("System A has 11% slip?", None),
        ("GripLoop has 11 turns?", None),
        ("GripLoop takes 11 ms?", "research_in_teaching"),
        ("Why does GripLoop reach recall 11?", "research_in_teaching"),
    ],
)
def test_a_made_up_number_may_not_look_like_a_result(question: str, rule: str | None) -> None:
    """Even computed, and even with a credit."""
    done = verify(quiz(question=question, records=[record()]), credits=[CREDIT])
    found = [r for _, r in dropped(done) if r != "block_incomplete"]
    assert found == ([] if rule is None else [rule])


# ------------------------------------------------------------------- computed blocks (6)
def test_a_wrong_figure_is_replaced_in_the_caption() -> None:
    done = verify(example("The product is 12.", outputs=12))
    assert shown(done) == {"x1": ["The product is 11."]}
    assert {e.outcome for e in done.log} == {"replaced"}


def trace(caption: str, function: str = "softmax", **inputs: Any) -> dict[str, Any]:
    made = {"function": function, "inputs": inputs or {"x": [0, 0]}, "precision": 2}
    return block("x1", "trace", "example", record=made, sentences=[caption])


def test_a_trace_may_name_its_states() -> None:
    assert dropped(verify(trace("The total is 2."))) == []
    assert dropped(verify(trace("The total is 5."))) == [("x1", "uncomputed_number")]
    untraced = trace("A product.", "dot", a=[1, 2], b=[3, 4])
    assert dropped(verify(untraced))[0] == ("x1", "record_invalid")


def plot(path: str = "/inputs/a/0", **more: Any) -> dict[str, Any]:
    point = {"x": {"record": 0, "path": path}, "y": {"record": 0, "path": "/inputs/b/0"}}
    shape = {"plot_type": "scatter", "x_label": "a", "y_label": "b"}
    drawn = {**shape, "series": [{"name": "one", "points": [point]}], "records": [record()]}
    return block("x1", "plot", "example", **{**drawn, "sentences": ["A point."], **more})


@pytest.mark.parametrize(
    ("made", "rule"),
    [
        (plot(), None),
        (plot("/inputs/a/2"), "record_invalid"),
        (plot("/inputs/a/01"), "record_invalid"),
        (plot("/inputs/a"), "record_invalid"),
        (plot("inputs/a/0"), "record_invalid"),
        (plot(x_label="a of 11"), None),
        (plot(x_label="a of 12"), "uncomputed_number"),
        (plot(x_label="best a"), "unsupported_general"),
    ],
)
def test_a_visual_is_drawn_from_its_records(made: dict[str, Any], rule: str | None) -> None:
    found = [r for _, r in dropped(verify(made))][:1]
    assert found == ([] if rule is None else [rule])


def test_a_label_may_name_a_state_and_a_caption_may_not() -> None:
    pooled = {"function": "mean_pool", "inputs": {"tokens": [[1, 2], [3, 5]]}, "precision": 2}
    point = {axis: {"record": 0, "path": "/inputs/tokens/0/0"} for axis in ("x", "y")}
    drawn = {"records": [pooled], "series": [{"name": "one", "points": [point]}]}
    assert dropped(verify(plot(**drawn, x_label="sum of 7"))) == []
    assert dropped(verify(plot(**drawn, sentences=["They add to 7."]))) == [
        ("x1", "uncomputed_number")
    ]


def test_a_matrix_fits_its_labels() -> None:
    grid = {"function": "mean_pool", "precision": 2, "inputs": {"tokens": [[1, 2], [3, 4]]}}
    value = {"record": 0, "path": "/inputs/tokens"}
    shape = {"values": value, "row_labels": ["a", "b"], "column_labels": ["c", "d"]}
    fits = block("x1", "matrix", "example", records=[grid], sentences=["A grid."], **shape)
    assert dropped(verify(fits)) == []
    assert dropped(verify({**fits, "row_labels": ["a"]}))[0] == ("x1", "record_invalid")


def test_computed_blocks_are_ranked_by_code() -> None:
    made = block("x1", "computed", "computed", rule="bm25", query="wet rope", sentences=["See."])
    done = verify({**made, "paper_ids": [OTHER]})
    assert dropped(done) == [("x1", "computed_value")]
    assert done.by_id["x1"].paper_ids == sorted([PAPER, OTHER])
    assert dropped(verify({**made, "query": "3 ropes"}))[0] == ("x1", "uncomputed_number")
    assert dropped(verify({**made, "sentences": ["See 2."]})) == [("x1", "uncomputed_number")]


# ------------------------------------------------------------------------- research (7)
def test_what_a_question_block_may_link_to() -> None:
    def ask(relation: str, target: str) -> dict[str, Any]:
        link = {"block": target, "sentence": None, "relation": relation}
        return research("p1", "Do loops hold in rain?", part="R2", links=[link])

    steps = block("s1", "steps", sentences=["Pull."])
    assert dropped(verify(B1, steps, ask("illustrates", "b1"))) == []
    for wrong in (ask("supports", "b1"), ask("illustrates", "s1")):
        assert dropped(verify(B1, steps, wrong)) == [("p1", "unlinked_research")] * 2


def cells(text: str, **source: Any) -> dict[str, Any]:
    return {"text": text, "source": source}


COMPUTED = cells("11", record=0)


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ({}, None),
        ({"rows": [[cells("Loops beat 3.", block="f1", quote=0), COMPUTED]]}, "number"),
        ({"rows": [[cells("Loops.", block="f1", quote=1), COMPUTED]]}, "block_incomplete"),
        ({"rows": [[cells("Loops.", block="b1", quote=0), COMPUTED]]}, "block_incomplete"),
        (
            {"rows": [[cells("Loops.", block="f1", quote=0), cells("12", record=0)]]},
            "uncomputed_number",
        ),  # noqa: E501
        (
            {"rows": [[cells("Loops.", block="f1", quote=0), cells("11", record=1)]]},
            "record_invalid",
        ),  # noqa: E501
        ({"row_labels": ["The Bowline"]}, "name"),
        ({"row_labels": ["GripLoop"]}, "name"),
        ({"header": ["Rope", "Best finding", "Product"]}, "unsupported_general"),
        ({"header": ["Rope", "Found", "Product"]}, "unattributed_research"),
        ({"rows": [[cells("Loops usually beat it.", block="f1", quote=0), COMPUTED]]}, None),
    ],
)
def test_a_table_from_papers(change: dict[str, Any], rule: str | None) -> None:
    done = verify(B1, finding(), table(**change))
    assert [r for _, r in dropped(done)] == ([] if rule is None else [rule])


def test_a_credited_name_may_label_a_row() -> None:
    done = verify(B1, finding(), table(row_labels=["GripLoop"]), credits=[CREDIT])
    assert dropped(done) == []


def test_a_synthesis_rests_on_shown_findings() -> None:
    said = {"text": "Papers differ on loops.", "synthesis": True, "links": ["f1", "f2"]}
    both = (B1, finding(), other_finding())
    assert dropped(verify(*both, prose("b2", said))) == []
    counted = {**said, "text": "Papers differ on 2 loops."}
    assert dropped(verify(*both, prose("b2", counted))) == [("b2", "number")]
    twice = {**said, "links": ["f1", "f1"]}
    assert dropped(verify(*both, prose("b2", twice))) == [("b2", "synthesis_links")]
    lost = other_finding(links=[])
    done = verify(B1, finding(), lost, disagreement())
    assert ("d1", "synthesis_links") in dropped(done)


def test_the_course_cap_counts_earlier_lessons() -> None:
    blocks = (B1, research("p1"))
    assert dropped(verify(*blocks, quoted={PAPER: 11})) == []
    assert dropped(verify(*blocks, quoted={PAPER: 12})) == [("p1", "quote_cap")]
    assert verify(*blocks).quote_counts() == {PAPER: 1}


# --------------------------------------------------------------------- generated lines
def test_dated_lines_are_ordered_and_a_single_one_is_not_shown() -> None:
    place = {"section": "research_exploration", "part": "R9"}
    entries = [{"paper_id": OTHER}, {"paper_id": PAPER}, {"record_id": RECORD}]
    line = block("v1", "evolution", "metadata", **place, entries=entries)
    done = verify(line)
    assert shown(done)["v1"] == [
        "1950: A book of knots. Cy Marsh (1950). Not on arXiv; OpenAlex record W77.",
        "2021: Pulling loops until they slip. Ada Quill (2021), arXiv:2101.00001.",
        "2021: Rain on ropes. Bo Reed (2021), arXiv:2101.00002.",
    ]
    unknown = {**line, "entries": [{"paper_id": PAPER}, {"paper_id": "2101.09999"}]}
    done = verify(unknown)
    assert shown(done) == {}
    assert dropped(done) == [("v1", "unknown_paper"), ("v1", "block_incomplete")]


def test_a_gap_shows_fixed_sentences() -> None:
    part = block("g1", "gap", "gap", section="research_exploration", part="R5", missing="Tests.")
    assert shown(verify(part))["g1"] == [
        "No stored source supports this part, so the lesson does not state it.",
        "Missing: Tests.",
    ]


def test_the_checker_is_not_sent_beliefs_syntheses_or_practice() -> None:
    wrong = block("w", "misconception", belief="Loops slip.", correction="Loops hold.")
    said = {"text": "Papers differ.", "synthesis": True, "links": ["f1", "f2"]}
    done = verify(prose("b1", "A loop.", said), wrong, quiz(), finding(), other_finding())
    assert [address for address, _, _ in done.teaching_items()] == [("b1", 0), ("w", 1)]
    assert len(done.research_items()) == 4


def test_the_same_lesson_gives_the_same_log() -> None:
    blocks = (B1, finding(), other_finding(), disagreement(), table(), complexity())
    assert verify(*blocks).log == verify(*blocks).log
    assert draft(*blocks) == draft(*blocks)


# ------------------------------------------------------- found by the review of 2026-12-29
def test_a_comment_in_code_may_not_name_a_paper() -> None:
    lines = ("def tie(rope):  # Pulling loops until they slip", "    return rope")
    assert dropped(verify(code("k1", *lines)))[0] == ("k1", "research_in_teaching")


def test_a_quote_cell_is_plain_text() -> None:
    done = verify(
        B1, finding(), table(rows=[[cells("Loops <b>beat</b> it.", block="f1", quote=0), COMPUTED]])
    )
    assert dropped(done) == [("t1", "plain_text")]


def test_only_copied_wording_records_what_was_retrieved() -> None:
    (entry,) = verify(prose("b1", "In 2021.")).log
    assert (entry.candidates, entry.reference_candidates) == (None, None)
    (entry,) = verify(prose("b1", COPIED)).log
    assert (len(entry.candidates or []), len(entry.reference_candidates or [])) == (1, 1)


@pytest.mark.parametrize("made", [example("Rope 1.2.3 is used."), plot(sentences=["See 1.2.3."])])
def test_a_dotted_number_is_no_value(made: dict[str, Any]) -> None:
    assert dropped(verify(made)) == [("x1", "uncomputed_number")]
    minus = [{"value": -1, "meaning": "a sign"}]
    done = verify(formula(constants=minus, sentences=["See 1.2.3."]))
    assert dropped(done) == [("m1", "uncomputed_number")]


def about_paper(**more: Any) -> dict[str, Any]:
    place = {"section": "research_exploration", "part": "R1"}
    return block("v1", "metadata", "metadata", **{**place, "fields": ["title"], **more})


def test_an_id_must_be_stored_as_what_the_file_calls_it() -> None:
    assert len(shown(verify(about_paper(paper_id=PAPER)))["v1"]) == 1
    assert len(shown(verify(about_paper(record_id=RECORD)))["v1"]) == 1
    for wrong in ({"paper_id": RECORD}, {"record_id": PAPER}, {"paper_id": "x"}):
        assert dropped(verify(about_paper(**wrong))) == [("v1", "unknown_paper")]
        place = {"section": "research_exploration", "part": "R9"}
        entries = [wrong, {"paper_id": PAPER}, {"paper_id": OTHER}]
        dated = block("v1", "evolution", "metadata", **place, entries=entries)
        done = verify(dated)
        assert dropped(done) == [("v1", "unknown_paper")]
        assert len(shown(done)["v1"]) == 2
    nothing = about_paper(paper_id=PAPER, fields=["licence"])
    assert dropped(verify(nothing)) == [("v1", "block_incomplete")]


def test_a_title_that_is_no_plain_sentence_drops_its_line() -> None:
    """Protocol DR-21: a shown line is a sentence, whatever the paper is called."""
    base = scope().base
    odd = replace(base.papers[PAPER], title="Loops of {n} turns")
    within = scope(base=replace(base, papers={**base.papers, PAPER: odd}))
    line = "Loops of {n} turns. Ada Quill (2021), arXiv:2101.00001."
    done = verify(about_paper(paper_id=PAPER), within=within)
    assert [(e.original, e.rule) for e in done.log] == [
        (line, "plain_text"),
        ("v1", "block_incomplete"),
    ]
    place = {"section": "research_exploration", "part": "R9"}
    entries = [{"paper_id": PAPER}, {"paper_id": OTHER}, {"record_id": RECORD}]
    dated = block("v1", "evolution", "metadata", **place, entries=entries)
    done = verify(dated, within=within)
    assert dropped(done) == [("v1", "plain_text")]
    assert len(shown(done)["v1"]) == 2


def test_the_same_work_twice_is_one_dated_line() -> None:
    place = {"section": "research_exploration", "part": "R9"}
    twice = block("v1", "evolution", "metadata", **place, entries=[{"paper_id": PAPER}] * 2)
    done = verify(twice)
    assert shown(done) == {}
    assert dropped(done) == [("v1", "block_incomplete")] * 2


def test_the_end_of_a_range_is_a_literal() -> None:
    symbols = [
        {"symbol": "y", "meaning": "a sum"},
        {"symbol": "x", "meaning": "x", "kind": "vector"},
    ]
    whole = formula(expression="y = sum(i=1..10, x_i)", symbols=symbols, sentences=["It adds 10."])
    assert dropped(verify(whole)) == []
    steps = [*STEPS, {"sentence": "So.", "expression": "sum(i=1..10, x)"}]
    given = [{"value": 1, "role": "given"}]
    item = exercise(symbols=X, prompt=["Take 1."], givens=given, solution=steps)
    assert ("e1", "uncomputed_number") in dropped(verify(item))


@pytest.mark.parametrize("literal", ["0.00001", "9" * 400])
def test_no_literal_is_too_small_or_large_to_check(literal: str) -> None:
    steps = [*STEPS, {"sentence": "So.", "expression": f"{literal} * x"}]
    item = exercise(symbols=X, solution=steps, records=[THIRDS])
    assert ("e1", "uncomputed_number") in dropped(verify(item))


def test_the_failing_sentence_of_an_item_is_logged_once_with_its_place() -> None:
    done = verify(quiz(options=options("7", "b", "c")))
    entries = [(e.original, e.rule, e.position) for e in done.log if e.original == "7"]
    assert entries == [("7", "uncomputed_number", 1)]
    assert len(done.log) == 7


def test_a_number_goes_with_the_row_that_backed_it() -> None:
    bound = {"form": "asymptotic", "case": "expected", "growing": ["n"], "distribution": "other"}
    lost = row("r1", "O(n^7)", **bound, distribution_text="Loops usually hold")
    done = verify(complexity(lost, row("r2"), sentences=["Turns.", "The power is 7."]))
    assert dropped(done) == [("c1", "unsupported_general"), ("c1", "uncomputed_number")]
    assert shown(done) == {"c1": ["Turns."]}


def test_a_total_goes_with_a_row_lost_late() -> None:
    bound = {"form": "asymptotic", "case": "expected", "growing": ["n"], "distribution": "other"}
    said = {**bound, "distribution_text": "Even turns"}
    lost = row("r1", "O(n)", **{**said, "distribution_text": "Loops usually hold"})
    total = row("r9", "O(n)", step="query.total", total_of=["r1", "r2"], **said)
    done = verify(complexity(lost, row("r2", "O(n)", **said), total))
    assert list(done.by_id["c1"].rows) == ["r2"]
    assert dropped(done) == [("c1", "unsupported_general"), ("c1", "complexity_invalid")]


def test_a_derivation_goes_with_a_formula_lost_late() -> None:
    done = verify(derivation(), formula(sentences=["It usually doubles."]))
    assert shown(done) == {}
    assert dropped(done)[0] == ("m1", "unsupported_general")
    assert set(dropped(done)[1:]) == {("v1", "block_incomplete")}


def test_the_support_check_comes_before_the_cap() -> None:
    """A claim the checker drops frees its quote for the next block."""
    outcome = CheckOutcome(not_stated=frozenset({("p0", 0)}))
    done = verify(B1, *QUOTES, finding(), finding("f3"), outcome=outcome)
    assert set(shown(done)) == {"b1", "p1", "f1", "f3"}


def test_a_reference_quote_over_the_cap_goes_and_its_sentence_stays() -> None:
    check = SentenceCheck(
        verdict="supports",
        passage_id=3,
        reference_quote=REFERENCE,
        char_start=0,
        char_end=len(REFERENCE),
    )
    names = [f"b{i}" for i in range(1, 5)]
    outcome = CheckOutcome(teaching={(n, 0): check for n in names})
    done = verify(*(prose(n) for n in names), outcome=outcome)
    supports = [done.by_id[n].units[0].support for n in names]
    assert [bool(s and s.support_records[0].reference_quote) for s in supports] == [
        True,
        True,
        True,
        False,
    ]
    assert {s.support for s in supports if s} == {"referenced"}


def test_a_dataset_is_never_excused_as_the_short_name() -> None:
    setup = {"datasets": ["GripLoop"], "metric": "slip", "compared": ["GripLoop"]}
    assert dropped(verify(B1, finding(short_name="GripLoop", setup=setup)))[0] == (
        "f1",
        "finding_fields",
    )
    fine = {**setup, "datasets": []}
    assert dropped(verify(B1, finding(short_name="GripLoop", setup=fine))) == []


def test_a_replaced_figure_may_not_break_the_plain_text_rule() -> None:
    inputs = {"a": [1, 2], "b": [-3, -4]}
    done = verify(example("12 is the product.", inputs=inputs, outputs=12))
    assert dropped(done) == [("x1", "computed_value"), ("x1", "plain_text")]


def test_written_counters_that_differ_are_logged() -> None:
    made = {"function": "dot", "counters": [{"step": "query.score", "value": 3}]}
    assert dropped(verify(example("A product.", **made))) == [("x1", "computed_value")]


def test_a_graph_is_a_layer_of_a_built_index() -> None:
    index: dict[str, Any] = {
        "function": "hnsw_build_trace",
        "precision": 2,
        "inputs": {
            "vectors": [[0, 0], [1, 0], [0, 1]],
            "M": 2,
            "ef_construction": 2,
            "seed": "s",
        },
    }
    made = block("x1", "graph", "example", records=[index], record=0, layer=0, sentences=["Links."])
    assert dropped(verify(made)) == []
    asked = {**index["inputs"], "query": [1, 1], "k": 1, "ef": 2}
    search = {**index, "function": "hnsw_search_trace", "inputs": asked}
    assert dropped(verify({**made, "records": [search]})) == []
    for wrong in ({"layer": 5}, {"record": 1}, {"records": [record()]}):
        assert dropped(verify({**made, **wrong})) == [("x1", "record_invalid")]


def test_a_library_lesson_knows_only_the_papers_it_names() -> None:
    course = scope()
    library = scope(
        base=replace(course.base, scope="library", course_paper_ids=frozenset(), exempt_names=())
    )
    assert dropped(verify(prose("b1", "Bo Reed ties."), within=library)) == []
    assert dropped(verify(prose("b1", "Bo Reed ties."))) == [("b1", "research_in_teaching")]
    credited = verify(prose("b1", "Ada Quill ties."), credits=[CREDIT], within=library)
    assert dropped(credited) == [("b1", "research_in_teaching")]
    with pytest.raises(ValueError, match="course cap"):
        verify(B1, within=library, quoted={})


def test_an_undeclared_symbol_in_an_exercise_keeps_its_rule() -> None:
    steps = [*STEPS, {"sentence": "So.", "expression": "x + w"}]
    assert ("e1", "undeclared_symbol") in dropped(verify(exercise(symbols=X, solution=steps)))
