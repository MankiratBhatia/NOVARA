"""The attribution and complexity registers of course format 3: loading, and checking that they are
sound (protocol section 6; DR-8, DR-20, DR-23, DR-24).

The **public index** (`eval/courses_v2/register_index.yaml`) is committed and writers read it. The
**sealed registers** (`data/eval/courses/v2/registers/`) are gitignored and only the eval-engineer
opens them; `eval/courses_v2/sealed.sha256` pins them.

What a check of a sealed file prints, following 6.5: the public place (algorithm, variant, name),
the row's id, and the class of the check that failed (`schema`, `index`, `form`, `source`, `credit`,
`evidence`, `key`, `counter`), and never why, so a message holds no expression, form, case, growing
set, paper, status or quoted span. The text of an exception from sealed content is never shown;
only its type is. The committed index is public, so its messages say what is wrong.

    python -m eval.course3_registers validate --yes     every check, on the real registers
    python -m eval.course3_registers seal --yes         write the manifest of the sealed files
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sqlite3
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from typing import Any

import yaml

from eval.course3_compute import FUNCTIONS, compute
from eval.course3_expr import NoValue
from eval.course3_growth import compare
from eval.course3_records import BYTES_PER_VALUE, Refused, Result
from eval.course3_rows import (
    GRID_LIMIT,
    Variable,
    evaluate,
    grid,
    grid_count,
    parse_asymptotic,
    parse_exact,
    variables_of,
)

ROOT = Path(__file__).resolve().parents[1]
INDEX_PATH = ROOT / "eval/courses_v2/register_index.yaml"
CHANGES_PATH = ROOT / "eval/courses_v2/register_changes.md"
MANIFEST_PATH = ROOT / "eval/courses_v2/sealed.sha256"
SEALED_DIR = ROOT / "data/eval/courses/v2/registers"
PAPERS_PATH = ROOT / "data/eval/courses/v2/papers.db"
PAPERS_SHA256 = "b2447f6db62fb490e97b0639be0d0616e466f7b45e534f794980774ac834ce17"
ATTRIBUTION, COMPLEXITY = "attribution.yaml", "complexity.yaml"

UNITS = frozenset(
    {"multiply_adds", "scalar_comparisons", "distance_evaluations", "node_visits"}
    | {"scalar_writes", "bytes", "entries"}
)
COMPONENTS = frozenset({"work", "auxiliary_work", "payload", "overhead"})
CASES = frozenset({"all_inputs", "worst", "expected", "amortised"})
STATUSES = frozenset({"required", "optional"})
OPERATIONS = frozenset({"build", "query", "insert", "delete"})
KINDS = frozenset(
    {"method", "framework", "taxonomy", "dataset", "benchmark", "metric", "loss", "architecture"}
)
CREDIT_STATUSES = frozenset({"stored", "metadata_only", "fetch_pending", "generic", "uncreditable"})
BARRED = frozenset({"fetch_pending", "uncreditable"})  # TS15 (f)
SOURCES = frozenset({"counted", "derived", "paper"})
STEP = re.compile(r"(build|query|insert|delete|space)\.[a-z_]+")  # contract 3.6
SLUG = re.compile(r"[a-z][a-z0-9_]*")
SHAPE = re.compile(r"[a-z]+(,[a-z]+)*")
# DR-26: an assumption of the index holds no expression, bound, case or source of a row
NOT_IN_WORDS = re.compile(
    r"[*^=<>+/]|\b(O|Theta|Omega)\(|\d{4}\.\d{4,5}|"
    r"\b(at most|at least|worst[- ]case|on average|expected|amorti[sz]ed)\b",
    re.IGNORECASE,
)
ROW_ID = re.compile(r"[A-Z]+[0-9]+")
MAX_WORKERS = 8
INPUTS_PER_POINT = 5  # 6.2.4

Point = dict[str, int]
Loaded = dict[str, Any]
RowKey = tuple[str, str, str | None]  # step, unit, shape


class RegisterError(ValueError):
    """A register file cannot be read at all."""


@dataclass
class Report:
    """What a check found: problems as the module's docstring describes, and totals."""

    problems: list[str] = field(default_factory=list)
    counts: Counter[str] = field(default_factory=Counter)

    def need(self, holds: bool, where: str, rule: str) -> bool:
        if not holds:
            self.problems.append(f"{where}: {rule}")
        return holds

    def add(self, other: Report) -> None:
        self.problems += other.problems
        self.counts.update(other.counts)


def load(path: Path) -> Loaded:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:  # a YAML or decoding error quotes the text around it, so it is not shown
        raise RegisterError(f"{path.name} cannot be read as YAML") from None
    if not isinstance(data, dict):
        raise RegisterError(f"{path.name} is not a mapping")
    return data


