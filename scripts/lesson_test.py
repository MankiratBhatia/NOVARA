"""The lesson test (February release, step N2): can a model write lessons good enough to publish?

    HF_HUB_OFFLINE=1 python -m scripts.lesson_test              the plan; sends nothing
    HF_HUB_OFFLINE=1 python -m scripts.lesson_test --rehearse   canned replies, free
    HF_HUB_OFFLINE=1 python -m scripts.lesson_test --yes        SPENDS MONEY

Two models each write the same three guide lessons (`app.learn.guide`): one on RAG and two on
transformers. Each model works on its own copy of `data/app.db`, which is only read. Every paid
request passes the release's spending cap, step N2 (`app.llm.spend_cap`), and every accepted
draft is kept, so running the test again asks only for what is missing.

It writes to `data/release/lesson-test/` (`rehearsal/` below it for `--rehearse`):

- `lessons.html`: the lessons to read, as "version A" and "version B", without the writers' names;
- `sheet.md`: the reading sheet;
- `key.json`: which model wrote which version. Do not open it before the sheet is filled in.

`--yes` needs the owner's approval, ANTHROPIC_API_KEY and USD_TO_INR.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy.orm import Session  # noqa: E402

from app.config import REPO_ROOT, Settings  # noqa: E402
from app.learn.blocks import LessonDocument  # noqa: E402
from app.learn.guide import Guide  # noqa: E402
from app.llm.pricing import FIXTURE_PREFIX  # noqa: E402
from app.llm.providers import Provider, make_provider  # noqa: E402
from app.llm.spend_cap import STEP_CAPS_USD, CappedProvider, SpendCap  # noqa: E402
from app.llm.types import LLMError, LLMRequest, ProviderReply, TokenUsage  # noqa: E402
from app.ml.embedder import get_embedder  # noqa: E402
from app.pipeline.course_build import CourseBuildReport, build_course  # noqa: E402
from app.pipeline.draft_store import FileDraftStore  # noqa: E402
from app.storage.db import make_engine  # noqa: E402
from app.storage.models import utcnow  # noqa: E402

STEP = "N2"
MODELS = ("claude-haiku-5-5", "claude-sonnet-5-6")
CHECKER = "claude-haiku-5-5"
TOPICS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("rag", ("guide-3-how-it-works",)),
    ("transformers", ("guide-1-what-it-is", "guide-3-how-it-works")),
)
MAX_TOKENS = 12_000
INPUTS = ("curriculum/concepts.yaml", "reference_sources.yaml")


def main_folder() -> Path:
    """The main checkout, where `data/app.db`, `.env` and the one spending file live, also when
    this runs from a git worktree (two spending files would allow the cap twice)."""
    common = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return Path(common).parent


# ------------------------------------------------------------------- canned replies (free)
_RESEARCH = re.compile(r"^((?:p\d+)|(?:a:[^ ]+)) \| [^|]+ \| (.+)$", re.MULTILINE)
_ITEM = re.compile(r"^(SENTENCE|CLAIM) (\d+):", re.MULTILINE)


def _block(kind: str, label: str, **fields: Any) -> dict[str, Any]:
    empty: dict[str, Any] = dict.fromkeys(
        ("diagram_type", "question", "answer", "check_kind", "belief", "correction", "source")
        + ("quote", "short_name", "paper_id", "rule", "query")
    )
    lists = ("sentences", "header", "rows", "nodes", "edges", "lines", "fields")
    return {
        **empty,
        **{k: [] for k in lists},
        "kind": kind,
        "layer": "core",
        "label": label,
    } | fields


class CannedProvider:
    """Answers the writer and the checker from the request alone. It teaches nothing: it proves
    that a reply becomes a stored, readable lesson. Its identity is `fixture/<model>` (cost 0)."""

    name = "canned"

    def __init__(self) -> None:
        self.sent: list[LLMRequest] = []

    def ledger_model(self, model: str) -> str:
        return f"{FIXTURE_PREFIX}{model}"

    async def send(self, request: LLMRequest) -> ProviderReply:
        self.sent.append(request)
        if request.purpose == "check":
            items = _ITEM.findall(request.user)
            reply: dict[str, Any] = {
                "sentences": [
                    {
                        "sentence": n,
                        "verdict": "no_relevant_passage",
                        "passage_id": None,
                        "reference_quote": None,
                    }
                    for n in range(1, sum(k == "SENTENCE" for k, _ in items) + 1)
                ],
                "claims": [
                    {"claim": n, "states_it": True}
                    for n in range(1, sum(k == "CLAIM" for k, _ in items) + 1)
                ],
            }
        else:
            blocks = [
                _block("prose", "teaching", sentences=["This is a rehearsal sentence."]),
                _block("steps", "teaching", sentences=["First read this.", "Then read that."]),
            ]
            found = _RESEARCH.search(request.user)
            if found:
                quote = re.split(r"(?<=[.!?])\s", found.group(2))[0][:450]
                blocks.append(
                    _block(
                        "research",
                        "research",
                        sentences=[quote],
                        source=found.group(1),
                        quote=quote,
                    )
                )
            reply = {"title": "Rehearsal lesson", "blocks": blocks}
        return ProviderReply(json.dumps(reply), "end_turn", TokenUsage(0, 0))


# --------------------------------------------------------------------------------- builds
@dataclass
class Written:
    model: str
    key: str
    lesson: LessonDocument
    dropped: Counter[str]


def copy_database(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    read = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)
    write = sqlite3.connect(target)
    try:
        read.backup(write)
    finally:
        write.close()
        read.close()


def settings_for(folder: Path, model: str, main: Path, *, rehearsal: bool) -> Settings:
    data = folder / "work" / model
    for name in INPUTS:
        (data / name).parent.mkdir(parents=True, exist_ok=True)
        (data / name).write_bytes((REPO_ROOT / "data" / name).read_bytes())
    values: dict[str, Any] = {
        "database_url": f"sqlite:///{data / 'app.db'}",
        "data_dir": data,
        "course_writer_model": model,
        "course_checker_model": CHECKER,
        "course_max_tokens": MAX_TOKENS,
        "course_effort": "medium",
        "use_llm_fixtures": False,
        "max_cost_inr_per_job": 1000.0,  # the release's cap, per request, is the limit here
    }
    if rehearsal:
        values |= {"usd_to_inr": 90.0, "anthropic_api_key": ""}
    env = None if rehearsal else main / ".env"
    return Settings(_env_file=env, **values)  # type: ignore[call-arg]


def run_model(
    model: str, folder: Path, main: Path, provider: Provider | None, cap: SpendCap
) -> tuple[list[Written], list[str]]:
    settings = settings_for(folder, model, main, rehearsal=provider is not None)

    def client(_: Settings) -> Provider:
        """A new real provider for each build: its connections belong to that build's event loop,
        and reusing them fails the next build's first request (which then counts in full)."""
        return provider or CappedProvider(make_provider(settings), cap, STEP)

    database = settings.data_dir / "app.db"
    if not database.exists():
        copy_database(main / "data" / "app.db", database)
    engine = make_engine(settings.database_url)
    written: list[Written] = []
    events: list[str] = []
    try:
        for topic, lessons in TOPICS:
            with Session(engine) as session:
                report: CourseBuildReport = build_course(
                    topic,
                    session,
                    settings=settings,
                    client_factory=client,
                    embedder=get_embedder(),
                    now=utcnow(),
                    guide=Guide(lessons),
                    draft_store=FileDraftStore(folder / "drafts"),
                )
            events.extend(report.events)
            for key, lesson in report.lessons.items():
                dropped = Counter(
                    e.rule
                    for e in report.verification_log
                    if e.lesson_key == key and e.outcome == "dropped"
                )
                written.append(Written(model, key, lesson, dropped))
    finally:
        engine.dispose()
    return written, events


