"""Accepted replies kept on disk, so no request of a journey is paid for twice (N3).

`RememberedReplies` stands in front of a client. The key is the whole request and the ledger
identity (a fixture reply therefore never stands in for a real model's); the value is the reply's
text, stored once it was accepted, and parsed and checked again each time it is used. A file that
is missing, unreadable or no longer passes the checks is a miss.

Two replies that were paid for and not accepted as they came are remembered too, or a build that
is continued would pay for the same lesson again:

- a repaired reply answers the request it repaired as well. The two belong together when they share
  a `fixture_key` and the repair's purpose is the first one's with `_repair` after it;
- a reply cut off at the length limit is told as cut off again, so its lesson is split as before.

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
from app.llm.types import LLMRequest, TokenUsage, UnusableReply

T = TypeVar("T")
REPAIR = "_repair"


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
        self._to_repair: dict[tuple[str, str], Path] = {}  # purpose and fixture key -> its file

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

    @staticmethod
    def _cut(path: Path) -> Path:
        return path.with_suffix(".cut")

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
            if self._cut(path).is_file():
                self.reused += 1
                detail = "the stored reply was cut off at the length limit"
                raise UnusableReply("truncated", "", detail, usage=TokenUsage(0, 0), cost_usd=0.0)
        accepted: list[str] = []

        def keep(text: str) -> T:
            made = parse(text)
            accepted.append(text)
            return made

        named = request.fixture_key or ""
        try:
            done = await self._client.complete_json(request, keep)
        except UnusableReply as bad:
            if bad.status == "truncated":
                write_text(self._cut(path), "")
            elif bad.status == "invalid_output" and named:
                self._to_repair[request.purpose, named] = path
            raise
        write_text(path, accepted[-1])
        repaired = self._to_repair.pop((request.purpose.removesuffix(REPAIR), named), None)
        if repaired is not None and request.purpose.endswith(REPAIR):
            write_text(repaired, accepted[-1])
        return done
