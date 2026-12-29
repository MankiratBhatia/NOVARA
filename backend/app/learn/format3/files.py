"""The files of a format 3 course, read and checked together (`contract_v2` sections 1.2 to 1.4, 2,
6.6, 8.1, 8.4, 8.5 and 10).

`read_course` takes a reader of paths under the data folder and returns every file the course
needs, or raises one of the errors below: nothing is repaired and nothing is written. The stage
maps them to its own not-ready errors. `check_names` and `check_notation` are the part that needs
stored papers: a header string may name only what the lesson credits (8.3), a lab file names no
author, and a notation string, which can have no credit, names no paper's thing at all.

**Reading.** UTF-8 YAML, plain data only: an alias, a tag, a repeated key, a key that is not text
and any value JSON does not have are refused, so a small file cannot grow into a large one. A path
is always built here from a checked key, id or slug.

Library lessons are read from the course's parts and from every prerequisite, whether or not the
course lists them (5.11). A library prerequisite with neither an entry nor a file is not an error
(v1 C12); it is in `unavailable`.

Dependency rule: `app.learn.*`, the standard library, PyYAML and Pydantic.
"""

from __future__ import annotations

import ast
import hashlib
import json
import math
import re
import sys
import tokenize
import unicodedata
from collections.abc import Collection, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Protocol, TypeGuard, TypeVar

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from app.learn.blocks import sentence_problem
from app.learn.curriculum import SLUG, Library, LibraryError, find_cycle, parse_library
from app.learn.format3 import lexicon
from app.learn.format3.credits import CreditSource, find_names, resolve, uncredited
from app.learn.format3.expressions import ExpressionError, source
from app.learn.format3.expressions import parse_symbol as parse_declared
from app.learn.format3.models import (
    ELEMENTS,
    LEVELS,
    SECTIONS,
    Code,
    Comparison,
    Complexity,
    Derivation,
    Disagreement,
    FileBlock,
    FileSentence,
    Gap,
    Lab,
    LessonFile,
    Level,
    Link,
    PaperId,
    PlainText,
    Practice,
    Prose,
    RecordId,
    Strict,
    SymbolEntry,
    Text,
    texts_in,
)
from app.learn.outline import LIBRARY_PREFIX, Outline, order_problems
from app.learn.outline import resolve as lesson_of
from app.learn.sentences import split_sentences
from app.learn.spans import number_tokens
from app.learn.verify import Detector, NameLists

LESSON_ID: Final = re.compile(r"[a-z0-9][a-z0-9._-]{0,80}\Z")
MAX_LISTED: Final = 30  # library-reference papers, and bibliographic records (13)
MAX_REASON: Final = 500
MAX_INT_BITS: Final = 1024  # beyond any float; Python cannot print much longer ones
LAB_FILES: Final = {"starter": "starter.py", "solution": "solution.py", "tests": "test_lab.py"}
LAB_COMMAND: Final = "python -m unittest test_lab"

CONCEPTS: Final = "curriculum/concepts.yaml"
LIBRARY_OUTLINE: Final = "curriculum/outline_v2.yaml"
LIBRARY_GLOSSARY: Final = "curriculum/glossary_v2.yaml"
LIBRARY_NOTATION: Final = "curriculum/notation_v2.yaml"
CREDIT_RECORDS: Final = "curriculum/credit_records.yaml"
REFERENCE_PAPERS: Final = "curriculum/reference_papers.yaml"


class CourseFileError(ValueError):
    """A file of the course is missing or invalid. The text names the file and the reason, with
    control characters escaped and at most `MAX_REASON` characters."""

    def __init__(self, reason: str) -> None:
        shown = "".join(c if c.isprintable() else ascii(c)[1:-1] for c in reason[:MAX_REASON])
        super().__init__(shown)


class MissingOutline(CourseFileError):
    pass


class OutlineFileError(CourseFileError):
    pass


class LibraryFileError(CourseFileError):
    pass


class LessonFileError(CourseFileError):
    pass


class GlossaryFileError(CourseFileError):
    pass


class ListFileError(CourseFileError):
    """The credit-record list or the reference-paper list."""


class Unreadable(Exception):
    """Raised by a reader for a file it will not read (a link, a folder, too large)."""


class Reader(Protocol):
    """Reads a file by its path under the data folder.

    None only when the file or a folder above it does not exist. Anything else is `Unreadable`
    with a fixed reason: a link at any part of the path, not a regular file, over the size limit
    (the only bound on the time the checks below take), a permission. Nothing else is raised."""

    def read(self, path: str) -> bytes | None: ...


# ------------------------------------------------------------------------------- reading
class _Loader(yaml.SafeLoader):
    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.events.AliasEvent):
            raise yaml.YAMLError("an alias (*name) is not allowed")
        if getattr(self.peek_event(), "tag", None) is not None:
            raise yaml.YAMLError("a tag (!name) is not allowed")
        return super().compose_node(parent, index)

    def construct_mapping(self, node: Any, deep: bool = False) -> dict[Hashable, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if not isinstance(key, str):
                raise yaml.YAMLError(f"the key {key!r} is not text")
            if key in seen:
                raise yaml.YAMLError(f"the key {key!r} is repeated")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def _is_data(value: Any) -> bool:
    if isinstance(value, dict):
        return all(_is_data(v) for kv in value.items() for v in kv)
    if isinstance(value, list):
        return all(_is_data(v) for v in value)
    if isinstance(value, str):
        return not any("\ud800" <= c <= "\udfff" for c in value)  # cannot be stored as UTF-8
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, int):
        return value.bit_length() <= MAX_INT_BITS
    return value is None


