"""The register checks of format 3 (protocol section 6; DR-8, DR-20, DR-23, DR-24), on fixture
registers, and the form of the committed public index. The sealed registers are not read here: the
fixture holds the public worked entry of protocol 6.4 and invented papers and names."""

from __future__ import annotations

import copy
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from eval import course3_registers as registers
from eval.course3_records import Refused
from eval.course3_rows import Variable, grid

QUOTE = "We call the method Foobar"
SECRET = "SEALEDWORD"

VARIANT: dict[str, Any] = {
    "variables": [
        {"symbol": "N", "meaning": "vectors", "lower": 1, "upper": None},
        {"symbol": "d", "meaning": "length", "lower": 1, "upper": None},
        {"symbol": "k", "meaning": "results", "lower": 1, "upper": "N"},
    ],
    "assumptions": [{"id": "A1", "text": "vectors are stored as 32-bit floats"}],
    "operations": {"query": "required", "insert": "optional"},
    "signature": {"requires": ["sort"], "excludes": ["heappush"], "own_names": ["by_sort"]},
}


def step(name: str, component: str, *units: str) -> dict[str, Any]:
    listed = []
    for text in units:
        unit, _, shape = text.partition(":")
        listed.append({"unit": unit, "component": component} | ({"shape": shape} if shape else {}))
    return {"id": name, "status": "required", "units": listed}


def row(name: str, at: str, component: str, unit: str, **more: Any) -> dict[str, Any]:
    unit, _, shape = unit.partition(":")
    made = {"id": name, "step": at, "component": component, "unit": unit, "status": "required"}
    made |= {"form": "exact", "source": {"kind": "counted", "function": "topk_brute"}}
    return made | ({"shape": shape} if shape else {}) | more


def make_index() -> dict[str, Any]:
    steps = [
        step("query.score", "work", "multiply_adds", "distance_evaluations"),
        step("query.select", "auxiliary_work", "scalar_comparisons"),
        step("query.score_buffer", "overhead", "entries:id,score"),
        step("query.sorted_copy", "overhead", "entries:id,score"),
        step("query.sort_auxiliary", "overhead", "entries:id,score"),
        step("query.result", "overhead", "entries:id,score"),
        step("space.vectors", "payload", "bytes"),
        step("space.ids", "overhead", "entries:id"),
    ]
    variant = {"id": "full_sort", "priority": 1, "constants": [], "steps": steps, **VARIANT}
    return {
        "version": 1,
        "frozen_on": "2026-12-30",
        "stage": "test",
        "distributions": [{"id": "some_draws", "text": "independent draws"}],
        "sequences": [],
        "algorithms": [{"id": "topk_brute", "names": ["exact search"], "variants": [variant]}],
        "attribution": [
            {
                "name": "Foobar",
                "aliases": ["foobar net"],
                "kind": "method",
                "not_creditable": ["foobar net"],
            },
            {"name": "Bazqux", "aliases": [], "kind": "dataset", "not_usable_yet": True},
        ],
    }


def make_complexity() -> dict[str, Any]:
    pair = "entries:id,score"
    select = {
        "form": "asymptotic",
        "expression": "Theta(N*log(N))",
        "case": "worst",
        "must_grow": ["N"],
        "may_grow": ["N", "d", "k"],
        "exact_form": "none",
        "inadmissible": ["all_inputs"],
        "source": {"kind": "derived", "derivation": "protocol 6.4"},
    }
    rows = [
        row("R1", "query.score", "work", "multiply_adds", expression="N*d"),
        row("R2", "query.score", "work", "distance_evaluations", expression="N"),
        row("R3", "query.select", "auxiliary_work", "scalar_comparisons", **select),
        row("R4", "query.score_buffer", "overhead", pair, expression="N"),
        row("R5", "query.sorted_copy", "overhead", pair, expression="N"),
        row("R6", "query.sort_auxiliary", "overhead", pair, expression="N"),
        row("R7", "query.result", "overhead", pair, expression="k"),
        row("R8", "space.vectors", "payload", "bytes", expression="4*N*d"),
        row("R9", "space.ids", "overhead", "entries:id", expression="N"),
    ]
    entry = {
        "algorithm": "topk_brute",
        "variant": "full_sort",
        "catalogue_functions": ["topk_brute"],
        "grid": {"rule": "6.2.4", "points": 95},
        "rows": rows,
        **copy.deepcopy(VARIANT),
    }
    return {"version": 1, "entries": [entry]}


