"""The made-up boats course stored for real: two invented papers, one record, one landscape, and a
topic lesson that holds every block kind of format 3."""

from __future__ import annotations

import copy
import hashlib
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.pipeline.course3_build import Course3BuildReport
from app.pipeline.course_build import build_course
from app.storage.models import (
    Author,
    Insight,
    InsightStatus,
    Paper,
    PaperAuthor,
    Passage,
    PassageKind,
    Source,
    SourceKind,
    Topic,
)
from app.storage.repositories import BibliographicFields, BibliographicRecordRepository
from tests import learn_v2_lesson as made
from tests import learn_v2_world as world
from tests.learn_v2_lesson import OTHER, SAID, block, prose
from tests.learn_v2_world import LESSON, LESSON_FILE, PAPER, RECORD, TOPIC
from tests.test_course_build import _add_landscape, embedder, settings_for

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
SOURCES = {PAPER: 8, OTHER: 9}
_TITLES = {PAPER: "Pulling loops until they slip", OTHER: "Rain on ropes"}
_AUTHORS = {PAPER: "Ada Quill", OTHER: "Bo Reed"}
_ABSTRACTS = {PAPER: "We pull a GripLoop. Loops are kind to a rope.", OTHER: "Rain falls on ropes."}
_X = "research_exploration"
INDEX = {
    "function": "hnsw_search_trace",
    "precision": 2,
    "inputs": {
        "vectors": [[0, 0], [1, 0], [0, 1]],
        "M": 2,
        "ef_construction": 2,
        "seed": "s",
        "query": [1, 1],
        "k": 1,
        "ef": 2,
    },
}


def seed(session: Session) -> None:
    for at, paper in enumerate((PAPER, OTHER)):
        session.add(
            Paper(
                id=paper,
                title=_TITLES[paper],
                abstract=_ABSTRACTS[paper],
                categories=[],
                title_norm=_TITLES[paper].lower(),
                published_at=datetime(2021, 1, at + 1, tzinfo=UTC),
                updated_at=NOW,
            )
        )
        author = Author(name=_AUTHORS[paper], name_norm=_AUTHORS[paper].lower())
        session.add(author)
        session.flush()
        session.add(PaperAuthor(paper_id=paper, author_id=author.id, position=0))
        rows = [(n, text) for n, (owner, text) in SAID.items() if owner == paper]
        text = "\n\n".join(t for _, t in rows)
        session.add(
            Source(
                id=SOURCES[paper],
                kind=SourceKind.ARXIV_HTML,
                paper_id=paper,
                url=f"https://arxiv.org/html/{paper}v1",
                version_label="v1",
                licence="http://creativecommons.org/licenses/by/4.0/",
                title=_TITLES[paper],
                text=text,
                sha256=hashlib.sha256(text.encode()).hexdigest(),
                parser_version="latexml_v1",
                fetched_at=NOW,
            )
        )
        session.flush()
        start = 0
        for idx, (number, passage) in enumerate(rows):
            session.add(
                Passage(
                    id=number,
                    source_id=SOURCES[paper],
                    idx=idx,
                    section_path="1 Introduction",
                    kind=PassageKind.PARAGRAPH,
                    text=passage,
                    char_start=start,
                    char_end=start + len(passage),
                )
            )
            start += len(passage) + 2
    session.add(
        Insight(
            paper_id=PAPER,
            prompt_version="extract_v3",
            model="claude-haiku-5-5",
            source_hash="h",
            status=InsightStatus.OK,
            method_name="GripLoop",
            datasets=[],
        )
    )
    book = BibliographicFields("W77", "A book of knots", ("Cy Marsh",), 1950, abstract="Oldknot.")
    BibliographicRecordRepository(session).store(book, fetched_on=date(2026, 12, 1))
    topic = Topic(slug=TOPIC, raw_query=TOPIC, expanded_queries=[TOPIC])
    session.add(topic)
    session.flush()
    _add_landscape(session, topic, [PAPER, OTHER])
    session.commit()


def _research(name: str, part: str, **more: Any) -> dict[str, Any]:
    return made.research(name, part=part, **more)


