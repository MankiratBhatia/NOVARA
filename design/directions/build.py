"""Builds the self-contained previews of the three design directions."""

import base64
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FONTS = ROOT / "frontend/node_modules/@fontsource-variable"
FACES = {
    "SANS": ("Instrument Sans", "instrument-sans/files/instrument-sans-latin-wdth-normal.woff2"),
    "SERIF": ("Newsreader", "newsreader/files/newsreader-latin-opsz-normal.woff2"),
    "ITALIC": ("Newsreader", "newsreader/files/newsreader-latin-opsz-italic.woff2"),
}
TERMS = (
    "language model",
    "token",
    "vector",
    "embedding",
    "context",
    "recurrent network",
    "attention weight",
    "softmax",
    "benchmark",
    "ablation",
)
LESSON = ("relevance score", "attention weight", "attention")
AXES = {
    "SANS": "font-weight:400 700;font-stretch:75% 100%",
    "SERIF": "font-weight:200 800",
    "ITALIC": "font-weight:200 800;font-style:italic",
}


def b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def face(key: str) -> str:
    family, path = FACES[key]
    return (
        f'@font-face{{font-family:"{family}";{AXES[key]};font-display:swap;'
        f'src:url(data:font/woff2;base64,{b64(FONTS / path)}) format("woff2")}}'
    )


def papers(map_file: str) -> str:
    """The map's papers since 2019, newest first (the 2009 one is about electrical transformers)."""
    rows = [
        {"i": p["paper_id"], "t": p["title"], "d": p["published_at"][:10], "g": p["theme_rank"]}
        for p in json.loads(Path(map_file).read_text())["papers"]
        if p["published_at"] >= "2019"
    ]
    rows.sort(key=lambda p: p["d"], reverse=True)
    return json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")


def lessons(topic: str) -> str:
    plan = yaml.safe_load((ROOT / "data/curriculum/journeys" / topic / "plan.yaml").read_text())
    return json.dumps([x["title"] for x in plan["lessons"]], ensure_ascii=False)


def terms(topic: str, wanted: tuple[str, ...]) -> str:
    plan = yaml.safe_load((ROOT / "data/curriculum/journeys" / topic / "plan.yaml").read_text())
    found = {c["label"]: c["meaning"] for c in plan["concepts"]}
    return json.dumps([[w, found[w]] for w in wanted], ensure_ascii=False)


def main(map_file: str, out: str, only: str = "*") -> None:
    target = Path(out)
    target.mkdir(parents=True, exist_ok=True)
    for source in sorted(HERE.glob(f"{only}.src.html")):
        page = source.read_text()
        page = re.sub(r"/\*FONT:(\w+)\*/", lambda m: face(m[1]), page)
        page = page.replace("/*PAPERS*/", papers(map_file))
        page = page.replace("/*LESSONS*/", lessons("transformers"))
        page = page.replace("/*LESSON*/", terms("transformers", LESSON))
        page = page.replace("/*TERMS*/", terms("transformers", TERMS))
        page = re.sub(
            r"art/([\w-]+)\.webp",
            lambda m: f"data:image/webp;base64,{b64(HERE / 'art' / (m[1] + '.webp'))}",
            page,
        )
        page = re.sub(
            r"shots/([\w-]+)\.jpg",
            lambda m: f"data:image/jpeg;base64,{b64(target / 'shots' / (m[1] + '.jpg'))}",
            page,
        )
        name = source.name.replace(".src", "")
        (target / name).write_text(page)
        print(name, len(page) // 1024, "KB")


if __name__ == "__main__":
    main(*sys.argv[1:4])
