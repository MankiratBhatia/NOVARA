import { ExternalLink } from "lucide-react";
import type { ReactNode } from "react";
import type { JourneyBlock } from "../../../api/types";
import { ContentBlock } from "../../../design/ContentBlock";
import { Button } from "../../../design/primitives";
import { arxivUrl } from "../../workspace/workspaceUrl";
import { CalculationFigure } from "./CalculationFigure";
import { FlowDrawing } from "./FlowDrawing";
import { EXERCISE_NAMES, PHASE_NAMES, ROLE_NAMES } from "./labels";
import { Maths } from "./Maths";
import { Scroller } from "./Scroller";

const BOX = "grid min-w-0 gap-3 rounded-card border border-line bg-surface p-4";

const paragraphs = (sentences: readonly string[]) => sentences.map((s, i) => <p key={i}>{s}</p>);

/** Named points about one thing: the name beside its text, or above it on a phone. */
export function Definitions({ rows }: { rows: readonly { name: ReactNode; text: string }[] }) {
  return (
    <dl className="m-0 grid gap-x-4 gap-y-1 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-y-2.5">
      {rows.map((row, i) => (
        <div key={i} className="contents">
          <dt className="text-sm font-medium text-muted">{row.name}</dt>
          <dd className="m-0 mb-2 min-w-0 sm:mb-0">{row.text}</dd>
        </div>
      ))}
    </dl>
  );
}

function Block({
  block,
  onOpenPaper,
}: {
  block: JourneyBlock;
  onOpenPaper: (arxivId: string) => void;
}) {
  switch (block.kind) {
    case "prose":
      return (
        <section
          className={
            block.role === "explanation"
              ? "grid gap-3"
              : "grid gap-3 border-l-[3px] border-line pl-4"
          }
        >
          {block.role !== "explanation" && (
            <p className="text-[13px] font-medium text-muted">{ROLE_NAMES[block.role]}</p>
          )}
          {block.heading !== null && (
            <h4 className="mt-3 text-[22px] leading-tight">{block.heading}</h4>
          )}
          {paragraphs(block.sentences)}
        </section>
      );
    case "steps":
      return (
        <ol className="m-0 grid list-decimal gap-2 pl-6">
          {block.sentences.map((s, i) => (
            <li key={i}>{s}</li>
          ))}
        </ol>
      );
    case "diagram":
      return <FlowDrawing diagram={block} />;
    case "comparison":
      return (
        <Scroller label={`Comparison: ${block.header.join(", ")}`}>
          <table className="w-full border-collapse text-[15px]">
            <thead>
              <tr>
                {block.header.map((cell, i) => (
                  <th
                    key={i}
                    scope="col"
                    className="border-b border-line px-2 py-2 text-left text-sm font-medium text-muted"
                  >
                    {cell}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row, r) => (
                <tr key={r}>
                  {row.map((cell, c) => (
                    <td key={c} className="border-b border-line px-2 py-2 align-top">
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </Scroller>
      );
    case "calculation":
      return <CalculationFigure block={block} />;
    case "formula":
      return (
        <figure className={`m-0 ${BOX}`}>
          <figcaption className="font-semibold">{block.question}</figcaption>
          <Scroller label="Formula">
            <p className="py-1 text-[22px]">
              <Maths math={block.formula} />
            </p>
          </Scroller>
          <Definitions
            rows={block.symbols.map((s) => ({
              name: <Maths math={s.symbol} />,
              text: s.meaning,
            }))}
          />
          {paragraphs(block.sentences)}
        </figure>
      );
    case "part":
      return (
        <section className={BOX}>
          <h4 className="text-lg leading-tight">{block.label}</h4>
          <p className="text-sm text-muted">{PHASE_NAMES[block.phase]}</p>
          <Definitions
            rows={[
              { name: "Receives", text: block.receives },
              { name: "Does", text: block.does },
              { name: "Passes on", text: block.passes_on },
              { name: "Why it is there", text: block.purpose },
              { name: "Without it", text: block.without },
            ]}
          />
        </section>
      );
    case "paper": {
      const url = arxivUrl(block.paper_id);
      return (
        <section className="grid min-w-0 gap-3" aria-label={`From the paper: ${block.title}`}>
          {/* Only the quote is research; what follows it is NOVARA's explanation. */}
          <ContentBlock kind="research">
            <figure className="m-0 grid gap-2">
              <blockquote className="m-0 font-reading text-[18px] leading-relaxed">
                {block.shown_quote}
              </blockquote>
              <figcaption className="grid gap-1.5 text-[13px] text-muted">
                <span>
                  <span className="text-ink">{block.title}</span>
                  {block.year !== null && ` (${String(block.year)})`}
                </span>
                <span className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                  <Button
                    size="sm"
                    aria-label={`About this paper: ${block.title}`}
                    onClick={() => {
                      onOpenPaper(block.paper_id);
                    }}
                  >
                    About this paper
                  </Button>
                  {url !== null && (
                    <a
                      href={url}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={`arXiv page, ${block.title} (opens in a new tab)`}
                      className="inline-flex items-center gap-1 text-accent"
                    >
                      arXiv page
                      <ExternalLink size={12} aria-hidden="true" />
                    </a>
                  )}
                </span>
              </figcaption>
            </figure>
          </ContentBlock>
          <Definitions
            rows={[
              { name: "The authors say", text: block.says.join(" ") },
              { name: "In plain words", text: block.plain.join(" ") },
              { name: "Why it matters", text: block.matters },
              { name: "Where it fits", text: block.connects },
              ...(block.limits === null ? [] : [{ name: "Limits", text: block.limits }]),
            ]}
          />
        </section>
      );
    }
    case "misconception":
      return (
        <section className={BOX}>
          <h4 className="text-lg leading-tight">A common misunderstanding</h4>
          <Definitions
            rows={[
              { name: "Easy to believe", text: block.belief },
              { name: "Because", text: block.tempting },
              { name: "In fact", text: block.truth },
            ]}
          />
        </section>
      );
    case "exercise":
      return (
        <section className={BOX}>
          <p className="text-[13px] font-medium text-muted">{EXERCISE_NAMES[block.type]}</p>
          <p className="font-medium">{block.question}</p>
          <details>
            <summary className="cursor-pointer text-accent">Hint</summary>
            <p className="pt-2">{block.hint}</p>
          </details>
          <details>
            <summary className="cursor-pointer text-accent">Answer, and why</summary>
            <div className="grid gap-2 pt-2">
              <p>{block.answer}</p>
              <p>{block.why}</p>
            </div>
          </details>
        </section>
      );
  }
}

/** One block of a lesson. What a first reader can skip is folded away. */
export function BlockView(props: { block: JourneyBlock; onOpenPaper: (arxivId: string) => void }) {
  const body = <Block {...props} />;
  return props.block.layer === "deeper" ? (
    <details>
      <summary className="cursor-pointer text-accent">Going deeper (you can skip this)</summary>
      <div className="pt-3">{body}</div>
    </details>
  ) : (
    body
  );
}
