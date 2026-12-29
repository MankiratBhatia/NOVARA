"""The course stage for format 3 (`contract_v2` sections 1, 5.11 and 11; learning step V2-4a, E5).

`build_course3` is what `app.pipeline.course_build.build_course` calls for
`contract="contract_v2"`. It follows format 2's stage (that module's docstring) and shares its
errors, retrieval, claim-row checks and file writing. What differs:

- **Files** are format 3's (`app.learn.format3.files`), all read through `DataReader`: below the
  data folder only, no link at any part of a path, regular files of at most `MAX_FILE_BYTES`.
- **No planner and no writer.** The only model request is the support check, `check_v1`, and only
  with a client; its requests belong to one job, as in format 2. With no client there is no job.
- **Lists:** only entries marked `reviewed: true` are used, and a work only once it is stored.
- **Order** (5.11): library lessons in prerequisite order, ties by slug, then topic lessons in
  outline order. Each lesson is finished before the next, which is given the code functions of the
  lessons it requires and, for a topic lesson, the quotes the course already shows.
- **A library lesson needed but not listed** is verified, so that the lessons that build on it see
  what it ends with. It is not stored and never sent to the checker, which cannot change its code.
- **A library lesson's re-run key** holds nothing of the course: its file, outline entry, terms and
  labs, the library's notation, the works it names, the functions it builds on and the shared
  versions and lists.

**Nothing before the checks pass.** Every `CourseNotReady` error is raised before any job, request,
row or file. A later failure rolls everything back; with a client the job is then `failed` and the
requests already sent stay recorded.

Layering: `app/pipeline/` is the only place that touches storage and `app.learn` together.
"""

from __future__ import annotations

import asyncio
import errno
import hashlib
import json
import os
import stat
import time
from collections import Counter
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Final, TypeVar
from uuid import UUID

import structlog
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.topic import DEFAULT_ALIASES_PATH, expand_topic
from app.learn.blocks import DEVELOPMENT_SESSION
from app.learn.checker import Checker
from app.learn.format3.assemble import (
    ASSEMBLE_VERSION,
    assemble_course,
    assemble_lesson,
    canonical_bytes,
    lesson_hash,
    shown_quotes,
    summary,
    unwritten_lesson,
    version_hash,
    with_review,
)
from app.learn.format3.code import read_code
from app.learn.format3.compute import COMPUTE_VERSION
from app.learn.format3.document import (
    CourseDocument,
    LessonDocument,
    ShownBibliographicRecord,
    ShownBlock,
    ShownCode,
    ShownSentence,
)
from app.learn.format3.files import (
    CourseFileError,
    CourseFiles,
    GlossaryFileError,
    LessonFileError,
    LibraryFileError,
    ListFileError,
    MissingOutline,
    OutlineFileError,
    Unreadable,
    check_names,
    check_notation,
    is_library,
    lesson_path,
    parse_yaml,
    read_course,
    required_lessons,
)
from app.learn.format3.lexicon import LEXICONS_SHA256
from app.learn.format3.log import LogEntry
from app.learn.format3.models import CONTRACT_VERSION, Evolution, Finding, LessonFile, Metadata
from app.learn.format3.models import Research as ResearchFile
from app.learn.format3.reading import reading_copy
from app.learn.format3.verify import (
    VERIFY_VERSION,
    RecordFacts,
    Scope,
    VerifiedLesson,
    apply_checks,
    check_text,
    credit_sources,
    lesson_detector,
    settle,
)
from app.learn.outline import LIBRARY_PREFIX
from app.learn.retrieve import RETRIEVE_VERSION
from app.learn.sentences import INDEX_VERSION
from app.learn.spans import SPAN_RULES_VERSION
from app.learn.verify import (
    MIN_TITLE_WORDS,
    CheckOutcome,
    Detector,
    NameLists,
    PassageFacts,
    VerifyScope,
    build_name_lists,
)
from app.llm.client import LLMClient
from app.llm.ledger import BudgetPolicy
from app.llm.pricing import worst_case_usd
from app.llm.prompts.registry import check_prompt
from app.llm.providers import Provider
from app.ml.embedder import Embedder
from app.pipeline.course_build import (
    CourseBuildError,
    CourseNotReady,
    CourseReloadMismatch,
    InvalidGlossary,
    InvalidLessonFile,
    InvalidLibrary,
    InvalidOutline,
    InvalidReferenceList,
    LessonDrift,
    NoCoursePapers,
    NoLandscape,
    NoOutline,
    ReservedTopicSlug,
    _approved_review,
    _check_library_cap,
    _check_support_rows,
    _exempt_names,
    _graph_job_id,
    _renew,
    _requests_by_purpose,
    _Retrieval,
    _still_running,
    _stored_claims,
    build_retrieval,
    write_atomically,
)
from app.pipeline.course_inputs import (
    AllowList,
    ReferenceListError,
    StoredPaper,
    load_papers,
    parse_allow_list,
)
from app.pipeline.llm_ledger import DatabaseLedger
from app.storage.models import (
    COURSE_FORMAT_V2,
    BibliographicRecord,
    ClaimLabel,
    Course,
    JobStage,
    Landscape,
    LandscapeStatus,
    LessonScope,
    SupportMethod,
    SupportVerdict,
    Topic,
)
from app.storage.repositories import (
    JOB_KIND_COURSE,
    JOB_KIND_KEY,
    BibliographicRecordRepository,
    ClaimRecord,
    CourseRepository,
    JobRepository,
    LandscapeRepository,
    LessonRecord,
    LessonRepository,
    LLMCallRepository,
    SupportRecord,
    TopicFoundationRepository,
    TopicRepository,
)