def parse_yaml(data: bytes) -> dict[str, Any]:
    """The mapping in a file. Raises `ValueError` with a short reason."""
    try:
        # `_Loader` is a `SafeLoader`: it builds plain values only, never Python objects.
        raw = yaml.load(data.decode("utf-8"), Loader=_Loader)  # noqa: S506
        if raw is not None and not isinstance(raw, dict):
            raise ValueError("expected a mapping")
        if not _is_data(raw):
            raise ValueError("holds a value that is not plain data")
    except yaml.YAMLError as exc:
        reason = str(exc).splitlines()[0] if str(exc) else "invalid"
        raise ValueError(f"not valid YAML ({reason})") from exc
    except UnicodeDecodeError as exc:
        raise ValueError("not UTF-8 text") from exc
    except RecursionError as exc:
        raise ValueError("nested too deeply") from exc
    except OverflowError as exc:
        raise ValueError("holds a number out of range") from exc
    return raw or {}


_Parsed = TypeVar("_Parsed", bound=BaseModel)


def _validate(model: type[_Parsed], raw: Any) -> _Parsed:
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise ValueError(f"{where}: {first['msg']}" if where else first["msg"]) from exc


def canonical_sha256(value: Any) -> str:
    """The sha256 of the canonical JSON of 1.5 (v1 5.9)."""
    text = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------- shown strings
_NO_NAMES: Final = Detector(NameLists((), (), (), (), ()))


def string_problem(text: str) -> str | None:
    """Why a header or notation string may not be shown, papers' names apart (2.4)."""
    problem = sentence_problem(text)
    if problem:
        return problem
    if found := lexicon.hedges(text):
        return f"a claim of generality ({found[0]!r})"
    if found := lexicon.research_reporting(text):
        return f"reports research ({found[0]!r})"
    if item := _NO_NAMES.research_item(text):
        return f"carries research (item {item})"
    return None


def _require_plain(what: str, text: str) -> None:
    if problem := string_problem(text):
        raise ValueError(f"{what}: {problem}")


# ------------------------------------------------------------------------------ outline
class Objective(Strict):
    id: str = Field(pattern=r"^o[0-9]{1,4}$")
    level: Level
    verb: str
    text: Text
    mechanisms: list[str]

    @model_validator(mode="after")
    def _rules(self) -> Objective:
        words = lexicon.VERBS[self.level].get(self.verb)
        if words is None:
            raise ValueError(f"{self.verb!r} is not a verb of the level {self.level}")
        if not re.match(rf"{re.escape(words)}(?![^\W_])", self.text):
            raise ValueError(f"the text starts with {words!r}")
        if self.verb == "explain_plain" and re.match(r"explain\s+why\b", self.text, re.I):
            raise ValueError("a Core objective does not start with 'Explain why'")
        if found := lexicon.matches(self.text, lexicon.BANNED_VERBS):
            raise ValueError(f"the verb {found[0]!r} is banned")
        _require_plain("text", self.text)
        if len(split_sentences(self.text)) != 1:
            raise ValueError("the text is one sentence")
        return self


class Mechanism(Strict):
    id: str = Field(pattern=r"^m[0-9]{1,4}$")
    name: Text

    @field_validator("name")
    @classmethod
    def _plain(cls, value: str) -> str:
        _require_plain("name", value)
        return value


class OutlineEntry(Strict):
    title: Text
    objectives: list[Objective]
    mechanisms: list[Mechanism] = Field(min_length=1, max_length=3)
    split_from: str | None = None

    @model_validator(mode="after")
    def _rules(self) -> OutlineEntry:
        _require_plain("title", self.title)
        declared = [m.id for m in self.mechanisms]
        ids = [o.id for o in self.objectives]
        if len(set(declared)) != len(declared) or len(set(ids)) != len(ids):
            raise ValueError("an objective or mechanism id is used twice")
        for level in LEVELS:
            count = sum(o.level == level for o in self.objectives)
            if not 2 <= count <= 5:
                raise ValueError(f"{count} objectives at the level {level}; 2 to 5 are needed")
        for objective in self.objectives:
            if unknown := set(objective.mechanisms) - set(declared):
                raise ValueError(f"{objective.id} names the unknown mechanism {min(unknown)!r}")
        return self


class _LibraryOutline(Strict):
    lessons: dict[str, OutlineEntry]


class _CourseOutline(Strict):
    topic: str
    parts: dict[str, list[str]]
    lessons: dict[str, OutlineEntry]


# -------------------------------------------------------------------- glossary, notation
class Term(Strict):
    term: Text
    variants: list[Text] = Field(default_factory=list)
    home: str

    @model_validator(mode="after")
    def _plain(self) -> Term:
        for text in (self.term, *self.variants):
            if problem := sentence_problem(text):
                raise ValueError(f"{text!r}: {problem}")
        return self


