"""The February release's spending cap (`app.llm.spend_cap`): nothing here sends a request."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from app.llm.pricing import cost_usd, worst_case_usd
from app.llm.spend_cap import STEP_CAPS_USD, TOTAL_USD, CappedProvider, SpendCap
from app.llm.types import (
    BudgetExhausted,
    LLMConfigError,
    LLMRequest,
    ProviderError,
    ProviderReply,
    TokenUsage,
)

MODEL = "claude-sonnet-5-6"
REQUEST = LLMRequest("lesson", "v1", MODEL, "system", "user", {}, 1000, "medium")
WORST = worst_case_usd(MODEL, REQUEST.size_bytes(), 1000)


class Paid:
    """Stands in for the real provider: the real model's identity, no network."""

    name = "paid"

    def __init__(self, outcome: ProviderReply | BaseException) -> None:
        self.outcome = outcome
        self.sent = 0

    def ledger_model(self, model: str) -> str:
        return model

    async def send(self, request: LLMRequest) -> ProviderReply:
        self.sent += 1
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def reply() -> ProviderReply:
    return ProviderReply("{}", "end_turn", TokenUsage(100, 50))


def test_the_step_caps_leave_the_planned_reserve() -> None:
    assert sum(STEP_CAPS_USD.values()) == pytest.approx(3.10)
    assert pytest.approx(3.93) == TOTAL_USD


def test_an_answered_request_counts_at_its_cost(tmp_path: Path) -> None:
    cap = SpendCap(tmp_path / "spend.json")
    asyncio.run(CappedProvider(Paid(reply()), cap, "N2").send(REQUEST))
    assert cap.spent("N2") == pytest.approx(cost_usd(MODEL, TokenUsage(100, 50)))
    assert 0 < cap.spent() < WORST
    assert cap.left("N2") == pytest.approx(0.90 - cap.spent())


@pytest.mark.parametrize(
    ("error", "counted"),
    [
        (ProviderError("error", "refused", retryable=False, http_status=400), 0.0),
        (ProviderError("error", "overloaded", retryable=True, http_status=529), WORST),
        (ProviderError("error", "no answer", retryable=True), WORST),
        (asyncio.CancelledError(), WORST),
    ],
)
def test_a_failed_request_counts_in_full_unless_it_was_rejected(
    tmp_path: Path, error: BaseException, counted: float
) -> None:
    cap = SpendCap(tmp_path / "spend.json")
    with pytest.raises(type(error)):
        asyncio.run(CappedProvider(Paid(error), cap, "N2").send(REQUEST))
    assert cap.spent() == pytest.approx(counted)


@pytest.mark.parametrize("limits", [{"caps": {"N2": WORST * 1.5}}, {"total": WORST * 1.5}])
def test_a_request_that_might_not_fit_is_never_sent(tmp_path: Path, limits: dict) -> None:
    cap = SpendCap(tmp_path / "spend.json", **limits)
    cap.reserve("N2", MODEL, "an earlier request", WORST)
    paid = Paid(reply())
    with pytest.raises(BudgetExhausted, match="is not sent"):
        asyncio.run(CappedProvider(paid, cap, "N2").send(REQUEST))
    assert paid.sent == 0 and cap.spent() == pytest.approx(WORST)


def test_the_total_holds_across_steps_and_processes(tmp_path: Path) -> None:
    path = tmp_path / "spend.json"
    SpendCap(path, total=1.0).reserve("N3-sonnet", MODEL, "guide", 0.9)
    with pytest.raises(BudgetExhausted):
        SpendCap(path, total=1.0).reserve("N2", MODEL, "lesson", 0.2)


@pytest.mark.parametrize("text", ["", "{not json", '{"a": 1}', '[{"step": "N2"}]', '[{"usd": 1}]'])
def test_a_damaged_file_stops_spending(tmp_path: Path, text: str) -> None:
    path = tmp_path / "spend.json"
    path.write_text(text)
    paid = Paid(reply())
    with pytest.raises(LLMConfigError):
        asyncio.run(CappedProvider(paid, SpendCap(path), "N2").send(REQUEST))
    assert paid.sent == 0 and path.read_text() == text


@pytest.mark.parametrize("usd", ["-1", "NaN", "Infinity"])
def test_an_amount_that_is_not_a_cost_stops_spending(tmp_path: Path, usd: str) -> None:
    path = tmp_path / "spend.json"
    path.write_text(f'[{{"step": "N2", "usd": {usd}}}]')
    with pytest.raises(LLMConfigError):
        SpendCap(path).reserve("N2", MODEL, "x", 0.01)


def test_an_unknown_step_has_no_money(tmp_path: Path) -> None:
    with pytest.raises(LLMConfigError):
        SpendCap(tmp_path / "spend.json").reserve("N4", MODEL, "x", 0.01)


def test_the_file_says_what_was_spent_on_what(tmp_path: Path) -> None:
    path = tmp_path / "spend.json"
    asyncio.run(CappedProvider(Paid(reply()), SpendCap(path), "N2").send(REQUEST))
    (entry,) = json.loads(path.read_text())
    assert entry["step"] == "N2" and entry["model"] == MODEL and entry["state"] == "known"