def make_attribution() -> dict[str, Any]:
    added = {"date": "2026-12-30", "before_any_v2_lesson": True}
    abstract = {"arxiv_id": "0001.00001", "where": "abstract", "quote": QUOTE}
    passage = {"arxiv_id": "0001.00002", "where": "passage", "passage_id": 7, "quote": "use Bazqux"}
    stored = {
        "name": "Foobar",
        "aliases": ["foobar net"],
        "kind": "method",
        "introduced_by": {"arxiv_id": "0001.00001"},
        "accepted": ["0001.00001"],
        "credit_status": "stored",
        "evidence": [abstract],
        "tempting_wrong": ["0001.00002"],
        "notes": [],
        "added": added,
    }
    pending = {
        "name": "Bazqux",
        "aliases": [],
        "kind": "dataset",
        "introduced_by": {"not_stored": "Someone (1999)"},
        "accepted": [],
        "credit_status": "fetch_pending",
        "evidence": [passage],
        "notes": [],
        "added": added,
    }
    return {"version": 1, "entries": [stored, pending], "left_out": []}


Files = dict[str, Any]


@pytest.fixture
def check(tmp_path: Path) -> Callable[..., registers.Report]:
    """Writes the three files (after a change to them), a papers database and a manifest, and
    runs every check on them."""

    def run(
        change: Callable[[Files], None] = lambda f: None,
        seal: bool = True,
        papers_sha256: str = "",
        log: Callable[[str], str] = lambda text: text,
    ) -> Any:
        files = {
            "index": make_index(),
            "complexity": make_complexity(),
            "attribution": make_attribution(),
        }
        change(files)
        sealed = tmp_path / "registers"
        sealed.mkdir(exist_ok=True)
        for name in ("complexity", "attribution"):
            (sealed / f"{name}.yaml").write_text(yaml.safe_dump(files[name]))
        index = tmp_path / "register_index.yaml"
        index.write_text(yaml.safe_dump(files["index"]))
        papers = tmp_path / "papers.db"
        papers.unlink(missing_ok=True)
        with sqlite3.connect(papers) as db:
            db.execute("CREATE TABLE papers (id TEXT, title TEXT, abstract TEXT)")
            db.execute("CREATE TABLE sources (id INTEGER, paper_id TEXT)")
            db.execute("CREATE TABLE passages (id INTEGER, source_id INTEGER, text TEXT)")
            db.execute("INSERT INTO papers VALUES ('0001.00001', 'A title', ?)", (f"{QUOTE}.",))
            db.execute("INSERT INTO papers VALUES ('0001.00002', 'Other', 'Nothing.')")
            db.execute("INSERT INTO sources VALUES (1, '0001.00002')")
            db.execute("INSERT INTO passages VALUES (7, 1, 'We use Bazqux here.')")
        manifest = tmp_path / "sealed.sha256"
        lines = registers.manifest_lines(sealed)
        manifest.write_text("\n".join(["# head", *(lines if seal else lines[:1]), ""]))
        changes = tmp_path / "register_changes.md"
        old = f"- `{index.name}`, sha256 `{'0' * 64}`\n"
        now = [f"- `{p.name}`\n  `{registers.sha256(p)}`" for p in [index, *sealed.iterdir()]]
        changes.write_text(log(old + "\n".join(now)))
        pinned = papers_sha256 or registers.sha256(papers)
        return registers.validate(index, sealed, papers, manifest, changes, pinned, workers=1)

    return run


def rows_of(files: Files) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = files["complexity"]["entries"][0]["rows"]
    return rows


