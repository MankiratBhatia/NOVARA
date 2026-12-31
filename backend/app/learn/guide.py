"""The short guide: five fixed lessons for any topic (February release, step N1).

`docs/RELEASE_PLAN_FEBRUARY.md` section 2. A guide is a format 2 course whose outline is this
table instead of a file or a planner's reply, so building one needs no planning request. Every
lesson is written by the writer (`app.learn.writer`), then verified, checked and stored as any
other. The spine parts a guide leaves out are not gaps in the evidence: a client says "not in a
short guide" for them (`is_guide_key` tells a guide's lessons from a full course's).

A lesson has no formal prerequisites: its aim says what the reader has read. A brief therefore
does not depend on which of the five lessons a build asks for, and a draft paid for once (the
lesson test) is reused by the full guide.

Any change to the table or the constants needs a new `GUIDE_VERSION`: it is part
of the course's re-run key.

Dependency rule: `app.learn.*` and the standard library.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.learn.outline import Outline
from app.learn.planner import PlannedEntry
from app.learn.retrieve import Candidate

GUIDE_VERSION = "guide_v1"
# Research passages in one lesson's brief. A search for a lesson's title finds passages that only
# repeat the topic's name ("this survey is organised as follows"), so each lesson searches for
# what it has to teach, in three queries. Their results are taken in turn, few per paper, so one
# paper cannot fill a beginner's lesson.
POOL = 40  # results read per query
MIN_CHARS = 80  # a shorter passage is a heading or a caption
MAX_PASSAGES = 10
PER_PAPER = 2


@dataclass(frozen=True)
class GuideLesson:
    id: str
    part: str
    title: str  # "{t}" is the topic's name
    aim: str
    queries: tuple[str, ...]


GUIDE_LESSONS: tuple[GuideLesson, ...] = (
    GuideLesson(
        "guide-1-what-it-is",
        "p01",
        "Introduction to {t}",
        "For a complete beginner: give the idea of {t} in plain words and say what it is for, and "
        "explain each basic idea it builds on. Define every technical word when it first appears.",
        (
            "{t} is an approach that combines",
            "{t} are used in applications such as",
            "the key components of {t} are",
        ),
    ),
    GuideLesson(
        "guide-2-why-it-exists",
        "p03",
        "The problem behind {t}",
        "The reader knows the basic idea of {t}. Explain the problem behind it, what people did "
        "before, and where that fell short, with one concrete everyday example.",
        (
            "{t} addresses the limitation of earlier models that",
            "earlier methods struggle because they cannot, which {t} overcome",
            "why {t} were introduced: the problem of existing approaches",
        ),
    ),
    GuideLesson(
        "guide-3-how-it-works",
        "p04",
        "{t} step by step",
        "The reader knows the idea of {t} and why it is needed. Follow one small example from "
        "input to output, in order, and say what each step does and why it is needed.",
        (
            "The architecture consists of the following main components, each of which",
            "{t}: first the input is encoded, then passed on, and finally the output is generated",
            "overview of the {t} pipeline and what each step does",
        ),
    ),
    GuideLesson(
        "guide-4-main-approaches",
        "p08",
        "The main approaches to {t}",
        "The reader knows {t} step by step. Compare the main families of approaches: the idea "
        "behind each, when it fits, and what it costs.",
        (
            "{t} methods can be divided into the following categories",
            "trade-off between computational cost and quality in {t}",
            "different types of {t} and how they compare",
        ),
    ),
    GuideLesson(
        "guide-5-open-problems",
        "p12",
        "Open problems in {t}",
        "The reader knows {t} and its main approaches. Explain the limits and open "
        "problems that papers report, and why each is hard.",
        (
            "limitations and failure cases of {t}",
            "open challenges and future directions for {t}",
            "{t} still struggle when",
        ),
    ),
)
GUIDE_IDS: tuple[str, ...] = tuple(lesson.id for lesson in GUIDE_LESSONS)
_MAX_NAME = 60
_CITATION = re.compile(r"\s*\[\d+\]")  # an entry of a paper's reference list


@dataclass(frozen=True)
class Guide:
    """Which of the five lessons to build (all by default; the lesson test asks for fewer)."""

    lessons: tuple[str, ...] = GUIDE_IDS

    def __post_init__(self) -> None:
        unknown = [i for i in self.lessons if i not in GUIDE_IDS]
        if unknown or not self.lessons or len(set(self.lessons)) != len(self.lessons):
            raise ValueError("a guide needs distinct lesson ids from GUIDE_IDS, at least one")

    def _chosen(self) -> list[GuideLesson]:
        return [lesson for lesson in GUIDE_LESSONS if lesson.id in self.lessons]

    def outline(self, topic_slug: str) -> Outline:
        return Outline(
            topic=topic_slug,
            parts={lesson.part: [f"{topic_slug}/{lesson.id}"] for lesson in self._chosen()},
        )

    def entries(self, topic_slug: str, phrase: str) -> dict[str, PlannedEntry]:
        name = topic_name(phrase)
        return {
            f"{topic_slug}/{lesson.id}": PlannedEntry(
                key=f"{topic_slug}/{lesson.id}",
                title=lesson.title.replace("{t}", name),
                concept_ids=(),
                prerequisites=(),
                aim=lesson.aim.replace("{t}", name),
            )
            for lesson in self._chosen()
        }

    @property
    def sha256(self) -> str:
        """The outline's identity in the course's re-run key."""
        table = [[i.id, i.part, i.title, i.aim, list(i.queries)] for i in self._chosen()]
        data = json.dumps([GUIDE_VERSION, POOL, MIN_CHARS, MAX_PASSAGES, PER_PAPER, table])
        return hashlib.sha256(data.encode("utf-8")).hexdigest()


def is_guide_key(key: str) -> bool:
    return key.partition("/")[2] in GUIDE_IDS


def topic_name(phrase: str) -> str:
    """The topic as a guide writes it: one line, bounded."""
    return " ".join(phrase.split())[:_MAX_NAME]


def queries(key: str, name: str) -> tuple[str, ...]:
    """The searches for a guide lesson's research passages (see `POOL`). `name` is the topic's
    shortest name: a long one outweighs what the query asks for."""
    lesson = next(i for i in GUIDE_LESSONS if i.id == key.partition("/")[2])
    return tuple(q.replace("{t}", topic_name(name)) for q in lesson.queries)


def pick_passages(results: Sequence[Sequence[Candidate]]) -> list[Candidate]:
    """One result of each query in turn, best first, skipping repeats, passages under `MIN_CHARS`
    and papers already used `PER_PAPER` times, until there are `MAX_PASSAGES`."""
    seen: set[tuple[object, ...]] = set()
    per_paper: dict[str | None, int] = {}
    out: list[Candidate] = []
    waiting = [iter(found) for found in results]
    while waiting and len(out) < MAX_PASSAGES:
        for found in list(waiting):
            for candidate in found:
                identity = candidate.sort_key
                if (
                    identity in seen
                    or len(candidate.window.strip()) < MIN_CHARS
                    or _CITATION.match(candidate.window)
                    or per_paper.get(candidate.paper_id, 0) >= PER_PAPER
                ):
                    continue
                seen.add(identity)
                per_paper[candidate.paper_id] = per_paper.get(candidate.paper_id, 0) + 1
                out.append(candidate)
                break
            else:
                waiting.remove(found)
            if len(out) == MAX_PASSAGES:
                break
    return out
