"""The files of a format 3 course: every load error of `contract_v2` 1.4 (V2-4a, E3).

`NoLandscape`, `NoCoursePapers` and `ReservedTopicSlug` need the database, so the stage raises
them (E5). The contents are made up."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.learn.format3 import files as f
from app.learn.format3.credits import CreditSource
from app.learn.verify import Detector, NameLists
from tests.learn_v2_world import (
    COURSE_OUTLINE,
    LAB,
    LESSON,
    LESSON_FILE,
    PAPER,
    SHARED,
    SHARED_FILE,
    entry,
    finding,
    prose,
    quiz,
    read,
    world,
    write,
)

World = dict[str, Any]
Change = Callable[[World], Any]
GLOSSARY = "courses/boats/glossary_v2.yaml"
NOTATION = "courses/boats/notation_v2.yaml"
LIBRARY_OUTLINE = "curriculum/outline_v2.yaml"
RECORDS = "curriculum/credit_records.yaml"
PAPERS = "curriculum/reference_papers.yaml"


def test_a_valid_course_loads(tmp_path: Path) -> None:
    course = read(tmp_path)
    assert list(course.lessons) == [SHARED, LESSON]
    assert course.entries[LESSON].objectives[0].text == "Describe a knot in a rope."
    assert course.lessons[LESSON].mechanisms["m1"].credit == "GripLoop"
    assert [t.term for t in course.library_terms + course.course_terms] == ["yarn", "bight"]
    assert course.labs[LESSON, "b4"]["tests"].path == LAB + "test_lab.py"
    assert course.unavailable == ()


def test_every_file_read_is_hashed(tmp_path: Path) -> None:
    contents = world()
    course = read(tmp_path, contents)
    assert set(course.sha256) == set(contents)
    for path, digest in course.sha256.items():
        assert digest == hashlib.sha256((tmp_path / path).read_bytes()).hexdigest()
    assert course.outline_sha256 == {
        "library": course.sha256[LIBRARY_OUTLINE],
        "course": course.sha256[COURSE_OUTLINE],
    }


def test_an_entry_hash_changes_with_its_own_entry_only(tmp_path: Path) -> None:
    before = read(tmp_path / "a").entry_sha256
    contents = world()
    contents[COURSE_OUTLINE]["lessons"][LESSON]["mechanisms"][0]["name"] = "Another loop"
    after = read(tmp_path / "b", contents).entry_sha256
    assert before[SHARED] == after[SHARED] and before[LESSON] != after[LESSON]


def test_optional_files_may_be_missing(tmp_path: Path) -> None:
    contents = world()
    contents[LESSON_FILE]["blocks"][0]["sentences"][0].pop("defines")
    for path in (GLOSSARY, NOTATION, RECORDS, PAPERS):
        del contents[path]
    course = read(tmp_path, contents)
    assert course.course_terms == () and course.credit_records == ()


def test_an_entry_with_no_file_is_an_unwritten_lesson(tmp_path: Path) -> None:
    contents = world()
    del contents[LESSON_FILE]
    course = read(tmp_path, contents)
    assert LESSON in course.entries and LESSON not in course.lessons


def test_a_required_library_lesson_is_read_though_not_listed(tmp_path: Path) -> None:
    contents = world()
    contents[COURSE_OUTLINE]["parts"] = {"p02": [LESSON]}
    assert SHARED in read(tmp_path / "a", contents).lessons
    del contents[SHARED_FILE]
    assert read(tmp_path / "b", contents).unavailable == (SHARED,)


@pytest.mark.parametrize("line", ["GripLoop, by us", None])
def test_a_credit_with_a_written_line_loads_and_credits_nothing(
    tmp_path: Path, line: str | None
) -> None:
    contents = world()
    contents[LESSON_FILE]["credits"].append({"name": "Hitch", "source": PAPER, "line": line})
    lesson = read(tmp_path, contents).lessons[LESSON]
    assert [c.name for c in lesson.credits] == ["GripLoop", "Hitch"]
    assert [c.name for c in lesson.held_credits] == ["GripLoop"]


def test_code_of_a_prerequisite_lesson_may_be_counted(tmp_path: Path) -> None:
    contents = world()
    blocks = contents[LESSON_FILE]["blocks"]
    contents[SHARED_FILE]["blocks"].append({**blocks[1], "id": "a2"})
    blocks[4]["code_block"] = {"block": "library/ropes#a2", "function": "tie"}
    assert LESSON in read(tmp_path / "a", contents).lessons
    blocks[4]["code_block"]["block"] = "library/ropes#a9"
    with pytest.raises(f.LessonFileError, match="a9"):
        read(tmp_path / "b", contents)


@pytest.mark.parametrize(
    "change",
    [
        lambda b: b[5].update(paper_id="2101.00001v2"),
        lambda b: b[5]["quotes"][0].update(char_start=-1),
        lambda b: b[4].update(code_block={"block": "b1", "function": "tie"}),
        lambda b: b[2].update(options=quiz("x")["options"][:2]),
        lambda b: b.insert(6, {**R6, "rows": [[{"text": "x", "source": {"block": "b1"}}]]}),
        lambda b: b.insert(6, {**CLASH, "findings": ["b6", "b1"]}),
    ],
    ids=["paper", "offset", "code", "options", "cell", "disagreement"],
)
def test_what_the_verifier_drops_still_loads(tmp_path: Path, change: Change) -> None:
    contents = world()
    change(contents[LESSON_FILE]["blocks"])
    assert LESSON in read(tmp_path, contents).lessons


# --------------------------------------------------------------------------- the errors
def _set(path: str, *keys: Any, to: Any) -> Change:
    def change(contents: World) -> None:
        target = contents[path]
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = to

    return change


def _drop(path: str) -> Change:
    return lambda contents: contents.pop(path)


def _entry(*keys: Any, to: Any) -> Change:
    return _set(COURSE_OUTLINE, "lessons", LESSON, *keys, to=to)


def _lesson(*keys: Any, to: Any) -> Change:
    return _set(LESSON_FILE, *keys, to=to)


def _block(at: int, **fields: Any) -> Change:
    return lambda contents: contents[LESSON_FILE]["blocks"][at].update(fields)


def _add(block: dict[str, Any], at: int = 1) -> Change:
    return lambda contents: contents[LESSON_FILE]["blocks"].insert(at, block)


def _both(*changes: Change) -> Change:
    return lambda contents: [change(contents) for change in changes]


def _follow(block: str = "b1") -> Change:
    credit = {"name": "GripLoop", "source": PAPER, "relation": "follows", "block": block}
    return _both(_lesson("credits", to=[credit]), _lesson("mechanisms", to={}))


OBJECTIVE = ("objectives", 0)
OUTLINE_ERRORS: dict[str, tuple[Change, str]] = {
    "unknown key": (_entry("note", to="x"), "note"),
    "wrong topic": (_set(COURSE_OUTLINE, "topic", to="cars"), "topic"),
    "unknown part": (_set(COURSE_OUTLINE, "parts", "p99", to=[]), "p99"),
    "listed twice": (_set(COURSE_OUTLINE, "parts", "p03", to=[LESSON]), "listed twice"),
    "listed with no entry": (_set(COURSE_OUTLINE, "parts", "p03", to=["boats/oars"]), "no entry"),
    "path in a key": (_set(COURSE_OUTLINE, "lessons", "boats/../x", to=entry("X")), "is not"),
    "library entry in the course": (
        _set(COURSE_OUTLINE, "lessons", SHARED, to=entry("Ropes")),
        "is not",
    ),
    "library entry of no concept": (
        _set(LIBRARY_OUTLINE, "lessons", "library/sails", to=entry("Sails")),
        "concept slug",
    ),
    "library outline with parts": (_set(LIBRARY_OUTLINE, "parts", to={}), "parts"),
    "no library outline": (_drop(LIBRARY_OUTLINE), "no such file"),
    "split from no key": (_entry("split_from", to="knots"), "split_from"),
    "objective id": (_entry(*OBJECTIVE, "id", to="x1"), "id"),
    "objective id twice": (_entry(*OBJECTIVE, "id", to="o2"), "twice"),
    "too few objectives": (_entry("objectives", to=entry("K")["objectives"][1:]), "2 to 5"),
    "too many objectives": (
        _entry(
            "objectives",
            to=[
                *entry("K")["objectives"],
                *({**entry("K")["objectives"][0], "id": f"o{i}"} for i in range(10, 14)),
            ],
        ),
        "2 to 5",
    ),
    "mechanism id twice": (_entry("mechanisms", to=entry("K")["mechanisms"] * 2), "twice"),
    "verb of another level": (_entry(*OBJECTIVE, "verb", to="derive"), "not a verb"),
    "leading words": (_entry(*OBJECTIVE, "text", to="Show a knot."), "starts with"),
    "longer first word": (_entry(*OBJECTIVE, "text", to="Describes a knot."), "starts with"),
    "banned verb": (_entry(*OBJECTIVE, "text", to="Describe and understand a knot."), "banned"),
    "two sentences": (_entry(*OBJECTIVE, "text", to="Describe a knot. Tie a rope."), "one sent"),
    "explain why at Core": (
        _both(
            _entry(*OBJECTIVE, "verb", to="explain_plain"),
            _entry(*OBJECTIVE, "text", to="Explain why a knot holds."),
        ),
        "Explain why",
    ),
    "hedge": (_entry(*OBJECTIVE, "text", to="Describe the best knot."), "generality"),
    "reporting": (_entry(*OBJECTIVE, "text", to="Describe what researchers tie."), "research"),
    "research number": (_entry(*OBJECTIVE, "text", to="Describe a 45% stronger knot."), "item"),
    "link in a title": (_entry("title", to="Knots https://x.example"), "title"),
    "objective of no mechanism": (_entry(*OBJECTIVE, "mechanisms", to=["m9"]), "m9"),
    "no mechanism": (_entry("mechanisms", to=[]), "mechanisms"),
    "four mechanisms": (
        _entry("mechanisms", to=[{"id": f"m{i}", "name": "Loop"} for i in range(1, 5)]),
        "mechanisms",
    ),
    "markup in a mechanism": (_entry("mechanisms", 0, "name", to="<b>Loop</b>"), "name"),
    "required library lesson with no entry": (
        _both(
            _set(LIBRARY_OUTLINE, "lessons", to={}),
            _set(COURSE_OUTLINE, "parts", to={"p02": [LESSON]}),
            _set("curriculum/glossary_v2.yaml", "terms", to=[]),
        ),
        "no entry",
    ),
}


def _defining(text: str, term: str) -> dict[str, Any]:
    return {"text": text, "sid": "s1", "claim_class": "definition", "defines": term}


RESEARCH = {"section": "research_exploration", "part": "R5"}
GAP = {"id": "x", "section": "core", "label": "gap", "kind": "gap"}
CLASH = {
    "id": "d1",
    "section": "research_exploration",
    "part": "R7",
    "label": "research",
    "kind": "disagreement",
    "findings": ["b6", "b6"],
    "sentence": {"text": "They differ.", "claim_class": "explanation"},
    "links": [{"block": "b1", "relation": "qualifies"}],
}
LINK = {"block": "b1", "sentence": "s1", "relation": "supports"}
NONE = {"tie": {"none": "only a helper"}}
R6 = {
    "id": "t1",
    "section": "research_exploration",
    "part": "R6",
    "label": "research",
    "kind": "comparison",
    "header": ["Knot", "Held"],
    "row_labels": ["Loop"],
    "rows": [[{"text": "Loops held.", "source": {"block": "b6", "quote": 0}}]],
    "links": [LINK],
}


def _library_requires(contents: World) -> None:
    concept = {**contents["curriculum/concepts.yaml"]["concepts"][0], "slug": "yarn"}
    contents["curriculum/concepts.yaml"]["concepts"].append(concept)
    contents[LIBRARY_OUTLINE]["lessons"]["library/yarn"] = entry("Yarn")
    contents["curriculum/lessons_v2/yarn.yaml"] = {
        **contents[SHARED_FILE],
        "key": "library/yarn",
        "title": "Yarn",
        "prerequisites": ["library/ropes"],
    }
    contents[SHARED_FILE]["prerequisites"] = ["library/yarn"]


def _two_sources(contents: World) -> None:
    contents[SHARED_FILE]["credits"] = [{"name": "GripLoop", "source": "2101.00002"}]


LESSON_ERRORS: dict[str, tuple[Change, str]] = {
    # The file (12).
    "unknown key": (_lesson("summary", to="x"), "summary"),
    "a field code fills": (_block(6, **{"credits": []}), "credits"),
    "another writer": (_lesson("writer", to="a model"), "writer"),
    "another key": (_lesson("key", to="boats/oars"), "key"),
    "another title": (_lesson("title", to="Knot"), "title"),
    "no blocks": (_lesson("blocks", to=[]), "blocks"),
    "block id twice": (_block(1, id="b1"), "twice"),
    "unknown kind": (_block(0, kind="poem"), "kind"),
    "number for text": (_block(0, sentences=[5]), "sentences"),
    "text for a number": (
        _add(finding("x", quotes=[{**finding("x")["quotes"][0], "char_end": "1"}]), 6),
        "char_end",
    ),  # noqa: E501
    "undeclared mechanism entry": (_lesson("mechanisms", "m2", to={}), "m2"),
    # Sections, labels, levels, parts (2.1 to 2.3).
    "section out of order": (_block(0, section="deeper"), "comes after"),
    "kind not in the section": (_add(quiz("x", section="header"), 0), "not allowed"),
    "label not of the kind": (_block(1, label="rule_of_thumb"), "not allowed"),
    "level outside the summary": (_block(0, level="core"), "level"),
    "no level in the summary": (_block(6, level=None), "level"),
    "part outside research": (_block(0, part="R1"), "part"),
    "no part in research": (_block(5, part=None), "part"),
    "unknown part": (_block(5, part="R10"), "part"),
    "kind in another part": (_add({**R6, "part": "R4"}, 6), "R6"),
    "recap in a level": (_block(0, recap=True), "recap"),
    "second recap": (_add(prose("x", section="summary", level="core", recap=True), 7), "second"),
    "closing in a level": (_block(2, closing=True), "closing"),
    "summary item not closing": (_block(7, closing=False), "closing"),
    # Tags (2.7).
    "undeclared mechanism": (_block(0, mechanisms=["m2"]), "m2"),
    "undeclared objective": (_block(0, objectives=["o9"]), "o9"),
    "item with no objective": (_block(2, objective=None), "exactly one"),
    "item with two objectives": (_block(2, objectives=["o1", "o2"]), "one"),
    "objective of another level": (_block(2, objective="o3"), "level"),
    "unknown duty": (_block(0, mechanisms=["m1"], duty=["D7"]), "duty"),
    "unknown element": (_block(0, mechanisms=["m1"], element=["glow"]), "element"),
    "element of another level": (_block(0, mechanisms=["m1"], element=["internals"]), "level"),
    "duty with no mechanism": (_block(0, duty=["D1"]), "mechanism"),
    "waived duty": (
        _lesson("mechanisms", "m1", "not_applicable", 0, "target", to="D1"),
        "may not",
    ),
    "short reason": (
        _lesson("mechanisms", "m1", "not_applicable", 0, "reason", to="no need"),
        "three words",
    ),
    "hedge in a reason": (
        _lesson("mechanisms", "m1", "not_applicable", 0, "reason", to="it is usually clear"),
        "generality",
    ),
    # Sentences (2.4).
    "no claim class": (_add(prose("x", claim_class=None)), "claim_class"),
    "class outside Teaching": (
        _block(2, question={"text": "Which?", "claim_class": "definition"}),
        "Teaching",
    ),
    "default class outside Teaching": (_block(2, claim_class="definition"), "claim_class"),
    "sid twice": (
        _add(prose("x", sentences=[{"text": "A.", "sid": "s"}, {"text": "B.", "sid": "s"}])),
        "twice",
    ),
    "links on a plain sentence": (
        _add(prose("x", sentences=[{"text": "A.", "links": ["b6"]}])),
        "synthesis",
    ),  # noqa: E501
    # Links and references (7.1, 7.3, 7.4, 3.6).
    "unknown relation": (_block(5, links=[{**LINK, "relation": "proves"}]), "relation"),
    "unknown link block": (_block(5, links=[{**LINK, "block": "b99"}]), "b99"),
    "unknown sid": (_block(5, links=[{**LINK, "sentence": "s9"}]), "s9"),
    "code of no block": (_block(4, code_block={"block": "b77", "function": "tie"}), "b77"),
    "code of another lesson": (
        _block(4, code_block={"block": "boats/oars#b2", "function": "tie"}),
        "prerequisite",
    ),
    "function declared none": (_block(1, implements=NONE), "none"),
    "synthesis on no block": (
        _add(prose("x", sentences=[{"text": "A.", "synthesis": True, "links": ["b99"]}])),
        "b99",
    ),
    "cell from no block": (
        _add({**R6, "rows": [[{"text": "x", "source": {"block": "b99"}}]]}, 6),
        "b99",
    ),
    "disagreement of no block": (_add({**CLASH, "findings": ["b6", "b99"]}, 6), "b99"),
    "final of no block": (
        _add(
            {
                "id": "x",
                "section": "core",
                "label": "teaching",
                "claim_class": "explanation",
                "kind": "derivation",
                "steps": [{"expression": "n", "justification": "Given."}] * 2,
                "final": {"block": "b99"},
            }
        ),
        "b99",
    ),
    "sentence fields in a header of R6": (
        _add({**R6, "header": [{"text": "Knot", "sid": "s"}, "Held"]}, 6),
        "plain text",
    ),
    # Gaps (5.7).
    "evidence on a part's Gap": (_add({**GAP, **RESEARCH, "evidence": True}, 6), "evidence"),
    "missing with no evidence": (_add({**GAP, "missing": "tests"}), "missing"),
    "part Gap with nothing missing": (
        _add(
            {
                "id": "x",
                "section": "research_exploration",
                "part": "R5",
                "label": "gap",
                "kind": "gap",
            },
            6,
        ),  # noqa: E501
        "missing",
    ),
    "number in missing": (
        _add(
            {
                "id": "x",
                "section": "core",
                "label": "gap",
                "kind": "gap",
                "evidence": True,
                "missing": "The 3 tests",
            }
        ),  # noqa: E501
        "number",
    ),
    # Credits (8.1).
    "two sources in the lesson": (
        _lesson(
            "credits",
            to=[{"name": "GripLoop", "source": s} for s in (PAPER, "2101.00002")],
        ),
        "two sources",
    ),
    "two sources in the course": (_two_sources, "credited to"),
    "source of no known form": (_lesson("credits", 0, "source", to="W77"), "source"),
    "mechanism of no credit": (_lesson("credits", to=[]), "GripLoop"),
    "follows with no block": (_lesson("credits", 0, "relation", to="follows"), "block"),
    "follows on no block": (_follow("b99"), "b99"),
    **{
        f"follows named in {where}": (_both(_follow(), change), "follows")
        for where, change in {
            "code": _block(1, lines=["def tie(rope):", "    return GripLoop"]),
            "a short name": _block(5, short_name="GripLoop"),
            "a quote": _block(5, quotes=[{**finding("x")["quotes"][0], "quote": "A GripLoop"}]),
            "a lab": lambda c: c.update({LAB + "starter.py": "# GripLoop\n"}),
            "a title": _both(_entry("title", to="GripLoop"), _lesson("title", to="GripLoop")),
        }.items()
    },
    "mechanism credited by a written line": (_lesson("credits", 0, "line", to="x"), "GripLoop"),
    "markup in a credited name": (_lesson("credits", 0, "name", to="Grip\nLoop"), "name"),
    "concept id that is no slug": (_lesson("concept_ids", to=["<b>"]), "concept_ids"),
    "waived twice": (
        _lesson(
            "mechanisms",
            "m1",
            "not_applicable",
            to=[{"target": "visual", "reason": "nothing to draw"}] * 2,
        ),
        "twice",
    ),
    "follows that is named": (
        _both(
            _add(prose("x", "A GripLoop holds.")),
            _lesson(
                "credits",
                to=[{"name": "GripLoop", "source": PAPER, "relation": "follows", "block": "b1"}],
            ),  # noqa: E501
            _lesson("mechanisms", to={}),
        ),
        "follows",
    ),
    # Terms (10.1).
    "defines no term": (_block(0, sentences=[_defining("A knot.", "knot")]), "glossary"),
    "defines another lesson's term": (
        _block(0, sentences=[_defining("A yarn.", "yarn")]),
        "home",
    ),
    "defined twice": (_add(prose("x", sentences=[_defining("A bight.", "bight")])), "second"),
    "defines without the term": (_block(0, sentences=[_defining("A bend.", "bight")]), "hold"),
    "defines outside a definition": (
        _block(0, sentences=[{**_defining("A bight.", "bight"), "claim_class": "explanation"}]),
        "definition",
    ),
    # Prerequisites (C11, C12).
    "unknown prerequisite": (_lesson("prerequisites", to=["library/sails"]), "sails"),
    "later prerequisite": (
        _set(COURSE_OUTLINE, "parts", to={"p01": [LESSON], "p02": [SHARED]}),
        "later",
    ),
    "library lesson that needs a topic lesson": (
        _set(SHARED_FILE, "prerequisites", to=[LESSON]),
        "unknown prerequisite",
    ),
    "cycle": (_library_requires, "cycle"),
    # Labs (6.6).
    "missing lab file": (_drop(LAB + "test_lab.py"), "no such file"),
    "path in a lab id": (_block(3, lab_id="../x"), "lab_id"),
    "link in a lab": (lambda c: c.update({LAB + "solution.py": "# http://x"}), "link"),
    "lab that does not parse": (lambda c: c.update({LAB + "solution.py": "def ("}), "Python"),
    "lab outside the standard library": (
        lambda c: c.update({LAB + "solution.py": "import numpy"}),
        "numpy",
    ),
    "solution that imports the lab": (
        lambda c: c.update({LAB + "solution.py": "import lab"}),
        "lab",
    ),
}

GLOSSARY_ERRORS: dict[str, tuple[Change, str]] = {
    "unknown key": (_set(GLOSSARY, "note", to="x"), "note"),
    "no library glossary": (_drop("curriculum/glossary_v2.yaml"), "no such file"),
    "no library notation": (_drop("curriculum/notation_v2.yaml"), "no such file"),
    "home in another file": (_set(GLOSSARY, "terms", 0, "home", to=SHARED), "no lesson"),
    "term twice": (_set(GLOSSARY, "terms", 0, "term", to="Yarn"), "twice"),
    "variant twice": (_set(GLOSSARY, "terms", 0, "variants", to=["YARN"]), "twice"),
    "markup in a term": (_set(GLOSSARY, "terms", 0, "term", to="<i>bight</i>"), "bight"),
    "symbol in both tables": (_set(NOTATION, "symbols", 0, "symbol", to="n"), "twice"),
    "not a symbol": (_set(NOTATION, "symbols", 0, "symbol", to="r+1"), "unexpected"),
    "unknown symbol kind": (_set(NOTATION, "symbols", 0, "kind", to="knot"), "kind"),
    "hedge in a meaning": (_set(NOTATION, "symbols", 0, "meaning", to="usual best radius"), "best"),
}


def _record(number: int) -> dict[str, Any]:
    name = f"openalex:W{number}"
    return {"record_id": name, "names": ["Oldknot"], "reason": "a book", "reviewed": True}


LIST_ERRORS: dict[str, tuple[Change, str]] = {
    "record id": (_set(RECORDS, "records", 0, "record_id", to="W77"), "record_id"),
    "record with no names": (_set(RECORDS, "records", 0, "names", to=[]), "names"),
    "record twice": (lambda c: c[RECORDS]["records"].append(c[RECORDS]["records"][0]), "twice"),
    "paper twice": (lambda c: c[PAPERS]["papers"].append(c[PAPERS]["papers"][0]), "twice"),
    "too many records": (
        _set(RECORDS, "records", to=[_record(i) for i in range(31)]),
        "records",
    ),
    "markup in a record's name": (_set(RECORDS, "records", 0, "names", to=["<b>"]), "names"),
    "paper id": (_set(PAPERS, "papers", 0, "arxiv_id", to="W1"), "arxiv_id"),
    "too many papers": (
        _set(
            PAPERS,
            "papers",
            to=[{"arxiv_id": f"2101.{i:05}", "reason": "r", "reviewed": True} for i in range(31)],
        ),  # noqa: E501
        "papers",
    ),
}

CASES = [
    pytest.param(error, change, match, id=f"{error.__name__}: {name}")
    for error, table in (
        (f.OutlineFileError, OUTLINE_ERRORS),
        (f.LessonFileError, LESSON_ERRORS),
        (f.GlossaryFileError, GLOSSARY_ERRORS),
        (f.ListFileError, LIST_ERRORS),
        (f.MissingOutline, {"no course outline": (_drop(COURSE_OUTLINE), "no such file")}),
        (
            f.LibraryFileError,
            {
                "no library": (_drop("curriculum/concepts.yaml"), "no such file"),
                "bad library": (_set("curriculum/concepts.yaml", "concepts", to=[{}]), "concept"),
            },
        ),
    )
    for name, (change, match) in table.items()
]


@pytest.mark.parametrize(("error", "change", "match"), CASES)
def test_a_bad_file_is_refused_and_nothing_is_written(
    tmp_path: Path, error: type[f.CourseFileError], change: Change, match: str
) -> None:
    contents = world()
    change(contents)
    reader = write(tmp_path, contents)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    with pytest.raises(f.CourseFileError, match=match) as caught:
        f.read_course(reader, "boats")
    assert type(caught.value) is error
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("text", ["a: [", "a: &x [*x]"])
@pytest.mark.parametrize(
    ("path", "error"),
    [
        ("curriculum/concepts.yaml", f.LibraryFileError),
        (COURSE_OUTLINE, f.OutlineFileError),
        (LIBRARY_OUTLINE, f.OutlineFileError),
        (GLOSSARY, f.GlossaryFileError),
        (NOTATION, f.GlossaryFileError),
        (LESSON_FILE, f.LessonFileError),
        (RECORDS, f.ListFileError),
        (PAPERS, f.ListFileError),
    ],
)
def test_a_file_that_is_not_yaml_gives_its_own_error(
    tmp_path: Path, path: str, error: type[f.CourseFileError], text: str
) -> None:
    contents = world()
    contents[path] = text
    with pytest.raises(error, match="not valid YAML"):
        read(tmp_path, contents)


@pytest.mark.parametrize(
    "data",
    [
        b"# coding: raw_unicode_escape\n# \\u000aimport requests\n",
        b"#\r# coding: utf-7\n",
        b"# coding: latin-1\n",
        b"# coding: nothing\n",
        b"\xef\xbb\xbfx = 1\n",
        b"x = '\xff'\n",
        "x = 1  # \u202e\n".encode(),
        b"x = 1  # \x1b[2J\n",
        b"# a\rimport requests\n",
    ],
    ids=[
        "escape",
        "utf-7",
        "latin-1",
        "unknown",
        "mark",
        "bytes",
        "direction",
        "escape-code",
        "return",
    ],  # noqa: E501
)
def test_a_lab_reads_the_same_to_python_and_to_a_person(tmp_path: Path, data: bytes) -> None:
    reader = write(tmp_path, world())
    (tmp_path / LAB / "starter.py").write_bytes(data)
    with pytest.raises(f.LessonFileError, match=r"starter\.py"):
        f.read_course(reader, "boats")


def test_a_lab_may_declare_utf_8_and_use_windows_line_ends(tmp_path: Path) -> None:
    reader = write(tmp_path, world())
    (tmp_path / LAB / "starter.py").write_bytes(b"# coding: utf-8\r\nx = 1\r\n")
    assert LESSON in f.read_course(reader, "boats").lessons


def test_an_error_text_is_short_and_printable() -> None:
    text = str(f.LessonFileError("a \x1b[2J\n" + "b" * 5000))
    assert text.isprintable() and len(text) < 600


@pytest.mark.parametrize("topic", ["library", "../boats", "", "Boats"])
def test_a_topic_that_is_no_slug_reads_no_file(tmp_path: Path, topic: str) -> None:
    reader = write(tmp_path, world())
    with pytest.raises(f.OutlineFileError):
        f.read_course(reader, topic)
    assert reader.asked == []


def test_a_linked_lab_file_is_refused(tmp_path: Path) -> None:
    reader = write(tmp_path, world())
    (tmp_path / "elsewhere.py").write_text("x = 1", "utf-8")
    (tmp_path / LAB / "solution.py").unlink()
    (tmp_path / LAB / "solution.py").symlink_to(tmp_path / "elsewhere.py")
    with pytest.raises(f.LessonFileError, match="a link"):
        f.read_course(reader, "boats")


def test_a_lab_is_never_run(tmp_path: Path) -> None:
    contents = world()
    contents[LAB + "solution.py"] = f"open({str(tmp_path / 'ran')!r}, 'w')\n"
    read(tmp_path, contents)
    assert not (tmp_path / "ran").exists()


# --------------------------------------------------------------------------------- YAML
@pytest.mark.parametrize(
    "text",
    [
        "a: &x [*x]",
        "a: &x [1]\nb: *x",
        "a: 1\na: 2",
        "1: a",
        "? [a]\n: b",
        "a: 2024-01-01",
        "a: 2024-13-45",
        "a: .nan",
        "a: -.inf",
        "a: 0x" + "f" * 5000,
        "a: " + "9" * 5000,
        "a: 1" + ":00" * 200 + ".0",
        'a: "\\UFFFFFFFF"',
        "a: !!timestamp x",
        "a: !!int ''",
        "a: !!python/object/apply:os.getcwd []",
        "a: !!set {b}",
        "<<: {a: 1}",
        'a: "\\ud800"',
        "- a",
        "a: [",
        "a: " + "[" * 5000,
    ],
    ids=range(22),
)
def test_yaml_that_is_not_plain_data_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match=r"\S"):
        f.parse_yaml(text.encode())


def test_yaml_must_be_utf_8() -> None:
    with pytest.raises(ValueError, match="UTF-8"):
        f.parse_yaml(b"a: \xff")
    assert f.parse_yaml("a: [1, 2.5, é, null, true]".encode()) == {"a": [1, 2.5, "é", None, True]}
    assert f.parse_yaml(b"") == {}


# ------------------------------------------------------------------- against the papers
def _source(**fields: Any) -> CreditSource:
    base = {"title": "Pulling loops", "authors": ("Ada Quill",), "texts": ("GripLoop holds.",)}
    return CreditSource(**{**base, **fields})


SOURCES = {PAPER: _source()}
DETECTOR = Detector(NameLists(("Ada Quill",), ("GripLoop",), ("RopeSet",), ("Pulling loops",), ()))


def _check(root: Path, change: Change, sources: dict[str, CreditSource] | None = None) -> None:
    contents = world()
    change(contents)
    course = read(root, contents)
    f.check_names(
        course, LESSON, detector=DETECTOR, sources=SOURCES if sources is None else sources
    )


def _named(text: str) -> Change:
    return _entry(*OBJECTIVE, "text", to=text)


def test_a_header_may_name_what_the_lesson_credits(tmp_path: Path) -> None:
    _check(tmp_path, _named("Describe a GripLoop knot."))


@pytest.mark.parametrize(
    ("change", "sources", "match"),
    [
        (_named("Describe a RopeSet knot."), None, "RopeSet"),
        (_named("Describe a griploop knot."), None, "griploop|no credit"),
        (_named("Describe a GripLoop knot."), {}, "credit_unresolved"),
        (lambda c: None, {}, "credit_unresolved"),
        (lambda c: None, {PAPER: _source(texts=())}, "credit_name_absent"),
        (lambda c: c.update({LAB + "starter.py": "# by Ada Quill\n"}), None, "author"),
        (
            _add(
                {
                    "id": "x",
                    "section": "core",
                    "label": "gap",
                    "kind": "gap",
                    "evidence": True,
                    "missing": "RopeSet tests",
                }
            ),  # noqa: E501
            None,
            "RopeSet",
        ),
        (_add({**GAP, "evidence": True, "missing": "GripLoop tests"}), None, "GripLoop"),
    ],
    ids=[
        "uncredited",
        "case",
        "failed",
        "mechanism",
        "absent",
        "lab author",
        "gap",
        "credit in a gap",
    ],  # noqa: E501
)
def test_a_name_with_no_valid_credit_refuses_the_lesson(
    tmp_path: Path, change: Change, sources: dict[str, CreditSource] | None, match: str
) -> None:
    with pytest.raises(f.LessonFileError, match=match):
        _check(tmp_path, change, sources)


def test_a_failed_credit_inside_a_longer_valid_one_is_not_an_occurrence(tmp_path: Path) -> None:
    short = {"name": "Grip", "source": "2101.00009"}
    _check(
        tmp_path,
        _both(
            _named("Describe a Grip Pro knot."),
            _lesson("credits", to=[{"name": "Grip Pro", "source": PAPER}, short]),
            _lesson("mechanisms", to={}),
        ),
        {PAPER: _source(texts=("Grip Pro holds.",))},
    )


NOBODY = Detector(NameLists((), (), (), (), ()))


@pytest.mark.parametrize("field", ["meaning", "units"])
@pytest.mark.parametrize("path", ["curriculum/notation_v2.yaml", NOTATION])
def test_each_notation_table_is_held_to_its_own_papers(
    tmp_path: Path, path: str, field: str
) -> None:
    contents = world()
    contents[path]["symbols"][0][field] = "GripLoop radius"
    course = read(tmp_path, contents)
    shared = path != NOTATION
    f.check_notation(
        course, library=NOBODY if shared else DETECTOR, own=DETECTOR if shared else NOBODY
    )
    with pytest.raises(f.GlossaryFileError, match="GripLoop"):
        f.check_notation(
            course, library=DETECTOR if shared else NOBODY, own=NOBODY if shared else DETECTOR
        )
