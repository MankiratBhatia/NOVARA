"""The verification log of course format 3 (`contract_v2` section 5.12). Never shown or served.

Format 2's rules that still apply, plus the added ones; `position` is a sentence's place in the
file, null for anything that is not a sentence.

Dependency rule: `app.learn.format3.models` and the standard library.
"""

from __future__ import annotations

from typing import Literal

from app.learn.format3.models import Strict

Rule = Literal[
    # v1's
    "span",
    "quote_length",
    "quote_boundary",
    "quote_cap",
    "unknown_paper",
    "unknown_passage",
    "number",
    "name",
    "comparative",
    "research_in_teaching",
    "copied_wording",
    "plain_text",
    "computed_value",
    "uncomputed_number",
    "checker_not_supported",
    "checker_contradicted",
    "checker_not_stated",
    "not_allow_listed",
    "not_retrieved",
    "support_consulted",
    # added
    "unsupported_general",
    "unattributed_research",
    "unlinked_research",
    "synthesis_links",
    "finding_fields",
    "complexity_invalid",
    "expression_invalid",
    "undeclared_symbol",
    "final_form",
    "code_invalid",
    "pseudocode_open",
    "writer_credit",
    "credit_unresolved",
    "credit_name_absent",
    "practice_invalid",
    "record_invalid",
    "block_incomplete",
]
Outcome = Literal["dropped", "relabelled", "replaced", "kept"]


class LogEntry(Strict):
    """`block_id` is empty for a lesson's credit. The other fields are as in format 2."""

    lesson_key: str
    block_id: str
    original: str
    rule: Rule
    outcome: Outcome
    position: int | None = None
    verdict: str | None = None
    candidates: list[int | str] | None = None
    reference_candidates: list[int | str] | None = None
    discarded_passage_id: int | None = None
