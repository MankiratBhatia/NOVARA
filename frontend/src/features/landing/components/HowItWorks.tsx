import type { ReactNode } from "react";
import { LESSON_COUNT, LEVELS } from "../data/lesson";
import { TOPICS } from "../data/topics";
import { Reveal } from "./Reveal";

/** Topics as the dividers of a card index, the chosen one pulled up. */
function TopicDrawer() {
  return (
    <div className="drawer" aria-hidden="true">
      {[...TOPICS].reverse().map((t) => (
        <div key={t.slug} className={`card card-${t.slug}`}>
          <span className="card-tab">{t.name}</span>
          <span className="num">{t.papers} papers</span>
        </div>
      ))}
      <div className="drawer-front">
        <span>Topics</span>
      </div>
    </div>
  );
}

/** Three surveys of the Transformers map, tied to the theme they share. */
function Threads() {
  const pages = [
    { x: 24, y: 40, r: -6, year: "2021", lines: ["Transformers", "in Vision"] },
    { x: 146, y: 20, r: 2, year: "2022", lines: ["Transformers in", "3D Point Clouds"] },
    { x: 268, y: 42, r: 7, year: "2022", lines: ["Vision", "Transformers"] },
  ];
  return (
    <svg className="threads" viewBox="0 0 400 268" aria-hidden="true" focusable="false">
      <g className="thread">
        <path d="M78 160C80 204 120 224 200 226" />
        <path d="M200 142V226" />
        <path d="M318 164C318 204 280 224 200 226" />
      </g>
      {pages.map((p) => (
        <g
          key={p.x}
          transform={`translate(${String(p.x)} ${String(p.y)}) rotate(${String(p.r)} 54 66)`}
        >
          <rect className="page" width="108" height="132" rx="4" />
          <text className="page-year" x="10" y="22">
            {p.year}
          </text>
          <text className="page-title" x="10" y="42">
            {p.lines.map((l, i) => (
              <tspan key={l} x="10" dy={i === 0 ? 0 : 14}>
                {l}
              </tspan>
            ))}
          </text>
          <path className="page-lines" d="M12 74h84M12 84h78M12 94h84M12 104h70M12 114h40" />
        </g>
      ))}
      <rect className="knot" x="128" y="208" width="144" height="36" rx="18" />
      <text className="knot-text" x="200" y="231">
        Object detection
      </text>
    </svg>
  );
}

const STEP_LEVEL = [1, 1, 2, 2, 2, 2, 3, 3, 3, 3] as const;

/** The course as a flight of steps, one per lesson, up to the paper itself. */
function Stairs() {
  const x = (i: number) => 12 + i * 31;
  const y = (i: number) => 196 - i * 13;
  return (
    <svg className="stairs" viewBox="0 0 400 268" aria-hidden="true" focusable="false">
      {STEP_LEVEL.map((level, i) => (
        <g key={i}>
          <rect
            className={`stair stair-${String(level)}`}
            x={x(i)}
            y={y(i)}
            width="29"
            height={232 - y(i)}
            rx="4"
            data-here={i === 2 || undefined}
          />
          <text
            className="stair-num"
            data-here={i === 2 || undefined}
            x={x(i) + 14.5}
            y={y(i) + 18}
          >
            {i + 1}
          </text>
        </g>
      ))}
      <g className="stair-labels">
        <text x="12" y="254">
          {LEVELS[1]}
        </text>
        <text x="74" y="254">
          {LEVELS[2]}
        </text>
        <text x="198" y="254">
          {LEVELS[3]}
        </text>
      </g>
      <g transform="translate(332 20) rotate(6 26 32)">
        <rect className="page" width="52" height="64" rx="3" />
        <path className="page-lines" d="M9 13h26M9 23h34M9 30h34M9 51h34M9 57h20" />
        <rect x="7" y="36" width="38" height="8" rx="1.5" className="page-mark" />
      </g>
      {/* A bookmark on lesson 3: the reader left off here. */}
      <path className="bookmark" d="M82 132h13v26l-6.5-5-6.5 5z" />
    </svg>
  );
}

const STEPS: readonly { n: string; title: string; text: string; visual: ReactNode }[] = [
  {
    n: "01",
    title: "Choose a topic",
    text: "Start with a machine learning topic you want to understand.",
    visual: <TopicDrawer />,
  },
  {
    n: "02",
    title: "Discover the connections",
    text: "Explore the papers, concepts and relationships behind it.",
    visual: <Threads />,
  },
  {
    n: "03",
    title: "Learn at your own pace",
    text: "Work through guided explanations and return to the original research whenever you need it.",
    visual: <Stairs />,
  },
];

export function HowItWorks() {
  return (
    <section id="how" className="section wrap" aria-labelledby="how-title">
      <Reveal className="head">
        <h2 id="how-title">A clearer way to explore research.</h2>
        <p>
          A full course has {LESSON_COUNT} short lessons. It starts with an everyday question and
          works up to reading the original paper.
        </p>
      </Reveal>
      <ol className="steps">
        {STEPS.map((s) => (
          <li key={s.n} className={`step step-${s.n}`}>
            <Reveal className="step-in">
              <div className="step-copy">
                <span className="num" aria-hidden="true">
                  {s.n}
                </span>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </div>
              <div className="step-visual">{s.visual}</div>
            </Reveal>
          </li>
        ))}
      </ol>
    </section>
  );
}
