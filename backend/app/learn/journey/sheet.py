"""What the planner of a journey is given for a topic nobody has written a course on.

Two choices decide the planning sheet, and both are plain rules over stored papers:

- `choose_founding`: the papers a journey reads first. The candidates are the works many of the
  topic's papers cite. Those that name the topic are kept, the oldest first, because the paper
  that introduced an idea explains it to readers who do not have it yet. When too few name the
  topic (its name is a description rather than a term), the half closest to it in meaning is used.
- `choose_passages`: what the planner reads of the papers. It searches for what a beginner's
  course has to teach (the queries of `app.learn.guide`), and takes a few passages from each
  paper so that no single paper fills the sheet.

They decide what a model is shown, never what a reader is told is important.

Dependency rule: `app.learn.*` and the standard library.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from app.learn import spans
from app.learn.compute import bm25
from app.learn.guide import GUIDE_IDS, queries
from app.learn.verify import PassageFacts

MAX_FOUNDING = 5
MIN_NAMED = 2  # fewer candidates naming the topic than this: closeness decides
MIN_CHARS = 80  # a shorter passage is a heading or a caption
FOUNDING_PASSAGES = 5  # of each founding paper
OTHER_PASSAGES = 2  # of each other paper
MAX_PASSAGES = 45
_CITATION = re.compile(r"\s*\[\d+\]")  # an entry of a reference list


@dataclass(frozen=True)
class Candidate:
    paper_id: str
    title: str
    abstract: str
    published: date | None
    rank: int  # by how many of the topic's papers cite it, from 1


def _plain(text: str) -> str:
    """Lower-case words with single spaces, without a plural `s`, so forms of a name match."""
    words = re.findall(r"[a-z0-9]+", text.casefold())
    return f" {' '.join(w[:-1] if len(w) > 3 and w.endswith('s') else w for w in words)} "


def _form(name: str) -> re.Pattern[str]:
    """The name's words in order, with at most two others between them: the first papers on
    diffusion models call them "diffusion probabilistic models"."""
    return re.compile(rf" {r'(?: [a-z0-9]+){0,2} '.join(_plain(name).split())} ")


def choose_founding(
    names: Sequence[str],
    candidates: Sequence[Candidate],
    closeness: Callable[[Sequence[Candidate]], Sequence[float]],
) -> list[Candidate]:
    """At most `MAX_FOUNDING`, the oldest first (module docstring). `closeness` is called only
    when too few candidates name the topic."""
    wanted = [_form(name) for name in names if _plain(name).strip()]
    kept = [
        c for c in candidates if any(w.search(_plain(f"{c.title} {c.abstract}")) for w in wanted)
    ]
    if len(kept) < MIN_NAMED and candidates:
        scores = closeness(candidates)
        order = sorted(zip(scores, candidates, strict=True), key=lambda x: (-x[0], x[1].rank))
        near = [c for _, c in order[: max(MIN_NAMED, (len(order) + 1) // 2)]]
        kept += [c for c in near if c not in kept]
    kept.sort(key=lambda c: (c.published or date.max, c.rank))
    return kept[:MAX_FOUNDING]


def choose_passages(
    name: str, founding: Sequence[str], papers: Mapping[str, Sequence[PassageFacts]]
) -> list[PassageFacts]:
    """One result of each query in turn, the founding papers' first."""
    asked = [spans.words(q) for lesson in GUIDE_IDS for q in queries(f"/{lesson}", name)]

    def pick(ids: Sequence[str], each: int, limit: int) -> list[PassageFacts]:
        pool = [
            p
            for pid in ids
            for p in papers.get(pid, ())
            if len(p.text.strip()) >= MIN_CHARS and not _CITATION.match(p.text)
        ]
        documents = [spans.words(p.text) for p in pool]
        waiting = []
        for query in asked:
            scores = bm25(query, documents)
            ranked = sorted(zip(scores, pool, strict=True), key=lambda x: (-x[0], x[1].passage_id))
            waiting.append(iter([p for score, p in ranked if score > 0]))
        chosen: dict[int, PassageFacts] = {}
        used: dict[str, int] = {}
        while waiting and len(chosen) < limit:
            for found in list(waiting):
                for passage in found:
                    if passage.passage_id in chosen or used.get(passage.paper_id, 0) >= each:
                        continue
                    chosen[passage.passage_id] = passage
                    used[passage.paper_id] = used.get(passage.paper_id, 0) + 1
                    break
                else:
                    waiting.remove(found)
                if len(chosen) == limit:
                    break
        return list(chosen.values())

    first = pick(founding, FOUNDING_PASSAGES, MAX_PASSAGES)
    others = [pid for pid in papers if pid not in founding]
    return first + pick(others, OTHER_PASSAGES, MAX_PASSAGES - len(first))
