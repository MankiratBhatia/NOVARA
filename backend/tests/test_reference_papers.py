"""V2-4b: the library reference papers by id (`app/pipeline/reference_papers.py`), offline."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ingestion.arxiv_client import ArxivClient, RateLimiter
from app.learn.format3.files import MAX_LISTED, ListFileError, ReferencePaper, read_reference_papers
from app.pipeline import reference_papers as stage
from app.pipeline.course3_build import DataReader
from app.pipeline.fulltext import FulltextError
from app.pipeline.reference_papers import (
    ReferenceReport,
    fetch_reference_papers,
    plan_reference_papers,
)
from app.sources import arxiv_html as parser
from app.storage.models import (
    Author,
    Job,
    LLMCall,
    Paper,
    PaperExternal,
    Passage,
    PassageEmbedding,
    Source,
)
from app.storage.repositories import InsertResult, PaperRepository
from tests.sources_helpers import OAI_CC_BY, OAI_DEFAULT, Recorder, latexml_page
from tests.test_sources_pipeline import (
    NOW,
    UA,
    FulltextNet,
    HashBackend,
    atom,
    count,
    embedder,
    seed,
    settings_for,
    snapshot,
)

HNSW, OLD, HELD, GONE = "1603.09320", "1508.07909", "2401.00001", "9999.00001"
TITLES = {HNSW: "Small World Graphs", OLD: "Subword Units"}
CC_BY = "http://creativecommons.org/licenses/by/4.0/"
Respond = Callable[[httpx.Request], httpx.Response]


def entry(arxiv_id: str, *, reviewed: bool = True) -> ReferencePaper:
    return ReferencePaper(arxiv_id=arxiv_id, reason="A reason", reviewed=reviewed)


LIST = [entry(HNSW), entry(OLD)]


def api(request: httpx.Request) -> httpx.Response:
    asked = request.url.params["id_list"].split(",")
    return httpx.Response(200, text=atom([(i, TITLES[i]) for i in asked if i in TITLES]))


def html(request: httpx.Request) -> httpx.Response:
    if OLD in request.url.path:
        return httpx.Response(404, text="no html")
    return httpx.Response(200, text=latexml_page(["First.", "Second."], "In the page"))


def oai(request: httpx.Request) -> httpx.Response:
    old = request.url.params["identifier"].endswith(OLD)
    return httpx.Response(200, text=OAI_DEFAULT if old else OAI_CC_BY)


def refuse(_: httpx.Request) -> httpx.Response:
    return httpx.Response(403)


class Net(FulltextNet):
    """The three arXiv hosts on one limiter, each request recorded."""

    def __init__(self, api: Respond = api, html: Respond = html, oai: Respond = oai) -> None:
        super().__init__(html, oai)
        self.api_rec = Recorder(api, self.clock)
        self.arxiv = ArxivClient(
            user_agent=UA,
            limiter=RateLimiter(3.0, clock=self.clock.time, sleep=self.clock.sleep),
            http_client=self.api_rec.client(),
            sleep=self.clock.sleep,
        )

    @property
    def all_sent(self) -> int:
        return self.sent + len(self.api_rec.requests)


@pytest.fixture
def world(db_session: Session) -> Session:
    seed(db_session)
    return db_session


async def run(
    session: Session,
    engine: Engine,
    tmp_path: Path,
    net: Net,
    papers: list[ReferencePaper] = LIST,
    *,
    store: bool = True,
    **more: Any,
) -> ReferenceReport:
    more.setdefault("embedder", embedder())
    return await fetch_reference_papers(
        session,
        papers,
        store=store,
        settings=settings_for(engine, tmp_path),
        arxiv=net.arxiv,
        html_client=net.html,
        licence_client=net.oai,
        now=NOW,
        **more,
    )


def statuses(report: ReferenceReport) -> dict[str, str]:
    return {x.arxiv_id: x.status for x in report.lines}


# ------------------------------------------------------------------------------ the plan
def test_the_plan_sends_and_writes_nothing(world: Session) -> None:
    before = snapshot(world)
    plan = plan_reference_papers(world, [entry(HNSW), entry(OLD, reviewed=False), entry(HELD)])
    assert [x.stored_title for x in plan.lines] == [None, None, f"Stored title {HELD}"]
    # One metadata query, then HTML and licence each. The stored paper has no full text yet.
    assert plan.requests(store=False) == 7
    assert plan.requests(store=True) == 5
    held = plan_reference_papers(world, [entry(HELD)])  # its record is asked for only to look
    assert (held.requests(store=False), held.requests(store=True)) == (3, 2)
    assert snapshot(world) == before


# --------------------------------------------------------------------------- the dry run
async def test_the_dry_run_shows_every_paper_and_writes_no_row(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    before, net = snapshot(world), Net()
    encoded = HashBackend()
    papers = [entry(HNSW), entry(OLD, reviewed=False)]
    report = await run(
        world, db_engine, tmp_path, net, papers, store=False, embedder=embedder(encoded)
    )

    assert snapshot(world) == before and encoded.encoded == []
    assert count(world, Author) == count(world, LLMCall) == 0 and count(world, Job) == 1
    hnsw, old = report.lines
    assert (hnsw.status, hnsw.title, hnsw.authors) == ("available", TITLES[HNSW], ("A. Writer",))
    assert (hnsw.version, hnsw.licence, hnsw.passages) == (3, CC_BY, 2)
    assert (old.status, old.title, old.reviewed) == ("no_html", TITLES[OLD], False)
    assert old.licence is not None and "arxiv.org/licenses" in old.licence
    assert report.ok and report.model_requests == 0
    assert report.requests == {"arxiv_api": 1, "arxiv_html": 2, "oaipmh": 2}
    assert net.all_sent == plan_reference_papers(world, papers).requests(store=False)


async def test_the_dry_run_shows_arxivs_title_of_a_stored_paper(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    """Contract 8.5: "arXiv's own title and authors", for each id."""
    await run(world, db_engine, tmp_path, Net(), [entry(HNSW)])

    def renamed(request: httpx.Request) -> httpx.Response:
        assert request.url.params["id_list"] == f"{HNSW},{HELD}"
        return httpx.Response(200, text=atom([(HNSW, "Title one now"), (HELD, "Title two now")]))

    before, net = snapshot(world), Net(api=renamed)
    papers = [entry(HNSW), entry(HELD)]
    report = await run(world, db_engine, tmp_path, net, papers, store=False)
    held, stored = report.lines
    assert (held.status, held.title, held.in_database) == ("held", "Title one now", True)
    # The version is the stored one, whatever arXiv's latest is.
    assert (stored.status, stored.title, stored.version) == ("available", "Title two now", 1)
    assert [r.url.path for r in net.html_rec.requests] == [f"/html/{HELD}v1"]
    assert snapshot(world) == before


# ------------------------------------------------------------------------------- the run
async def test_the_run_stores_papers_text_vectors_and_licences(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    before = snapshot(world)
    report = await run(world, db_engine, tmp_path, Net())

    assert statuses(report) == {HNSW: "stored", OLD: "no_html"} and report.ok
    assert all(x.paper_inserted for x in report.lines)
    world.expire_all()
    paper = world.get(Paper, HNSW)
    assert paper is not None and paper.latest_version == 3 and paper.title == TITLES[HNSW]
    assert [a.author.name for a in paper.authors] == ["A. Writer"]
    assert paper.citation_count is None
    (source,) = world.scalars(select(Source)).all()
    assert (source.paper_id, source.version_label, source.licence) == (HNSW, "v3", CC_BY)
    assert count(world, Passage) == count(world, PassageEmbedding) == 2
    # The paper without HTML is stored, abstract-only, with its licence.
    old = world.get(PaperExternal, OLD)
    assert world.get(Paper, OLD) is not None and old is not None
    assert old.arxiv_licence is not None and "arxiv.org/licenses" in old.arxiv_licence
    # Nothing that was there has changed.
    kept = {row[0]: row for row in snapshot(world)["papers"]}
    assert [kept[row[0]] for row in before["papers"]] == before["papers"]
    assert count(world, LLMCall) == 0


async def test_an_entry_the_owner_has_not_reviewed_is_neither_asked_for_nor_stored(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    before, net = snapshot(world), Net()
    report = await run(world, db_engine, tmp_path, net, [entry(HNSW, reviewed=False)])
    assert statuses(report) == {HNSW: "not_reviewed"} and report.ok
    assert net.all_sent == 0 and snapshot(world) == before


async def test_a_mixed_list_asks_only_for_the_reviewed_entries(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    net = Net()
    papers = [entry(OLD, reviewed=False), entry(HNSW)]
    report = await run(world, db_engine, tmp_path, net, papers)
    assert statuses(report) == {OLD: "not_reviewed", HNSW: "stored"}
    assert [r.url.params["id_list"] for r in net.api_rec.requests] == [HNSW]
    assert world.get(Paper, OLD) is None


async def test_a_new_parser_version_fetches_the_text_again(
    world: Session, db_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    await run(world, db_engine, tmp_path, Net(), [entry(HNSW)])
    monkeypatch.setattr(parser, "PARSER_VERSION", "latexml_v2")
    monkeypatch.setattr(stage, "PARSER_VERSION", "latexml_v2")
    net = Net()
    report = await run(world, db_engine, tmp_path, net, [entry(HNSW)])
    assert statuses(report) == {HNSW: "stored"} and net.sent == 2
    assert count(world, Source) == 1


async def test_a_stored_paper_is_never_updated_and_its_own_version_is_fetched(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    net = Net()
    row = world.get(Paper, HELD)
    assert row is not None
    was = (row.title, row.abstract, row.latest_version, row.updated_at)
    report = await run(world, db_engine, tmp_path, net, [entry(HELD)])
    assert statuses(report) == {HELD: "stored"} and not report.lines[0].paper_inserted
    assert net.api_rec.requests == []
    assert [r.url.path for r in net.html_rec.requests] == [f"/html/{HELD}v1"]
    world.expire_all()
    row = world.get(Paper, HELD)
    assert row is not None and (row.title, row.abstract, row.latest_version, row.updated_at) == was


async def test_a_rerun_with_the_full_text_stored_sends_nothing_and_changes_nothing(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    await run(world, db_engine, tmp_path, Net(), [entry(HNSW)])
    before, net = snapshot(world), Net(refuse, refuse, refuse)
    report = await run(world, db_engine, tmp_path, net, [entry(HNSW)])
    assert statuses(report) == {HNSW: "held"} and report.ok
    assert net.all_sent == 0 and snapshot(world) == before


async def test_the_run_after_the_dry_run_repeats_no_request(
    world: Session, db_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With the clients the command makes, whose responses are cached on disk."""
    recorders = {
        "export.arxiv.org/api": Recorder(api),
        "export.arxiv.org/html": Recorder(html),
        "oaipmh.arxiv.org": Recorder(oai),
    }

    def route(request: httpx.Request) -> httpx.Response:
        address = f"{request.url.host}{request.url.path}"
        return next(r for prefix, r in recorders.items() if address.startswith(prefix))(request)

    real = httpx.AsyncClient

    def client(**options: Any) -> httpx.AsyncClient:
        return real(**{**options, "transport": httpx.MockTransport(route)})

    async def no_wait(_: RateLimiter) -> None:
        return None

    monkeypatch.setattr(httpx, "AsyncClient", client)
    monkeypatch.setattr(RateLimiter, "wait", no_wait)
    settings = settings_for(db_engine, tmp_path)
    look = await fetch_reference_papers(world, LIST, store=False, settings=settings)
    assert look.ok and sum(look.requests.values()) == 5
    kept = await fetch_reference_papers(
        world, LIST, store=True, settings=settings, embedder=embedder(), now=NOW
    )
    assert statuses(kept) == {HNSW: "stored", OLD: "no_html"}
    assert sum(kept.requests.values()) == 0
    again = await fetch_reference_papers(
        world, LIST, store=True, settings=settings, embedder=embedder(), now=NOW
    )
    assert statuses(again) == {HNSW: "held", OLD: "no_html"}
    assert sum(again.requests.values()) == 0


