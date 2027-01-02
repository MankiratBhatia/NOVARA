import { ArrowRight, ArrowUpRight } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { arxivUrl } from "../../workspace/workspaceUrl";
import {
  displayTitle,
  PAPER_GROUPS,
  PAPERS,
  SPAN,
  type PaperFact,
  type PaperGroup,
} from "../data/papers";
import { PROBLEMS } from "../data/problems";
import { ATLAS, mapHref } from "../links";
import { Reveal } from "./Reveal";

const FIRST = "2011.04006";

/** Where each theme's papers lie on the desk, by group number: the middle of the fan. */
const PLACE: Readonly<Record<number, readonly [number, number]>> = {
  1: [158, 108],
  2: [470, 84],
  7: [684, 148],
  8: [66, 316],
  5: [676, 352],
  3: [176, 506],
  4: [470, 528],
  6: [676, 544],
};
const HUB = [366, 306] as const;
const STEP = 25;

const COLOUR: Readonly<Record<number, string>> = {
  1: "orange",
  2: "violet",
  3: "sage",
  4: "orange",
  5: "sage",
  6: "violet",
  7: "orange",
  8: "violet",
};

const date = new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });
const groupOf = (k: number) => PAPER_GROUPS.find((g) => g.k === k);

/** One theme: its papers fanned out like a hand of cards, oldest on the left. */
function Fan({
  group,
  at,
  paper,
  onPick,
}: {
  group: PaperGroup;
  at: readonly [number, number];
  paper: PaperFact;
  onPick: (paper: PaperFact) => void;
}) {
  const [cx, cy] = at;
  const on = group.k === paper.group;
  return (
    <g className={`fan fan-${COLOUR[group.k] ?? "orange"}`} data-on={on || undefined}>
      {group.papers.map((p, i) => {
        const t = i - (group.papers.length - 1) / 2;
        return (
          <g
            key={p.id}
            className="fan-page"
            data-picked={p.id === paper.id || undefined}
            transform={`translate(${String(cx + t * STEP - 23)} ${String(cy - 36 + t * t * 1.5)}) rotate(${String(t * 3.4)} 23 60)`}
            onClick={() => {
              onPick(p);
            }}
          >
            <title>{displayTitle(p.title)}</title>
            <g className="fan-lift">
              <rect width="46" height="60" rx="3.5" />
              <path className="fan-rule" d="M7 10h20" />
              <path className="fan-lines" d="M7 18h32M7 24h28M7 30h32M7 36h24M7 46h32M7 52h18" />
            </g>
          </g>
        );
      })}
      <text x={cx} y={cy + 50 + group.papers.length * 2.6}>
        {group.name}
      </text>
    </g>
  );
}

/** The papers of one real topic, by theme. The panel beside the drawing does everything it does. */
export function ResearchMap() {
  const [paper, setPaper] = useState<PaperFact>(
    () => PAPERS.find((p) => p.id === FIRST) ?? PAPERS[0]!,
  );
  const group = groupOf(paper.group);
  const problem = PROBLEMS[paper.id];
  const url = arxivUrl(paper.id);

  return (
    <section id="explore" className="section" aria-labelledby="map-title">
      <div className="map-sheet">
        <Reveal className="head">
          <h2 id="map-title">See how ideas connect.</h2>
          <p>
            These are {PAPERS.length} real papers from our Transformers map, published {SPAN}. Pick
            one to see what it set out to solve and what it was grouped with.
          </p>
        </Reveal>
        <div className="themes" role="group" aria-label="Themes">
          {PAPER_GROUPS.map((g) => (
            <button
              key={g.k}
              type="button"
              aria-pressed={g.k === paper.group}
              onClick={() => {
                if (g.k !== paper.group && g.papers[0]) setPaper(g.papers[0]);
              }}
            >
              {g.name} <span className="num">{g.papers.length}</span>
            </button>
          ))}
        </div>
        <div className="map">
          <div className="map-desk" aria-hidden="true">
            <svg className="map-all" viewBox="0 0 780 624">
              {PAPER_GROUPS.map((g) => {
                const at = PLACE[g.k];
                if (at === undefined) return null;
                const [x, y] = at;
                return (
                  <path
                    key={g.k}
                    className="map-thread"
                    data-on={g.k === paper.group || undefined}
                    d={`M${String(HUB[0])} ${String(HUB[1])}Q${String((HUB[0] + x) / 2)} ${String(y)} ${String(x)} ${String(y)}`}
                  />
                );
              })}
              <g className="hub">
                <rect x={HUB[0] - 84} y={HUB[1] - 26} width="168" height="52" rx="26" />
                <text x={HUB[0]} y={HUB[1] + 8}>
                  Transformers
                </text>
              </g>
              {PAPER_GROUPS.map((g) => {
                const at = PLACE[g.k];
                return at && <Fan key={g.k} group={g} at={at} paper={paper} onPick={setPaper} />;
              })}
            </svg>
            <svg className="map-one" viewBox="0 0 300 150">
              {group && <Fan group={group} at={[150, 74]} paper={paper} onPick={setPaper} />}
            </svg>
          </div>
          <div className="map-panel">
            <div className="map-paper" role="status">
              <p className="num">{date.format(new Date(paper.date))}</p>
              <h3>{displayTitle(paper.title)}</h3>
              {problem !== undefined && (
                <p>
                  <span className="map-label">What it set out to solve</span>
                  {problem.replace(/\.?$/, ".")}
                </p>
              )}
            </div>
            {url !== null && (
              <a className="text-link" href={url} target="_blank" rel="noreferrer">
                Read it on arXiv
                <ArrowUpRight aria-hidden="true" />
                <span className="sr"> (opens in a new tab)</span>
              </a>
            )}
            <p className="map-label" id="map-with">
              Grouped under {group?.name}
            </p>
            <ul aria-labelledby="map-with">
              {group?.papers.map((p) => (
                <li key={p.id}>
                  <button
                    type="button"
                    aria-pressed={p.id === paper.id}
                    onClick={() => {
                      setPaper(p);
                    }}
                  >
                    <span className="num">{p.date.slice(0, 4)}</span>
                    <span className="map-name">{displayTitle(p.title)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </div>
        <p className="map-foot">
          <span>Each theme is named after a term its papers share.</span>
          <span className="map-links">
            <Link className="text-link" to={mapHref("transformers")}>
              Open the full map
              <ArrowRight aria-hidden="true" />
            </Link>
            <Link className="btn btn-dark" to={ATLAS}>
              See every topic
              <ArrowUpRight aria-hidden="true" />
            </Link>
          </span>
        </p>
      </div>
    </section>
  );
}