log = structlog.get_logger(__name__)

COURSE3_BUILD_VERSION: Final = "course3_build_v1"
OUT_SUFFIX: Final = ".course3.json"
READING_SUFFIX: Final = ".course3.html"
REFERENCE_LIST: Final = "reference_sources.yaml"
MAX_FILE_BYTES: Final = 400_000
PURPOSES: Final = frozenset({"check"})

_NOT_READY: Final[tuple[tuple[type[CourseFileError], type[CourseNotReady]], ...]] = (
    (MissingOutline, NoOutline),
    (OutlineFileError, InvalidOutline),
    (LibraryFileError, InvalidLibrary),
    (LessonFileError, InvalidLessonFile),
    (GlossaryFileError, InvalidGlossary),
    (ListFileError, InvalidReferenceList),
)


# ------------------------------------------------------------------------------- reader
class DataReader:
    """Reads files below the data folder, and nothing else (`files.Reader`).

    The data folder's own path may hold links. Below it each part is opened from the folder already
    open, refusing a link, so nothing can be swapped between a check and the read. Every failure is
    `Unreadable` with a fixed reason, never a path or a system message."""

    def __init__(self, root: Path) -> None:
        self._root = os.path.realpath(root)

    def read(self, path: str) -> bytes | None:
        folder = self._folder(path.split("/")[:-1])
        if folder is None:
            return None
        try:
            # O_NONBLOCK: opening a pipe must not wait for a writer.
            file = _open(path.rpartition("/")[2], os.O_RDONLY | os.O_NONBLOCK, folder)
        finally:
            os.close(folder)
        if file is None:
            return None
        if not stat.S_ISREG(os.fstat(file).st_mode):
            os.close(file)
            raise Unreadable("not a regular file")
        with os.fdopen(file, "rb") as handle:
            try:
                data = handle.read(MAX_FILE_BYTES + 1)
            except OSError:
                raise Unreadable("the system refused") from None
        if len(data) > MAX_FILE_BYTES:
            raise Unreadable(f"larger than {MAX_FILE_BYTES} bytes")
        return data

    def refuse_links(self, path: str) -> None:
        """Raise `Unreadable` when the folder holds a link, read or not, at any depth (6.6)."""
        folder = self._folder(path.split("/"))
        if folder is None:
            return
        try:
            linked = any(
                stat.S_ISLNK(os.stat(name, dir_fd=here, follow_symlinks=False).st_mode)
                for _, folders, files, here in os.fwalk(dir_fd=folder, onerror=_refuse)
                for name in (*folders, *files)
            )
        except OSError:
            raise Unreadable("the system refused") from None
        finally:
            os.close(folder)
        if linked:
            raise Unreadable("the folder holds a link")

    def _folder(self, parts: Sequence[str]) -> int | None:
        here = _open(self._root, os.O_RDONLY | os.O_DIRECTORY, None)
        for part in parts:
            if here is None:
                return None
            try:
                inside = _open(part, os.O_RDONLY | os.O_DIRECTORY, here)
            finally:
                os.close(here)
            here = inside
        return here


def _refuse(error: OSError) -> None:
    raise error


def _open(name: str, flags: int, folder: int | None) -> int | None:
    if folder is not None and (name in ("", ".", "..") or "/" in name or "\0" in name):
        raise Unreadable("not a plain path")
    try:
        return os.open(name, flags | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=folder)
    except FileNotFoundError:
        return None
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise Unreadable("a link, or not a folder") from None
        if exc.errno in (errno.EACCES, errno.EPERM):
            raise Unreadable("no permission") from None
        raise Unreadable("the system refused") from None


# ------------------------------------------------------------------------------- report
@dataclass(frozen=True)
class Course3BuildReport:
    """The fields of format 2's report that apply, with format 3's documents."""

    slug: str
    course_id: int
    version: int
    reused: bool
    document: CourseDocument
    lessons: dict[str, LessonDocument]
    verification_log: list[LogEntry]
    requests: dict[str, int]  # by purpose; empty with no client
    lessons_stored: list[str] = field(default_factory=list)
    lessons_reused: list[str] = field(default_factory=list)
    plan_problems: list[str] = field(default_factory=list)
    reference_papers: list[str] = field(default_factory=list)
    reference_missing: list[str] = field(default_factory=list)
    records_missing: list[str] = field(default_factory=list)  # reviewed, not stored
    long_passages: int = 0
    out_path: Path | None = None
    seconds: float = 0.0
    job_id: UUID | None = None
    events: list[str] = field(default_factory=list)  # each check that fell back


# --------------------------------------------------------------------------- the read step
@dataclass
class _Plan:
    topic: Topic
    slug: str
    landscape: Landscape
    graph_job_id: str | None
    files: CourseFiles
    required: dict[str, set[str]]
    foundations: list[list[Any]]
    course_paper_ids: frozenset[str]
    papers: dict[str, StoredPaper]
    records: dict[str, BibliographicRecord]  # reviewed and stored
    facts: dict[str, RecordFacts]
    records_missing: list[str]
    allow: AllowList
    reference_ids: list[str]
    allowed_sources: frozenset[int]
    exempt: tuple[str, ...]
    aliases_sha: str
    short_names: frozenset[str]

    @property
    def keys(self) -> list[str]:
        return self.files.parts.keys()

    @property
    def problems(self) -> list[str]:
        return [f"{key}: required, but it has no lesson file" for key in self.files.unavailable]

    def order(self) -> list[str]:
        """Every lesson to finish, in the order of 5.11, needed but unlisted ones included."""
        waiting = {key for key in (*self.keys, *self.files.lessons) if is_library(key)}
        done: list[str] = []
        while waiting:  # there is no cycle: the files were refused otherwise
            ready = min(k for k in waiting if not self.required.get(k, set()) & waiting)
            done.append(ready)
            waiting.remove(ready)
        return done + [key for key in self.keys if not is_library(key)]