class _Glossary(Strict):
    terms: list[Term]


class _Notation(Strict):
    symbols: list[SymbolEntry]


# --------------------------------------------------------------------- the reviewed lists
class CreditRecord(Strict):
    record_id: RecordId
    names: list[PlainText] = Field(min_length=1)
    reason: Text
    reviewed: bool


class ReferencePaper(Strict):
    arxiv_id: PaperId
    reason: Text
    reviewed: bool


class _CreditRecords(Strict):
    records: list[CreditRecord] = Field(max_length=MAX_LISTED)


class _ReferencePapers(Strict):
    papers: list[ReferencePaper] = Field(max_length=MAX_LISTED)


# ------------------------------------------------------------------------------- result
@dataclass(frozen=True)
class LabFile:
    path: str  # relative to the data folder
    sha256: str
    text: str


@dataclass(frozen=True)
class CourseFiles:
    topic: str
    library: Library
    parts: Outline
    entries: dict[str, OutlineEntry]  # library and course, by lesson key
    entry_sha256: dict[str, str]
    lessons: dict[str, LessonFile]  # listed and required; an entry without one is unwritten
    unavailable: tuple[str, ...]  # required library lessons with no file
    library_terms: tuple[Term, ...]
    course_terms: tuple[Term, ...]
    library_notation: tuple[SymbolEntry, ...]
    course_notation: tuple[SymbolEntry, ...]
    credit_records: tuple[CreditRecord, ...]
    reference_papers: tuple[ReferencePaper, ...]
    labs: dict[tuple[str, str], dict[str, LabFile]]  # (lesson key, block id) -> its files
    sha256: dict[str, str]  # of every file read, by path: the re-run key

    @property
    def outline_sha256(self) -> dict[str, str]:
        course = self.sha256[course_file(self.topic, "outline_v2")]
        return {"library": self.sha256[LIBRARY_OUTLINE], "course": course}


def course_file(topic: str, name: str) -> str:
    return f"courses/{topic}/{name}.yaml"


def is_library(key: str) -> bool:
    return key.startswith(LIBRARY_PREFIX)


def _folder(key: str) -> tuple[str, str]:
    """(the folder that holds a lesson's `lessons_v2` and `labs_v2`, the lesson's own name)."""
    prefix, _, name = key.partition("/")
    return ("curriculum" if is_library(key) else f"courses/{prefix}"), name


def lesson_path(key: str) -> str:
    folder, name = _folder(key)
    return f"{folder}/lessons_v2/{name}.yaml"


def lab_path(key: str, lab_id: str, file: str) -> str:
    folder, name = _folder(key)
    return f"{folder}/labs_v2/{name}/{lab_id}/{file}"


# ------------------------------------------------------------------------------ the read
class _Files:
    """Reads and hashes files; every failure becomes the error of the kind of file."""

    def __init__(self, reader: Reader) -> None:
        self._reader = reader
        self.sha256: dict[str, str] = {}

    def data(self, path: str, error: type[CourseFileError]) -> bytes | None:
        try:
            data = self._reader.read(path)
        except (Unreadable, OSError) as exc:
            raise error(f"{path}: cannot be read ({exc})") from exc
        if data is not None:
            self.sha256[path] = hashlib.sha256(data).hexdigest()
        return data

    def mapping(self, path: str, error: type[CourseFileError]) -> dict[str, Any] | None:
        data = self.data(path, error)
        if data is None:
            return None
        try:
            return parse_yaml(data)
        except ValueError as exc:
            raise error(f"{path}: {exc}") from exc

    def model(
        self, path: str, model: type[_Parsed], error: type[CourseFileError]
    ) -> tuple[_Parsed, dict[str, Any]] | None:
        raw = self.mapping(path, error)
        if raw is None:
            return None
        try:
            return _validate(model, raw), raw
        except ValueError as exc:
            raise error(f"{path}: {exc}") from exc


def read_course(reader: Reader, topic: str) -> CourseFiles:
    """Every format 3 file of the course of `topic` (a stored topic's slug)."""
    if not SLUG.fullmatch(topic) or topic == LIBRARY_PREFIX.rstrip("/"):
        raise OutlineFileError(f"{topic!r} cannot be a course's topic")
    files = _Files(reader)
    course_path = course_file(topic, "outline_v2")
    course = files.model(course_path, _CourseOutline, OutlineFileError)
    if course is None:
        raise MissingOutline(f"{course_path}: no such file")
    library = _read_library(files)
    shared = files.model(LIBRARY_OUTLINE, _LibraryOutline, OutlineFileError)
    if shared is None:
        raise OutlineFileError(f"{LIBRARY_OUTLINE}: no such file")
    parts = _check_outlines(topic, course_path, course[0], shared[0], library)
    entries = {**shared[0].lessons, **course[0].lessons}
    raw = {**shared[1]["lessons"], **course[1]["lessons"]}

    library_terms, course_terms = _read_glossaries(files, topic, shared[0], course[0])
    library_notation, course_notation = _read_notations(files, topic)
    lessons, unavailable = _read_lessons(files, parts, entries, library)
    _check_order(parts, lessons, library, unavailable)
    terms = {t.term: t for t in (*library_terms, *course_terms)}
    for key, lesson in lessons.items():
        _in_lesson(key, lambda k=key, le=lesson: check_lesson(le, entries[k], terms))
    _check_course_credits(parts, lessons)
    _check_code_references(lessons)
    return CourseFiles(
        topic=topic,
        library=library,
        parts=parts,
        entries=entries,
        entry_sha256={key: canonical_sha256(entry) for key, entry in raw.items()},
        lessons=lessons,
        unavailable=tuple(unavailable),
        library_terms=library_terms,
        course_terms=course_terms,
        library_notation=library_notation,
        course_notation=course_notation,
        credit_records=_read_credit_records(files),
        reference_papers=_read_reference_papers(files),
        labs=_read_labs(files, lessons),
        sha256=files.sha256,
    )


