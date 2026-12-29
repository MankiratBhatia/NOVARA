"""The lexicons of course format 3 (`contract_v2` section 9)."""

from __future__ import annotations

import pytest

from app.learn.format3 import lexicon


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("A state-of-the-art index.", ["state of the art"]),
        ("It is widely\u2011used.", ["widely"]),
        ("USUALLY  it works, but often not.", ["usually", "often"]),
        ("The heap holds at most k entries.", []),
        ("The most frequent pair is merged.", []),
        ("The most frequent failure is a timeout.", ["most"]),
        ("Use as many as half.", ["many"]),
        ("At most k, yet most fail.", ["most"]),  # only the excluded one is ignored
        ("The best-first search and the best result.", ["best"]),
        ("An almost standardised bestiary.", []),  # whole phrases only
        ("The standard's scope, most2 and 3most.", []),  # touching ', a digit
        ("A full-width \uff4d\uff4f\uff53\uff54 word.", ["most"]),  # NFKC
    ],
)
def test_hedges(text: str, found: list[str]) -> None:
    assert lexicon.hedges(text) == found


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("The paper shows it; later  work found more.", ["shows", "later work", "found"]),
        ("Finding the nearest shown item.", []),
        ("The foundation of case studies.", ["studies"]),
    ],
)
def test_research_reporting(text: str, found: list[str]) -> None:
    assert lexicon.research_reporting(text) == found


def test_the_closed_lists() -> None:
    assert lexicon.LEXICON_VERSION == "lexicons_v1"
    assert {level: len(v) for level, v in lexicon.VERBS.items()} == {
        "core": 6,
        "deeper": 6,
        "under_the_hood": 6,
    }
    assert lexicon.VERBS["deeper"]["explain_why"] == "Explain why"
    assert lexicon.BANNED_VERBS == ("understand", "know", "be familiar with")
    functions = {"len", "sort", "exp", "log", "sqrt", "max", "min", "sum", "range", "zip"}
    assert functions == lexicon.STANDARD_FUNCTIONS
