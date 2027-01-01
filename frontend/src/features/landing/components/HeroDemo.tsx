import { useRef, useState } from "react";
import {
  ATTENTION_PAPER,
  DISTANCE_QUOTE,
  LESSONS,
  LESSON_COUNT,
  LEVELS,
  SHARES,
} from "../data/lesson";
import { TERMS } from "../data/papers";
import { Mark } from "../illustrations/Marks";
import { useBoxes } from "../useBoxes";
import { Term } from "./Term";

type Ending = "slippery" | "tired";
type Word = "dog" | "dropped" | "ball";

/** The lesson's two sentences: one word of context moves the shares of "it". */
const SHARE: Record<Ending, Record<Word, number>> = {
  slippery: { dog: SHARES.some, dropped: SHARES.least, ball: SHARES.most },
  tired: { dog: SHARES.most, dropped: SHARES.least, ball: SHARES.some },
};
const WINNER: Record<Ending, Word> = { slippery: "ball", tired: "dog" };
const WHY: Record<Ending, string> = {
  slippery: "Slippery things are easily dropped.",
  tired: "A dog can be tired. A ball cannot.",
};
const WORDS: readonly Word[] = ["dog", "dropped", "ball"];

function explain(word: Word, ending: Ending): string {
  if (word === WINNER[ending]) {
    return `“it” takes about two thirds of its attention from “${word}”. ${WHY[ending]}`;
  }
  return word === "dropped"
    ? "“dropped” gets the smallest share. It is turned down, not thrown away."
    : `A little of “${word}” stays in the mixture. The words are only given different amounts.`;
}

const meaningOf = (term: string) => TERMS.find((t) => t.term === term)?.meaning ?? "";

/**
 * NOVARA itself, in small: lesson 3 of the Transformers course with its path, one thing to try
 * and the passage behind it. Plain React over fixed data: it calls nothing.
 */
export function HeroDemo() {
  const [ending, setEnding] = useState<Ending>("slippery");
  const [picked, setPicked] = useState<Word>("ball");
  const figure = useRef<HTMLDivElement>(null);
  const boxes = useBoxes(figure, ending);
  const from = boxes.it?.first;
  const shares = SHARE[ending];

  const choose = (next: Ending) => {
    setEnding(next);
    setPicked(WINNER[next]);
  };
  const word = (w: Word) => (
    <button
      type="button"
      className="word"
      data-box={w}
      data-weight={shares[w] > 0.5 ? "most" : shares[w] > 0.1 ? "some" : "least"}
      aria-pressed={picked === w}
      onClick={() => {
        setPicked(w);
      }}
    >
      {w}
    </button>
  );

  return (
    <section className="demo" aria-label="Try a NOVARA lesson">
      <div className="demo-bar">
        <span className="demo-brand">
          <Mark /> Transformers
        </span>
        <span className="demo-progress">
          Lesson 3 of {LESSON_COUNT}
          <span className="demo-track" aria-hidden="true">
            <span />
          </span>
        </span>
      </div>
      <div className="demo-body">
        <div className="demo-path">
          {([1, 2] as const).map((level) => (
            <div key={level}>
              <p className="demo-level">
                Level {level} · {LEVELS[level]}
              </p>
              <ol start={level === 1 ? 1 : 3}>
                {LESSONS.filter((l) => l.level === level).map((l) => (
                  <li key={l.number} aria-current={l.number === 3 ? "step" : undefined}>
                    <span className="num">{l.number}</span>
                    {l.title}
                  </li>
                ))}
              </ol>
            </div>
          ))}
        </div>

        <div className="demo-lesson">
          <p className="eyebrow">Level 2 · {LEVELS[2]}</p>
          <h2 className="demo-title">How one word finds the words it needs</h2>
          <p className="demo-text">
            With attention, every word can look directly at every other word and take more from the
            useful ones. Which words does <em>“it”</em> need here?
          </p>

          <div className="try">
            <div className="try-head">
              <span id="try-label">Change one word</span>
              <span className="switch" role="group" aria-labelledby="try-label">
                {(["slippery", "tired"] as const).map((e) => (
                  <button
                    key={e}
                    type="button"
                    aria-pressed={ending === e}
                    onClick={() => {
                      choose(e);
                    }}
                  >
                    {e}
                  </button>
                ))}
              </span>
            </div>
            <div className="sentence" ref={figure}>
              <svg className="arcs" aria-hidden="true" focusable="false">
                {from !== undefined &&
                  WORDS.map((w) => {
                    const to = boxes[w]?.first;
                    if (to === undefined || Math.abs(to.top - from.top) > 4) return null;
                    const x1 = (from.left + from.right) / 2;
                    const x2 = (to.left + to.right) / 2;
                    const lift = from.top - 12 - Math.abs(x1 - x2) * 0.2;
                    return (
                      <path
                        key={w}
                        data-on={picked === w || undefined}
                        d={`M${String(x1)} ${String(from.top)}C${String(x1)} ${String(lift)} ${String(x2)} ${String(lift)} ${String(x2)} ${String(to.top)}`}
                        strokeWidth={1.2 + shares[w] * 7}
                      />
                    );
                  })}
              </svg>
              <p>
                The {word("dog")} {word("dropped")} the {word("ball")} because{" "}
                <span className="it" data-box="it">
                  it
                </span>{" "}
                was <span className="ending">{ending}</span>.
              </p>
            </div>
            <ul className="bars" aria-label="How “it” shares out its attention">
              {WORDS.map((w) => (
                <li key={w} data-on={picked === w || undefined}>
                  <span>{w}</span>
                  <span className="bar" aria-hidden="true">
                    <span style={{ transform: `scaleX(${String(shares[w])})` }} />
                  </span>
                  <span className="num">{shares[w].toFixed(2)}</span>
                </li>
              ))}
            </ul>
            <p className="try-say" role="status">
              {explain(picked, ending)}
            </p>
            <p className="try-note">
              Each number is an{" "}
              <Term meaning={meaningOf("attention weight")}>attention weight</Term>, worked out from
              scores made up for this lesson. No model produced them.
            </p>
          </div>
        </div>

        <aside className="demo-source" aria-label="The research behind it">
          <p className="eyebrow">From the paper</p>
          <blockquote>
            <p>
              … allowing modeling of dependencies <mark>{DISTANCE_QUOTE.mark}</mark>
              {DISTANCE_QUOTE.after}
            </p>
          </blockquote>
          <p className="demo-cite">
            <cite>{ATTENTION_PAPER.title}</cite>
            <span>{ATTENTION_PAPER.short}</span>
            <span className="num">arXiv:{ATTENTION_PAPER.id}</span>
          </p>
          <p className="eyebrow">In plain words</p>
          <p className="demo-plain">{DISTANCE_QUOTE.plain}</p>
        </aside>
      </div>
    </section>
  );
}
