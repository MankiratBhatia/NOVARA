"""Written lesson drafts kept on disk, so no lesson is paid for twice (February release, N1).

A draft is stored the moment the writer's reply is accepted, before the checker or the course's
transaction runs: a build that fails later, or a second build with the same brief, reuses it with
no request. The key (`app.learn.writer.draft_key`) covers everything that decides the reply: the
writer's ledger identity, the prompt's sha256, the effort, `max_tokens` and the brief. Fixture
replies therefore never stand in for a real model's.

A file that cannot be read, or that holds another lesson, is a miss. Only accepted drafts are
stored: an unusable reply is asked for again.

`app.llm.remembered` does the same for every request of a journey.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import ValidationError

from app.learn.blocks import DraftLesson
from app.llm.remembered import write_text

_KEY = re.compile(r"^[0-9a-f]{64}$")


class FileDraftStore:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def _path(self, key: str) -> Path:
        if not _KEY.match(key):
            raise ValueError("a draft key is a sha256")
        return self._folder / f"{key}.json"

    def get(self, key: str) -> DraftLesson | None:
        try:
            return DraftLesson.model_validate_json(self._path(key).read_bytes())
        except (OSError, ValidationError):
            return None

    def put(self, key: str, draft: DraftLesson) -> None:
        write_text(self._path(key), draft.model_dump_json(by_alias=True))