def guarded(report: Report, where: str, check: Callable[[], object]) -> None:
    """Runs a check on sealed content. An unexpected exception fails it by its type alone: its
    message may quote the content."""
    try:
        check()
    except Exception as error:
        report.need(False, where, f"schema (stopped by {type(error).__name__})")


def _keys(report: Report, item: Any, where: str, needed: str, optional: str = "") -> bool:
    if not report.need(isinstance(item, dict), where, "schema"):
        return False
    missing = set(needed.split()) - set(item)
    unknown = set(item) - set(needed.split()) - set(optional.split())
    return report.need(not missing and not unknown, where, "schema")


def _texts(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value)


def _repeated(values: Iterable[Any]) -> bool:
    listed = list(values)
    return len(set(listed)) != len(listed)


# ------------------------------------------------------------------ the public index


def variables(variant: Mapping[str, Any]) -> list[Variable]:
    return [Variable(v["symbol"], v["lower"], v["upper"]) for v in variant["variables"]]


def check_index(index: Loaded) -> Report:
    """The committed index alone: its form, and the grid limit of every variant (DR-23)."""
    report = Report()
    if not _keys(
        report,
        index,
        "index",
        "version frozen_on stage distributions sequences algorithms attribution",
    ):
        return report
    for name in ("distributions", "sequences"):
        for item in index[name]:
            if _keys(report, item, f"index {name}", "id text"):
                report.need(bool(SLUG.fullmatch(item["id"])), f"index {name}", "not a slug")
    for algorithm in index["algorithms"]:
        if _keys(report, algorithm, "an algorithm", "id names variants"):
            _check_algorithm(report, algorithm)
    names = [n for a in index["algorithms"] for n in {x.casefold() for x in (a["id"], *a["names"])}]
    report.need(not _repeated(names), "index", "two algorithms share an id or a name")
    if not report.problems:
        own = [n for a in index["algorithms"] for v in a["variants"] for n in _own_names(v)]
        report.need(not _repeated(own), "index", "two variants share an own name")
    _check_public_names(report, index["attribution"])
    return report


def _own_names(variant: Mapping[str, Any]) -> list[str]:
    names: list[str] = variant["signature"]["own_names"]
    return names


def _check_algorithm(report: Report, algorithm: Mapping[str, Any]) -> None:
    where = str(algorithm["id"])
    report.counts["algorithms"] += 1
    report.need(bool(SLUG.fullmatch(where)), where, "the id is not a slug")
    report.need(_texts(algorithm["names"]), where, "names is not a list of texts")
    ids, priorities = [], []
    for variant in algorithm["variants"]:
        fields = "id priority signature variables constants assumptions operations steps"
        if _keys(report, variant, f"{where}, a variant", fields):
            ids.append(variant["id"])
            priorities.append(variant["priority"])
            _check_variant(report, f"{where}/{variant['id']}", variant)
    report.need(not _repeated(ids) and bool(ids), where, "no variants, or one listed twice")
    report.need(sorted(priorities) == list(range(1, len(ids) + 1)), where, "priorities")


def _check_variant(report: Report, where: str, variant: Mapping[str, Any]) -> None:
    report.counts["variants"] += 1
    signature = variant["signature"]
    if _keys(report, signature, f"{where} signature", "requires excludes own_names"):
        listed = [x for part in signature.values() for x in part]
        ok = _texts(listed) and all(x.isidentifier() for x in listed) and not _repeated(listed)
        report.need(ok, f"{where} signature", "not three separate lists of names")
        ok = bool(signature["requires"] or signature["own_names"])
        report.need(ok, f"{where} signature", "no code can meet it (DR-26)")
    ids = []
    for assumption in variant["assumptions"]:
        if _keys(report, assumption, f"{where} assumptions", "id text"):
            ids.append(assumption["id"])
            ok = _texts([assumption["text"]]) and not NOT_IN_WORDS.search(assumption["text"])
            report.need(ok, f"{where} assumptions", "not in words, or it states a bound (DR-26)")
            report.counts["assumptions"] += 1
    report.need(bool(ids) and not _repeated(ids), f"{where} assumptions", "none, or an id twice")
    for v in variant["variables"]:
        if _keys(report, v, f"{where} variables", "symbol meaning lower upper"):
            ok = isinstance(v["lower"], int) and v["lower"] >= 1
            report.need(ok, f"{where} variables", "a lower bound below 1")
    for c in variant["constants"]:
        _keys(report, c, f"{where} constants", "name value meaning")
    try:
        points = grid_count(variables(variant))
    except (ValueError, KeyError, TypeError):
        report.need(False, where, "the variables or their bounds cannot be ordered")
    else:
        report.counts["grid points declared"] += points
        report.need(points <= GRID_LIMIT, where, f"{points} grid points, over {GRID_LIMIT}")
        lower = {v["symbol"]: v["lower"] for v in variant["variables"]}
        for v in variant["variables"]:
            ok = v["upper"] is None or v["lower"] <= lower[v["upper"]]
            report.need(ok, where, "a lower bound above that of the bounding variable (DR-23)")
    operations = variant["operations"]
    ok = set(operations) <= OPERATIONS and set(operations.values()) <= STATUSES
    report.need(ok, where, "an operation or its status is not of the closed set")
    seen = []
    for step in variant["steps"]:
        if not _keys(report, step, f"{where} steps", "id status units"):
            continue
        at = f"{where} {step['id']}"
        seen.append(step["id"])
        report.counts["steps"] += 1
        report.need(bool(STEP.fullmatch(step["id"])), at, "not a step id")
        report.need(step["status"] in STATUSES, at, "neither required nor optional")
        head = step["id"].partition(".")[0]
        report.need(head == "space" or head in operations, at, "its operation is not listed")
        report.need(bool(step["units"]), at, "no unit")
        for unit in step["units"]:
            if _keys(report, unit, at, "unit component", "shape"):
                report.need(unit["component"] in COMPONENTS, at, "component")
                report.need(_unit_ok(unit["unit"], unit.get("shape")), at, "a unit or its shape")
    report.need(not _repeated(seen), where, "a step is listed twice")
    for operation, status in operations.items():
        steps = [s for s in variant["steps"] if s["id"].startswith(f"{operation}.")]
        required = any(s["status"] == "required" for s in steps)
        report.need(status == "optional" or required, where, "a required operation has no step")