def _read_library(files: _Files) -> Library:
    raw = files.mapping(CONCEPTS, LibraryFileError)
    if raw is None:
        raise LibraryFileError(f"{CONCEPTS}: no such file")
    try:
        library = parse_library(raw, sha256=files.sha256[CONCEPTS])
    except LibraryError as exc:
        raise LibraryFileError(str(exc)) from exc
    for slug in library.slugs():  # a path is built from it
        if not SLUG.fullmatch(slug):
            raise LibraryFileError(f"{CONCEPTS}: {slug!r} is not a slug")
    return library


def _check_outlines(
    topic: str, path: str, course: _CourseOutline, shared: _LibraryOutline, library: Library
) -> Outline:
    if course.topic != topic:
        raise OutlineFileError(f"{path}: the topic {course.topic!r} is not {topic!r}")
    for key in shared.lessons:
        if not is_library(key) or key.removeprefix(LIBRARY_PREFIX) not in library.slugs():
            raise OutlineFileError(f"{LIBRARY_OUTLINE}: {key!r} is not `library/<concept slug>`")
    for key in course.lessons:
        prefix, _, name = key.partition("/")
        if prefix != topic or not LESSON_ID.match(name):
            raise OutlineFileError(f"{path}: {key!r} is not `{topic}/<id>`")
    known = {*shared.lessons, *course.lessons}
    for where, lessons in ((LIBRARY_OUTLINE, shared.lessons), (path, course.lessons)):
        for key, entry in lessons.items():
            if entry.split_from is not None and not _is_key(entry.split_from, topic):
                raise OutlineFileError(f"{where}: {key}: `split_from` is not a lesson key")
    try:
        parts = _validate(Outline, {"topic": topic, "parts": course.parts})
    except ValueError as exc:
        raise OutlineFileError(f"{path}: {exc}") from exc
    listed = parts.keys()
    for key in listed:
        if key not in known:
            raise OutlineFileError(f"{path}: {key!r} has no entry in an outline")
    return parts


def _is_key(key: str, topic: str) -> bool:
    prefix, _, name = key.partition("/")
    return bool(prefix in ("library", topic) and LESSON_ID.match(name))


def _read_glossaries(
    files: _Files, topic: str, shared: _LibraryOutline, course: _CourseOutline
) -> tuple[tuple[Term, ...], tuple[Term, ...]]:
    course_path = course_file(topic, "glossary_v2")
    found = files.model(LIBRARY_GLOSSARY, _Glossary, GlossaryFileError)
    if found is None:
        raise GlossaryFileError(f"{LIBRARY_GLOSSARY}: no such file")
    own = files.model(course_path, _Glossary, GlossaryFileError)
    library_terms, course_terms = tuple(found[0].terms), tuple(own[0].terms if own else ())
    seen: set[str] = set()
    for path, terms, homes in (
        (LIBRARY_GLOSSARY, library_terms, shared.lessons),
        (course_path, course_terms, course.lessons),
    ):
        for term in terms:
            if term.home not in homes:
                raise GlossaryFileError(f"{path}: {term.term!r}: no lesson {term.home!r} there")
            for text in (term.term, *term.variants):
                # As section 9 matches, so no sentence can hold two terms at one place.
                key = lexicon.normalise(text)
                if key in seen:
                    raise GlossaryFileError(f"{path}: {text!r} is listed twice")
                seen.add(key)
    return library_terms, course_terms


def _read_notations(
    files: _Files, topic: str
) -> tuple[tuple[SymbolEntry, ...], tuple[SymbolEntry, ...]]:
    course_path = course_file(topic, "notation_v2")
    found = files.model(LIBRARY_NOTATION, _Notation, GlossaryFileError)
    if found is None:
        raise GlossaryFileError(f"{LIBRARY_NOTATION}: no such file")
    own = files.model(course_path, _Notation, GlossaryFileError)
    library_symbols, course_symbols = tuple(found[0].symbols), tuple(own[0].symbols if own else ())
    seen: set[str] = set()
    for path, symbols in ((LIBRARY_NOTATION, library_symbols), (course_path, course_symbols)):
        for entry in symbols:
            try:
                name = source(parse_declared(entry.symbol))
            except ExpressionError as exc:
                raise GlossaryFileError(f"{path}: {entry.symbol!r}: {exc}") from exc
            if name in seen:
                raise GlossaryFileError(f"{path}: the symbol {entry.symbol!r} is listed twice")
            seen.add(name)
            for text in (entry.meaning, entry.units):
                if text is not None and (problem := string_problem(text)):
                    raise GlossaryFileError(f"{path}: {entry.symbol!r}: {text!r}: {problem}")
    return library_symbols, course_symbols