def _works(lesson: LessonFile) -> set[str]:
    """Every paper and record a lesson names, by id."""
    found = {credit.source for credit in lesson.held_credits}
    for block in lesson.blocks:
        if isinstance(block, ResearchFile | Finding):
            found.add(block.paper_id)
        elif isinstance(block, Metadata):
            found.add(block.paper_id or block.record_id or "")
        elif isinstance(block, Evolution):
            found |= {entry.paper_id or entry.record_id or "" for entry in block.entries}
    return found


def _read_files(settings: Settings, slug: str) -> tuple[CourseFiles, AllowList]:
    reader = DataReader(settings.data_dir)
    try:
        files = read_course(reader, slug)
        for lab in files.labs.values():
            folder = lab["starter"].path.rpartition("/")[0]
            try:
                reader.refuse_links(folder)
            except Unreadable as exc:
                raise LessonFileError(f"{folder}: {exc}") from exc
    except CourseFileError as exc:
        raise _not_ready(exc) from exc
    try:
        data = reader.read(REFERENCE_LIST)
        # Format 2 reads this file too, more loosely: here it obeys format 3's YAML rules first.
        parse_yaml(data or b"")
        allow = AllowList(None, (), ()) if data is None else parse_allow_list(data, REFERENCE_LIST)
    except (Unreadable, ReferenceListError, ValueError) as exc:
        raise InvalidReferenceList(f"{REFERENCE_LIST}: {exc}") from exc
    return files, allow


def _not_ready(error: CourseFileError) -> CourseNotReady:
    return next(ready for kind, ready in _NOT_READY if isinstance(error, kind))(str(error))


def _read(topic_text: str, session: Session, settings: Settings) -> _Plan:
    """Reads only. Raises a `CourseNotReady` for anything that stops the build."""
    slug = expand_topic(topic_text).slug
    if slug == LIBRARY_PREFIX.rstrip("/"):
        raise ReservedTopicSlug(f"topic slug {slug!r} is reserved")
    topic = TopicRepository(session).get_by_slug(slug)
    if topic is None:
        raise NoLandscape(f"topic {slug!r} is not stored")
    landscapes = LandscapeRepository(session)
    landscape = landscapes.current_for_topic(topic.id)
    if landscape is None or landscape.status is not LandscapeStatus.COMPLETE:
        raise NoLandscape(f"topic {slug!r} has no current complete landscape")
    files, allow = _read_files(settings, slug)

    map_ids = {lp.paper_id for lp in landscapes.papers(landscape.id)}
    foundation_rows = TopicFoundationRepository(session).for_topic(topic.id)
    foundation_ids = {f.paper_id for f in foundation_rows if f.paper_id is not None}
    shared = {p.arxiv_id for p in files.reference_papers if p.reviewed}
    works = {work for lesson in files.lessons.values() for work in _works(lesson)}
    papers = load_papers(session, {*map_ids, *foundation_ids, *shared, *works, *allow.reviewed})
    if not any(p in papers and (papers[p].facts.abstract or papers[p].passages) for p in map_ids):
        raise NoCoursePapers(f"topic {slug!r}: {len(map_ids)} map papers, none with text")
    names = {r.record_id: frozenset(r.names) for r in files.credit_records if r.reviewed}
    records = BibliographicRecordRepository(session).get_many(names)
    listed = files.parts.keys()
    reference_ids = [p for p in allow.reviewed if p in papers and papers[p].passages]
    plan = _Plan(
        topic=topic,
        slug=slug,
        landscape=landscape,
        graph_job_id=_graph_job_id(session, landscape),
        files=files,
        required=required_lessons(files.lessons),
        foundations=[
            [f.openalex_id, f.paper_id, f.rank, f.rule_version]
            for f in sorted(foundation_rows, key=lambda f: f.rank)
        ],
        course_paper_ids=frozenset(p for p in map_ids | foundation_ids if p in papers),
        papers=papers,
        records=records,
        facts={
            key: RecordFacts(
                record_id=key,
                work_id=row.work_id,
                title=row.title,
                authors=tuple(row.authors),
                year=row.year,
                venue=row.venue,
                abstract=row.abstract,
                names=names[key],
                fetched_on=row.fetched_on,
            )
            for key, row in records.items()
        },
        records_missing=sorted(set(names) - set(records)),
        allow=allow,
        reference_ids=reference_ids,
        allowed_sources=frozenset(s for p in reference_ids for s in papers[p].source_ids),
        exempt=_exempt_names(topic),
        aliases_sha=hashlib.sha256(DEFAULT_ALIASES_PATH.read_bytes()).hexdigest(),
        short_names=frozenset(
            block.short_name
            for key, lesson in files.lessons.items()
            if key in listed
            for block in lesson.blocks
            if isinstance(block, ResearchFile | Finding) and block.short_name
        ),
    )
    try:
        _check_shown_names(plan)
    except CourseFileError as exc:
        raise _not_ready(exc) from exc
    return plan


