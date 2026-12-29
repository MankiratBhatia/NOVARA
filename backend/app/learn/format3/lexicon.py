"""The word lists `lexicons_v1` and how they match text (`contract_v2` section 9).

`lexicons.json` is a copy of `docs/contract_v2/lexicons.json`, pinned equal by a test; a change is
a new version and a contract change.

**Matching.** Text and entries are NFKC-normalised and case-folded, U+2019 becomes `'`, hyphens
become spaces and whitespace is normalised. An entry matches as a whole phrase, not touching a
letter, a digit or `'`. A match lying inside an excluded phrase is ignored.

Dependency rule: standard library only.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

_FILE: Final = Path(__file__).with_name("lexicons.json").read_bytes()
_DATA: Final[dict[str, Any]] = json.loads(_FILE)

LEXICONS_SHA256: Final = hashlib.sha256(_FILE).hexdigest()

LEXICON_VERSION: Final[str] = _DATA["version"]
VERBS: Final[Mapping[str, Mapping[str, str]]] = MappingProxyType(
    {level: MappingProxyType(dict(verbs)) for level, verbs in _DATA["verbs"].items()}
)
BANNED_VERBS: Final[tuple[str, ...]] = tuple(_DATA["banned_verbs"])
STANDARD_FUNCTIONS: Final[frozenset[str]] = frozenset(_DATA["standard_functions"])

_HYPHENS = str.maketrans(dict.fromkeys("-\u2010\u2011", " ") | {"\u2019": "'"})


def normalise(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(folded.translate(_HYPHENS).split())


def _touches(char: str) -> bool:
    return char.isalpha() or char.isdigit() or char == "'"


def _spans(text: str, phrase: str) -> Iterator[tuple[int, int]]:
    """Every whole-phrase occurrence of `phrase` in `text`, both normalised."""
    start = text.find(phrase)
    while start >= 0:
        end = start + len(phrase)
        before, after = text[start - 1 : start], text[end : end + 1]
        if not (before and _touches(before)) and not (after and _touches(after)):
            yield start, end
        start = text.find(phrase, start + 1)


def matches(text: str, entries: Sequence[str], excluded: Sequence[str] = ()) -> list[str]:
    """The entries found in `text`, one per occurrence, in reading order."""
    line = normalise(text)
    covered = [span for phrase in excluded for span in _spans(line, normalise(phrase))]
    found = [
        (start, end, entry)
        for entry in entries
        for start, end in _spans(line, normalise(entry))
        if not any(a <= start and end <= b for a, b in covered)
    ]
    return [entry for _, _, entry in sorted(found)]


def hedges(text: str) -> list[str]:
    lists = _DATA["hedge"]
    return matches(text, lists["entries"], lists["excluded_phrases"])


def research_reporting(text: str) -> list[str]:
    lists = _DATA["research_reporting"]
    return matches(text, lists["entries"], lists["excluded_phrases"])
