"""The most that one visitor's build may spend with their own key, and a provider that keeps to it.

`docs/RELEASE_PLAN_FEBRUARY.md`, section 6. A job's budget (`app.llm.ledger`) limits one job;
building a course runs several. `Allowance` holds the visitor's maximum for all of them together,
in US dollars. `OwnKeyProvider` wraps the provider made from the visitor's key:

- a request is sent only when its worst case still fits, so the maximum is never passed. While
  other requests are under way it waits for them, since they nearly always cost far less than
  their worst case; with none under way it is refused (`BudgetExhausted`);
- an answered request counts at its cost, and one the provider rejected (HTTP 4xx) at 0;
- one whose outcome is unknown (a timeout, a server error) keeps counting at its worst case;
- the first rejection that retrying cannot fix is kept as `trouble`, so the build can say what is
  wrong with the key or the account; `silent` says whether the latest request got no answer;
- the key never leaves in an error: it is cut out of every message.

Kept in memory and used on one event loop. Nothing here is written anywhere.

Dependency rule: may import only `app.llm.*`.
"""

from __future__ import annotations

import asyncio
from typing import Protocol

from app.llm.pricing import cost_usd, worst_case_usd
from app.llm.types import BudgetExhausted, LLMRequest, ProviderError, ProviderReply

HIDDEN = "[key removed]"


class KeyProvider(Protocol):
    """A provider made from one key, which can say whether the key works."""

    name: str

    def ledger_model(self, model: str) -> str: ...

    async def send(self, request: LLMRequest) -> ProviderReply: ...

    async def check(self, model: str) -> None:
        """Free. Raises `ProviderError` when the key cannot use the model."""
        ...

    async def aclose(self) -> None: ...


class Allowance:
    def __init__(self, max_usd: float) -> None:
        if max_usd <= 0:
            raise ValueError("max_usd must be positive")
        self.max_usd = max_usd
        self.refused = False  # whether a request was ever not sent because of the maximum
        self._settled = 0.0
        self._under_way: dict[int, float] = {}
        self._next = 0
        self._changed = asyncio.Event()

    @property
    def spent_usd(self) -> float:
        """What is known to be spent, with the worst case of a request that got no answer.
        Requests under way are not in it."""
        return self._settled

    async def reserve(self, worst_usd: float) -> int:
        while self._settled + sum(self._under_way.values()) + worst_usd > self.max_usd:
            if not self._under_way:
                self.refused = True
                raise BudgetExhausted(
                    f"the build's maximum is ${self.max_usd:.2f}, ${self._settled:.4f} is spent, "
                    f"and the next request could cost ${worst_usd:.4f}"
                )
            self._changed.clear()
            await self._changed.wait()
        self._next += 1
        self._under_way[self._next] = worst_usd
        return self._next

    def settle(self, reservation: int, usd: float | None) -> None:
        """`None`: the cost is not known, so the worst case stands."""
        worst = self._under_way.pop(reservation)
        self._settled += worst if usd is None else usd
        self._changed.set()


class OwnKeyProvider:
    """A visitor's provider under their allowance (module docstring)."""

    def __init__(self, inner: KeyProvider, key: str, allowance: Allowance) -> None:
        self._inner = inner
        self._key = key
        self._allowance = allowance
        self.name = inner.name
        self.trouble: ProviderError | None = None
        self.silent = False

    def ledger_model(self, model: str) -> str:
        return self._inner.ledger_model(model)

    def _safe(self, error: Exception) -> Exception:
        """The same error without the key in its message."""
        text = str(error).replace(self._key, HIDDEN)
        if isinstance(error, ProviderError):
            return ProviderError(
                error.status,
                text,
                retryable=error.retryable,
                http_status=error.http_status,
                retry_after=error.retry_after,
            )
        return RuntimeError(f"{type(error).__name__}: {text}")

    async def check(self, model: str) -> None:
        try:
            await self._inner.check(model)
        except Exception as error:
            raise self._safe(error) from None

    async def send(self, request: LLMRequest) -> ProviderReply:
        identity = self._inner.ledger_model(request.model)
        worst = worst_case_usd(identity, request.size_bytes(), request.max_tokens)
        reservation = await self._allowance.reserve(worst)
        spent: float | None = None
        try:
            reply = await self._inner.send(request)
            spent = cost_usd(identity, reply.usage)
            self.silent = False
            return reply
        except Exception as error:
            safe = self._safe(error)
            if isinstance(safe, ProviderError):
                if safe.http_status is not None and 400 <= safe.http_status < 500:
                    spent = 0.0
                self.silent = safe.retryable
                if not safe.retryable and self.trouble is None:
                    self.trouble = safe
            raise safe from None
        finally:
            self._allowance.settle(reservation, spent)

    async def aclose(self) -> None:
        await self._inner.aclose()