def _unit_ok(unit: Any, shape: Any) -> bool:
    if unit != "entries":
        return unit in UNITS and shape is None
    fields = shape.split(",") if isinstance(shape, str) and SHAPE.fullmatch(shape) else []
    return bool(fields) and fields == sorted(set(fields))


_MARKS = "not_usable_yet not_creditable"


def _check_public_names(report: Report, entries: Sequence[Any]) -> None:
    forms: list[str] = []
    for entry in entries:
        if not _keys(report, entry, "attribution", "name aliases kind", _MARKS):
            continue
        where = f"name {entry['name']!r}"
        report.counts["names"] += 1
        report.counts[f"names, {entry['kind']}"] += 1
        report.need(entry["kind"] in KINDS, where, "kind is not of the closed set")
        report.need(_texts([entry["name"], *entry["aliases"]]), where, "not plain texts")
        report.need(entry.get("not_usable_yet", True) is True, where, "not_usable_yet is true")
        report.counts["names not usable yet"] += "not_usable_yet" in entry
        marked = entry.get("not_creditable")
        if marked is not None:
            ok = _texts(marked) and bool(marked) and set(marked) <= set(entry["aliases"])
            ok = ok and "not_usable_yet" not in entry
            report.need(ok, where, "not_creditable is not a list of aliases of a usable name")
            report.counts["spellings not creditable"] += len(marked)
        forms += [entry["name"], *entry["aliases"]]
    report.need(not _repeated(forms), "attribution", "a name or alias is listed twice")


# ------------------------------------------------------------------ the sealed files' form


def row_name(entry: Mapping[str, Any], row: Mapping[str, Any]) -> str:
    """The public place and the row id. An id that is not of the form is not shown."""
    known = isinstance(row.get("id"), str) and ROW_ID.fullmatch(row["id"])
    return f"{entry['algorithm']}/{entry['variant']} {row['id'] if known else 'a row'}"


def key_of(row: Mapping[str, Any]) -> RowKey:
    return row["step"], row["unit"], row.get("shape")


def _case_of(row: Mapping[str, Any]) -> tuple[Any, Any, Any]:
    return row.get("case"), row.get("distribution"), row.get("sequence")


_ENTRY = (
    "algorithm variant catalogue_functions variables assumptions operations signature grid rows"
)
_ROW = "id step component unit form status source"
_ROW_MORE = (
    "shape expression case distribution sequence must_grow may_grow exact_form inadmissible "
    "no_accepted_bound note"
)


def check_complexity(sealed: Loaded, index: Loaded) -> Report:
    """Schemas, expressions, decidability, and agreement with the public index."""
    report = Report()
    public = {(a["id"], v["id"]): v for a in index["algorithms"] for v in a["variants"]}
    if not _keys(report, sealed, COMPLEXITY, "version entries"):
        return report
    listed = Counter(
        (e.get("algorithm"), e.get("variant")) if isinstance(e, dict) else None
        for e in sealed["entries"]
    )
    report.need(listed == Counter(list(public)), COMPLEXITY, "index (its variants)")
    ids = {name: {x["id"] for x in index[name]} for name in ("distributions", "sequences")}
    for entry in sealed["entries"]:
        shown = public.get((entry.get("algorithm"), entry.get("variant")))
        if shown is not None:
            where = f"{entry['algorithm']}/{entry['variant']}"
            guarded(report, where, lambda e=entry, s=shown: _check_entry(report, e, s, ids))  # type: ignore[misc]
    return report


