"""One real build with a real key through the website's own-key route (step N6): SPENDS MONEY.

    python -m scripts.own_key_live "<topic>"          the plan; sends nothing, writes nothing
    python -m scripts.own_key_live "<topic>" --yes    the build, on Haiku

`--yes` needs the owner's approval. The website code runs in this process over a COPY of the
database in `data/release/own-key/live-<slug>/`; `data/app.db` is only read. The website's own key
is blank: the owner's key arrives in the form, as a visitor's would. The build's maximum is what
step N6 of the release's spending cap (`app.llm.spend_cap`) has left, and every request is counted
there too. Run it again after a stop: it goes on in the same folder.

It shows that the route works with the real provider. It says nothing about how good lessons are.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from pydantic import SecretStr  # noqa: E402

from app.config import Settings  # noqa: E402
from app.core.topic import expand_topic  # noqa: E402
from app.llm.providers.anthropic import AnthropicProvider  # noqa: E402
from app.llm.spend_cap import CappedProvider, SpendCap  # noqa: E402
from app.main import create_app  # noqa: E402
from app.worker.course_builds import ACTIVE, CourseBuilds  # noqa: E402
from scripts.lesson_test import cap_path, copy_database, main_folder  # noqa: E402

STEP = "N6"
MODEL = "claude-haiku-5-5"
MOST_USD = 0.25  # what the owner approved for each run after the second ($0.40 and $0.30)
BASE = "/api/course-builds"
WRONG_KEY = "sk-ant-example-not-a-real-key"


class Counted(CappedProvider):
    """The real provider, counted in the release's register as well."""

    def __init__(self, key: str, timeout_seconds: float, cap: SpendCap) -> None:
        self._real = AnthropicProvider(api_key=key, timeout_seconds=timeout_seconds)
        super().__init__(self._real, cap, STEP)

    async def check(self, model: str) -> None:
        await self._real.check(model)

    async def aclose(self) -> None:
        await self._real.aclose()


def site_settings(main: Path, folder: Path) -> Settings:
    return Settings(
        _env_file=main / ".env",  # type: ignore[call-arg]
        anthropic_api_key=SecretStr(""),
        arxiv_contact_email="",  # a test run names nobody
        openalex_contact="",
        database_url=f"sqlite:///{folder / 'app.db'}",
        data_dir=folder / "data",
        journeys_dir=folder / "data" / "journeys",
        cache_dir=folder / "cache",
        use_llm_fixtures=False,
        own_key_builds=True,
    )


def follow(site: TestClient, url: str) -> dict[str, Any]:
    """The build's last status; every change is printed with the time since the start."""
    started, before = time.monotonic(), ""
    while True:
        status: dict[str, Any] = site.get(url).json()
        lessons = " ".join(f"{n}:{x['state']}" for n, x in enumerate(status["lessons"], 1))
        now = f"{status['state']} {status['step'] or ''} {lessons}"
        if now != before:
            minutes, seconds = divmod(int(time.monotonic() - started), 60)
            print(f"[{minutes:02d}:{seconds:02d}] ${status['spent_usd']:.4f} {now}", flush=True)
            before = now
        if status["state"] not in ACTIVE:
            return status
        time.sleep(1)


def build(topic: str, main: Path, folder: Path, key: str, cap: SpendCap, most: float) -> int:
    if not folder.is_dir():
        (folder / "data" / "curriculum").mkdir(parents=True)
        basics = Path("data") / "curriculum" / "basics.yaml"
        shutil.copy(ROOT / basics, folder / basics)
        copy_database(main / "data" / "app.db", folder / "app.db")
    settings = site_settings(main, folder)
    before = cap.spent(STEP)
    app = create_app(settings)
    app.state.course_builds = CourseBuilds(
        settings, app.state.sessions, make_provider=lambda k, seconds: Counted(k, seconds, cap)
    )
    order = {"topic": topic, "model": MODEL, "max_usd": most, "public_ok": True}
    order["start_over"] = False
    with TestClient(app, base_url="http://localhost") as site:
        print("a made-up key:")
        wrong = site.post(BASE, json={**order, "api_key": WRONG_KEY})
        if wrong.status_code != 202:
            print(f"refused: HTTP {wrong.status_code} {wrong.json().get('detail')}")
            return 1
        refused = follow(site, wrong.json()["status_url"])
        print(f"  {refused['state']}: {(refused['error'] or {}).get('code')}")
        print("the real key:")
        asked = site.post(BASE, json={**order, "api_key": key})
        if asked.status_code != 202:
            print(f"refused: HTTP {asked.status_code} {asked.json().get('code')}")
            return 1
        status = follow(site, asked.json()["status_url"])
        listed = [x["slug"] for x in site.get("/api/journeys").json()]
        print(f"the copy's website lists: {listed}")
    name = f"result-{datetime.now():%Y%m%d-%H%M%S}.json"
    (folder / name).write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
    holding = [p for p in folder.rglob("*") if p.is_file() and key.encode() in p.read_bytes()]
    print(f"files that hold the key: {len(holding)}")
    print(f"error: {status['error']}")
    print(f"counted by the build ${status['spent_usd']:.4f}, ", end="")
    print(f"by the register ${cap.spent(STEP) - before:.4f}; {folder / name}")
    return 0 if status["state"] == "complete" and not holding else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One real build with a real key (step N6)")
    parser.add_argument("topic")
    parser.add_argument("--yes", action="store_true", help="real requests: SPENDS MONEY")
    args = parser.parse_args(argv)
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        print("refused: set HF_HUB_OFFLINE=1 (the embedding model is never downloaded)")
        return 2
    main_dir = main_folder()
    slug = expand_topic(args.topic).slug
    folder = main_dir / "data" / "release" / "own-key" / f"live-{slug}"
    cap = SpendCap(cap_path(main_dir))
    # Whole cents, as a visitor enters them; the register still stops at the step's own cap.
    most = round(min(MOST_USD, cap.left(STEP)), 2)
    owner = Settings(_env_file=main_dir / ".env")  # type: ignore[call-arg]
    key = owner.anthropic_api_key.get_secret_value()
    print(f"{args.topic!r} ({slug}) on {MODEL}, at most ${most:.4f}, in {folder}")
    print(f"key: {'set' if key else 'MISSING'}; folder: {'goes on' if folder.is_dir() else 'new'}")
    if not args.yes:
        print("nothing was sent or written; --yes spends money")
        return 0
    return build(args.topic, main_dir, folder, key, cap, most) if key else 2


if __name__ == "__main__":
    sys.exit(main())