def _check_shown_names(plan: _Plan) -> None:
    """The file rules that need the stored works (8.3, and DR-19 for the notation tables)."""
    shared = [p.arxiv_id for p in plan.files.reference_papers if p.reviewed]
    works = VerifyScope(
        scope="library", papers={p: plan.papers[p].facts for p in shared if p in plan.papers},
        passages={},
    )  # fmt: skip
    lists = build_name_lists(works, shared, ())
    facts = plan.facts.values()
    titles = {r.title for r in facts if len(r.title.split()) >= MIN_TITLE_WORDS}
    library = replace(
        lists,
        authors=tuple(sorted({*lists.authors, *(a for r in facts for a in r.authors)})),
        methods=tuple(sorted({*lists.methods, *(n for r in facts for n in r.names)})),
        titles=tuple(sorted({*lists.titles, *titles})),
    )
    own: NameLists = build_name_lists(
        _base_scope(plan, None, set(plan.course_paper_ids)), plan.course_paper_ids, ()
    )
    check_notation(plan.files, library=Detector(library), own=Detector(own))
    for key, lesson in plan.files.lessons.items():
        scope = _scope(plan, key, {})
        detector, _ = lesson_detector(lesson, scope)
        check_names(plan.files, key, detector=detector, sources=credit_sources(scope))


# ------------------------------------------------------------------------------- scopes
def _base_scope(plan: _Plan, key: str | None, ids: set[str]) -> VerifyScope:
    """What the text rules see: these papers and the reference passages. `key` None: the topic."""
    papers = {p: plan.papers[p] for p in sorted(ids) if p in plan.papers}
    passages: dict[int, PassageFacts] = {
        p.passage_id: p
        for paper in (*papers.values(), *(plan.papers[r] for r in plan.reference_ids))
        for p in paper.passages
    }
    facts = {p: paper.facts for p, paper in papers.items()}
    metadata = {p: paper.metadata for p, paper in papers.items()}
    if key is not None and is_library(key):
        return VerifyScope(scope="library", papers=facts, passages=passages, metadata=metadata)
    return VerifyScope(
        scope="topic",
        papers=facts,
        passages=passages,
        course_paper_ids=plan.course_paper_ids,
        exempt_names=plan.exempt,
        short_names=plan.short_names,
        metadata=metadata,
    )


Functions = dict[str, dict[str, frozenset[str]]]  # by lesson key, then code block


def _paper_ids(plan: _Plan, key: str) -> set[str]:
    """The papers a lesson is held against: those it names, and for a topic lesson the course's."""
    named = _works(plan.files.lessons[key])
    return named if is_library(key) else {*named, *plan.course_paper_ids}


def _scope(plan: _Plan, key: str, functions: Mapping[str, Mapping[str, frozenset[str]]]) -> Scope:
    files = plan.files
    works = _works(files.lessons[key])
    own = () if is_library(key) else files.course_notation
    return Scope(
        base=_base_scope(plan, key, _paper_ids(plan, key)),
        records={r: facts for r, facts in plan.facts.items() if r in works},
        notation=(*files.library_notation, *own),
        functions={k: functions[k] for k in sorted(plan.required[key]) if k in functions},
    )


# --------------------------------------------------------------------------- re-run keys
def _versions() -> dict[str, str]:
    return {
        "stage": COURSE3_BUILD_VERSION,
        "contract": CONTRACT_VERSION,
        "verify": VERIFY_VERSION,
        "assemble": ASSEMBLE_VERSION,
        "compute": COMPUTE_VERSION,
        "lexicons": LEXICONS_SHA256,
        "retrieve": RETRIEVE_VERSION,
        "abstract_split": INDEX_VERSION,
        "spans": SPAN_RULES_VERSION,
    }


def _identities(embedding_model: str) -> dict[str, Any]:
    return {"writer": DEVELOPMENT_SESSION, "checker": None, "embedding_model": embedding_model}


def _prints(plan: _Plan, ids: set[str]) -> dict[str, Any]:
    """What is stored of these works. A record's names come from its reviewed entry."""
    papers = {p: plan.papers[p].fingerprint for p in ids if p in plan.papers}
    records = {
        r: [plan.records[r].record_sha256, sorted(plan.facts[r].names),
            plan.records[r].fetched_on.isoformat()]
        for r in ids
        if r in plan.records
    }  # fmt: skip
    return {"papers": papers, "records": records}


def _references(plan: _Plan) -> dict[str, Any]:
    papers = {p: plan.papers[p].fingerprint for p in plan.reference_ids}
    return {"list_sha256": plan.allow.sha256, "papers": papers}


def course_inputs(plan: _Plan, ids: Mapping[str, Any]) -> dict[str, Any]:
    works = {work for lesson in plan.files.lessons.values() for work in _works(lesson)}
    shared = {p.arxiv_id for p in plan.files.reference_papers if p.reviewed}
    return {
        "versions": _versions(),
        **ids,
        "topic": plan.slug,
        "files": dict(sorted(plan.files.sha256.items())),
        "landscape": {
            "id": plan.landscape.id,
            "version": plan.landscape.version,
            "graph_job_id": plan.graph_job_id,
        },
        "foundations": plan.foundations,
        **_prints(plan, {*plan.course_paper_ids, *works, *shared, *plan.facts}),
        "topic_aliases_sha256": plan.aliases_sha,
        "exempt_names": list(plan.exempt),
        "references": _references(plan),
    }


