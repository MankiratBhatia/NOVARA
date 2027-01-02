"""The sentence behind each link of a landscape's graph (read-only).

A stored edge names the insight it came from, not the field. This module finds the field by
replaying the graph's own rules on that insight: each label is normalised and looked up
(`ReadOnlyLookup`: alias file, concepts, learned aliases) and `concept_edges` /
`builds_on_edges` say which link each single field gives. A field counts only when the link
it gives is exactly the stored one, so nothing is matched by likeness; a link no field gives
any more (an alias removed since the build) has no sentence, and the client says so.

The evidence span of a field can be a fragment. What is served is the whole sentence (or
sentences) of the current abstract holding it, cut out of the stored text by offsets, with
the span's own offsets beside it. An insight whose paper text has changed since it was read
gives no sentence, since its offsets no longer point into the text.

Writes nothing, creates no concept, embeds nothing.

Layering: pipeline. The build itself (`app.graph.builder`, `app.pipeline.graph`) is used as it
is and never changed from here.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.graph.builder import (
    EdgeCandidate,
    InsightContext,
    InsightView,
    ReadOnlyLookup,
    builds_on_edges,
    concept_edges,
    mentions,
)
from app.graph.concepts import AliasRecord, load_alias_table
from app.graph.dto import GraphDTO, GraphEvidenceDTO, LinkEvidenceDTO, LinkSentenceDTO
from app.graph.normalise import normalise_label
from app.graph.serialise import concept_node_id, paper_node_id
from app.learn.sentences import split_sentences
from app.pipeline.graph import insight_view
from app.storage.models import EvidenceSource, EvidenceSpan, Insight, InsightStatus, NodeType, Paper
from app.storage.repositories import ConceptRepository, insight_source_hash

# (paper node, target node, relation)
Link = tuple[str, str, str]


def _fields(
    view: InsightView, lookup: ReadOnlyLookup, titles: dict[str, tuple[str, ...]]
) -> list[tuple[str, str, EdgeCandidate]]:
    """Every link this insight gives, as (field, the label as extracted, the link)."""
    found = mentions([view])
    keys = {m.field: lookup.find(normalise_label(m.label)) for m in found}
    out: list[tuple[str, str, EdgeCandidate]] = []
    for mention in found:
        one = InsightContext(view, {mention.field: keys[mention.field]}, lookup, titles)
        out += [(mention.field, mention.label, edge) for edge in concept_edges(one)]
    introduced = {k: v for k, v in keys.items() if k == "method_name"}
    for index, text in enumerate(view.builds_on):
        quotes = view.builds_on_quotes[index : index + 1]
        item = replace(view, builds_on=(text,), builds_on_quotes=quotes)
        one = InsightContext(item, introduced, lookup, titles)
        out += [(f"builds_on[{index}]", text, edge) for edge in builds_on_edges(one)]
    return out


def sentence_around(span: EvidenceSpan, paper: Paper) -> LinkSentenceDTO | None:
    """The whole sentence(s) of the stored text around `span`; None if it is not in it."""
    if span.source is EvidenceSource.TITLE:
        text, parts = paper.title, [(0, len(paper.title))]
    elif span.source is EvidenceSource.ABSTRACT:
        text, parts = paper.abstract, split_sentences(paper.abstract)
    else:
        return None
    if text[span.char_start : span.char_end] != span.quote:
        return None
    held = [(a, b) for a, b in parts if a < span.char_end and b > span.char_start]
    start = min([a for a, _ in held] + [span.char_start])
    end = max([b for _, b in held] + [span.char_end])
    return LinkSentenceDTO(
        source="title" if span.source is EvidenceSource.TITLE else "abstract",
        text=text[start:end],
        char_start=start,
        char_end=end,
        quote_start=span.char_start,
        quote_end=span.char_end,
    )


def link_evidence(session: Session, graph: GraphDTO, aliases_path: Path) -> GraphEvidenceDTO:
    """Each stored link of `graph` with the words it was read from and their sentences, in
    the graph's own order. Links computed from others (`derived`) have none and are left out."""
    stored = [e for e in graph.edges if not e.derived]
    insights = {
        row.id: row
        for row in session.scalars(
            select(Insight)
            .where(Insight.id.in_({e.evidence_insight_id for e in stored}))
            .options(selectinload(Insight.spans))
        )
    }
    order = [n.id.removeprefix("paper:") for n in graph.nodes if n.type == "paper"]
    papers = {p.id: p for p in session.scalars(select(Paper).where(Paper.id.in_(order)))}

    concepts = ConceptRepository(session)
    ids = concepts.ids_by_label_norm()
    learned = [AliasRecord(a.alias_norm, a.label_norm, a.source) for a in concepts.all_aliases()]
    lookup = ReadOnlyLookup(load_alias_table(aliases_path), ids, learned, ())
    titles: dict[str, tuple[str, ...]] = {}
    for paper_id in order:
        norm = normalise_label(papers[paper_id].title) if paper_id in papers else ""
        if norm:
            titles[norm] = (*titles.get(norm, ()), paper_id)

    found: dict[tuple[int, Link], list[tuple[str, str]]] = defaultdict(list)
    for row in insights.values():
        paper = papers.get(row.paper_id)
        if paper is None or row.status is not InsightStatus.OK:
            continue
        if row.source_hash != insight_source_hash(paper.title, paper.abstract):
            continue
        for field, label, edge in _fields(insight_view(row, paper.title), lookup, titles):
            target = (
                paper_node_id(edge.dst_id)
                if edge.dst_type is NodeType.PAPER
                else concept_node_id(ids[edge.dst_id])
            )
            link = (paper_node_id(edge.src_id), target, edge.relation.value)
            found[row.id, link].append((field, label))

    out: list[LinkEvidenceDTO] = []
    for e in stored:
        insight_id = e.evidence_insight_id or 0
        fields = found.get((insight_id, (e.source, e.target, e.relation)), [])
        sentences: dict[tuple[str, int, int], LinkSentenceDTO] = {}
        if fields:
            row = insights[insight_id]
            names = {field for field, _ in fields}
            for span in sorted(row.spans, key=lambda s: (s.source.value, s.char_start, s.id)):
                shown = sentence_around(span, papers[row.paper_id]) if span.field in names else None
                if shown is not None:
                    key = (shown.source, shown.char_start, shown.char_end)
                    sentences.setdefault(key, shown)
        out.append(
            LinkEvidenceDTO(
                source=e.source,
                target=e.target,
                relation=e.relation,
                read_as=list(dict.fromkeys(label for _, label in fields)),
                sentences=list(sentences.values()),
            )
        )
    return GraphEvidenceDTO(links=out)
