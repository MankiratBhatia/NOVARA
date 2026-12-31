"""Builds the self-contained landing page prototype from the stored lessons and one map file."""

import base64
import html
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FONTS = ROOT / "frontend/node_modules/@fontsource-variable"


def face(family: str, path: str, axes: str) -> str:
    data = base64.b64encode((FONTS / path).read_bytes()).decode()
    return (
        f'@font-face{{font-family:"{family}";{axes};font-display:swap;'
        f'src:url(data:font/woff2;base64,{data}) format("woff2")}}'
    )


def course(topic: str, name: str) -> str:
    folder = ROOT / "data/curriculum/journeys" / topic
    plan = yaml.safe_load((folder / "plan.yaml").read_text())
    items = "".join(f"<li>{html.escape(x['title'], quote=False)}</li>" for x in plan["lessons"])
    return (
        f'<details class="course"{" open" if topic == "transformers" else ""}><summary>'
        f'<span class="name display">{name}</span><span class="c">10 lessons</span>'
        f'</summary><ol>{items}</ol><p class="go">'
        f'<a class="btn" href="../reading/{topic}-journey.html">Start {name}</a></p></details>'
    )


def main(map_file: str, out: str) -> None:
    papers = [
        {"i": p["paper_id"], "t": p["title"], "d": p["published_at"][:10], "g": p["theme_rank"]}
        for p in json.loads(Path(map_file).read_text())["papers"]
    ]
    fonts = face(
        "Instrument Sans",
        "instrument-sans/files/instrument-sans-latin-wdth-normal.woff2",
        "font-weight:400 700;font-stretch:75% 100%",
    ) + face(
        "Newsreader",
        "newsreader/files/newsreader-latin-opsz-normal.woff2",
        "font-weight:200 800",
    )
    page = (HERE / "landing.src.html").read_text()
    data = json.dumps(papers, ensure_ascii=False).replace("<", "\\u003c")
    courses = course("transformers", "Transformers") + course(
        "rag", "Retrieval-augmented generation"
    )
    for mark, text in (
        ("/*FONTS*/", fonts),
        ("/*PAPERS*/", data),
        ("<!--COURSES-->", courses),
    ):
        page = page.replace(mark, text)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(page)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
