"""V2-4a E5: assembly and completeness of format 3 (`contract_v2` 2.4 to 2.7, 5.8, 8.2)."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from app.learn.format3 import files
from app.learn.format3.assemble import assemble_lesson, lesson_bytes, lesson_hash
from app.learn.format3.document import LessonDocument, ShownGraph
from app.learn.format3.files import LabFile, OutlineEntry
from app.learn.format3.models import ELEMENTS, LessonFile
from app.learn.format3.verify import apply_checks, check_text, settle
from app.learn.verify import CheckOutcome
from tests import learn_v2_lesson as made
from tests.learn_v2_course import INDEX
from tests.learn_v2_lesson import block, finding, prose, quiz, record, research
from tests.learn_v2_world import LESSON, PAPER, RECORD, entry

Block = dict[str, Any]
_X = "research_exploration"
LABS = {
    "b4": {
        r: LabFile(path=f"x/{r}.py", sha256=r, text="") for r in ("starter", "solution", "tests")
    }
}


def assemble(
    *blocks: Block,
    credits: Any = (),
    terms: Any = (),
    outcome: CheckOutcome | None = None,
    **more: Any,
) -> LessonDocument:
    outline = OutlineEntry.model_validate(entry("Knots"))
    file = LessonFile.model_validate(
        {
            "key": LESSON,
            "title": "Knots",
            "writer": "development session",
            "credits": list(credits),
            "blocks": list(blocks),
            **more,
        }
    )
    glossary = {t: files.Term(term=t, home=LESSON) for t in terms}
    files.check_lesson(file, outline, glossary)
    verified = check_text(file, made.scope(), made.Found(), ranker=lambda r, q, p: sorted(p))
    apply_checks(verified, outcome, allow_listed_sources=(9,))
    settle(verified)
    return assemble_lesson(
        verified, entry=outline, entry_sha256="e", terms=list(terms), labs=LABS, version=1
    )


def by_id(lesson: LessonDocument, name: str) -> Any:
    return next(b for b in lesson.blocks if b.id == name)


# ------------------------------------------------------------------------- a whole lesson
def whole() -> list[Block]:
    """A lesson that lacks nothing."""

    def at(section: str, made: Block, *objectives: str, **more: Any) -> Block:
        tags = {"objectives": list(objectives)} if objectives else {}
        return {**made, "section": section, "mechanisms": ["m1"], **tags, **more}

    def ask(name: str, section: str, objective: str, **more: Any) -> Block:
        return {**quiz(name, objective=objective, **more), "section": section}

    def check(name: str, objective: str) -> Block:
        words = {"question": "Will it hold?", "answer": "It will.", "check_kind": "predict"}
        return block(name, "check", "practice", objective=objective, **words)

    def problem(name: str, objective: str, kind: str = "problem") -> Block:
        return {**made.exercise(objective=objective, exercise_type=kind), "id": name}

    def example(name: str) -> Block:
        return block(name, "example", "example", records=[record()], sentences=["It is 11."])

    picture = {
        "diagram_type": "flow",
        "nodes": [{"id": "bend", "text": "Bend it."}, {"id": "pull", "text": "Pull it."}],
        "edges": [{"from": "bend", "to": "pull"}],
    }
    rows = [{"label": "Loop", "cells": ["It grips."]}, {"label": "Hook", "cells": ["Weak."]}]
    deep, under = "deeper", "under_the_hood"
    cited = {"section": _X, "part": "R3", "links": [{"block": "t1", "relation": "illustrates"}]}
    cited["links"][0]["sentence"] = None  # type: ignore[index]

    def gap(part: str) -> Block:
        words = "No study is stored."
        return block(f"n{part[1]}", "gap", "gap", section=_X, part=part, missing=words)

    def recap(level: str) -> Block:
        return prose(f"z_{level}", section="summary", level=level, recap=True)

    def closing(objective: str, level: str) -> Block:
        return quiz(
            f"c{objective}", objective=objective, section="summary", level=level, closing=True
        )

    return [
        at("core", prose("b1"), "o1", "o2", duty=["D1"], element=["purpose"]),
        at("core", block("s1", "steps", sentences=["Bend it."]), duty=["D2"],
           element=["plain_steps"]),
        at("core", example("x1"), duty=["D3"], element=["worked_example"]),
        at("core", block("g1", "diagram", **picture), duty=["D4"], element=["visual"]),
        at("core", prose("b2", "A loop slips."), duty=["D5"], element=["failure"]),
        at("core", check("p1", "o1"), duty=["D6"], element=["check"]),
        ask("q1", "core", "o2"),
        at(deep, prose("t1", "Loops cost rope."), "o3", "o4", element=["trade_offs", "internals"]),
        at(deep, block("k1", "comparison", header=["Knot", "Hold"], rows=rows),
           element=["comparison"]),
        at(deep, example("x2"), element=["second_example"]),
        at(deep, check("p2", "o3")),
        at(deep, ask("q2", deep, "o4", item_type="diagnose"), element=["diagnosis"]),
        at(deep, problem("e1", "o3")),
        at(deep, problem("e2", "o4", "application")),
        at(under, prose("u1", "A loop bends."), "o5", "o6"),
        at(under, made.formula(), element=["formulation"]),
        at(under, made.derivation(), element=["derivation"]),
        at(under, made.complexity(), element=["complexity"]),
        at(under, made.code("d2", "def tie(rope):", "    return rope"), element=["full_code"]),
        at(under, block("s2", "steps", sentences=["Bend it."]), element=["walkthrough"]),
        at(under, {k: v for k, v in finding("f9").items() if k != "part"},
           element=["quantitative_results"]),
        at(under, problem("e3", "o5")),
        block("h1", "metadata", "metadata", section=_X, part="R1", paper_id=PAPER,
              fields=["title"]),
        research("h2", "Do loops hold in rain?", part="R2"),
        research("h3", **cited),
        made.other_finding("f1"),  # the cap allows three quotes of one paper
        gap("R5"), gap("R6"), gap("R7"), gap("R8"), gap("R9"),
        recap("core"), recap(deep), recap(under),
        closing("o1", "core"), closing("o2", "core"), closing("o3", deep), closing("o4", deep),
        closing("o5", under), closing("o6", under),
    ]  # fmt: skip


def absent(blocks: list[Block], **more: Any) -> list[tuple[str, str]]:
    return [(m.rule, m.id) for m in assemble(*blocks, **more).completeness]


def without(*names: str) -> list[Block]:
    return [b for b in whole() if b["id"] not in names]


def changed(name: str, **fields: Any) -> list[Block]:
    return [{**b, **fields} if b["id"] == name else b for b in whole()]


def test_a_whole_lesson_lacks_nothing() -> None:
    lesson = assemble(*whole())
    assert lesson.completeness == []
    assert not lesson.needs_review and lesson.needs_review_reasons == []
    assert {e for names in ELEMENTS.values() for e in names} == {
        e for b in lesson.blocks for e in b.element or ()
    }


@pytest.mark.parametrize(
    ("blocks", "expected"),
    [
        (without("u1"), [("objective_untaught", "o5"), ("objective_untaught", "o6")]),
        (without("s1"), [("duty_missing", "m1:D2"), ("element_missing", "m1:plain_steps")]),
        (without("g1"), [("duty_missing", "m1:D4"), ("element_missing", "m1:visual")]),
        (
            without("x1"),
            [
                ("duty_missing", "m1:D3"),
                ("element_missing", "m1:worked_example"),
                ("floor_missing", "m1:core:example"),
            ],
        ),
        (
            without("p1"),
            [
                ("duty_missing", "m1:D6"),
                ("element_missing", "m1:check"),
                ("floor_missing", "core:predict"),
            ],
        ),
        (without("q1"), [("floor_missing", "core:quiz")]),
        (without("e2"), [("floor_missing", "deeper:application")]),
        (without("e3"), [("floor_missing", "under_the_hood:problem")]),
        (without("co6"), [("objective_unassessed", "o6"), ("closing_missing", "o6"),
                          ("floor_missing", "under_the_hood:quiz")]),
        (changed("co6", item_type="recall"), [("objective_recall_only", "o6")]),
        (without("n6"), [("part_missing", "R6")]),
        (without("h1"), [("part_missing", "R1")]),
        (without("z_deeper"), [("recap_missing", "deeper")]),
        (without("h3"), [("part_missing", "R3"), ("deeper_evidence_missing", "deeper")]),
        # An `ask` of kind recall fills no duty.
        (changed("q2", item_type="recall"), [("element_missing", "m1:diagnosis")]),
    ],
)  # fmt: skip
def test_what_is_not_shown_is_listed(blocks: list[Block], expected: list[tuple[str, str]]) -> None:
    lesson = assemble(*blocks)
    assert [(m.rule, m.id) for m in lesson.completeness] == expected
    assert lesson.needs_review_reasons == ["incomplete"]


def test_what_was_dropped_counts_for_nothing() -> None:
    lost = changed("b1", sentences=["Bo Reed ties a knot."])  # and what links to it falls
    rules = {rule for rule, _ in absent(lost)}
    assert {"objective_untaught", "duty_missing", "element_missing", "part_missing"} <= rules


def test_a_waiver_stands_for_what_it_names() -> None:
    def waive(*targets: str) -> dict[str, Any]:
        reasons = [{"target": t, "reason": "nothing to draw"} for t in targets]
        return {"m1": {"credit": None, "not_applicable": reasons}}

    assert absent(without("g1"), mechanisms=waive("D4")) == []
    assert absent(without("g1"), mechanisms=waive("visual")) == [("duty_missing", "m1:D4")]


def test_a_gap_of_the_deeper_level_may_state_the_missing_evidence() -> None:
    blocks = without("h3")
    spot = next(i for i, b in enumerate(blocks) if b["id"] == "t1") + 1
    gap = block("n0", "gap", "gap", evidence=True, missing="No study is stored.")
    blocks.insert(spot, {**gap, "section": "deeper"})
    assert absent(blocks) == [("part_missing", "R3")]
    plain = {k: v for k, v in blocks[spot].items() if k not in ("evidence", "missing")}
    blocks[spot] = plain
    assert ("deeper_evidence_missing", "deeper") in absent(blocks)


def test_a_third_of_the_quizzes_may_ask_for_recall() -> None:
    blocks = whole()
    quizzes = [b for b in blocks if b["kind"] == "quiz"]
    assert len(quizzes) == 8
    for b in quizzes[2:4]:
        b["item_type"] = "recall"
    assert "recall_share" not in {rule for rule, _ in absent(blocks)}
    quizzes[4]["item_type"] = "recall"
    assert ("recall_share", "quiz") in absent(blocks)


def test_a_term_needs_its_shown_definition() -> None:
    said = {"text": "A bight is a bend.", "claim_class": "definition", "defines": "bight"}
    assert absent(whole(), terms=["bight"]) == [("term_undefined", "bight")]
    assert absent(changed("b1", sentences=["A loop holds.", said]), terms=["bight"]) == []


# --------------------------------------------------------------------- addresses and links
def test_addresses_close_up_after_a_drop() -> None:
    told = {"text": "A loop grips.", "sid": "s"}
    link = [{"block": "b1", "sentence": "s", "relation": "result_discussed"}]
    lesson = assemble(prose("b1", "Bo Reed ties.", told), finding(links=link))
    assert [s.text for s in by_id(lesson, "b1").sentences] == ["A loop grips."]
    assert [(x.block, x.sentence) for x in by_id(lesson, "f1").links] == [("b1", 0)]


def test_a_teaching_sentence_states_its_labels_and_others_do_not() -> None:
    both = {"text": "Papers differ.", "synthesis": True, "links": ["f1", "f2"]}
    lesson = assemble(prose("b1", "A loop holds.", both), quiz(), finding(), made.other_finding())
    plain, joined = by_id(lesson, "b1").sentences
    assert (plain.claim_class, plain.support, plain.support_checked) == (
        "explanation", "standard", False,
    )  # fmt: skip
    assert (plain.synthesis, plain.links) == (False, [])
    assert (joined.synthesis, joined.links) == (True, ["f1", "f2"])
    asked = by_id(lesson, "q1").sentences[0]
    assert (asked.claim_class, asked.support, asked.synthesis, asked.links) == (None,) * 4


def test_a_quote_is_the_stored_text() -> None:
    lesson = assemble(prose("b1"), finding(), research("h3"))
    for quote in (by_id(lesson, "f1").quotes[0], by_id(lesson, "h3")):
        text = made.SAID[quote.passage_id][1]
        assert quote.quote == text[quote.char_start : quote.char_end]
        assert quote.source_id == 9 and quote.abstract_sha256 is None


# ---------------------------------------------------------------------------- credits (8.2)
GRIP = {"name": "GripLoop", "source": PAPER}


def _lines(lesson: LessonDocument, name: str) -> list[list[tuple[str, bool, bool]]]:
    return [
        [(c.name, c.shown, c.line is not None) for c in s.credits or ()]
        for s in by_id(lesson, name).sentences
    ]


def test_the_first_occurrence_in_reading_order_has_the_line() -> None:
    lesson = assemble(
        prose("b1", "GripLoop holds a GripLoop.", "A loop holds."),
        prose("b2", "GripLoop slips."),
        credits=[GRIP],
    )
    assert _lines(lesson, "b1") == [[("GripLoop", True, True)], []]
    assert _lines(lesson, "b2") == [[("GripLoop", False, False)]]
    assert lesson.header.credits == []


def test_a_mechanism_s_credit_is_in_the_header() -> None:
    lesson = assemble(
        prose("b1", "GripLoop holds."), credits=[GRIP], mechanisms={"m1": {"credit": "GripLoop"}}
    )
    assert [(c.name, c.shown) for c in lesson.header.credits] == [("GripLoop", True)]
    assert _lines(lesson, "b1") == [[("GripLoop", False, False)]]


def test_a_followed_source_is_shown_with_its_block() -> None:
    follow = {"name": "Oldknot", "source": RECORD, "relation": "follows"}
    code = made.code("d1", "def tie(rope):", "    return rope")
    lesson = assemble(
        prose("b1", "A loop holds.", "It grips."),
        code,
        credits=[{**follow, "block": "b1"}, {**follow, "block": "d1"}],
    )
    assert _lines(lesson, "b1") == [[("Oldknot", True, True)], []]
    assert [(c.name, c.relation, c.shown) for c in by_id(lesson, "d1").credits] == [
        ("Oldknot", "follows", True)
    ]
    assert lesson.footer.credits == lesson.footer.record_credits == 1


# ------------------------------------------------------------------------ header and footer
def test_the_header_lists_agree_with_the_tags() -> None:
    lesson = assemble(*whole())
    for objective in lesson.header.objectives:
        tagged = [b.id for b in lesson.blocks if objective.id in b.objectives]
        assert sorted([*objective.taught_by, *objective.assessed_by]) == sorted(tagged)
        practice = [b.id for b in lesson.blocks if b.label == "practice"]
        assert set(objective.assessed_by) <= set(practice)
        assert not set(objective.taught_by) & set(practice)


def test_the_footer_counts_what_is_shown() -> None:
    lesson = assemble(prose("b1"), quiz(), finding(), made.other_finding(), made.disagreement())
    footer = lesson.footer
    assert (footer.papers, footer.quotes, footer.findings) == (2, 2, 2)
    assert (footer.teaching_standard, footer.practice_items, footer.gaps) == (2, 1, 0)
    assert footer.review_state == "not_reviewed" and lesson.support_state == "not_checked"


def test_reading_time_leaves_practice_out() -> None:
    words = " ".join(["rope"] * 179)
    lesson = assemble(prose("b1", f"A {words}."), quiz(), {**quiz("q2"), "question": f"{words}?"})
    assert lesson.header.time_estimate.reading_minutes == 1
    assert lesson.header.time_estimate.practice_minutes == 2
    lesson = assemble(prose("b1", f"A {words}.", "A loop."))
    assert lesson.header.time_estimate.reading_minutes == 2


def test_many_dropped_counts_code_and_rows_too() -> None:
    kept = [prose(f"b{i}", "A loop holds.", "It grips.") for i in range(4)]
    bad = made.code("d1", "def tie(rope):", "    return undefined_name(rope)")
    assert "many_dropped" not in assemble(*kept, bad).needs_review_reasons  # 2 of 10
    longer = made.code("d1", "def tie(rope):", "    x = 1", "    return undefined_name(rope)")
    assert "many_dropped" in assemble(*kept, longer).needs_review_reasons  # 3 of 11
    rows = [made.row("r1"), made.row("r2", "zz"), made.row("r3", "zz"), made.row("r4", "zz")]
    lesson = assemble(*kept, made.complexity(*rows))
    assert [r.id for r in by_id(lesson, "c1").rows] == ["r1"]
    assert "many_dropped" in lesson.needs_review_reasons  # 3 of 13
    assert "no_core_teaching" not in lesson.needs_review_reasons
    assert "no_core_teaching" in assemble(quiz()).needs_review_reasons


# ------------------------------------------------------------------------------- computed
def test_a_visual_holds_the_rounded_values() -> None:
    pooled = {"function": "mean_pool", "inputs": {"tokens": [[1], [1], [0]]}, "precision": 2}
    path = {"record": 0, "path": "/outputs/pooled/0"}
    lesson = assemble(
        block(
            "x1",
            "plot",
            "example",
            records=[pooled],
            plot_type="bar",
            x_label="a",
            y_label="b",
            series=[{"name": "one", "points": [{"x": path, "y": path}]}],
            sentences=["A point."],
        )  # fmt: skip
    )
    plot = by_id(lesson, "x1")
    assert plot.records[0].outputs["pooled"] == [0.67]
    assert plot.series[0].points[0].y.value == 0.67


def test_a_graph_numbers_the_visits_of_its_layer() -> None:
    drawn = block("x1", "graph", "example", records=[INDEX], record=0, layer=0, sentences=["See."])
    graph = by_id(assemble(drawn), "x1")
    assert isinstance(graph, ShownGraph)
    assert [n["id"] for n in graph.nodes] == [0, 1, 2]
    assert sorted(n["visited"] for n in graph.nodes) == [1, 2, 3]
    assert graph.edges == sorted(graph.edges)
    built = copy.deepcopy(INDEX)
    built["function"] = "hnsw_build_trace"
    built["inputs"] = {k: v for k, v in INDEX["inputs"].items() if k not in ("query", "k", "ef")}
    graph = by_id(assemble({**drawn, "records": [built]}), "x1")
    assert {n["visited"] for n in graph.nodes} == {None}


# ---------------------------------------------------------------------- canonical form (1.5)
def test_the_hash_leaves_out_what_may_change_on_its_own() -> None:
    lesson = assemble(*whole())
    review = lesson.footer.model_copy(update={"review_state": "reviewed"})
    assert lesson_hash(lesson.model_copy(update={"review": 7, "footer": review})) == lesson_hash(
        lesson
    )
    assert lesson_hash(lesson.model_copy(update={"title": "Other"})) != lesson_hash(lesson)
    parsed = LessonDocument.model_validate_json(lesson.model_dump_json())
    assert parsed == lesson and lesson_bytes(parsed) == lesson_bytes(lesson)