def _check_entry(
    report: Report, entry: Mapping[str, Any], shown: Mapping[str, Any], ids: Mapping[str, set[str]]
) -> None:
    where = f"{entry['algorithm']}/{entry['variant']}"
    if not _keys(report, entry, where, _ENTRY):
        return
    for part in ("variables", "assumptions", "operations", "signature"):
        report.need(entry[part] == shown[part], where, f"index ({part})")
    ok = _keys(report, entry["grid"], where, "rule points")
    report.need(ok and entry["grid"]["points"] == grid_count(variables(shown)), where, "schema")
    functions = entry["catalogue_functions"]
    ok = set(functions) <= set(FUNCTIONS) and not _repeated(functions)
    report.need(ok, where, "source (the catalogue functions)")
    rows = [r for r in entry["rows"] if _keys(report, r, f"{where} a row", _ROW, _ROW_MORE)]
    report.need(not _repeated(r["id"] for r in rows), where, "key (a row id is used twice)")
    for row in rows:
        at = row_name(entry, row)
        guarded(report, at, lambda r=row, a=at: _check_row(report, a, r, shown, ids, functions))  # type: ignore[misc]
    _check_keys(report, entry, rows)
    _check_steps(report, where, rows, shown)


def _check_keys(
    report: Report, entry: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]
) -> None:
    """Rows may share a step, unit and shape only as asymptotic rows of one component for different
    cases. An exact row answers for every case, so it stands alone."""
    by_key: dict[RowKey, list[Mapping[str, Any]]] = {}
    for row in rows:
        by_key.setdefault(key_of(row), []).append(row)
    for shared in by_key.values():
        apart = not _repeated(_case_of(r) for r in shared)
        one = len({r["component"] for r in shared}) == 1
        if len(shared) > 1 and (any(r["form"] == "exact" for r in shared) or not (apart and one)):
            for row in shared:
                report.need(False, row_name(entry, row), "key (repeated)")


def _check_steps(
    report: Report, where: str, rows: Sequence[Mapping[str, Any]], shown: Mapping[str, Any]
) -> None:
    """Steps, statuses, units and components: the same on both sides."""
    ours = {(r["step"], r["status"], r["unit"], r.get("shape"), r["component"]) for r in rows}
    theirs = {
        (s["id"], s["status"], u["unit"], u.get("shape"), u["component"])
        for s in shown["steps"]
        for u in s["units"]
    }
    report.need(ours == theirs, where, "index (steps, statuses, units, shapes or components)")


def _check_row(
    report: Report,
    where: str,
    row: Mapping[str, Any],
    shown: Mapping[str, Any],
    ids: Mapping[str, set[str]],
    functions: Sequence[str],
) -> None:
    report.counts["rows"] += 1
    report.counts[f"rows, {'required' if row['status'] == 'required' else 'optional'}"] += 1
    report.need(bool(ROW_ID.fullmatch(row["id"])), where, "schema")
    report.need(row["component"] in COMPONENTS, where, "schema")
    report.need(_unit_ok(row["unit"], row.get("shape")), where, "schema")
    _check_source(report, where, row, functions)
    declared = variables(shown)
    symbols = {v.symbol for v in declared}
    if row["form"] == "exact":
        extra = set(_ROW_MORE.split()) - {"shape", "expression", "note"}
        report.need(not extra & set(row), where, "form")
        _parsed(report, where, parse_exact, row.get("expression"), symbols)
        return
    case, distribution, sequence = _case_of(row)
    ok = row["form"] == "asymptotic" and case in CASES and row.get("exact_form") == "none"
    ok = ok and (distribution in ids["distributions"] if case == "expected" else not distribution)
    ok = ok and (sequence in ids["sequences"] if case == "amortised" else not sequence)
    barred = set(row.get("inadmissible", []))
    if not report.need(ok and barred <= CASES and case not in barred, where, "form"):
        return
    if "no_accepted_bound" in row:
        ok = _texts([row["no_accepted_bound"]]) and "expression" not in row
        report.need(ok, where, "form")
        return
    must, may = set(row.get("must_grow", [])), set(row.get("may_grow", []))
    bound = _parsed(report, where, parse_asymptotic, row.get("expression"), symbols)
    if not report.need(bool(may) and must <= may <= symbols, where, "form") or bound is None:
        return
    answers = [
        compare(bound.body, bound.body, declared, growing).same
        for growing in growing_sets(must, may, declared)
    ]
    report.need(bool(answers) and all(a is True for a in answers), where, "form")
    report.counts["growing sets decided"] += len(answers)


def growing_sets(
    must: set[str], may: set[str], declared: Sequence[Variable]
) -> Iterator[frozenset[str]]:
    """The non-empty sets of the family that 5.4.5 (a) allows: a growing variable's bound grows."""
    upper = {v.symbol: v.upper for v in declared}
    free = sorted(may - must)
    for size in range(len(free) + 1):
        for more in combinations(free, size):
            chosen = frozenset(must | set(more))
            if chosen and all(upper[v] is None or upper[v] in chosen for v in chosen):
                yield chosen