# ------------------------------------------------------------------------------- reading
def _items(texts: list[str | None], tag: str) -> str:
    return "".join(f"<{tag}>{html.escape(t)}</{tag}>" for t in texts if t)


def render_block(block: Any) -> str:
    kind = block.kind
    # These kinds repeat their own fields in `sentences` (a check would show its answer).
    repeats = kind in ("comparison", "diagram", "check", "misconception")
    text = "" if repeats else _items(block.sentences, "p")
    if kind == "steps":
        text = f"<ol>{_items(block.sentences, 'li')}</ol>"
    elif kind == "comparison":
        head = _items([c or "-" for c in block.header], "th")
        rows = "".join(f"<tr>{_items([c or '-' for c in r], 'td')}</tr>" for r in block.rows)
        text += f"<table><tr>{head}</tr>{rows}</table>"
    elif kind == "diagram":
        names = {n.id: n.text or "?" for n in block.nodes}
        text += f"<p>Diagram: {html.escape(', '.join(names.values()))}</p><ul>"
        text += _items(
            [
                f"{names.get(e.source, '?')} → {names.get(e.to, '?')}"
                + (f" ({e.text})" if e.text else "")
                for e in block.edges
            ],
            "li",
        )
        text += "</ul>"
    elif kind == "check":
        text += _items([block.question], "p")
        text += f"<details><summary>Answer</summary>{_items([block.answer], 'p')}</details>"
    elif kind == "misconception":
        text += _items([f"Wrong idea: {block.belief}", f"In fact: {block.correction}"], "p")
    elif kind == "code":
        text += f"<pre>{html.escape(chr(10).join(block.lines))}</pre>"
    elif kind == "research":
        text += f"<blockquote>{html.escape(block.quote)}</blockquote>"
        text += f"<p class=s>arXiv {html.escape(block.paper_id)}</p>"
    elif kind == "computed":
        text += _items([f"Ranking for: {block.query}", ", ".join(block.paper_ids)], "p")
    return (
        f"<section><p class=s>{html.escape(f'{block.label} · {block.layer}')}</p>{text}</section>"
    )


