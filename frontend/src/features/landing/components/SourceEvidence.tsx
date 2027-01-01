import { ArrowUpRight } from "lucide-react";
import { useRef, useState } from "react";
import { ATTENTION_PAPER, TRANSFORMER_QUOTE } from "../data/lesson";
import { ATTENTION_URL } from "../links";
import { useBoxes } from "../useBoxes";
import { Greek } from "./PaperSheet";
import { Reveal } from "./Reveal";

/** The lesson's words for each marked part of the passage. */
const PLAIN = [
  {
    phrase: "No word-by-word memory",
    rest: "The model does without the running memory that earlier ones relied on.",
  },
  {
    phrase: "Attention does the whole job",
    rest: "It was already known as a helper. The new claim is that it can work alone.",
  },
  {
    phrase: "Links between any two places",
    rest: "Near or far, one word can connect directly to another.",
  },
] as const;

const path = (x1: number, y1: number, x2: number, y2: number) => {
  const bend = (x2 - x1) / 2;
  return `M${String(x1)} ${String(y1)}C${String(x1 + bend)} ${String(y1)} ${String(x2 - bend)} ${String(y2)} ${String(x2)} ${String(y2)}`;
};

/** An explanation and the passage it came from, each part tied to its words in the paper. */
export function SourceEvidence() {
  const [on, setOn] = useState(1);
  const root = useRef<HTMLDivElement>(null);
  const boxes = useBoxes(root, "source");
  const from = boxes[`plain-${String(on)}`]?.first;
  const to = boxes[`quote-${String(on)}`]?.first;
  // The line ends in the paper's margin, beside the marked words, so it crosses no text.
  const margin = boxes.passage?.first.left;
  const beside =
    from !== undefined && to !== undefined && margin !== undefined && margin > from.right;

  return (
    <section className="section" aria-labelledby="source-title">
      <div className="source-sheet">
        <div className="source" ref={root}>
          <svg className="source-line" aria-hidden="true" focusable="false">
            {beside && (
              <path
                key={on}
                pathLength="1"
                d={path(
                  from.right + 8,
                  (from.top + from.bottom) / 2,
                  margin - 14,
                  (to.top + to.bottom) / 2,
                )}
              />
            )}
          </svg>
          <div className="source-plain">
            <Reveal className="head">
              <h2 id="source-title">Always connected to the source.</h2>
              <p>
                Every quotation in a lesson is checked word for word against its paper. The
                explanations are written by AI and can be wrong, so the original is always one click
                away.
              </p>
            </Reveal>
            <p className="eyebrow">In plain words</p>
            <ul>
              {PLAIN.map((p, i) => (
                <li key={p.phrase}>
                  <button
                    type="button"
                    aria-pressed={on === i}
                    onPointerEnter={(e) => {
                      if (e.pointerType === "mouse") setOn(i);
                    }}
                    onFocus={() => {
                      setOn(i);
                    }}
                    onClick={() => {
                      setOn(i);
                    }}
                  >
                    <span className="source-phrase" data-box={`plain-${String(i)}`}>
                      {p.phrase}
                    </span>
                    <span>{p.rest}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
          <div className="paper source-paper">
            <p className="paper-title">{ATTENTION_PAPER.title}</p>
            <p className="paper-authors">
              {ATTENTION_PAPER.short}
              <span className="num"> · arXiv:{ATTENTION_PAPER.id}</span>
            </p>
            <Greek widths={[100, 96, 100, 54]} />
            <blockquote data-box="passage">
              <p>
                {TRANSFORMER_QUOTE.map(({ text, link }) =>
                  link === undefined ? (
                    text
                  ) : (
                    <mark
                      key={text}
                      data-box={`quote-${String(link)}`}
                      data-on={on === link || undefined}
                    >
                      {text}
                    </mark>
                  ),
                )}
              </p>
            </blockquote>
            <Greek widths={[97, 100, 92, 100, 38]} />
            <a className="text-link" href={ATTENTION_URL} target="_blank" rel="noreferrer">
              Read the paper on arXiv
              <ArrowUpRight aria-hidden="true" />
              <span className="sr"> (opens in a new tab)</span>
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