def _parsed(
    report: Report, where: str, parse: Callable[[str], Any], text: Any, symbols: set[str]
) -> Any:
    """The parsed expression, or None when it does not parse or uses an undeclared variable."""
    try:
        tree = parse(text)
        ok = variables_of(getattr(tree, "body", tree)) <= symbols
    except Exception:  # a parser's message quotes the text, so it is not shown
        ok = False
    return tree if report.need(ok, where, "form") else None


def _check_source(
    report: Report, where: str, row: Mapping[str, Any], functions: Sequence[str]
) -> None:
    """A `counted` row is exact and names a function of its own entry, or nothing would count it. A
    `paper` row rests on at least one span of an abstract or passage."""
    source = row["source"]
    kind = str(source.get("kind")) if isinstance(source, dict) else ""
    if not report.need(kind in SOURCES, where, "source"):
        return
    needed, more, said = {
        "counted": ("kind function", "output", "function"),
        "derived": ("kind derivation", "evidence", "derivation"),
        "paper": ("kind evidence assumptions", "", "assumptions"),
    }[kind]
    if not _keys(report, source, where, needed, more):
        return
    report.need(_texts([source[said]]), where, "source")
    if kind == "counted":
        report.need(row["form"] == "exact" and source["function"] in functions, where, "source")
    if "evidence" in source:
        report.need(_spans(source["evidence"]), where, "source")
    report.counts[f"rows sourced, {kind}"] += 1


def _spans(evidence: Any) -> bool:
    """A list with at least one span of an abstract or a passage (6.1)."""
    ok = isinstance(evidence, list) and all(isinstance(e, dict) for e in evidence)
    return ok and any(e.get("where") in ("abstract", "passage") for e in evidence)


def _name_at(entry: Any, position: int, index: Loaded) -> str:
    """The entry's name when the public index lists it, else its position."""
    name = entry.get("name") if isinstance(entry, dict) else None
    known = any(name == e["name"] for e in index["attribution"])
    return f"name {name!r}" if known else f"attribution entry {position}"


def check_attribution(sealed: Loaded, index: Loaded) -> Report:
    """Schemas, statuses, and agreement with the public index, which lists every name but the
    generic ones (DR-26). Its `not_creditable` marks are checked against the papers."""
    report = Report()
    if not _keys(report, sealed, ATTRIBUTION, "version entries left_out"):
        return report
    fields = "name aliases kind introduced_by accepted credit_status evidence notes added"
    public: list[dict[str, Any]] = []

    def check(entry: Mapping[str, Any], where: str) -> None:
        if not _keys(report, entry, where, fields, "tempting_wrong"):
            return
        status, work, accepted = entry["credit_status"], entry["introduced_by"], entry["accepted"]
        ok = status in CREDIT_STATUSES
        ok = ok and (status in ("stored", "metadata_only")) == bool(accepted)
        ok = ok and not set(entry.get("tempting_wrong", [])) & set(accepted)
        if status == "generic":
            ok = ok and work is None
        else:
            ok = ok and isinstance(work, dict) and len(work) == 1
            ok = ok and set(work) <= {"arxiv_id", "record_id", "not_stored"}
            ok = ok and _texts(list(work.values()))
            report.need(_spans(entry["evidence"]), where, "evidence")
        report.need(ok, where, "credit")
        _keys(report, entry["added"], where, "date before_any_v2_lesson")
        shown = {"name": entry["name"], "aliases": entry["aliases"], "kind": entry["kind"]}
        if status != "generic":
            public.append({**shown, "not_usable_yet": True} if status in BARRED else shown)

    for position, entry in enumerate(sealed["entries"], 1):
        where = _name_at(entry, position, index)
        guarded(report, where, lambda e=entry, w=where: check(e, w))  # type: ignore[misc]
    listed = [{k: e[k] for k in e if k != "not_creditable"} for e in index["attribution"]]
    report.need(public == listed, ATTRIBUTION, "index (names)")
    return report


# ------------------------------------------------------------------ the cited sources


def _occurs(name: str, text: str) -> bool:
    """Whole phrase, case-sensitive (contract 8.2)."""
    return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", text))