STYLE = (
    "body{font:17px/1.6 Georgia,serif;max-width:44rem;margin:2rem auto;padding:0 1rem;color:#222;"
    "background:#fff}.s{font:12px sans-serif;color:#666}blockquote{border-left:3px solid #999;"
    "margin:0;padding-left:1rem}table{border-collapse:collapse}td,th{border:1px solid #bbb;"
    "padding:.3rem .6rem;text-align:left}pre{background:#f4f4f4;padding:.6rem;overflow:auto}"
    "article{border-top:4px solid #222;margin-top:3rem}"
)

RULE = (
    "A lesson passes if it has no central error (nothing important is wrong) and you could "
    "explain its main point afterwards."
)


def write_reading(folder: Path, written: list[Written], *, rehearsal: bool) -> None:
    """The versions of each lesson under blind labels, the sheet, and the key."""
    note = "REHEARSAL: canned text, not real lessons. " if rehearsal else ""
    pages = [f"<h1>Lesson test</h1><p>{note}{RULE}</p>"]
    sheet = ["# Lesson test: reading sheet", "", f"{note}{RULE}", ""]
    key: dict[str, dict[str, Any]] = {}
    for lesson_key in dict.fromkeys(w.key for w in written):
        versions = [w for w in written if w.key == lesson_key]
        # The order depends on the text, so it cannot be guessed from the model's name.
        versions.sort(
            key=lambda w: hashlib.sha256(
                w.lesson.model_dump_json(exclude={"writer"}).encode("utf-8")
            ).hexdigest()
        )
        for label, item in zip("AB", versions, strict=False):
            name = f"{lesson_key} · version {label}"
            key[name] = {
                "model": item.model,
                "written": item.lesson.written,
                "dropped": dict(item.dropped),
            }
            if not item.lesson.written:
                continue  # nothing to read; the key says so
            body = "".join(render_block(b) for b in item.lesson.blocks)
            pages.append(
                f"<article><p class=s>{html.escape(name)}</p>"
                f"<h2>{html.escape(item.lesson.title)}</h2>{body}</article>"
            )
            sheet += [
                f"## {name}",
                "",
                "- Anything important that is wrong? (no / yes, what):",
                "- Could you explain its main point to a friend? (yes / no):",
                "- Clear for a beginner? (1 to 4):",
                "- Passes? (yes / no):",
                "",
            ]
    document = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Lesson test</title>'
        f"<style>{STYLE}</style>{''.join(pages)}</html>"
    )
    (folder / "lessons.html").write_text(document, encoding="utf-8")
    sheet_path = folder / "sheet.md"
    if rehearsal or not sheet_path.exists():  # never over the owner's answers
        sheet_path.write_text("\n".join(sheet), encoding="utf-8")
    (folder / "key.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")


