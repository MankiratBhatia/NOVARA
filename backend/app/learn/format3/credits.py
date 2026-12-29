"""Credited names in text and their sources (`contract_v2` sections 5.1, 8.1 to 8.3).

- `find_names`: every occurrence of a credited name, the longest winning at one place;
- `resolve`: 8.3's checks of one declared credit against its stored source;
- `uncredited`: what items 6 to 9 of 5.1 find in a text that no credit there covers;
- `paper_reference`, `record_reference`, `credit_line`, `metadata_line`: the lines of 8.2 and 7.5,
  built from stored records only.

Dependency rule: `app.learn.*` and the standard library only.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from app.learn.format3.models import RECORD_ID, CreditEntry
from app.learn.spans import normalise_ws
from app.learn.verify import Detector, NameLists

CreditRule = Literal["credit_unresolved", "credit_name_absent"]


@dataclass(frozen=True)
class CreditSource:
    """A stored paper, or a stored bibliographic record on the reviewed list."""

    title: str
    authors: tuple[str, ...]
    texts: tuple[str, ...]  # the abstract and stored passages; a record's abstract, if any
    names: frozenset[str] = frozenset()  # of a record: the names on its reviewed list entry
    reference: str = ""  # authors, year and id, as every line shows them


def _by(authors: Sequence[str]) -> str:
    if len(authors) > 2:
        return f"{authors[0]} et al."
    return " and ".join(authors)


def paper_reference(paper_id: str, authors: Sequence[str], year: int) -> str:
    return f"{_by(authors)} ({year}), arXiv:{paper_id}"


def record_reference(work_id: str, authors: Sequence[str], year: int, venue: str | None) -> str:
    where = f", {venue}" if venue else ""
    return f"{_by(authors)} ({year}){where}. Not on arXiv; OpenAlex record {work_id}"


def metadata_line(source: CreditSource) -> str:
    return f"{source.title}. {source.reference}."


@dataclass(frozen=True)
class Resolved:
    """`rule` is why the credit fails, or None. `name_checked` is false where 8.3's last check
    was not possible: a record with no abstract, and no match in its title."""

    entry: CreditEntry
    rule: CreditRule | None
    name_checked: bool = True


def credit_line(credit: Resolved, source: CreditSource) -> str:
    unchecked = "" if credit.name_checked else " (name not checked)"
    return f"{credit.entry.name}, {source.reference}{unchecked}"


def _is_edge(text: str, at: int) -> bool:
    return not (0 <= at < len(text) and text[at].isalnum())


def find_names(text: str, names: Collection[str]) -> list[tuple[int, int, str]]:
    """(start, end, name) of each occurrence, in order: whole phrase, case-sensitive."""
    taken: list[tuple[int, int, str]] = []
    for name in sorted(set(names), key=lambda n: (-len(n), n)):
        start = text.find(name) if name else -1
        while start >= 0:
            end = start + len(name)
            free = all(end <= a or start >= b for a, b, _ in taken)
            if free and _is_edge(text, start - 1) and _is_edge(text, end):
                taken.append((start, end, name))
            start = text.find(name, start + 1)
    return sorted(taken)


def _occurs(name: str, texts: Iterable[str]) -> bool:
    phrase = normalise_ws(name)
    return any(find_names(normalise_ws(text), [phrase]) for text in texts)


def resolve(entry: CreditEntry, sources: Mapping[str, CreditSource]) -> Resolved:
    source = sources.get(entry.source)
    if source is None:
        return Resolved(entry, "credit_unresolved")
    if not RECORD_ID.fullmatch(entry.source):
        found = _occurs(entry.name, (source.title, *source.texts))
        return Resolved(entry, None if found else "credit_name_absent")
    if entry.name not in source.names:
        return Resolved(entry, "credit_name_absent")
    if _occurs(entry.name, (source.title, *source.texts)):
        return Resolved(entry, None)
    if source.texts:
        return Resolved(entry, "credit_name_absent")
    return Resolved(entry, None, name_checked=False)


def uncredited(
    text: str,
    detector: Detector,
    credits: Collection[Resolved],
    sources: Mapping[str, CreditSource],
    near: Iterable[str] = (),
) -> str | None:
    """The first author, method, benchmark or paper named in `text` that no valid `names`
    credit occurring in the same text covers (5.1, the exemption for credited names). `near` holds
    the other strings of a string's block, whose credits it shares."""
    valid = {c.entry.name: c.entry.source for c in credits if _covers(c)}
    found = find_names(text, valid)
    shared = [name for other in near for _, _, name in find_names(other, valid)]
    names = {name for _, _, name in found} | set(shared)
    own = [sources[valid[name]] for name in sorted(names) if valid[name] in sources]
    for pattern in (*detector.authors, *detector.methods, *detector.datasets, *detector.papers):
        for match in pattern.finditer(text):
            inside = any(a <= match.start() and match.end() <= b for a, b, _ in found)
            if not inside and not any(_belongs(match.group(), s) for s in own):
                return match.group()
    return None


def _covers(credit: Resolved) -> bool:
    return credit.rule is None and credit.entry.relation == "names"


def _belongs(matched: str, source: CreditSource) -> bool:
    """Whether the matched words are an author or the title of a source."""
    if normalise_ws(matched).casefold() == normalise_ws(source.title).casefold():
        return True
    lists = NameLists(authors=source.authors, methods=(), datasets=(), titles=(), short_names=())
    return any(p.fullmatch(matched) for p in lists.author_patterns())
