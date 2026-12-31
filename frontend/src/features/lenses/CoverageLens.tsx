import type { ReactNode } from "react";
import { Link } from "react-router";
import { coverageStatement, generatedOn } from "../../data/atlasModel";
import { coverageFigures } from "../../data/coverageModel";
import { count } from "../../lib/count";
import type { LensProps } from "./lensProps";
import { PaperList } from "./PaperList";

const HEADING = "text-lg font-semibold";

/**
 * The Coverage: how the papers were found, what is missing and how each part was made. Every
 * figure is the document's own; what holds for every landscape is said in plain sentences.
 */
export function CoverageLens({ model, selection, select, href }: LensProps) {
  const { doc } = model;
  const figures = coverageFigures(doc);
  const statement = coverageStatement(doc);
  const date = generatedOn(doc.provenance.generated_at);
  const byRule = model.themes.filter((t) => t.label_source === "fallback").length;
  const named =
    byRule === model.themes.length
      ? "By rule, from the ideas its papers mention most"
      : byRule === 0
        ? `By a model (${doc.provenance.landscape_model})`
        : `By a model (${doc.provenance.landscape_model}), ${String(byRule)} of ${String(model.themes.length)} by rule`;

  const steps: { figure: number; text: string }[] = [
    { figure: figures.searches, text: "searches on arXiv" },
    { figure: figures.found, text: "different papers found" },
    { figure: figures.ranked, text: "papers compared with the topic" },
    { figure: figures.selected, text: "papers put on the map" },
    { figure: figures.read, text: "papers with facts NOVARA could use" },
  ].flatMap(({ figure, text }) => (figure === null ? [] : [{ figure, text }]));

  const made: { name: string; value: ReactNode }[] = [
    { name: "Made on", value: date ?? "Not stated" },
    {
      name: "Facts read from the papers",
      value: `By a model (${doc.provenance.extraction_model})`,
    },
    { name: "Themes named", value: named },
    {
      name: "Summary written",
      value:
        doc.overview_source === "template"
          ? "By rule, from counts and theme names"
          : `By a model (${doc.provenance.landscape_model})`,
    },
    {
      name: "How separate the themes are",
      value: `${doc.clustering.silhouette.toFixed(2)} on a scale from −1 to 1. Near 0 means they overlap.`,
    },
  ];

  return (
    <div className="grid max-w-4xl grid-cols-[minmax(0,1fr)] gap-8">
      <section aria-labelledby="coverage-found" className="grid gap-3">
        <h3 id="coverage-found" className={HEADING}>
          From search to map
        </h3>
        <ol className="grid gap-1.5">
          {steps.map(({ figure, text }) => (
            <li key={text} className="grid grid-cols-[3.5rem_minmax(0,1fr)] gap-3">
              <span className="text-right font-semibold tabular-nums">{figure}</span>
              <span>{text}</span>
            </li>
          ))}
        </ol>
        <p>
          <Link to={href({}, "papers")} className="text-accent underline underline-offset-2">
            See the {count(figures.selected, "paper")} on the map
          </Link>
        </p>
      </section>

      <section aria-labelledby="coverage-missing" className="grid gap-3">
        <h3 id="coverage-missing" className={HEADING}>
          What this map leaves out
        </h3>
        <ul className="grid max-w-[70ch] list-disc gap-2 pl-5">
          <li>Work that is not on arXiv, such as many books and journal articles.</li>
          <li>
            Papers the searches did not bring up. Each search keeps only its best results, so a
            large topic has more papers than were found.
          </li>
          {figures.withoutCitations && (
            <li>
              Possibly the most famous papers. Papers were chosen by how well they match the topic
              and how recent they are. How often a paper is cited was not known.
            </li>
          )}
          <li>
            What the papers say beyond their titles and abstracts. This map was not made from their
            full text.
          </li>
          {date !== null && (
            <li>Newer papers. The map was made on {date}, from searches done by then.</li>
          )}
        </ul>
      </section>

      {figures.unread.length > 0 && (
        <section aria-labelledby="coverage-unread" className="grid gap-3">
          <h3 id="coverage-unread" className={HEADING}>
            On the map, but without facts
          </h3>
          <p className="max-w-[70ch]">
            NOVARA got no usable facts from {count(figures.unread.length, "abstract")}, so{" "}
            {figures.unread.length === 1 ? "this paper adds" : "these papers add"} no ideas and no
            open problems to the map.
          </p>
          <PaperList
            ids={figures.unread.map((p) => p.paper_id)}
            model={model}
            selection={selection}
            select={select}
          />
        </section>
      )}

      <section aria-labelledby="coverage-made" className="grid gap-3">
        <h3 id="coverage-made" className={HEADING}>
          How it was made
        </h3>
        <dl className="grid gap-2">
          {made.map(({ name, value }) => (
            <div key={name} className="grid gap-x-3 min-[720px]:grid-cols-[14rem_minmax(0,1fr)]">
              <dt className="text-muted">{name}</dt>
              <dd className="m-0 [overflow-wrap:anywhere]">{value}</dd>
            </div>
          ))}
        </dl>
        <p className="max-w-[70ch] text-sm text-muted">
          No person has checked what the model read, how the papers are grouped, or whether every
          paper belongs to the topic.
        </p>
      </section>

      {statement !== null && (
        <section aria-labelledby="coverage-record" className="grid gap-2">
          <h3 id="coverage-record" className={HEADING}>
            The full record
          </h3>
          <p className="max-w-[70ch] text-sm [overflow-wrap:anywhere] text-muted">{statement}</p>
        </section>
      )}
    </div>
  );
}
