import type { LandscapePaper, Theme } from "../../api/types";
import { themeSwatch } from "../../design/classes";
import { Swatch } from "../../design/primitives";
import { count } from "../../lib/count";
import { ConceptNames } from "./ConceptNames";
import type { LensProps } from "./lensProps";
import { PaperList } from "./PaperList";
import { PickButton } from "./PickButton";

/** "2024", "2022–2026", or null when no paper has a year. */
function span(papers: readonly LandscapePaper[]): string | null {
  const years = papers.flatMap((p) => p.year ?? []);
  if (years.length === 0) return null;
  const [first, last] = [Math.min(...years), Math.max(...years)];
  return first === last ? String(first) : `${String(first)}–${String(last)}`;
}

function namedBy(themes: readonly Theme[]): string {
  const byRule = themes.filter((t) => t.label_source === "fallback").length;
  if (byRule === themes.length) {
    return "Each group is named by rule after the ideas its papers mention most. No model wrote the names.";
  }
  return byRule === 0
    ? "A model wrote the names and descriptions."
    : `A model wrote the names and descriptions, except ${count(byRule, "name")} made by rule.`;
}

/**
 * The Themes: every group of papers with its ideas and all its papers. A year in the address
 * keeps that year's papers, as it does on the Papers table.
 */
export function ThemesLens({ model, graph, params, selection, select }: LensProps) {
  const { year } = params;
  return (
    <div className="grid max-w-4xl grid-cols-[minmax(0,1fr)] gap-6">
      <p className="max-w-[70ch] text-sm text-muted">
        A program put the {count(model.doc.papers.length, "paper")} into{" "}
        {count(model.themes.length, "group")} by how alike their titles and abstracts are. Groups
        can overlap in subject, so use them to look around, not as fixed categories.{" "}
        {namedBy(model.themes)}
      </p>
      <ol className="grid gap-8">
        {model.themes.map((theme) => {
          const all = model.papersByTheme.get(theme.id) ?? [];
          const papers = year === null ? all : all.filter((p) => p.year === year);
          const years = span(all);
          const title = `theme-${String(theme.rank)}`;
          return (
            <li key={theme.id} className="border-t border-line pt-4">
              <section aria-labelledby={title} className="grid gap-3">
                <div className="grid gap-1">
                  <h3 id={title} className="flex items-baseline gap-2 text-lg font-semibold">
                    <Swatch className={themeSwatch(theme.rank)} />
                    <PickButton
                      pressed={selection?.kind === "theme" && selection.rank === theme.rank}
                      onClick={() => {
                        select({ kind: "theme", rank: theme.rank });
                      }}
                    >
                      {theme.title}
                    </PickButton>
                  </h3>
                  <p className="text-sm text-muted">
                    {count(all.length, "paper")}
                    {years !== null && ` · ${years}`}
                  </p>
                </div>
                {/* A rule-made description only repeats the ideas listed below. */}
                {theme.label_source !== "fallback" && (
                  <p className="max-w-[70ch] [overflow-wrap:anywhere]">{theme.description}</p>
                )}
                {theme.distinguishes_from != null && (
                  <p className="max-w-[70ch] [overflow-wrap:anywhere]">
                    {theme.distinguishes_from}
                  </p>
                )}
                {theme.concept_ids.length > 0 && (
                  <div className="grid gap-1.5">
                    <h4 className="font-medium">Ideas its papers mention most</h4>
                    <ConceptNames
                      concepts={theme.concept_ids.map((id, i) => ({
                        id,
                        label: theme.concept_labels[i] ?? `Concept ${String(id)}`,
                      }))}
                      graph={graph}
                      selection={selection}
                      select={select}
                      className="flex flex-wrap gap-x-4 gap-y-1 text-sm"
                    />
                  </div>
                )}
                <div className="grid gap-1.5">
                  <h4 className="font-medium">
                    {year === null ? "Papers" : `Papers from ${String(year)}`}
                  </h4>
                  {papers.length === 0 ? (
                    <p className="text-sm text-muted">None of its papers is from {String(year)}.</p>
                  ) : (
                    <PaperList
                      ids={papers.map((p) => p.paper_id)}
                      model={model}
                      selection={selection}
                      select={select}
                    />
                  )}
                </div>
              </section>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
