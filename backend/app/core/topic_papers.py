"""Papers a person has ruled in or out of a topic's map: `data/topic_papers.yaml`.

Deterministic and network-free. Most topics have no entry, and then nothing changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from app.config import REPO_ROOT

DEFAULT_TOPIC_PAPERS_PATH: Path = REPO_ROOT / "data" / "topic_papers.yaml"


@dataclass(frozen=True)
class TopicPapers:
    include: tuple[str, ...] = ()
    exclude: frozenset[str] = frozenset()


@lru_cache(maxsize=4)
def _load(path: Path) -> dict[str, TopicPapers]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out: dict[str, TopicPapers] = {}
    for slug, entry in raw.items():
        if unknown := set(entry) - {"include", "exclude"}:
            raise ValueError(f"{path.name}: {slug}: unknown keys {sorted(unknown)}")
        include = tuple(dict.fromkeys(entry.get("include") or ()))
        exclude = frozenset(entry.get("exclude") or ())
        # An unquoted id is read as a number (1706.10 becomes 1706.1), so only strings pass.
        if bad := [i for i in (*include, *exclude) if not isinstance(i, str)]:
            raise ValueError(f"{path.name}: {slug}: put quotes around the ids {bad}")
        if both := exclude.intersection(include):
            raise ValueError(f"{path.name}: {slug}: both included and excluded: {sorted(both)}")
        out[str(slug)] = TopicPapers(include, exclude)
    return out


def topic_papers(slug: str, path: Path | None = None) -> TopicPapers:
    """The entry of one topic, by its slug; empty when it has none."""
    return _load(path or DEFAULT_TOPIC_PAPERS_PATH).get(slug, TopicPapers())