def _read_credit_records(files: _Files) -> tuple[CreditRecord, ...]:
    found = files.model(CREDIT_RECORDS, _CreditRecords, ListFileError)
    records = found[0].records if found else []
    _once(CREDIT_RECORDS, [r.record_id for r in records])
    return tuple(records)


def read_reference_papers(reader: Reader) -> tuple[ReferencePaper, ...]:
    """The reviewed list of 8.5 on its own, for the fetch command. A missing file is empty."""
    return _read_reference_papers(_Files(reader))


def _read_reference_papers(files: _Files) -> tuple[ReferencePaper, ...]:
    found = files.model(REFERENCE_PAPERS, _ReferencePapers, ListFileError)
    papers = found[0].papers if found else []
    _once(REFERENCE_PAPERS, [p.arxiv_id for p in papers])
    return tuple(papers)


def _once(path: str, ids: Sequence[str]) -> None:
    if len(set(ids)) != len(ids):
        raise ListFileError(f"{path}: an entry is listed twice")


# ------------------------------------------------------------------------------ lessons
def _read_lessons(
    files: _Files, parts: Outline, entries: Mapping[str, OutlineEntry], library: Library
) -> tuple[dict[str, LessonFile], list[str]]:
    keys = parts.keys()
    lessons: dict[str, LessonFile] = {}
    unavailable: list[str] = []
    todo, seen = list(keys), set(keys)
    while todo:
        key = todo.pop(0)
        path = lesson_path(key)
        found = files.model(path, LessonFile, LessonFileError)
        if found is None:
            if key not in keys:
                unavailable.append(key)
            continue
        if key not in entries:
            raise OutlineFileError(f"{path}: the lesson has no entry in {LIBRARY_OUTLINE}")
        lesson = lessons[key] = found[0]
        if lesson.key != key:
            raise LessonFileError(f"{path}: the key {lesson.key!r} is not {key!r}")
        allowed = () if is_library(key) else keys
        for prerequisite in lesson.prerequisites:
            slug = prerequisite.removeprefix(LIBRARY_PREFIX)
            if prerequisite not in allowed and slug not in library.slugs():
                raise LessonFileError(f"{path}: unknown prerequisite {prerequisite!r}")
            needed = lesson_of(prerequisite, keys)
            if needed not in seen:
                seen.add(needed)
                todo.append(needed)
    return lessons, unavailable


def _edges(lessons: Mapping[str, LessonFile]) -> dict[str, list[str]]:
    """Each lesson's prerequisites that have a file."""
    return {
        key: [n for p in lesson.prerequisites if (n := lesson_of(p, lessons)) in lessons]
        for key, lesson in lessons.items()
    }


def required_lessons(lessons: Mapping[str, LessonFile]) -> dict[str, set[str]]:
    """The lessons with a file that each lesson requires, directly or through another."""
    edges = _edges(lessons)
    closure: dict[str, set[str]] = {}
    for key in lessons:
        found = closure[key] = set()
        todo = [key]
        while todo:
            for needed in edges[todo.pop()]:
                if needed not in found:
                    found.add(needed)
                    todo.append(needed)
    return closure


def _check_order(
    parts: Outline,
    lessons: Mapping[str, LessonFile],
    library: Library,
    unavailable: Collection[str],
) -> None:
    edges = [(key, needed) for key, found in _edges(lessons).items() for needed in found]
    if cycle := find_cycle(lessons, edges):
        raise LessonFileError(f"prerequisite cycle: {' -> '.join(cycle)}")
    problems = order_problems(
        parts,
        {key: lesson.prerequisites for key, lesson in lessons.items()},
        library_slugs=library.slugs(),
        available_library={*lessons, *unavailable},
    )
    for problem in problems:
        if problem.kind == "later":
            raise LessonFileError(
                f"{lesson_path(problem.lesson)}: the prerequisite {problem.prerequisite!r} "
                "comes later in the outline"
            )


def _in_lesson(key: str, check: Any) -> None:
    try:
        check()
    except ValueError as exc:
        raise LessonFileError(f"{lesson_path(key)}: {exc}") from exc


def _check_course_credits(parts: Outline, lessons: Mapping[str, LessonFile]) -> None:
    """A credited name has one source in the course: its listed lessons (8.1)."""
    known: dict[str, tuple[str, str]] = {}
    listed = parts.keys()
    for key in listed:
        for credit in lessons[key].held_credits if key in lessons else []:
            first, owner = known.setdefault(credit.name, (credit.source, key))
            if first != credit.source:
                raise LessonFileError(
                    f"{lesson_path(key)}: {credit.name!r} is credited to {credit.source} here "
                    f"and to {first} in {owner}"
                )