def check_sources(attribution: Loaded, complexity: Loaded, index: Loaded, papers: Path) -> Report:
    """Every cited arXiv id, passage id and quoted span is in the papers database, and a credit
    rests on spans of the papers it accepts (6.1). The index marks as `not_creditable` exactly the
    aliases that no accepted paper contains (DR-26)."""
    report = Report()
    with sqlite3.connect(f"file:{papers}?mode=ro&immutable=1", uri=True) as db:
        stored = {i: (t, a) for i, t, a in db.execute("SELECT id, title, abstract FROM papers")}
        passages = {
            i: (paper, text)
            for i, paper, text in db.execute(
                "SELECT p.id, s.paper_id, p.text FROM passages p JOIN sources s"
                " ON s.id = p.source_id"
            )
        }
    texts: dict[str, list[str]] = {}
    for paper, text in passages.values():
        texts.setdefault(paper, []).append(text)

    def cited(where: str, evidence: Mapping[str, Any]) -> None:
        if not _keys(report, evidence, where, "arxiv_id where quote", "passage_id"):
            return
        report.counts["quoted spans"] += 1
        paper, quote, place = evidence["arxiv_id"], evidence["quote"], evidence["where"]
        if place == "passage":
            found = passages.get(evidence.get("passage_id", -1), ("", ""))
            ok = found[0] == paper and quote in found[1]
        else:
            ok = place in ("title", "abstract") and "passage_id" not in evidence
            ok = ok and paper in stored and quote in stored[paper][place == "abstract"]
        report.need(ok and paper in stored and bool(quote.strip()), where, "evidence")

    def credit(where: str, entry: Mapping[str, Any]) -> None:
        for evidence in entry["evidence"]:
            cited(where, evidence)
        accepted, work = entry["accepted"], entry["introduced_by"] or {}
        named = {*accepted, *entry.get("tempting_wrong", [])}
        named |= {work["arxiv_id"]} if "arxiv_id" in work else set()
        if not report.need(named <= set(stored), where, "credit"):
            return
        if not accepted:  # its work is not stored: the evidence is where a stored paper cites it
            return
        shown = {e["arxiv_id"] for e in entry["evidence"]}
        allowed = {*accepted, work.get("arxiv_id")}
        report.need(set(accepted) <= shown <= allowed, where, "evidence")
        held = [[*stored[p], *texts.get(p, [])] for p in accepted]
        ok = all(any(_occurs(entry["name"], t) for t in there) for there in held)  # TS15 (c)
        report.need(ok, where, "credit")
        absent = [a for a in entry["aliases"] if not any(_occurs(a, t) for h in held for t in h)]
        marked = next(e for e in index["attribution"] if e["name"] == entry["name"])
        report.need(absent == marked.get("not_creditable", []), where, "index (not_creditable)")

    for position, entry in enumerate(attribution["entries"], 1):
        where = _name_at(entry, position, index)
        guarded(report, where, lambda w=where, e=entry: credit(w, e))  # type: ignore[misc]
    for entry in complexity["entries"]:
        for row in entry["rows"]:
            for item in row["source"].get("evidence", []):
                where = row_name(entry, row)
                guarded(report, where, lambda w=where, i=item: cited(w, i))  # type: ignore[misc]
    return report


# ------------------------------------------------------------------ inputs on the grid (6.2.4)

Vectors = list[list[float]]


def point_text(declared: Sequence[Variable], point: Mapping[str, int]) -> str:
    """`point` in the seed string of 6.2.4: `symbol=value` for each variable, joined by commas with
    no space, in the order in which the public index lists the variant's variables."""
    return ",".join(f"{v.symbol}={point[v.symbol]}" for v in declared)


def _numbers(count: int, mode: str, rng: random.Random, start: int = 0) -> list[float]:
    if mode == "ties":
        return [1.0] * count
    if mode == "ascending":
        return [float(start + i) for i in range(count)]
    return [rng.uniform(-1.0, 1.0) for _ in range(count)]


def _table(rows: int, d: int, mode: str, rng: random.Random) -> Vectors:
    """Random, all equal, or rows in ascending order."""
    if mode == "ascending":
        return [[float(i)] * d for i in range(rows)]
    return [_numbers(d, mode, rng) for _ in range(rows)]