# ------------------------------------------------------------------------------- commands
def show_plan(cap: SpendCap, main: Path) -> None:
    env = Settings(_env_file=main / ".env")  # type: ignore[call-arg]
    print(f"lesson test (step {STEP}): {len(MODELS)} models x 3 lessons, checker {CHECKER}")
    for topic, lessons in TOPICS:
        print(f"  {topic}: {', '.join(lessons)}")
    print(f"models: {', '.join(MODELS)}; at most {MAX_TOKENS} output tokens a request")
    print(f"cap ${STEP_CAPS_USD[STEP]:.2f}; counted so far ${cap.spent(STEP):.4f}")
    print(f"spending file: {cap_path(main)}")
    ready = bool(env.anthropic_api_key.get_secret_value()) and env.usd_to_inr is not None
    print(f"API key and USD_TO_INR: {'set' if ready else 'MISSING'}")


def cap_path(main: Path) -> Path:
    return main / "data" / "release" / "spend.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The lesson test (February release, step N2)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rehearse", action="store_true", help="canned replies, free")
    mode.add_argument("--yes", action="store_true", help="send real requests: SPENDS MONEY")
    args = parser.parse_args(argv)
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        print("refused: set HF_HUB_OFFLINE=1 (the embedding model is never downloaded)")
        return 2
    main_dir = main_folder()
    cap = SpendCap(cap_path(main_dir))
    if not (args.rehearse or args.yes):
        show_plan(cap, main_dir)
        print("nothing was sent; --rehearse is free, --yes spends money")
        return 0
    folder = main_dir / "data" / "release" / "lesson-test"
    folder = folder / "rehearsal" if args.rehearse else folder
    before = cap.spent()
    written: list[Written] = []
    try:
        for model in MODELS:
            canned = CannedProvider() if args.rehearse else None
            lessons, events = run_model(model, folder, main_dir, canned, cap)
            written += lessons
            print(f"{model}: {sum(w.lesson.written for w in lessons)} of {len(lessons)} written")
            for event in events:
                print(f"  {event}")
            if canned is not None:
                sizes = [r.size_bytes() for r in canned.sent if r.purpose == "lesson"]
                print(f"  writer requests: {len(sizes)}, largest {max(sizes, default=0)} bytes")
    except LLMError as exc:
        print(f"stopped: {exc}", file=sys.stderr)
        return 1
    write_reading(folder, written, rehearsal=args.rehearse)
    print(f"counted against the release cap by this run: ${cap.spent() - before:.4f}")
    print(f"read {folder / 'lessons.html'} and fill in {folder / 'sheet.md'}")
    print("do not open key.json before the sheet is filled in")
    return 0


if __name__ == "__main__":
    sys.exit(main())