def test_sound_registers_pass_every_check(check: Callable[..., registers.Report]) -> None:
    report = check()
    assert report.problems == []
    counts = report.counts
    assert (counts["algorithms"], counts["variants"], counts["rows"]) == (1, 1, 9)
    assert counts["function runs, grid points used"] == 95
    assert counts["counted rows compared"] == 8
    assert counts["counters compared"] == 95 * 5 * 8  # every point, five inputs, eight rows
    assert counts["growing sets decided"] == 4  # N with or without d and k
    assert counts["spellings not creditable"] == 1
    assert counts["names not usable yet"] == 1


def edit(at: int, **more: Any) -> Callable[[Files], None]:
    return lambda files: rows_of(files)[at].update(more)


def index_edit(**more: Any) -> Callable[[Files], None]:
    return lambda files: files["index"]["algorithms"][0]["variants"][0].update(more)


def name_edit(at: int, **more: Any) -> Callable[[Files], None]:
    return lambda files: files["attribution"]["entries"][at].update(more)


FREE = [{"symbol": s, "meaning": s, "lower": 1, "upper": None} for s in "abcdefg"]
RAISED = [{**v, "lower": 2 if v["symbol"] == "k" else 1} for v in VARIANT["variables"]]
AT = "topk_brute/full_sort"


def paper_source(*evidence: Any) -> dict[str, Any]:
    return {"kind": "paper", "assumptions": "none", "evidence": list(evidence)}


SPAN = {"arxiv_id": "0001.00001", "where": "abstract", "quote": QUOTE}


def add_row(**more: Any) -> Callable[[Files], None]:
    """A second row beside R3, of another id."""
    return lambda files: rows_of(files).append({**rows_of(files)[2], "id": "R10", **more})


def amortised(sequence: str) -> Callable[[Files], None]:
    def change(files: Files) -> None:
        files["index"]["sequences"] = [{"id": "appends", "text": "N appends"}]
        rows_of(files)[2].update(case="amortised", sequence=sequence)

    return change


GENERIC = {"credit_status": "generic", "introduced_by": None, "accepted": [], "evidence": []}
GENERIC |= {"tempting_wrong": []}
OWN = {"requires": [], "excludes": ["heappush"], "own_names": ["by_sort"]}


def generic(files: Files) -> None:
    """The first name as a generic term: no work, paper or evidence, and not in the index."""
    name_edit(0, **GENERIC)(files)
    files["index"]["attribution"].pop(0)


def listed_edit(**more: Any) -> Callable[[Files], None]:
    return lambda files: files["index"]["attribution"][0].update(more)


def signature_edit(**more: Any) -> Callable[[Files], None]:
    return index_edit(signature={**VARIANT["signature"], **more})


def assume(text: str) -> Callable[[Files], None]:
    return index_edit(assumptions=[{"id": "A1", "text": text}])


def unit_edit(**more: Any) -> Callable[[Files], None]:
    def change(files: Files) -> None:
        files["index"]["algorithms"][0]["variants"][0]["steps"][0]["units"][0].update(more)

    return change