def _lesson_inputs(
    plan: _Plan,
    key: str,
    ids: Mapping[str, Any],
    functions: Functions,
    quotes_before: Mapping[str, int] | None,
) -> dict[str, Any]:
    files = plan.files
    common: dict[str, Any] = {
        "versions": _versions(),
        **ids,
        "key": key,
        "entry_sha256": files.entry_sha256[key],
        "file_sha256": files.sha256.get(lesson_path(key)),
        "scope": "library" if is_library(key) else "topic",
    }
    if key not in files.lessons:  # what an unwritten lesson shows comes from its outline entry
        return {**common, "unwritten": True, "concept": list(_concept(plan, key))}
    terms = files.library_terms if is_library(key) else files.course_terms
    common |= {
        "terms": [t.model_dump(mode="json") for t in terms if t.home == key],
        "labs": {
            file.path: file.sha256
            for (owner, _), lab in files.labs.items()
            if owner == key
            for file in lab.values()
        },
        "functions": {
            other: {block: sorted(names) for block, names in functions[other].items()}
            for other in sorted(plan.required[key])
            if other in functions
        },
        "notation": [s.model_dump(mode="json") for s in _scope(plan, key, {}).notation],
        "references": _references(plan),
        **_prints(plan, {*_paper_ids(plan, key), *_works(files.lessons[key])}),
    }
    if is_library(key):
        return common
    return {
        **common,
        "topic": plan.slug,
        "course_papers": sorted(plan.course_paper_ids),
        "short_names": sorted(plan.short_names),
        "exempt_names": list(plan.exempt),
        "quotes_before": dict(sorted((quotes_before or {}).items())),
    }


def _concept(plan: _Plan, key: str) -> tuple[list[str], list[str]]:
    """An unwritten library lesson's concept and prerequisites, from the concept library."""
    if not is_library(key):
        return [], []
    concept = plan.files.library.by_slug()[key.removeprefix(LIBRARY_PREFIX)]
    return [concept.slug], list(concept.prerequisites)


# ------------------------------------------------------------------- the lessons, in order
@dataclass
class _Finished:
    docs: dict[str, LessonDocument] = field(default_factory=dict)  # listed lessons only
    logs: dict[str, list[LogEntry]] = field(default_factory=dict)
    inputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    reused: dict[str, int] = field(default_factory=dict)  # key -> stored lesson id


Checks = Generator[VerifiedLesson, CheckOutcome | None, _Finished]


def _finish_lessons(
    session: Session, plan: _Plan, world: _Retrieval, ids: Mapping[str, Any], *, replay: bool
) -> Checks:
    """Every lesson, each complete before the next (5.11). It hands out each lesson that needs the
    support check and is sent the outcome, or None for "not checked".

    A stored version with equal inputs is used as it is. With `replay` it is verified again all the
    same, for the drift check: only possible with no checker, whose verdicts cannot be repeated."""
    lessons = LessonRepository(session)
    listed = set(plan.keys)
    done = _Finished()
    functions: Functions = {}
    quotes: Counter[str] = Counter()
    of_library: dict[str, Counter[str]] = {}
    order = plan.order()
    library = [key for key in order if is_library(key)]
    for at, key in enumerate(order):
        if at == len(library):
            _check_library_cap([k for k in plan.keys if is_library(k)], of_library)
        before = None if is_library(key) else {p: n for p, n in quotes.items() if n}
        inputs = _lesson_inputs(plan, key, ids, functions, before)
        stored = lessons.find_by_inputs(key, inputs) if key in listed else None
        if stored is not None:
            done.reused[key] = stored.id
        counts: Counter[str] = Counter()
        if stored is not None and not replay:
            doc = _parsed(LessonDocument, stored.document)
            entries = [LogEntry.model_validate(e) for e in stored.verification_log]
            functions[key] = _functions(doc)
            counts = _quote_counts(plan, doc)
        else:
            latest = lessons.latest(key)
            version = stored.version if stored else 1 if latest is None else latest.version + 1
            if key not in plan.files.lessons:
                concepts, prerequisites = _concept(plan, key)
                entries = []
                doc = unwritten_lesson(
                    key,
                    entry=plan.files.entries[key],
                    entry_sha256=plan.files.entry_sha256[key],
                    version=version,
                    concept_ids=concepts,
                    prerequisites=prerequisites,
                )
            else:
                verified = check_text(
                    plan.files.lessons[key],
                    _scope(plan, key, functions),
                    world.hybrid,
                    ranker=world.ranker,
                )
                outcome = (yield verified) if key in listed else None
                apply_checks(verified, outcome, allow_listed_sources=plan.allowed_sources)
                settle(verified, course_quotes=before)
                functions[key], counts = verified.functions(), verified.quote_counts()
                entries = verified.log
                doc = _assembled(plan, verified, version)
        if key not in listed:
            continue
        if is_library(key):
            of_library[key] = counts
        quotes.update(counts)
        done.docs[key], done.logs[key], done.inputs[key] = doc, entries, inputs
    if len(order) == len(library):
        _check_library_cap([k for k in plan.keys if is_library(k)], of_library)
    return done


def _assembled(plan: _Plan, verified: VerifiedLesson, version: int) -> LessonDocument:
    files, key = plan.files, verified.lesson.key
    terms = (*files.library_terms, *files.course_terms)
    return assemble_lesson(
        verified,
        entry=files.entries[key],
        entry_sha256=files.entry_sha256[key],
        terms=[t.term for t in terms if t.home == key],
        labs={block: lab for (owner, block), lab in files.labs.items() if owner == key},
        version=version,
    )


def _functions(doc: LessonDocument) -> dict[str, frozenset[str]]:
    """As `VerifiedLesson.functions` gives them for the lesson the document came from."""
    return {
        b.id: frozenset(read_code(b.lines).top_level)
        for b in doc.blocks
        if isinstance(b, ShownCode)
    }


