import * as Tabs from "@radix-ui/react-tabs";
import { useRef, useState } from "react";
import { useMediaQuery } from "../../../lib/useMediaQuery";
import { ATTENTION_PAPER, HEADS_QUOTE, IDEAS, type Idea } from "../data/lesson";
import { TERMS } from "../data/papers";
import { useBoxes, type Box } from "../useBoxes";
import { Greek } from "./PaperSheet";
import { Reveal } from "./Reveal";
import { Term } from "./Term";

const VIEWS = [
  { id: "paper", title: "Original paper", text: "The passage, as its authors published it." },
  { id: "plain", title: "Plain language", text: "What the passage says, in everyday words." },
  { id: "ideas", title: "Connected ideas", text: "Where the idea sits among its neighbours." },
] as const;

const meaningOf = (term: string) => TERMS.find((t) => t.term === term)?.meaning ?? "";

function OriginalPaper() {
  return (
    <div className="paper">
      <p className="paper-title">{ATTENTION_PAPER.title}</p>
      <p className="paper-authors">
        {ATTENTION_PAPER.authors.join(", ")}
        <span className="num"> · {ATTENTION_PAPER.year}</span>
      </p>
      <Greek widths={[100, 97, 99, 72]} />
      <blockquote>
        <p>
          {HEADS_QUOTE.before}
          <mark>{HEADS_QUOTE.mark}</mark>
        </p>
      </blockquote>
      <Greek widths={[98, 100, 95, 100, 46]} />
    </div>
  );
}

function PlainLanguage() {
  return (
    <div className="plain">
      <div>
        <p className="plain-lead">More heads didn’t always mean better results.</p>
        <p>
          Each attention head can focus on different words at the same time. In this experiment,
          adding too many heads made the model perform worse.
        </p>
        <p className="plain-terms">
          The authors changed one part and measured again. Papers call that an{" "}
          <Term meaning={meaningOf("ablation")}>ablation</Term>.
        </p>
      </div>
      <figure>
        <svg viewBox="0 0 320 210" aria-hidden="true" focusable="false">
          <path className="axis" d="M26 168H300" />
          <path
            className="curve"
            pathLength="1"
            d="M48 140C84 84 112 52 160 50C208 48 236 74 276 100"
          />
          <path className="gap" d="M48 50v84M42 50h12" />
          <text x="38" y="38" className="gap-text">
            0.9 BLEU worse
          </text>
          {/* One lens per head: one, several, and a crowd that overlaps. */}
          <g className="heads">
            <circle cx="48" cy="140" r="9" />
            <circle cx="148" cy="44" r="9" />
            <circle cx="160" cy="56" r="9" />
            <circle cx="172" cy="44" r="9" />
            {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => (
              <circle key={i} cx={258 + (i % 4) * 10} cy={94 + Math.floor(i / 4) * 11} r="9" />
            ))}
          </g>
          <text x="48" y="190">
            one head
          </text>
          <text x="160" y="190">
            best setting
          </text>
          <text x="272" y="190">
            too many
          </text>
        </svg>
        <figcaption>
          A sketch of the finding, not the paper’s own plot. Higher is a better translation.
        </figcaption>
      </figure>
    </div>
  );
}

const LINKS: readonly { from: Idea; to: Idea; text: string }[] = [
  { from: "transformer", to: "attention", text: "The Transformer is built around attention." },
  { from: "self", to: "attention", text: "Self-attention is attention within one text." },
  {
    from: "multi",
    to: "attention",
    text: "Multi-head attention runs several attention calculations side by side.",
  },
  {
    from: "ablation",
    to: "multi",
    text: "The authors used an ablation to test the number of heads.",
  },
];

const middle = ({ first }: Box) => ({
  x: (first.left + first.right) / 2,
  y: (first.top + first.bottom) / 2,
});

function ConnectedIdeas() {
  const [idea, setIdea] = useState<Idea>("multi");
  const root = useRef<HTMLDivElement>(null);
  const boxes = useBoxes(root, "ideas");
  const shown = IDEAS[idea];
  return (
    <div className="ideas">
      <div className="ideas-map" ref={root}>
        <svg aria-hidden="true" focusable="false">
          {LINKS.map(({ from, to }) => {
            const a = boxes[from];
            const b = boxes[to];
            if (a === undefined || b === undefined) return null;
            const p = middle(a);
            const q = middle(b);
            return (
              <path
                key={from}
                data-on={from === idea || to === idea || undefined}
                d={`M${String(p.x)} ${String(p.y)}C${String(p.x)} ${String((p.y + q.y) / 2)} ${String(q.x)} ${String((p.y + q.y) / 2)} ${String(q.x)} ${String(q.y)}`}
              />
            );
          })}
        </svg>
        {(Object.keys(IDEAS) as Idea[]).map((key) => (
          <button
            key={key}
            type="button"
            className={`idea idea-${key}`}
            data-box={key}
            aria-pressed={key === idea}
            onClick={() => {
              setIdea(key);
            }}
          >
            {IDEAS[key].label}
          </button>
        ))}
      </div>
      <div className="ideas-say" role="status">
        <p className="ideas-name">{shown.label}</p>
        <p>{shown.meaning}</p>
        <ul>
          {LINKS.filter((l) => l.from === idea || l.to === idea).map((l) => (
            <li key={l.from}>{l.text}</li>
          ))}
        </ul>
        <p className="num">Taught in lesson {shown.lesson}</p>
      </div>
    </div>
  );
}

/** One finding, seen three ways. The citation stays where it is while the view changes. */
export function PaperToLesson() {
  // The tabs stand beside the panel in a wide window and above it in others (landing.css).
  const beside = useMediaQuery("(min-width: 1081px)");
  return (
    <section className="section wrap" aria-labelledby="lesson-title">
      <Reveal className="head">
        <h2 id="lesson-title">From a research paper to a lesson.</h2>
        <p>
          Explore the original idea, understand it in simpler language and discover how it connects
          to everything else.
        </p>
      </Reveal>
      <Reveal>
        <Tabs.Root
          defaultValue="paper"
          orientation={beside ? "vertical" : "horizontal"}
          className="views"
        >
          <Tabs.List className="views-list" aria-label="Three views of one finding">
            {VIEWS.map((v) => (
              <Tabs.Trigger key={v.id} value={v.id} className="views-tab">
                <span className="views-name">{v.title}</span>
                <span className="views-text">{v.text}</span>
              </Tabs.Trigger>
            ))}
          </Tabs.List>
          <div className="views-stage">
            <Tabs.Content value="paper" className="view">
              <OriginalPaper />
            </Tabs.Content>
            <Tabs.Content value="plain" className="view">
              <PlainLanguage />
            </Tabs.Content>
            <Tabs.Content value="ideas" className="view">
              <ConnectedIdeas />
            </Tabs.Content>
            <p className="views-cite">
              <cite>{ATTENTION_PAPER.title}</cite>
              <span>{ATTENTION_PAPER.short}</span>
              <span className="num">arXiv:{ATTENTION_PAPER.id}</span>
            </p>
          </div>
        </Tabs.Root>
      </Reveal>
    </section>
  );
}