# ------------------------------------------------------------------------------ failures
async def test_an_id_arxiv_does_not_know_is_reported_and_stores_nothing(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    report = await run(world, db_engine, tmp_path, Net(), [entry(GONE), entry(HNSW)])
    assert statuses(report) == {GONE: "not_found", HNSW: "stored"}
    assert not report.ok and world.get(Paper, GONE) is None


@pytest.mark.parametrize("status", [403, 429, 500])
async def test_a_failed_lookup_is_not_reported_as_an_unknown_paper(
    world: Session, db_engine: Engine, tmp_path: Path, status: int
) -> None:
    before, net = snapshot(world), Net(api=lambda _: httpx.Response(status))
    report = await run(world, db_engine, tmp_path, net)
    assert statuses(report) == {HNSW: "failed", OLD: "failed"}
    assert not report.ok and report.warnings and net.sent == 0
    assert snapshot(world) == before


async def test_a_refusal_of_the_lookup_stops_the_other_arxiv_hosts(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    net = Net(api=refuse)
    report = await run(world, db_engine, tmp_path, net, [entry(HNSW), entry(HELD)])
    assert statuses(report) == {HNSW: "failed", HELD: "failed"}
    assert net.sent == 0 and report.refused_hosts == ["arxiv"]


async def test_a_429_that_ends_in_a_503_also_stops_the_run(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    """The client reports only its last status, so every failed lookup stops the rest."""
    answers = iter([429])
    net = Net(api=lambda _: httpx.Response(next(answers, 503)))
    report = await run(world, db_engine, tmp_path, net, [entry(HNSW), entry(HELD)])
    assert statuses(report) == {HNSW: "failed", HELD: "failed"} and net.sent == 0


async def test_a_missing_model_stops_the_run_before_any_request_or_row(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    def missing() -> None:
        raise OSError("not cached")

    before, net = snapshot(world), Net()
    with pytest.raises(FulltextError, match="Nothing was asked or stored"):
        await run(
            world, db_engine, tmp_path, net, embedder=embedder(HashBackend(on_encode=missing))
        )
    assert net.all_sent == 0 and snapshot(world) == before


async def test_a_refused_write_is_one_papers_outcome(
    world: Session, db_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = PaperRepository.insert_missing

    def locked(self: PaperRepository, papers: Any) -> InsertResult:
        batch = list(papers)
        if batch[0].id == HNSW:
            raise OperationalError("insert", {}, Exception("database is locked"))
        return real(self, batch)

    monkeypatch.setattr(PaperRepository, "insert_missing", locked)
    report = await run(world, db_engine, tmp_path, Net())
    assert statuses(report) == {HNSW: "failed", OLD: "no_html"} and not report.ok
    assert report.lines[0].detail == "the database refused the write"


async def test_a_paper_another_run_stored_meanwhile_keeps_its_row_and_version(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    def meanwhile(request: httpx.Request) -> httpx.Response:
        with Session(db_engine) as other:
            other.add(Paper(id=HNSW, latest_version=2, title="Theirs", abstract="", title_norm=""))
            other.commit()
        return api(request)

    net = Net(api=meanwhile)
    report = await run(world, db_engine, tmp_path, net, [entry(HNSW)])
    assert statuses(report) == {HNSW: "stored"} and not report.lines[0].paper_inserted
    assert [r.url.path for r in net.html_rec.requests] == [f"/html/{HNSW}v2"]
    world.expire_all()
    paper = world.get(Paper, HNSW)
    assert paper is not None and paper.title == "Theirs"


async def test_an_insert_that_fails_is_reported(
    world: Session, db_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = InsertResult((), (), (HNSW,))
    monkeypatch.setattr(PaperRepository, "insert_missing", lambda self, papers: result)
    net = Net()
    report = await run(world, db_engine, tmp_path, net, [entry(HNSW)])
    assert statuses(report) == {HNSW: "failed"} and net.sent == 0


async def test_a_stored_paper_without_a_version_is_not_fetched(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    row = world.get(Paper, HELD)
    assert row is not None
    row.latest_version = None
    world.commit()
    net = Net()
    report = await run(world, db_engine, tmp_path, net, [entry(HELD)])
    assert statuses(report) == {HELD: "no_version"} and not report.ok and net.all_sent == 0


async def test_a_refused_page_stops_the_run_and_the_next_run_carries_on(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    net = Net(html=refuse)
    report = await run(world, db_engine, tmp_path, net)
    assert statuses(report) == {HNSW: "refused", OLD: "refused"} and not report.ok
    assert net.sent == 1 and count(world, Source) == 0
    assert world.get(Paper, HNSW) is not None  # stored on its own, before its text
    again = Net()
    report = await run(world, db_engine, tmp_path, again)
    assert statuses(report) == {HNSW: "stored", OLD: "no_html"} and report.ok
    assert again.api_rec.requests == []


async def test_a_refused_licence_of_an_abstract_only_paper_is_retried(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    report = await run(world, db_engine, tmp_path, Net(oai=refuse), [entry(OLD)])
    assert statuses(report) == {OLD: "refused"} and not report.ok
    assert world.get(PaperExternal, OLD) is None
    report = await run(world, db_engine, tmp_path, Net(), [entry(OLD)])
    assert statuses(report) == {OLD: "no_html"} and report.ok


async def test_no_transaction_is_open_while_asking_arxiv_or_embedding(
    world: Session, db_engine: Engine, tmp_path: Path
) -> None:
    open_during: list[bool] = []

    def watched(respond: Respond) -> Respond:
        def inner(request: httpx.Request) -> httpx.Response:
            open_during.append(world.in_transaction())
            return respond(request)

        return inner

    backend = HashBackend(on_encode=lambda: open_during.append(world.in_transaction()))
    net = Net(watched(api), watched(html), watched(oai))
    await run(world, db_engine, tmp_path, net, embedder=embedder(backend))
    assert open_during == [False] * 7  # the model check, then api, 2 pages, 2 licences, vectors


async def test_a_grown_request_ledger_fails_the_run(
    world: Session, db_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counts = iter([3, 4])
    monkeypatch.setattr(stage.LLMCallRepository, "count", lambda self: next(counts))
    report = await run(world, db_engine, tmp_path, Net())
    assert report.model_requests == 1 and not report.ok


# ------------------------------------------------------------------- the list and command
def test_the_committed_list_loads() -> None:
    """`reviewed` is the owner's to change, so it is not pinned."""
    papers = read_reference_papers(DataReader(get_settings().data_dir))
    assert 9 <= len(papers) <= MAX_LISTED and HNSW in {p.arxiv_id for p in papers}


def test_a_missing_list_is_empty_and_a_bad_one_is_refused(tmp_path: Path) -> None:
    assert read_reference_papers(DataReader(tmp_path)) == ()
    folder = tmp_path / "curriculum"
    folder.mkdir()
    line = '  - {arxiv_id: "1603.09320", reason: "x", reviewed: true}\n'
    (folder / "reference_papers.yaml").write_text(f"papers:\n{line}{line}", "utf-8")
    with pytest.raises(ListFileError, match="listed twice"):
        read_reference_papers(DataReader(tmp_path))


@pytest.fixture
def command(
    world: Session, db_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Any:
    """The command on the test database and a list of its own."""
    from scripts import reference_papers as script

    folder = tmp_path / "data" / "curriculum"
    folder.mkdir(parents=True)
    (folder / "reference_papers.yaml").write_text(
        f'papers:\n  - {{arxiv_id: "{HNSW}", reason: "Names it", reviewed: true}}\n', "utf-8"
    )
    monkeypatch.setattr(script, "get_settings", lambda: settings_for(db_engine, tmp_path))
    monkeypatch.setattr(script, "make_engine", lambda: db_engine)
    return script


async def test_the_command_alone_prints_the_plan(
    command: Any, world: Session, capsys: pytest.CaptureFixture[str], monkeypatch: Any
) -> None:
    async def never(*_: Any, **__: Any) -> None:
        raise AssertionError("the plan must not fetch")

    monkeypatch.setattr(command, "fetch_reference_papers", never)
    before = snapshot(world)
    assert await command.main(look=False, yes=False) == 0
    shown = capsys.readouterr().out
    assert HNSW in shown and "at most 3 arXiv requests" in shown
    assert "model requests 0, spend INR 0" in shown and "nothing was sent or written" in shown
    assert snapshot(world) == before


@pytest.mark.parametrize("yes", [False, True])
async def test_the_command_passes_its_mode_on_and_reports_failure(
    command: Any, capsys: pytest.CaptureFixture[str], monkeypatch: Any, yes: bool
) -> None:
    seen: list[bool] = []

    async def fetch(_: Any, papers: Any, *, store: bool) -> ReferenceReport:
        seen.append(store)
        line = stage.ReferenceLine(HNSW, True, "refused", title="A\x1b[2J title\n next")
        return ReferenceReport(store=store, lines=[line])

    monkeypatch.setattr(command, "fetch_reference_papers", fetch)
    assert await command.main(look=not yes, yes=yes) == 1
    shown = capsys.readouterr().out
    assert seen == [yes] and "INCOMPLETE" in shown
    assert ("dry run, no database row written" in shown) is not yes
    assert "\x1b" not in shown and "A [2J title next" in shown


async def test_the_command_never_creates_a_database(
    command: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: Any
) -> None:
    missing = tmp_path / "none.db"
    monkeypatch.setattr(command, "make_engine", lambda: create_engine(f"sqlite:///{missing}"))
    assert await command.main(look=False, yes=False) == 1
    assert "no database at" in capsys.readouterr().err and not missing.exists()