def _check_code_references(lessons: Mapping[str, LessonFile]) -> None:
    """A complexity block names a `code` block of its lesson or of a prerequisite lesson, and a
    function that does not declare `none` there (3.6, 4.1)."""
    required = required_lessons(lessons)
    for key, lesson in lessons.items():
        for block in lesson.blocks:
            if not isinstance(block, Complexity) or block.code_block is None:
                continue
            where = f"{lesson_path(key)}: block {block.id}"
            other, mark, block_id = block.code_block.block.rpartition("#")
            if mark and other not in required[key]:
                raise LessonFileError(f"{where}: {other!r} is not a prerequisite lesson")
            blocks = lessons[other if mark else key].blocks
            code = next((b for b in blocks if b.id == block_id), None)
            if code is None:
                raise LessonFileError(f"{where}: no block {block.code_block.block!r}")
            if not isinstance(code, Code):
                continue  # a block of another kind drops this one: the verifier's rule
            declared = code.implements.get(block.code_block.function)
            if declared is not None and declared.none is not None:
                raise LessonFileError(
                    f"{where}: {block.code_block.function!r} declares `none` in {code.id}"
                )


# --------------------------------------------------------------------- one lesson's rules
_SECTION_CODES: Final = {
    "header": "H",
    "core": "L",
    "deeper": "L",
    "under_the_hood": "L",
    "research_exploration": "X",
    "summary": "S",
}


def check_lesson(lesson: LessonFile, entry: OutlineEntry, terms: Mapping[str, Term]) -> None:
    """The rules of a file that need no stored paper. Raises `ValueError` with the reason."""
    if lesson.title != entry.title:
        raise ValueError("the title is not the outline's")
    _check_header(lesson, entry)
    objectives = {o.id: o for o in entry.objectives}
    recaps: set[str] = set()
    last = 0
    for block in lesson.blocks:
        try:
            place = SECTIONS.index(block.section)
            if place < last:
                raise ValueError(f"the section {block.section} comes after {SECTIONS[last]}")
            last = place
            _check_place(block)
            _check_tags(block, entry, objectives)
            _check_sentences(block)
            if isinstance(block, Prose) and block.recap and block.level is not None:
                if block.level in recaps:
                    raise ValueError(f"a second recap of the level {block.level}")
                recaps.add(block.level)
        except ValueError as exc:
            raise ValueError(f"block {block.id}: {exc}") from exc
    _check_links(lesson)
    _check_definitions(lesson, terms)
    shown = [text for block in lesson.blocks for text in texts_in(block.model_dump())]
    _check_follows(lesson, [*header_strings(lesson, entry), *shown])


def header_strings(lesson: LessonFile, entry: OutlineEntry) -> list[str]:
    reasons = [n.reason for m in lesson.mechanisms.values() for n in m.not_applicable]
    return [
        entry.title,
        *(m.name for m in entry.mechanisms),
        *(o.text for o in entry.objectives),
        *reasons,
    ]


def _check_header(lesson: LessonFile, entry: OutlineEntry) -> None:
    declared = {m.id for m in entry.mechanisms}
    names = {c.name for c in lesson.held_credits if c.relation == "names"}
    sources: dict[str, str] = {}
    for credit in lesson.held_credits:
        if sources.setdefault(credit.name, credit.source) != credit.source:
            raise ValueError(f"credits: {credit.name!r} has two sources")
    for key, mechanism in lesson.mechanisms.items():
        if key not in declared:
            raise ValueError(f"mechanisms: {key!r} is not in the outline")
        if mechanism.credit is not None and mechanism.credit not in names:
            raise ValueError(f"mechanisms: {key}: no credit names {mechanism.credit!r}")
        for waiver in mechanism.not_applicable:
            _require_plain(f"mechanisms: {key}: the reason for {waiver.target}", waiver.reason)


def _check_place(block: FileBlock) -> None:
    """Section, label, level, part, recap and closing (2.1, 2.3)."""
    kind = getattr(block, "kind", "?")
    code = _SECTION_CODES[block.section]
    if code not in block.PLACES.get(block.label, ""):
        raise ValueError(f"a {kind} labelled {block.label} is not allowed in {block.section}")
    if (block.level is not None) != (code == "S"):
        raise ValueError("`level` is given in the summary, on every block, and nowhere else")
    if (block.part is not None) != (code == "X"):
        raise ValueError("`part` is given in the research exploration, and nowhere else")
    if block.recap and not (code == "S" and isinstance(block, Prose)):
        raise ValueError("only a prose block of the summary is a recap")
    if block.closing != (code == "S" and isinstance(block, Practice)):
        raise ValueError("`closing` is true on every practice item of the summary, only there")
    only = {"disagreement": "R7", "evolution": "R9", "comparison": "R6"}.get(kind)
    if code == "X" and only is not None and block.part != only:
        raise ValueError(f"a {kind} belongs to part {only}")
    if isinstance(block, Gap):
        _check_gap(block, code)


def _check_gap(block: Gap, code: str) -> None:
    if code == "X" and block.evidence:
        raise ValueError("`evidence` belongs to a Gap of a level")
    if (block.missing is not None) != (code == "X" or block.evidence):
        raise ValueError("`missing` is given in a part's Gap and with `evidence`, only there")
    if block.missing is not None:
        _require_plain("missing", block.missing)
        if number_tokens(block.missing):
            raise ValueError("missing: holds a number")