def _quote_counts(plan: _Plan, doc: LessonDocument) -> Counter[str]:
    """As `VerifiedLesson.quote_counts`."""
    owner = {p.passage_id: p.paper_id for paper in plan.papers.values() for p in paper.passages}
    counts: Counter[str] = Counter()
    for block in doc.blocks:
        counts.update(getattr(block, "paper_id", "") for q in shown_quotes(block) if not q.abstract)
        counts.update(
            owner[r.passage_id]
            for s in block.sentences
            for r in s.support_records or ()
            if r.reference_quote is not None and r.passage_id in owner
        )
    return counts


# -------------------------------------------------------------------------- claim rows
def claim_records(doc: LessonDocument) -> list[ClaimRecord]:
    """The rows a lesson document implies: one per shown sentence, by address."""
    return [
        ClaimRecord(
            block_id=block.id,
            idx=at,
            label=ClaimLabel(block.label),
            text=sentence.text,
            supports=_supports(block, sentence),
        )
        for block in doc.blocks
        for at, sentence in enumerate(block.sentences)
    ]


def _supports(block: ShownBlock, sentence: ShownSentence) -> tuple[SupportRecord, ...]:
    if quotes := shown_quotes(block):
        return tuple(SupportRecord(SupportMethod.SPAN, passage_id=q.passage_id) for q in quotes)
    if block.label == "metadata":
        return (SupportRecord(SupportMethod.METADATA),)
    if block.label in ("example", "computed") and block.kind != "widget":
        return (SupportRecord(SupportMethod.COMPUTED),)
    return tuple(
        SupportRecord(
            SupportMethod.MODEL_CHECK, passage_id=r.passage_id, verdict=SupportVerdict(r.verdict)
        )
        for r in sentence.support_records or ()
    )


# ------------------------------------------------------------------------------- reload
_Model = TypeVar("_Model", bound=BaseModel)


def _parsed(model: type[_Model], stored: Any) -> _Model:
    """A stored document. Read as JSON: the models are strict, and only JSON may write a date or a
    pair as text or a list."""
    return model.model_validate_json(json.dumps(stored))


@dataclass(frozen=True)
class LoadedCourse3:
    course_id: int
    version: int
    document: CourseDocument
    lessons: dict[str, LessonDocument]
    logs: dict[str, list[LogEntry]]


def load_course3_rows(session: Session, row: Course) -> LoadedCourse3:
    """A format 3 course from its rows, or `CourseReloadMismatch` when they disagree with each
    other (CC6). Review ids are filled in from `lesson_reviews`."""
    if row.format != COURSE_FORMAT_V2:
        raise CourseReloadMismatch(f"course {row.id} is not a format 3 course")
    try:
        course = _parsed(CourseDocument, row.document)
    except ValidationError as exc:
        raise CourseReloadMismatch(f"course {row.id}: stored document has another shape") from exc
    repository = LessonRepository(session)
    lessons: dict[str, LessonDocument] = {}
    logs: dict[str, list[LogEntry]] = {}
    for key, listed in course.lessons.items():
        stored = repository.get(key, listed.version)
        if stored is None:
            raise CourseReloadMismatch(f"{key} v{listed.version} is not stored")
        where = f"{key} v{stored.version}"
        try:
            doc = _parsed(LessonDocument, stored.document)
            logs[key] = [LogEntry.model_validate(e) for e in stored.verification_log]
        except ValidationError as exc:
            raise CourseReloadMismatch(f"{where}: another shape") from exc
        if (doc.key, doc.version) != (key, stored.version):
            raise CourseReloadMismatch(f"{where}: the document names another")
        if lesson_hash(doc) != stored.sha256:
            raise CourseReloadMismatch(f"{where}: sha256 does not match")
        if _stored_claims(session, stored.id) != claim_records(doc):
            raise CourseReloadMismatch(f"{where}: claim rows differ")
        if summary(with_review(doc, None)) != listed.model_copy(update={"review": None}):
            raise CourseReloadMismatch(f"{key}: the course summary differs from the lesson")
        lessons[key] = with_review(doc, _approved_review(repository, stored.id, stored.version))
    course = course.model_copy(update={"lessons": {k: summary(d) for k, d in lessons.items()}})
    if course.version_hash != version_hash(course, lessons):
        raise CourseReloadMismatch(f"course {row.id}: version_hash does not match its rows")
    return LoadedCourse3(row.id, row.version, course, lessons, logs)


def load_course3(session: Session, slug: str) -> LoadedCourse3 | None:
    """The current format 3 course of a topic, or None."""
    topic = TopicRepository(session).get_by_slug(slug)
    if topic is None:
        return None
    row = CourseRepository(session).current_for_topic(topic.id, format=COURSE_FORMAT_V2)
    return None if row is None else load_course3_rows(session, row)


def _write_out(settings: Settings, slug: str, loaded: LoadedCourse3) -> Path:
    course = {
        "course": loaded.document.model_dump(mode="json"),
        "lessons": {k: d.model_dump(mode="json") for k, d in loaded.lessons.items()},
    }
    text = json.dumps(course, indent=2, ensure_ascii=False) + "\n"
    return write_atomically(settings.data_dir / "out" / f"{slug}{OUT_SUFFIX}", text)


def write_reading_copy(session: Session, slug: str, *, settings: Settings) -> Path:
    """The reading copy of the stored current course (section 11), from its reload."""
    loaded = load_course3(session, slug)
    if loaded is None:
        raise CourseBuildError(f"{slug!r} has no stored format 3 course")
    page = reading_copy(loaded.document, loaded.lessons)
    return write_atomically(settings.data_dir / "out" / f"{slug}{READING_SUFFIX}", page)


