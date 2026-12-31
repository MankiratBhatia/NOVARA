"""The February release's spending cap: a file that every paid request must pass (step N1).

`docs/RELEASE_PLAN_FEBRUARY.md` section 4. The per-job budget (`app.llm.ledger`) limits one job;
this limits all of them together, in US dollars, for each step and in total. `CappedProvider`
wraps the real provider, so it holds for whatever stage is running:

- before a request is sent, its worst case (`worst_case_usd`) is reserved in the file, only if it
  fits both the step's cap and the total; otherwise `BudgetExhausted` and nothing is sent;
- an answered request is settled at its cost, and one the provider rejected (HTTP 4xx) at 0;
- one whose outcome is unknown (a timeout, a server error, a crash) stays at its worst case.

The file is locked while it is read and rewritten, so two processes cannot both take the last
cents. A file that cannot be parsed stops all spending rather than starting from zero.

Dependency rule: may import only `app.llm.*` and `app.config`.
"""

from __future__ import annotations

import fcntl
import json
import math
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.llm.pricing import cost_usd, worst_case_usd
from app.llm.types import BudgetExhausted, LLMConfigError, LLMRequest, ProviderError, ProviderReply

if TYPE_CHECKING:
    from app.llm.providers import Provider

# Set by the owner on 2026-12-30: all the credits there are, and each step's share. On 2026-12-31
# the owner approved $1.20 for a test of Sonnet as a course writer. It takes N5's share: the
# ready-made courses are written in development sessions, at no API cost. The same day the owner
# raised N6 from $0.40 to $0.60 in three steps, out of the reserve, to finish its first live course.
TOTAL_USD = 3.93
STEP_CAPS_USD: Mapping[str, float] = {
    "N2": 0.90,
    "N3": 0.40,
    "N3-sonnet": 1.20,
    "N5": 0.0,
    "N6": 0.60,
}


class SpendCap:
    def __init__(
        self,
        path: Path,
        *,
        caps: Mapping[str, float] = STEP_CAPS_USD,
        total: float = TOTAL_USD,
    ) -> None:
        self._path = path
        self._caps = dict(caps)
        self._total = total

    @contextmanager
    def _locked(self) -> Iterator[list[dict[str, Any]]]:
        """The entries, under an exclusive lock; changes are written back atomically."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path.with_suffix(".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            entries = self._read()
            before = json.dumps(entries)
            yield entries
            if json.dumps(entries) != before:
                temporary = self._path.with_suffix(".tmp")
                with open(temporary, "w", encoding="utf-8") as handle:
                    json.dump(entries, handle, indent=1)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, self._path)

    def _read(self) -> list[dict[str, Any]]:
        if not self._path.exists():
            return []
        try:
            entries = json.loads(self._path.read_text(encoding="utf-8"))
            for entry in entries:
                if not (isinstance(entry["step"], str) and 0 <= float(entry["usd"]) < math.inf):
                    raise ValueError("bad entry")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise LLMConfigError(f"{self._path} cannot be read; no request is sent") from exc
        return list(entries)

    def spent(self, step: str | None = None) -> float:
        """What counts against the step's cap, or against the total."""
        return sum(float(e["usd"]) for e in self._read() if step is None or e["step"] == step)

    def left(self, step: str) -> float:
        return max(0.0, min(self._cap(step) - self.spent(step), self._total - self.spent()))

    def _cap(self, step: str) -> float:
        if step not in self._caps:
            raise LLMConfigError(f"no spending cap is set for step {step!r}")
        return self._caps[step]

    def reserve(self, step: str, model: str, label: str, worst_usd: float) -> int:
        cap = self._cap(step)
        with self._locked() as entries:
            in_step = sum(float(e["usd"]) for e in entries if e["step"] == step)
            in_all = sum(float(e["usd"]) for e in entries)
            if in_step + worst_usd > cap or in_all + worst_usd > self._total:
                raise BudgetExhausted(
                    f"release spending cap: step {step} has counted ${in_step:.4f} of ${cap:.2f} "
                    f"(${in_all:.4f} of ${self._total:.2f} in all); a request that could cost "
                    f"${worst_usd:.4f} is not sent"
                )
            entries.append(
                {
                    "step": step,
                    "model": model,
                    "label": label,
                    "usd": worst_usd,
                    "state": "worst_case",
                    "at": datetime.now(UTC).isoformat(timespec="seconds"),
                }
            )
            return len(entries) - 1

    def settle(self, index: int, usd: float) -> None:
        with self._locked() as entries:
            entries[index]["usd"] = usd
            entries[index]["state"] = "known"


class CappedProvider:
    """The real provider behind the cap (module docstring); its identities are unchanged."""

    def __init__(self, inner: Provider, cap: SpendCap, step: str) -> None:
        self._inner = inner
        self._cap = cap
        self._step = step
        self.name = inner.name

    def ledger_model(self, model: str) -> str:
        return self._inner.ledger_model(model)

    async def send(self, request: LLMRequest) -> ProviderReply:
        identity = self._inner.ledger_model(request.model)
        worst = worst_case_usd(identity, request.size_bytes(), request.max_tokens)
        label = f"{request.purpose} {request.fixture_key or request.paper_id or ''}".strip()
        index = self._cap.reserve(self._step, identity, label, worst)
        try:
            reply = await self._inner.send(request)
        except ProviderError as exc:
            if exc.http_status is not None and 400 <= exc.http_status < 500:
                self._cap.settle(index, 0.0)
            raise
        self._cap.settle(index, cost_usd(identity, reply.usage))
        return reply