def _level(block: FileBlock) -> str | None:
    return block.section if block.section in LEVELS else block.level


def _check_tags(block: FileBlock, entry: OutlineEntry, objectives: Mapping[str, Objective]) -> None:
    """Mechanisms, objectives, duties and elements (2.7)."""
    declared = {m.id for m in entry.mechanisms}
    for name in block.mechanisms:
        if name not in declared:
            raise ValueError(f"the mechanism {name!r} is not declared")
    named = list(block.objectives)
    if isinstance(block, Practice):
        if block.objective is not None:
            if named not in ([], [block.objective]):
                raise ValueError("`objectives` repeats the item's one `objective`")
            named = [block.objective]
        if len(named) != 1:
            raise ValueError("a practice item has exactly one objective")
    level = _level(block)
    for name in named:
        if name not in objectives:
            raise ValueError(f"the objective {name!r} is not declared")
        if isinstance(block, Practice) and objectives[name].level != level:
            raise ValueError(f"the objective {name!r} is not of the item's level")
    if (block.duty or block.element) and not block.mechanisms:
        raise ValueError("a duty or element needs a mechanism")
    for element in block.element or []:
        if element not in ELEMENTS.get(level or "", ()):
            raise ValueError(f"{element!r} is not an element of the block's level")


def _from_papers(block: FileBlock) -> TypeGuard[Comparison]:
    return isinstance(block, Comparison) and block.label == "research"


def _check_sentences(block: FileBlock) -> None:
    """Which fields a sentence may have (2.4)."""
    teaching = block.label == "teaching" or isinstance(block, Disagreement)
    if block.claim_class is not None and block.label != "teaching":
        raise ValueError("a default `claim_class` belongs to the label teaching")
    sids: set[str] = set()
    sentences = block.written()
    if _from_papers(block) and any(h != FileSentence(text=h.text) for h in block.header):
        raise ValueError("a header of part R6 is plain text")
    for at, sentence in enumerate(sentences):
        where = f"sentence {at}"
        if sentence.sid is not None:
            if sentence.sid in sids:
                raise ValueError(f"{where}: the sid {sentence.sid!r} is used twice")
            sids.add(sentence.sid)
        if not teaching:
            if sentence != FileSentence(text=sentence.text, sid=sentence.sid):
                raise ValueError(f"{where}: only a Teaching sentence has these fields")
            continue
        claim_class = sentence.claim_class or block.claim_class
        if claim_class is None:
            raise ValueError(f"{where}: no `claim_class`")
        if sentence.defines is not None and claim_class != "definition":
            raise ValueError(f"{where}: `defines` belongs to a definition")
        if sentence.links and not sentence.synthesis:
            raise ValueError(f"{where}: `links` belongs to a synthesis sentence")


def _check_links(lesson: LessonFile) -> None:
    """Every block and `sid` a block points to exists in the lesson. Whether an existing target is
    of a kind that may be pointed to is the verifier's: the outcome there is a drop."""
    blocks: dict[str, FileBlock] = {b.id: b for b in lesson.blocks}
    for block in lesson.blocks:
        links: list[Link] = getattr(block, "links", [])
        targets = [link.block for link in links]
        targets += [name for s in block.written() for name in s.links]
        if isinstance(block, Disagreement):
            targets += block.findings
        if isinstance(block, Derivation) and block.final.block is not None:
            targets.append(block.final.block)
        if isinstance(block, Comparison):
            cells = [c for row in block.rows if isinstance(row, list) for c in row]
            targets += [c.source.block for c in cells if c.source.block is not None]
        for target in targets:
            if target not in blocks:
                raise ValueError(f"block {block.id}: no block {target!r}")
        for link in links:
            sids = {s.sid for s in blocks[link.block].written()}
            if link.sentence is not None and link.sentence not in sids:
                raise ValueError(f"block {block.id}: no sentence {link.sentence!r} in {link.block}")
    for credit in lesson.held_credits:
        if credit.block is not None and credit.block not in blocks:
            raise ValueError(f"credits: {credit.name!r}: no block {credit.block!r}")


def _check_definitions(lesson: LessonFile, terms: Mapping[str, Term]) -> None:
    seen: set[str] = set()
    for block in lesson.blocks:
        for sentence in block.written():
            if sentence.defines is None:
                continue
            where = f"block {block.id}: `defines` {sentence.defines!r}"
            term = terms.get(sentence.defines)
            if term is None or term.home != lesson.key:
                raise ValueError(f"{where}: not a glossary term whose home is this lesson")
            if term.term in seen:
                raise ValueError(f"{where}: a second defining sentence")
            seen.add(term.term)
            if not lexicon.matches(sentence.text, [term.term, *term.variants]):
                raise ValueError(f"{where}: the sentence does not hold the term")


def _check_follows(lesson: LessonFile, texts: Iterable[str]) -> None:
    """A name that is followed occurs nowhere in the lesson (8.1)."""
    follows = {c.name for c in lesson.held_credits if c.relation == "follows"}
    names = {c.name for c in lesson.held_credits}
    for text in texts if follows else ():
        for _, _, name in find_names(text, names):
            if name in follows:
                raise ValueError(f"credits: {name!r} is a `follows` credit but is in the lesson")