# ------------------------------------------------------------------------------ the stage
def _persist(
    session: Session,
    plan: _Plan,
    done: _Finished,
    course: CourseDocument,
    inputs: Mapping[str, Any],
    now: datetime,
    *,
    replay: bool,
) -> tuple[LoadedCourse3, list[str]]:
    """All rows of the course, then the reload self-check. The caller commits."""
    lessons = LessonRepository(session)
    courses = CourseRepository(session)
    passages = {p.passage_id: p for paper in plan.papers.values() for p in paper.passages}
    stored: list[str] = []
    for key in plan.keys:
        doc = done.docs[key]
        entries = [e.model_dump(mode="json") for e in done.logs[key]]
        if key in done.reused:
            row = lessons.get(key, doc.version)
            assert row is not None and row.id == done.reused[key]
            same = lesson_hash(doc) == row.sha256 and list(row.verification_log) == entries
            if replay and not same:
                raise LessonDrift(
                    f"{key} v{row.version} was stored from these inputs but this build gives "
                    "another document or log: a rule changed without a new version"
                )
            continue
        claims = claim_records(doc)
        _check_support_rows(claims, plan.allowed_sources, passages)
        row = lessons.create(
            LessonRecord(
                key=key,
                scope=LessonScope.LIBRARY if is_library(key) else LessonScope.TOPIC,
                topic_id=None if is_library(key) else plan.topic.id,
                writer=doc.writer,
                inputs=done.inputs[key],
                document=doc.model_dump(mode="json"),
                sha256=lesson_hash(doc),
                verification_log=entries,
                built_at=now,
            ),
            claims,
        )
        if row.version != doc.version:
            raise CourseBuildError(f"{key}: stored as v{row.version}, built as v{doc.version}")
        stored.append(key)
    course_row = courses.create(
        topic_id=plan.topic.id,
        landscape_id=plan.landscape.id,
        version=courses.next_version(plan.topic.id, format=COURSE_FORMAT_V2),
        inputs=dict(inputs),
        document=course.model_dump(mode="json"),
        built_at=now,
        format=COURSE_FORMAT_V2,
    )
    course_id = course_row.id
    session.flush()
    session.expire_all()  # the reload reads the rows, not the objects built
    reloaded = session.get(Course, course_id)
    assert reloaded is not None
    loaded = load_course3_rows(session, reloaded)
    if canonical_bytes(loaded.document, loaded.lessons) != canonical_bytes(course, done.docs):
        raise CourseReloadMismatch("the stored rows do not reload to the course built")
    return loaded, stored


def _document(plan: _Plan, done: _Finished, *, checker: str | None) -> CourseDocument:
    shown = {
        key: ShownBibliographicRecord(
            record_id=row.record_id,
            source=row.source.value,
            work_id=row.work_id,
            title=row.title,
            authors=list(row.authors),
            year=row.year,
            venue=row.venue,
            fetched_on=row.fetched_on,
            record_sha256=row.record_sha256,
        )
        for key, row in plan.records.items()
    }
    return assemble_course(plan.files, done.docs, shown, checker=checker)


def _current(session: Session, plan: _Plan, inputs: Mapping[str, Any]) -> LoadedCourse3 | None:
    """The topic's current course when it was built from exactly these inputs (CS13)."""
    row = CourseRepository(session).current_for_topic(plan.topic.id, format=COURSE_FORMAT_V2)
    return load_course3_rows(session, row) if row is not None and row.inputs == inputs else None


def _report(
    settings: Settings, plan: _Plan, loaded: LoadedCourse3, started: float, **more: Any
) -> Course3BuildReport:
    out = _write_out(settings, plan.slug, loaded)
    report = Course3BuildReport(
        slug=plan.slug,
        course_id=loaded.course_id,
        version=loaded.version,
        document=loaded.document,
        lessons={key: loaded.lessons[key] for key in plan.keys},
        verification_log=[e for key in plan.keys for e in loaded.logs[key]],
        plan_problems=plan.problems,
        reference_papers=plan.reference_ids,
        reference_missing=sorted(set(plan.allow.reviewed) - set(plan.reference_ids)),
        records_missing=plan.records_missing,
        out_path=out,
        seconds=time.monotonic() - started,
        **more,
    )
    event = "course3_reused" if report.reused else "course3_built"
    log.info(event, topic=plan.slug, version=loaded.version, stored=len(report.lessons_stored))
    return report


def build_course3(
    topic: str,
    session: Session,
    *,
    settings: Settings,
    client_factory: Callable[[Settings], Provider] | None,
    embedder: Embedder,
    now: datetime,
) -> Course3BuildReport:
    """Contract 1.1 (module docstring). With a client this runs `build_course3_async` in a new event
    loop."""
    if client_factory is not None:
        return asyncio.run(
            build_course3_async(
                topic,
                session,
                settings=settings,
                client_factory=client_factory,
                embedder=embedder,
                now=now,
            )
        )
    started = time.monotonic()
    try:
        plan = _read(topic, session, settings)
        ids = _identities(embedder.model_name)
        inputs = course_inputs(plan, ids)
        if (current := _current(session, plan, inputs)) is not None:
            session.rollback()  # nothing was written; end the read transaction
            return _report(
                settings, plan, current, started, reused=True, requests={}, lessons_reused=plan.keys
            )
        world = _world(plan, embedder)
        done = _without_checks(_finish_lessons(session, plan, world, ids, replay=True))
        course = _document(plan, done, checker=None)
        loaded, stored = _persist(session, plan, done, course, inputs, now, replay=True)
        session.commit()
    except BaseException:
        session.rollback()
        raise
    return _report(
        settings,
        plan,
        loaded,
        started,
        reused=False,
        requests={},
        lessons_stored=stored,
        lessons_reused=[k for k in plan.keys if k in done.reused],
        long_passages=world.long_passages,
    )