@pytest.mark.parametrize(
    "change",
    [
        lambda f: None,
        edit(2, source=paper_source(SPAN)),
        add_row(case="expected", distribution="some_draws"),
        amortised("appends"),
        generic,
        lambda f: (
            f["complexity"]["entries"][0]["signature"].update(copy.deepcopy(OWN))
            or index_edit(signature=OWN)(f)
        ),
    ],
)
def test_other_sound_forms_pass(
    check: Callable[..., registers.Report], change: Callable[[Files], None]
) -> None:
    assert check(change).problems == []


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (edit(0, expression="N*d + 1"), f"{AT} R1: counter"),
        (edit(6, expression="N"), f"{AT} R7: counter"),
        (edit(0, expression=f"N*{SECRET}("), f"{AT} R1: form"),
        (edit(0, expression=f"N*{SECRET}"), f"{AT} R1: form"),
        (edit(0, case="worst"), f"{AT} R1: form"),
        (edit(2, expression=f"Theta({SECRET})"), f"{AT} R3: form"),
        (edit(2, must_grow=["k"], may_grow=["k"]), f"{AT} R3: form"),
        (edit(2, may_grow=[]), f"{AT} R3: form"),
        (edit(2, may_grow=["N", SECRET]), f"{AT} R3: form"),
        (edit(2, case="expected"), f"{AT} R3: form"),
        (edit(2, case="expected", distribution=SECRET), f"{AT} R3: form"),
        (edit(2, inadmissible=["worst"]), f"{AT} R3: form"),
        (edit(2, no_accepted_bound=SECRET), f"{AT} R3: form"),
        (amortised("other"), f"{AT} R3: form"),
        (edit(0, source={"kind": "memory"}), f"{AT} R1: source"),
        (edit(0, source={"kind": "derived", "derivation": "x"}), f"{AT} R1: source"),
        (edit(0, source={"kind": "counted", "function": "topk_brutE"}), f"{AT} R1: source"),
        (edit(0, source={"kind": "counted", "function": "dot"}), f"{AT} R1: source"),
        (edit(2, source={"kind": "counted", "function": "topk_brute"}), f"{AT} R3: source"),
        (edit(2, source=paper_source()), f"{AT} R3: source"),
        (edit(2, source=paper_source({**SPAN, "where": "title"})), f"{AT} R3: source"),
        (edit(2, source=paper_source({**SPAN, "quote": SECRET})), f"{AT} R3: evidence"),
        (edit(0, component="space"), f"{AT} R1: schema"),
        (edit(0, component=[SECRET]), f"{AT} R1: schema (stopped by TypeError)"),
        (edit(0, id=SECRET), f"{AT} a row: schema"),
        (edit(3, shape="score,id"), f"{AT} R4: schema"),
        (edit(3, status="optional"), f"{AT}: index (steps, statuses, units, shapes or components)"),
        (add_row(), f"{AT} R10: key (repeated)"),
        (add_row(case="expected", distribution="some_draws", component="work"), "key (repeated)"),
        (
            lambda f: rows_of(f).append({**rows_of(f)[0], "id": "R10", "expression": "N"}),
            f"{AT} R1: key (repeated)",
        ),
        (lambda f: rows_of(f).pop(), f"{AT}: index (steps, statuses, units, shapes or components)"),
        (lambda f: f["complexity"]["entries"].clear(), "complexity.yaml: index (its variants)"),
        (index_edit(operations={"query": "required"}), f"{AT}: index (operations)"),
        (index_edit(operations={"insert": "optional"}), "its operation is not listed"),
        (index_edit(priority=2), "priorities"),
        (index_edit(variables=FREE), "78125 grid points, over 20000"),
        (index_edit(variables=RAISED), "a lower bound above that of the bounding variable"),
        (lambda f: f["index"]["attribution"].pop(), "attribution.yaml: index (names)"),
        (lambda f: f["index"]["attribution"][1].pop("not_usable_yet"), "index (names)"),
        (lambda f: f["index"]["attribution"][1].update(name="Foobar"), "listed twice"),
        (name_edit(0, name=SECRET), "attribution.yaml: index (names)"),
        (name_edit(0, accepted=["9999.99999"]), "name 'Foobar': credit"),
        (name_edit(0, accepted=["0001.00002"], tempting_wrong=[]), "name 'Foobar': evidence"),
        (name_edit(0, aliases=[], name="foobar net"), "index (names)"),
        (name_edit(0, tempting_wrong=["0001.00001"]), "name 'Foobar': credit"),
        (name_edit(0, credit_status="fetch_pending"), "name 'Foobar': credit"),
        (name_edit(0, introduced_by=None), "name 'Foobar': credit"),
        (name_edit(0, **{**GENERIC, "introduced_by": {"not_stored": "x"}}), "'Foobar': credit"),
        (name_edit(0, **GENERIC), "attribution.yaml: index (names)"),
        (listed_edit(not_creditable=["Foobar"]), "not a list of aliases of a usable name"),
        (listed_edit(not_creditable=[]), "not a list of aliases of a usable name"),
        (lambda f: f["index"]["attribution"][0].pop("not_creditable"), "index (not_creditable)"),
        (signature_edit(own_names=["other"]), f"{AT}: index (signature)"),
        (signature_edit(own_names=["sort"]), "not three separate lists of names"),
        (signature_edit(requires=[], own_names=[]), "no code can meet it"),
        (assume("vectors are stored as 64-bit floats"), f"{AT}: index (assumptions)"),
        (assume("at most k entries are held"), "not in words, or it states a bound"),
        (assume("this costs N*d"), "not in words, or it states a bound"),
        (index_edit(assumptions=[]), "none, or an id twice"),
        (unit_edit(component="overhead"), f"{AT}: index (steps, statuses, units, shapes or comp"),
        (unit_edit(component="space"), "query.score: component"),
        (lambda f: rows_of(f)[0].update(component="overhead"), f"{AT}: index (steps, statuses,"),
        (name_edit(1, evidence=[]), "name 'Bazqux': evidence"),
        (name_edit(1, credit_status=[SECRET]), "name 'Bazqux': schema (stopped by TypeError)"),
    ],
)
def test_a_fault_is_found(
    check: Callable[..., registers.Report], change: Callable[[Files], None], problem: str
) -> None:
    report = check(change)
    assert any(problem in p for p in report.problems), report.problems
    assert SECRET not in "".join(report.problems)