# --------------------------------------------------------------------------------- labs
def _read_labs(
    files: _Files, lessons: Mapping[str, LessonFile]
) -> dict[tuple[str, str], dict[str, LabFile]]:
    labs: dict[tuple[str, str], dict[str, LabFile]] = {}
    for key, lesson in lessons.items():
        for block in lesson.blocks:
            if not isinstance(block, Lab):
                continue
            found: dict[str, LabFile] = {}
            for role, file in LAB_FILES.items():
                path = lab_path(key, block.lab_id, file)
                data = files.data(path, LessonFileError)
                if data is None:
                    raise LessonFileError(f"{path}: no such file")
                try:
                    text = _lab_text(data)
                    _check_lab_code(text, tests=role == "tests")
                    _check_follows(lesson, [text])
                except ValueError as exc:  # a decoding error too
                    raise LessonFileError(f"{path}: {exc}") from exc
                found[role] = LabFile(path=path, sha256=files.sha256[path], text=text)
            labs[key, block.id] = found
    return labs


def _lab_text(data: bytes) -> str:
    """The text of a lab file, refused where Python or a reader would see another text: a declared
    encoding other than UTF-8, a control character, an invisible or direction-changing one."""
    try:
        encoding, _ = tokenize.detect_encoding(iter(data.splitlines(keepends=True)).__next__)
    except SyntaxError as exc:
        raise ValueError("declares an encoding other than UTF-8") from exc
    if encoding != "utf-8":
        raise ValueError("declares an encoding other than UTF-8")
    text = data.decode("utf-8")
    for char in text.replace("\r\n", "\n"):
        if char not in "\n\t" and unicodedata.category(char) in ("Cc", "Cf"):
            raise ValueError(f"holds the invisible character U+{ord(char):04X}")
    return text


def _check_lab_code(text: str, *, tests: bool) -> None:
    """A lab is read, **never run**: it parses, has no link, and imports only the standard
    library (the tests import `lab` too). A check for mistakes, not a sandbox: a lab that passes is
    not safe to run outside one."""
    if "://" in text:
        raise ValueError("holds a link")
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise ValueError(f"is not valid Python ({type(exc).__name__})") from exc
    allowed = sys.stdlib_module_names | ({"lab"} if tests else set())
    for node in ast.walk(tree):
        names: Iterable[str] = ()
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                raise ValueError("a relative import is not allowed")
            names = [node.module or ""]
        for name in names:
            if name.partition(".")[0] not in allowed:
                raise ValueError(f"imports {name!r}, which is not in the standard library")


# ------------------------------------------------------- the rules that need stored papers
def check_names(
    course: CourseFiles,
    key: str,
    *,
    detector: Detector,
    sources: Mapping[str, CreditSource],
) -> None:
    """2.4 and 8.3 for one written lesson: its header strings name only what it credits, with
    credits that hold; its lab files name no author. `detector` holds the names of the lesson's
    papers (5.1), `sources` the stored papers and reviewed records."""
    lesson, entry = course.lessons[key], course.entries[key]
    credits = [resolve(c, sources) for c in lesson.held_credits]
    failed = {c.entry.name: c.rule for c in credits if c.rule is not None}
    declared = {c.entry.name for c in credits}
    where = lesson_path(key)
    for mechanism in lesson.mechanisms.values():
        if mechanism.credit in failed:
            raise LessonFileError(f"{where}: {mechanism.credit!r}: {failed[mechanism.credit]}")
    for text in header_strings(lesson, entry):
        for _, _, name in find_names(text, declared):
            if name in failed:
                raise LessonFileError(f"{where}: {text!r}: {failed[name]}")
        if found := uncredited(text, detector, credits, sources):
            raise LessonFileError(f"{where}: {text!r} names {found!r} with no credit")
    for block in lesson.blocks:
        missing = block.missing if isinstance(block, Gap) else None
        if missing is None:
            continue
        # A Gap shows no credits (8.2), so none can cover a name there.
        named = [name for _, _, name in find_names(missing, declared)]
        if culprit := named[0] if named else uncredited(missing, detector, (), {}):
            raise LessonFileError(f"{where}: block {block.id}: `missing` names {culprit!r}")
    for (owner, _), lab in course.labs.items():
        for file in lab.values() if owner == key else ():
            if any(pattern.search(file.text) for pattern in detector.authors):
                raise LessonFileError(f"{file.path}: holds an author's name")


def check_notation(course: CourseFiles, *, library: Detector, own: Detector) -> None:
    """2.4 for the notation tables (protocol DR-19). `library` holds the names of the papers and
    records on the reviewed lists, so no course can change whether the shared table is valid;
    `own` those of the topic's map and foundation papers, the topic's own name exempt."""
    for table, detector in ((course.library_notation, library), (course.course_notation, own)):
        for entry in table:
            for text in (entry.meaning, entry.units):
                if text is not None and (name := uncredited(text, detector, (), {})):
                    raise GlossaryFileError(f"notation: {entry.symbol!r}: {text!r} names {name!r}")