def every_kind() -> dict[str, Any]:
    """A lesson file with every block kind."""
    base = world.lesson()
    first = {**base["blocks"][0]["sentences"][0]}
    one = {"mechanisms": ["m1"], "objectives": ["o1"]}
    record = made.record()
    point = {"x": {"record": 0, "path": "/inputs/a/0"}, "y": {"record": 0, "path": "/inputs/b/0"}}
    grid = {"function": "mean_pool", "precision": 2, "inputs": {"tokens": [[1, 2], [3, 4]]}}
    abstract = "Loops are kind to a rope."
    start = _ABSTRACTS[PAPER].index(abstract)
    dated = [{"paper_id": OTHER}, {"paper_id": PAPER}, {"record_id": RECORD}]
    core = [
        prose("b1", first, "GripLoop grips a wet rope.", **one, duty=["D1"], element=["purpose"]),
        base["blocks"][1],
        block("s1", "steps", sentences=["Bend the rope.", "GripLoop closes the bend."], **one),
        block(
            "k1",
            "comparison",
            header=["Knot", "Hold"],
            rows=[{"label": "Loop", "cells": ["It grips."]}, {"label": "Hook", "cells": ["Weak."]}],
        ),
        block("w1", "misconception", belief="Any bend holds.", correction="A bend slides."),
        block(
            "g1",
            "diagram",
            diagram_type="flow",
            nodes=[{"id": "bend", "text": "Bend it."}, {"id": "pull", "text": "Pull it."}],
            edges=[{"from": "bend", "to": "pull", "text": "Then."}, {"from": "pull", "to": "bend"}],
        ),
        block(
            "x1", "example", "example", records=[record], sentences=["The product is 11."], **one
        ),
        block(
            "x2",
            "trace",
            "example",
            record={"function": "softmax", "inputs": {"x": [0, 0]}, "precision": 2},
            sentences=["The total is 2."],
        ),
        block(
            "x3",
            "plot",
            "example",
            records=[record],
            plot_type="scatter",
            x_label="a",
            y_label="b",
            series=[{"name": "one", "points": [point]}],
            sentences=["A point."],
        ),
        block(
            "x4",
            "matrix",
            "example",
            records=[grid],
            values={"record": 0, "path": "/inputs/tokens"},
            row_labels=["a", "b"],
            column_labels=["c", "d"],
            sentences=["A grid."],
        ),
        block(
            "x5", "graph", "example", records=[INDEX], record=0, layer=0, sentences=["The links."]
        ),
        block(
            "x6",
            "widget",
            "example",
            widget="rank-fusion",
            inputs={"lists": [["a", "b"]]},
            sentences=["Move a rope."],
        ),
        block("x7", "computed", "computed", rule="bm25", query="wet rope", sentences=["See."]),
        block(
            "p1",
            "check",
            "practice",
            objective="o1",
            question="Will it hold?",
            answer="It will.",
            check_kind="predict",
        ),
        made.quiz("q1"),
        base["blocks"][3],
        block("n1", "gap", "gap"),
    ]
    deeper = [
        {**made.formula(), "section": "deeper"},
        {**made.derivation(), "section": "deeper"},
        {**made.exercise(objective="o3", hints=["Fold it."]), "section": "deeper"},
        {**prose("r1", "Prefer a short rope."), "section": "deeper", "label": "rule_of_thumb"},
    ]
    del deeper[3]["claim_class"]
    here = {"section": _X}
    quoted = {
        "passage_id": None,
        "abstract": True,
        "char_start": start,
        "char_end": start + len(abstract),
        "quote": abstract,
    }
    research = [
        block("h1", "metadata", "metadata", **here, part="R1", paper_id=PAPER, fields=["title"]),
        _research("h2", "R2", text="Do loops hold in rain?"),
        _research("h3", "R3"),
        _research("h4", "R3") | quoted | {"sentences": ["Loops are kind to a rope."]},
        made.finding(),
        made.other_finding(),
        block("n5", "gap", "gap", **here, part="R5", missing="No study removes a part."),
        made.table(),
        made.disagreement(),
        block("n8", "gap", "gap", **here, part="R8", missing="No limits are stored."),
        block("v9", "evolution", "metadata", **here, part="R9", entries=dated),
    ]
    under = [{**base["blocks"][4], "sentences": ["Each turn is written once."]}]
    return {
        **base,
        "credits": [
            {"name": "GripLoop", "source": PAPER},
            {"name": "Oldknot", "source": RECORD, "relation": "follows", "block": "s1"},
        ],
        "blocks": [*core, *deeper, *under, *research, *base["blocks"][-2:]],
    }


def contents(lesson: dict[str, Any] | None = None) -> dict[str, Any]:
    """The course's files; `lesson` replaces the topic lesson."""
    files = world.world()
    files[LESSON_FILE] = lesson or every_kind()
    files["reference_sources.yaml"] = {"arxiv": [{"arxiv_id": OTHER, "reviewed": True}]}
    return copy.deepcopy(files)


def run(session: Session, engine: Engine, data: Path, **more: Any) -> Course3BuildReport:
    given = {"client_factory": None, "embedder": embedder(), "now": NOW, **more}
    report = build_course(
        TOPIC, session, settings=settings_for(engine, data), contract="contract_v2", **given
    )
    assert isinstance(report, Course3BuildReport)
    return report


__all__ = ["LESSON", "NOW", "contents", "every_kind", "run", "seed"]