def test_a_credit_needs_the_name_in_every_accepted_paper(
    check: Callable[..., registers.Report],
) -> None:
    passage = {"arxiv_id": "0001.00002", "where": "passage", "passage_id": 7, "quote": "We use"}
    both = {"accepted": ["0001.00001", "0001.00002"], "tempting_wrong": []}
    report = check(name_edit(0, **both, evidence=[SPAN, passage]))
    assert report.problems == ["name 'Foobar': credit"]


def test_evidence_comes_from_the_accepted_or_introducing_paper(
    check: Callable[..., registers.Report],
) -> None:
    other = {"arxiv_id": "0001.00002", "where": "passage", "passage_id": 7, "quote": "We use"}
    assert check(name_edit(0, evidence=[other])).problems == ["name 'Foobar': evidence"]
    assert check(name_edit(0, evidence=[SPAN, other])).problems == ["name 'Foobar': evidence"]


def test_a_counter_with_no_row_is_found(check: Callable[..., registers.Report]) -> None:
    def change(files: Files) -> None:
        rows_of(files).pop(0)
        steps = files["index"]["algorithms"][0]["variants"][0]["steps"]
        del steps[0]["units"][0]

    assert check(change).problems == [f"{AT}: counter (one has no row)"]


def test_a_function_that_refuses_every_point_is_found(
    check: Callable[..., registers.Report], monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object) -> None:
        raise Refused("no")

    monkeypatch.setattr(registers, "compute", refuse)
    problems = check().problems
    assert f"{AT}: counter (a function has no usable grid point)" in problems
    assert f"{AT} R1: counter" in problems  # and no counted row passes without a comparison


def test_a_function_that_counts_no_row_runs_on_the_whole_grid() -> None:
    entry = {**make_complexity()["entries"][0], "rows": []}
    work = registers.tasks({"entries": [entry]})
    assert sum(len(task[-1]) for task in work) == 95


def test_a_counted_row_that_was_not_compared_fails() -> None:
    """Even when the form check is not run first."""
    complexity = make_complexity()
    rows = complexity["entries"][0]["rows"]
    rows[0]["source"] = {"kind": "counted", "function": "topk_brutE"}
    assert registers.check_counters(complexity, workers=1).problems == [f"{AT} R1: counter"]


def test_the_papers_database_must_be_the_pinned_one(check: Callable[..., registers.Report]) -> None:
    assert check(papers_sha256="0" * 64).problems == ["papers.db: is not the pinned file"]


def test_the_change_log_must_end_with_the_files_hashes(
    check: Callable[..., registers.Report],
) -> None:
    stale = f"\n- `register_index.yaml`, sha256\n  `{'1' * 64}`\n"
    problem = "register_changes.md: not the sha256 of register_index.yaml"
    assert check(log=lambda text: text + stale).problems == [problem]
    assert len(check(log=lambda text: "").problems) == 3  # the index and both registers