def catalogue_input(
    function: str, variant: str, p: Mapping[str, int], mode: str, rng: random.Random
) -> dict[str, Any]:
    """The inputs of a catalogue function whose variables have the values of `p`."""
    if function in ("dot", "l2_distance"):
        return {"a": _numbers(p["d"], mode, rng), "b": _numbers(p["d"], mode, rng, 1)}
    if function == "attention_cost":  # its counts depend on the values only
        return {"n": p["n"], "d": p["d"], "heads": p["h"], "bytes_per_value": BYTES_PER_VALUE}
    rows = _table(p["N"], p["d"], mode, rng)
    if function == "topk_brute":
        query = [1.0] * p["d"] if mode == "ascending" else _numbers(p["d"], mode, rng)
        return {"query": query, "vectors": rows, "k": p["k"], "variant": variant}
    if function in ("hnsw_build_trace", "hnsw_search_trace"):
        built = {
            "vectors": rows,
            "M": p["M"],
            "ef_construction": p["ef_construction"],
            "seed": f"{mode}:{rng.random()}",
        }
        if function == "hnsw_build_trace":
            return built
        return {**built, "query": _numbers(p["d"], mode, rng), "k": p["k"], "ef": p["ef"]}
    if function == "ivf_assign":
        return {"vectors": rows, "centroids": _table(p["C"], p["d"], mode, rng)}
    if function == "pq_encode":
        width = max(1, p["d"] // p["m"])  # the function refuses an m that does not divide d
        return {
            "vectors": rows,
            "codebooks": [_table(p["K"], width, mode, rng) for _ in range(p["m"])],
        }
    raise RegisterError("no inputs are defined for a function")


def grid_inputs(
    function: str,
    algorithm: str,
    variant: str,
    declared: Sequence[Variable],
    point: Mapping[str, int],
) -> Iterator[dict[str, Any]]:
    """The five inputs of 6.2.4, from one generator in this order: three random ones (values drawn
    uniformly from [-1, 1]), one of equal values, one ascending."""
    rng = random.Random(f"20261214:v2-grid:{algorithm}:{variant}:{point_text(declared, point)}")
    for mode in ("random", "random", "random", "ties", "ascending"):
        yield catalogue_input(function, variant, point, mode, rng)


# ------------------------------------------------------------------ exact rows against the counters


def counted(result: Result, row: Mapping[str, Any]) -> int | None:
    """What the function counted for a row: a counter, or a named output (`attention_cost`)."""
    output = row["source"].get("output")
    if output is not None:
        value = result.outputs.get(output) if isinstance(result.outputs, dict) else None
        return value if isinstance(value, int) else None
    return {(c.step, c.unit, c.shape): c.value for c in result.counters}.get(key_of(row))


Task = tuple[str, str, str, list[Variable], list[dict[str, Any]], list[Point]]


@dataclass
class Tally:
    """One function on some grid points."""

    used: int = 0
    refused: int = 0
    mixed: bool = False  # a point where it refuses some inputs only
    compared: Counter[str] = field(default_factory=Counter)  # row id to comparisons made
    wrong: set[str] = field(default_factory=set)  # row ids
    recorded: set[RowKey] = field(default_factory=set)  # every counter it kept

    def add(self, other: Tally) -> None:
        self.used += other.used
        self.refused += other.refused
        self.mixed |= other.mixed
        self.compared.update(other.compared)
        self.wrong |= other.wrong
        self.recorded |= other.recorded


def count_points(task: Task) -> Tally:
    function, algorithm, variant, declared, rows, points = task
    parsed = [(row, parse_exact(row["expression"])) for row in rows]
    tally = Tally()
    for point in points:
        results = []
        for inputs in grid_inputs(function, algorithm, variant, declared, point):
            try:
                results.append(compute(function, inputs))
            except Refused:
                continue
        if not results:
            tally.refused += 1
            continue
        tally.used += 1
        tally.mixed |= len(results) != INPUTS_PER_POINT
        tally.recorded |= {(c.step, c.unit, c.shape) for r in results for c in r.counters}
        for row, tree in parsed:
            try:
                expected = evaluate(tree, point)
            except NoValue:
                tally.wrong.add(row["id"])
                continue
            for result in results:
                value = counted(result, row)
                tally.compared[row["id"]] += 1
                if value is None or Fraction(value) != expected:
                    tally.wrong.add(row["id"])
    return tally


def tasks(complexity: Loaded, chunk: int = 100) -> list[Task]:
    """Every catalogue function of an entry on its whole grid, with the rows it counts. A function
    that counts no row is run too: every counter it keeps must have a row."""
    out: list[Task] = []
    for entry in complexity["entries"]:
        declared = variables(entry)
        points = list(grid(declared))
        for function in entry["catalogue_functions"]:
            rows = [r for r in entry["rows"] if r["source"].get("function") == function]
            for at in range(0, len(points), chunk):
                part = points[at : at + chunk]
                out.append((function, entry["algorithm"], entry["variant"], declared, rows, part))
    return out


def check_counters(complexity: Loaded, workers: int = MAX_WORKERS) -> Report:
    """Every `counted` row equals its counter at every usable point of the variant's whole grid,
    five inputs each; every such row was in fact compared; every counter has a row, and an exact
    one is `counted`."""
    report = Report()
    work = tasks(complexity)
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            tallies = list(pool.map(count_points, work))
    else:
        tallies = [count_points(task) for task in work]
    found: dict[tuple[str, str, str], Tally] = {}
    for (function, algorithm, variant, *_), tally in zip(work, tallies, strict=True):
        found.setdefault((algorithm, variant, function), Tally()).add(tally)
    for (algorithm, variant, _), tally in found.items():
        where = f"{algorithm}/{variant}"
        report.need(tally.used > 0, where, "counter (a function has no usable grid point)")
        report.need(not tally.mixed, where, "counter (a point is refused for some inputs only)")
        report.counts["function runs, grid points used"] += tally.used
        report.counts["function runs, grid points refused"] += tally.refused
        report.counts["counters compared"] += sum(tally.compared.values())
    for entry in complexity["entries"]:
        name = (entry["algorithm"], entry["variant"])
        recorded = set().union(*(t.recorded for at, t in found.items() if at[:2] == name))
        keys = {key_of(row) for row in entry["rows"]}
        report.need(recorded <= keys, "/".join(name), "counter (one has no row)")
        for row in entry["rows"]:
            at = row_name(entry, row)
            if row["source"]["kind"] == "counted":
                tally = found.get((*name, row["source"]["function"]), Tally())
                full = tally.compared[row["id"]] == tally.used * INPUTS_PER_POINT > 0
                report.need(full and row["id"] not in tally.wrong, at, "counter")
                report.counts["counted rows compared"] += full
            elif row["form"] == "exact":
                report.need(key_of(row) not in recorded, at, "source")
    return report


# ------------------------------------------------------------------ the manifest


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_lines(directory: Path) -> list[str]:
    files = sorted(p for p in directory.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return [f"{sha256(p)}  {p.relative_to(directory).as_posix()}" for p in files]


def check_manifest(manifest: Path, directory: Path) -> Report:
    report = Report()
    if not report.need(manifest.is_file(), manifest.name, "is missing"):
        return report
    written = [x for x in manifest.read_text(encoding="utf-8").splitlines() if x and x[0] != "#"]
    report.need(written == manifest_lines(directory), manifest.name, "does not match the files")
    report.counts["sealed files"] = len(written)
    return report


def check_log(changes: Path, files: Iterable[Path]) -> Report:
    """The latest sha256 that the change log gives after each file's name is the file's own."""
    report = Report()
    if not report.need(changes.is_file(), changes.name, "is missing"):
        return report
    text = changes.read_text(encoding="utf-8")
    for path in files:
        logged = re.findall(rf"`{re.escape(path.name)}`[^`]*`([0-9a-f]{{64}})`", text)
        report.need(logged[-1:] == [sha256(path)], changes.name, f"not the sha256 of {path.name}")
    return report


# ------------------------------------------------------------------ the commands


def validate(
    index_path: Path = INDEX_PATH,
    sealed: Path = SEALED_DIR,
    papers: Path = PAPERS_PATH,
    manifest: Path = MANIFEST_PATH,
    changes: Path = CHANGES_PATH,
    papers_sha256: str = PAPERS_SHA256,
    workers: int = MAX_WORKERS,
) -> Report:
    """Every check. The form is checked first: the later checks need well-formed files."""
    index = load(index_path)
    attribution, complexity = load(sealed / ATTRIBUTION), load(sealed / COMPLEXITY)
    report = check_index(index)
    if report.problems:
        return report

    def run(where: str, check: Callable[[], Report]) -> None:
        guarded(report, where, lambda: report.add(check()))

    run(COMPLEXITY, lambda: check_complexity(complexity, index))
    run(ATTRIBUTION, lambda: check_attribution(attribution, index))
    report.add(check_manifest(manifest, sealed))
    files = [index_path, *sorted(p for p in sealed.iterdir() if p.is_file())]
    report.add(check_log(changes, files))
    report.need(sha256(papers) == papers_sha256, papers.name, "is not the pinned file")
    if report.problems:
        return report
    run("sources", lambda: check_sources(attribution, complexity, index, papers))
    run(COMPLEXITY, lambda: check_counters(complexity, workers))
    return report


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m eval.course3_registers")
    parser.add_argument("command", choices=("validate", "seal"))
    parser.add_argument("--yes", action="store_true", help="do it; without it, print the plan only")
    args = parser.parse_args(arguments)
    if args.command == "seal":
        print(f"Plan: write {MANIFEST_PATH.relative_to(ROOT)} from the files in the sealed folder.")
    else:
        print("Plan: check the public index and the sealed registers; read only, no network.")
    if not args.yes:
        print("Nothing done. Run again with --yes.")
        return 0
    try:
        if args.command == "seal":
            lines = manifest_lines(SEALED_DIR)
            head = "# sha256 of each file in data/eval/courses/v2/registers/ (sealed, gitignored)"
            MANIFEST_PATH.write_text("\n".join([head, *lines, ""]), encoding="utf-8")
            print("\n".join(lines))
            return 0
        report = validate()
    except RegisterError as error:  # its text is written here, and names a file only
        print(f"Cannot check: {error}", file=sys.stderr)
        return 2
    except Exception as error:  # a message or traceback may quote sealed content
        name = getattr(error, "filename", None)
        print(f"Cannot check: {type(error).__name__} {name or ''}".rstrip(), file=sys.stderr)
        return 2
    print(json.dumps(dict(sorted(report.counts.items())), indent=2, ensure_ascii=False))
    for problem in report.problems:
        print(f"PROBLEM {problem}")
    print("FAIL" if report.problems else "PASS")
    return 1 if report.problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
