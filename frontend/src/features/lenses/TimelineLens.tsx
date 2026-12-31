import { Link } from "react-router";
import { timelineRows } from "../../data/timeline";
import { count } from "../../lib/count";
import { YearColumns } from "../../visuals/charts";
import { ConceptNames } from "./ConceptNames";
import type { LensProps } from "./lensProps";
import { PaperList } from "./PaperList";

/**
 * The Timeline: the papers by year, and the ideas each year's papers are the first here to
 * mention. It says what it is not: the field's output, or the year an idea was invented.
 */
export function TimelineLens({ model, graph, params, selection, select, href }: LensProps) {
  const { doc } = model;
  const { year } = params;
  const rows = timelineRows(
    year === null ? doc.timeline : doc.timeline.filter((b) => b.year === year && b.count > 0),
  );
  return (
    <div className="grid max-w-4xl grid-cols-[minmax(0,1fr)] gap-6">
      <div className="max-w-xl">
        <YearColumns model={model} label="Papers by year" />
      </div>
      <p className="max-w-[70ch] text-sm text-muted">
        This counts the {count(doc.papers.length, "paper")} chosen for this map, not everything
        published. NOVARA prefers recent papers, so later years look fuller than they were.
        {doc.undated_papers > 0 &&
          ` ${count(doc.undated_papers, "paper")} with no stated year ${doc.undated_papers === 1 ? "is" : "are"} not shown here.`}
      </p>
      <p className="max-w-[70ch] text-sm text-muted">
        An idea is listed in the year of the first of these papers that mentions it. It may be much
        older than that.
      </p>
      {rows.length === 0 ? (
        <p>
          {year === null
            ? "None of these papers has a stated year."
            : `None of these papers is from ${String(year)}.`}
        </p>
      ) : (
        <ol className="grid gap-6">
          {rows.map((row) => {
            if (row.kind === "empty") {
              return (
                <li key={row.from} className="border-t border-line pt-3 text-sm text-muted">
                  {row.from === row.to ? row.from : `${String(row.from)}–${String(row.to)}`}: none
                  of these papers
                </li>
              );
            }
            const { bucket } = row;
            const title = `year-${String(bucket.year)}`;
            const some = bucket.count > bucket.top_paper_ids.length;
            return (
              <li key={bucket.year} className="border-t border-line pt-3">
                <section aria-labelledby={title} className="grid gap-3">
                  <div className="flex flex-wrap items-baseline gap-x-3">
                    <h3 id={title} className="text-lg font-semibold tabular-nums">
                      {bucket.year}
                    </h3>
                    <Link
                      to={href({ year: bucket.year }, "papers")}
                      aria-label={`${count(bucket.count, "paper")} from ${String(bucket.year)}`}
                      className="text-sm text-accent underline underline-offset-2"
                    >
                      {count(bucket.count, "paper")}
                    </Link>
                  </div>
                  <div className="grid gap-1.5">
                    <h4 className="font-medium">{some ? "Closest to the topic" : "Papers"}</h4>
                    <PaperList
                      ids={bucket.top_paper_ids}
                      model={model}
                      selection={selection}
                      select={select}
                    />
                  </div>
                  {bucket.new_concepts.length > 0 && (
                    <div className="grid gap-1.5">
                      <h4 className="font-medium">Ideas first mentioned here</h4>
                      <ConceptNames
                        concepts={bucket.new_concepts}
                        graph={graph}
                        selection={selection}
                        select={select}
                        className="flex flex-wrap gap-x-4 gap-y-1 text-sm"
                      />
                    </div>
                  )}
                </section>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