def test_the_change_log_gives_the_latest_hash_of_each_file_on_its_own(tmp_path: Path) -> None:
    """An entry gives the new hash first, then the old one, and only for the files it changed."""
    files = [tmp_path / name for name in ("a.yaml", "b.yaml")]
    for path in files:
        path.write_text(path.name)
    a, b = map(registers.sha256, files)
    log = tmp_path / "log.md"
    first = f"- `a.yaml`\n  `{'0' * 64}`\n- `b.yaml`\n  `{b}`\n"
    log.write_text(f"{first}\n- `a.yaml`, new sha256\n  `{a}`, old sha256 `{'0' * 64}`\n")
    assert registers.check_log(log, files).problems == []
    log.write_text(f"{first}\n- `a.yaml`, new sha256 `{'0' * 64}`, old sha256 `{a}`\n")
    assert registers.check_log(log, files).problems == ["log.md: not the sha256 of a.yaml"]


def test_only_three_variants_have_an_own_name() -> None:
    """DR-26. Every other variant of the committed index is recognised by its calls."""
    index = registers.load(registers.INDEX_PATH)
    own = {
        a["id"]: v["signature"]["own_names"]
        for a in index["algorithms"]
        for v in a["variants"]
        if v["signature"]["own_names"]
    }
    assert own == {"rrf": ["rrf"], "dot_product": ["dot"], "l2_distance": ["l2_distance"]}


