"""How a model writes a block: one small shape for every kind.

The API compiles a reply's schema into a grammar and refuses one that is too large. Ten kinds of
block, each spelled out, were refused on 2026-12-31 ("The compiled grammar is too large"). Here a
block names its texts instead: `texts` holds the single ones, `lists` the lists of sentences, and
the few structured fields are shared between kinds. `typed` turns it into the fields of
`models.Block`, whose own validation then decides, so nothing is accepted here that is not
accepted there: a field its kind does not have, or lacks, is an error the model is told about.

Dependency rule: `app.learn.journey.models` and Pydantic.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.learn.journey.models import Id, Item, Layer, Text

Kind = Literal[
    "prose",
    "steps",
    "diagram",
    "comparison",
    "calculation",
    "formula",
    "part",
    "paper",
    "misconception",
    "exercise",
]
TextName = Literal[
    "role",
    "heading",
    "caption",
    "function",
    "question",
    "decimals",
    "view",
    "expression",
    "component",
    "phase",
    "receives",
    "does",
    "passes_on",
    "purpose",
    "without",
    "source",
    "quote",
    "matters",
    "connects",
    "limits",
    "belief",
    "tempting",
    "truth",
    "type",
    "hint",
    "answer",
    "why",
    "query",  # the label of the item the others are compared with
    "after",  # in a correction only: the block a new one follows
]
ListName = Literal["sentences", "header", "row", "columns", "says", "plain"]
_PLAIN_TEXTS = tuple(n for n in TextName.__args__ if n not in ("query", "after"))  # type: ignore[attr-defined]
_PLAIN_LISTS = tuple(n for n in ListName.__args__ if n != "row")  # type: ignore[attr-defined]


class _Wire(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class NamedText(_Wire):
    name: TextName
    text: str


class NamedList(_Wire):
    name: ListName
    texts: list[Text]


class Entry(_Wire):
    """A node of a diagram (its id and its text) or a symbol of a formula and its meaning."""

    key: Text
    text: Text


class WireEdge(_Wire):
    source: str
    target: str
    text: str  # empty: no words on the arrow


class WireBlock(_Wire):
    id: Id
    kind: Kind
    layer: Layer
    texts: list[NamedText]
    lists: list[NamedList]
    entries: list[Entry]
    edges: list[WireEdge]
    items: list[Item]
    weights: list[float]


def typed(block: WireBlock) -> dict[str, Any]:
    """The fields of a `models.Block`, not yet validated. `ValueError` for a name given twice or
    a query that is not among the items."""
    out: dict[str, Any] = {"id": block.id, "kind": block.kind, "layer": block.layer}
    named: list[tuple[str, Any]] = [(t.name, t.text) for t in block.texts if t.text.strip()]
    named += [(x.name, x.texts) for x in block.lists if x.texts and x.name != "row"]
    for name, value in named:
        if name in out:
            raise ValueError(f"block {block.id}: {name} is given twice")
        out[name] = value
    if rows := [x.texts for x in block.lists if x.name == "row"]:
        out["rows"] = rows
    if block.entries and block.kind == "formula":
        out["symbols"] = [{"symbol": e.key, "meaning": e.text} for e in block.entries]
    elif block.entries:
        out["nodes"] = [{"id": e.key, "text": e.text} for e in block.entries]
    if block.edges:
        out["edges"] = [
            {"source": e.source, "target": e.target, "text": e.text.strip() or None}
            for e in block.edges
        ]
    items = [i.model_dump() for i in block.items]
    if "query" in out:
        found = [i for i in items if i["label"] == out["query"].strip()]
        if len(found) != 1:
            raise ValueError(f"block {block.id}: query must be the label of exactly one item")
        out["query"] = found[0]
        items.remove(found[0])
    if items:
        out["items"] = items
    if block.weights:
        out["weights"] = list(block.weights)
    return out


def compact(block: Mapping[str, Any]) -> dict[str, Any]:
    """The other way: a block's JSON fields as a model writes them."""
    texts = [{"name": n, "text": str(block[n])} for n in _PLAIN_TEXTS if block.get(n) is not None]
    lists = [{"name": n, "texts": block[n]} for n in _PLAIN_LISTS if block.get(n)]
    lists += [{"name": "row", "texts": row} for row in block.get("rows") or []]
    entries = [{"key": n["id"], "text": n["text"]} for n in block.get("nodes") or []]
    entries += [{"key": s["symbol"], "text": s["meaning"]} for s in block.get("symbols") or []]
    items = list(block.get("items") or [])
    if (query := block.get("query")) is not None:
        texts.append({"name": "query", "text": query["label"]})
        items.insert(0, query)
    return {
        "id": block["id"],
        "kind": block["kind"],
        "layer": block["layer"],
        "texts": texts,
        "lists": lists,
        "entries": entries,
        "edges": [dict(e) | {"text": e.get("text") or ""} for e in block.get("edges") or []],
        "items": items,
        "weights": block.get("weights") or [],
    }
