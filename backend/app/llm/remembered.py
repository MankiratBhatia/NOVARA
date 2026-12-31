"""Accepted replies kept on disk, so no request of a journey is paid for twice (N3).

`RememberedReplies` stands in front of a client. The key is the whole request and the ledger
identity (a fixture reply therefore never stands in for a real model's); the value is the reply's
text, stored once it was accepted, and parsed and checked again each time it is used. A file that
is missing, unreadable or no longer passes the checks is a miss.

It builds no request of its own: the call sites stay those of `tests/test_llm_call_sites.py`.

Dependency rule: may import only `app.llm.*`.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, TypeVar

from app.llm.client import Completion
from app.llm.types import LLMRequest, TokenUsage

T = TypeVar("T")


class Client(Protocol):
    """What is needed of `LLMClient`."""

    def ledger_model(self, model: str) -> str: ...

    async def complete_json(
        self, request: LLMRequest, parse: Callable[[str], T]
    ) -> Completion[T]: ...


def write_text(path: Path, text: str) -> None:
    """The whole text or nothing: a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


class RememberedReplies:
    """A client that sends no request whose accepted reply it already holds (module docstring).

    `fresh=True` asks again for everything; the new replies replace the stored ones.
    """

    def __init__(self, client: Client, folder: Path, *, fresh: bool = False) -> None:
        self._client = client
        self._folder = folder
        self._fresh = fresh
        self.reused = 0

    def ledger_model(self, model: str) -> str:
        return self._client.ledger_model(model)

    def _path(self, request: LLMRequest) -> Path:
        identity = [
            self.ledger_model(request.model),
            request.prompt_version,
            request.system,
            request.user,
            request.schema,
            request.max_tokens,
            request.effort,
        ]
        data = json.dumps(identity, sort_keys=True, ensure_ascii=False)
        return self._folder / f"{hashlib.sha256(data.encode('utf-8')).hexdigest()}.json"

    async def complete_json(self, request: LLMRequest, parse: Callable[[str], T]) -> Completion[T]:
        path = self._path(request)
        if not self._fresh:
            try:
                value = parse(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):  # not stored, or the checks have changed since
                pass
            else:
                self.reused += 1
                return Completion(value, 0, TokenUsage(0, 0), 0.0, self.ledger_model(request.model))
        accepted: list[str] = []

        def keep(text: str) -> T:
            made = parse(text)
            accepted.append(text)
            return made

        done = await self._client.complete_json(request, keep)
        write_text(path, accepted[-1])
        return done