@pytest.mark.parametrize("error", [ValueError(SECRET), KeyError(SECRET), RecursionError(SECRET)])
def test_an_exception_never_shows_its_text(
    error: Exception, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail() -> None:
        raise error

    monkeypatch.setattr(registers, "validate", fail)
    assert registers.main(["validate", "--yes"]) == 2
    captured = capsys.readouterr()
    assert type(error).__name__ in captured.err
    assert SECRET not in captured.out + captured.err


def test_an_exception_inside_a_check_is_a_problem_without_its_text(
    check: Callable[..., registers.Report], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: object) -> None:
        raise ValueError(SECRET)

    monkeypatch.setattr(registers, "count_points", fail)
    assert check().problems == ["complexity.yaml: schema (stopped by ValueError)"]


@pytest.mark.parametrize(
    "more", [{"quote": f"{SECRET} is not there"}, {"passage_id": 8}, {"arxiv_id": "0001.00001"}]
)
def test_a_quoted_span_must_be_in_its_passage(
    check: Callable[..., registers.Report], more: dict[str, Any]
) -> None:
    def change(files: Files) -> None:
        files["attribution"]["entries"][1]["evidence"][0].update(more)

    assert check(change).problems == ["name 'Bazqux': evidence"]


def test_a_changed_sealed_file_breaks_the_manifest(check: Callable[..., registers.Report]) -> None:
    assert check(seal=False).problems == ["sealed.sha256: does not match the files"]


@pytest.mark.parametrize("content", [f"{SECRET}: [".encode(), SECRET.encode() + b"\xff"])
def test_a_file_that_cannot_be_read_is_refused_without_its_text(
    tmp_path: Path, content: bytes
) -> None:
    (tmp_path / "a.yaml").write_bytes(content)
    with pytest.raises(registers.RegisterError) as error:
        registers.load(tmp_path / "a.yaml")
    assert SECRET not in str(error.value)


def test_the_five_inputs_of_a_point() -> None:
    declared = [Variable("k", 1, "N"), Variable("N"), Variable("d")]
    point = next(p for p in grid(declared) if p == {"N": 3, "d": 2, "k": 1})
    assert list(point) == ["N", "d", "k"]  # the grid places a bound first; the text does not
    assert registers.point_text(declared, point) == "k=1,N=3,d=2"
    made = list(registers.grid_inputs("topk_brute", "topk_brute", "full_sort", declared, point))
    again = {"d": 2, "k": 1, "N": 3}
    assert made == list(
        registers.grid_inputs("topk_brute", "topk_brute", "full_sort", declared, again)
    )
    assert len(made) == registers.INPUTS_PER_POINT
    assert made[0] != made[1] != made[2]
    assert made[3]["vectors"] == [[1.0, 1.0]] * 3
    assert made[4]["vectors"] == [[0.0, 0.0], [1.0, 1.0], [2.0, 2.0]]


@pytest.mark.parametrize(
    ("function", "point", "refused"),
    [
        ("dot", {"d": 3}, 0),
        ("l2_distance", {"d": 3}, 0),
        ("attention_cost", {"n": 3, "d": 4, "h": 2}, 0),
        ("attention_cost", {"n": 3, "d": 4, "h": 3}, 1),
        ("ivf_assign", {"N": 4, "d": 2, "C": 3}, 0),
        ("pq_encode", {"N": 4, "d": 4, "m": 2, "K": 3}, 0),
        ("pq_encode", {"N": 4, "d": 4, "m": 3, "K": 3}, 1),
        ("hnsw_build_trace", {"N": 4, "d": 2, "M": 2, "ef_construction": 3}, 0),
        (
            "hnsw_search_trace",
            {"N": 4, "d": 2, "M": 2, "ef_construction": 3, "ef": 2, "k": 1},
            0,
        ),
    ],
)
def test_every_function_gets_inputs_and_impossible_points_are_counted(
    function: str, point: dict[str, int], refused: int
) -> None:
    declared = [Variable(symbol) for symbol in point]
    tally = registers.count_points((function, "a", "v", declared, [], [point]))
    assert (tally.used, tally.refused, tally.mixed) == (1 - refused, refused, False)
    assert refused or tally.recorded or function == "attention_cost"


def test_growing_sets_keep_a_bounded_variable_with_its_bound() -> None:
    declared = [Variable("N"), Variable("k", 1, "N")]
    sets = set(registers.growing_sets(set(), {"N", "k"}, declared))
    assert sets == {frozenset({"N"}), frozenset({"N", "k"})}


@pytest.mark.parametrize("command", ["validate", "seal"])
def test_a_command_does_nothing_without_yes(
    command: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*_: object) -> None:
        raise AssertionError("ran")

    monkeypatch.setattr(registers, "validate", fail)
    monkeypatch.setattr(registers, "manifest_lines", fail)
    assert registers.main([command]) == 0
    assert "Nothing done" in capsys.readouterr().out


# ------------------------------------------------------------------ the committed public files


def test_the_committed_index_is_sound() -> None:
    report = registers.check_index(registers.load(registers.INDEX_PATH))
    assert report.problems == []
    assert report.counts["variants"] >= 2


def test_every_variant_of_the_committed_index_is_within_the_grid_limit() -> None:
    index = registers.load(registers.INDEX_PATH)
    for algorithm in index["algorithms"]:
        for variant in algorithm["variants"]:
            assert sum(1 for _ in grid(registers.variables(variant))) <= registers.GRID_LIMIT


def test_the_index_shows_only_public_fields() -> None:
    """Protocol 6.5, DR-8, DR-23, DR-24, DR-26: nothing that is sealed has a place in the index."""
    index = registers.load(registers.INDEX_PATH)
    text = registers.INDEX_PATH.read_text(encoding="utf-8")
    for word in ("expression", "must_grow", "accepted:", "credit_status", "derivation", "arxiv"):
        assert word not in text
    assert all(
        set(entry) <= {"name", "aliases", "kind", "not_usable_yet", "not_creditable"}
        for entry in index["attribution"]
    )


def test_the_change_log_holds_the_hash_of_the_committed_index() -> None:
    report = registers.check_log(registers.CHANGES_PATH, [registers.INDEX_PATH])
    assert report.problems == []


def test_the_manifest_lists_both_registers() -> None:
    lines = registers.MANIFEST_PATH.read_text(encoding="utf-8").splitlines()
    names = [line.split("  ")[1] for line in lines if not line.startswith("#")]
    assert {registers.ATTRIBUTION, registers.COMPLEXITY} <= set(names)