def _world(plan: _Plan, embedder: Embedder) -> _Retrieval:
    works = {work for lesson in plan.files.lessons.values() for work in _works(lesson)}
    return build_retrieval(plan.papers, plan.course_paper_ids | works, plan.reference_ids, embedder)


def _without_checks(steps: Checks) -> _Finished:
    try:
        next(steps)
        while True:
            steps.send(None)
    except StopIteration as finished:
        done: _Finished = finished.value
        return done


async def build_course3_async(
    topic: str,
    session: Session,
    *,
    settings: Settings,
    client_factory: Callable[[Settings], Provider],
    embedder: Embedder,
    now: datetime,
) -> Course3BuildReport:
    """The build with a support checker: one job, as format 2's model path."""
    started = time.monotonic()
    try:
        plan = _read(topic, session, settings)
        provider = client_factory(settings)
        prompt = check_prompt()
        identity = provider.ledger_model(settings.course_checker_model)
        ids = _identities(embedder.model_name) | {
            "prompts": {prompt.version: prompt.sha256},
            "checker": identity,
            "provider": provider.name,
            "effort": settings.course_effort,
            "max_tokens": settings.course_max_tokens,
        }
        inputs = course_inputs(plan, ids)
        if (current := _current(session, plan, inputs)) is not None:
            session.rollback()
            return _report(
                settings, plan, current, started, reused=True, requests={}, lessons_reused=plan.keys
            )
        policy = BudgetPolicy.from_settings(settings)  # no USD_TO_INR: fails before a job
        worst_case_usd(identity, 1, 1)  # an unpriced model too
        world = _world(plan, embedder)
        topic_id = plan.topic.id
        session.rollback()  # end the read transaction
    except BaseException:
        session.rollback()
        raise

    jobs = JobRepository(session)
    if abandoned := jobs.fail_stale(topic_id=topic_id):
        session.commit()
        log.warning("stale_jobs_reaped", topic=plan.slug, job_ids=[str(j.id) for j in abandoned])
    job = jobs.create(topic_id, checkpoint={JOB_KIND_KEY: JOB_KIND_COURSE})
    jobs.start(job)
    session.commit()
    job_id = job.id
    events: list[str] = []
    try:
        jobs.enter_stage(jobs.ensure_running(job_id), JobStage.COURSE, progress=0.0)
        session.commit()
        ledger = DatabaseLedger(session, job, policy, purposes=PURPOSES)
        checker = Checker(
            LLMClient(provider, ledger, concurrency=settings.llm_concurrency),
            prompt,
            model=settings.course_checker_model,
            effort=settings.course_effort,
            max_tokens=settings.course_max_tokens,
        )
        steps = _finish_lessons(session, plan, world, ids, replay=False)
        done = await _with_checks(steps, session, jobs, job_id, checker, events, len(plan.keys))
        checked = any(d.support_state in ("checked", "partly_checked") for d in done.docs.values())
        course = _document(plan, done, checker=identity if checked else None)
        jobs.ensure_running(job_id)
        loaded, stored = _persist(session, plan, done, course, inputs, now, replay=False)
        job = jobs.ensure_running(job_id)
        jobs.update_progress(
            job,
            checkpoint={
                "course": {
                    "course_id": loaded.course_id,
                    "version": loaded.version,
                    "stored": stored,
                    "events": events,
                }
            },
        )
        jobs.complete(job, cost_inr=LLMCallRepository(session).usage_for_job(job_id).cost_inr)
        session.commit()
    except asyncio.CancelledError:
        session.rollback()
        if _still_running(jobs, job_id):
            jobs.cancel(jobs.ensure_running(job_id))
            session.commit()
        raise
    except Exception as exc:
        session.rollback()
        # A reaped job is already `failed`; recording another failure would hide `exc`.
        if _still_running(jobs, job_id):
            jobs.fail(jobs.ensure_running(job_id), type(exc).__name__, str(exc))
            session.commit()
        log.warning("course3_failed", topic=plan.slug, job_id=str(job_id), error=str(exc))
        raise
    return _report(
        settings,
        plan,
        loaded,
        started,
        reused=False,
        requests=_requests_by_purpose(session, job_id),
        lessons_stored=stored,
        lessons_reused=[k for k in plan.keys if k in done.reused],
        long_passages=world.long_passages,
        job_id=job_id,
        events=events,
    )


async def _with_checks(
    steps: Checks,
    session: Session,
    jobs: JobRepository,
    job_id: UUID,
    checker: Checker,
    events: list[str],
    lessons: int,
) -> _Finished:
    """One checker call per lesson handed out; the lease is renewed before each."""
    try:
        lesson = next(steps)
        for at in range(lessons + 1):
            _renew(session, jobs, job_id, 0.1 + 0.8 * at / max(1, lessons))
            result = await checker.check(lesson)
            events += [f"check {lesson.lesson.key}: {e.kind}" for e in result.events]
            lesson = steps.send(result.outcome)
    except StopIteration as finished:
        done: _Finished = finished.value
        return done
    raise AssertionError("more lessons were checked than the course has")
