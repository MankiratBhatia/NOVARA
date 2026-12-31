import { Link } from "react-router";
import { coverageStatement } from "../../data/atlasModel";
import type { LandscapePaper } from "../../api/types";
import { parseOverview } from "../../data/overview";
import { ROLE_ORDER, ROLES } from "../../data/roles";
import { themeSwatch } from "../../design/classes";
import { Swatch } from "../../design/primitives";
import { YearColumns } from "../../visuals/charts";
import type { LensProps } from "./lensProps";
import { PaperList } from "./PaperList";
import { PickButton } from "./PickButton";

/** How many of the best-matching papers the Overview names. */
const CLOSEST = 5;
const HEADING = "text-lg font-semibold";

/**
 * The Overview: the stored cited summary, the landscape's figures, its themes and where to start
 * reading. Every sentence is the document's own or a count of what it holds.
 */
export function OverviewLens({ model, selection, select, href }: LensProps) {
  const { doc } = model;
  const statement = coverageStatement(doc);
  const papers = [...doc.papers].sort((a, b) => a.rank - b.rank);
  const surveys = papers.filter((p) => p.role === "survey");
  const closest = papers.filter((p) => p.role !== "survey").slice(0, CLOSEST);
  const roles = ROLE_ORDER.map((role) => ({
    role,
    words: ROLES[role],
    count: papers.filter((p) => p.role === role).length,
  })).filter((r) => r.count > 0);

  const paperList = (list: readonly LandscapePaper[]) => (
    <PaperList
      ids={list.map((p) => p.paper_id)}
      model={model}
      selection={selection}
      select={select}
    />
  );

  return (
    <div className="grid max-w-4xl grid-cols-[minmax(0,1fr)] gap-8">
      <section aria-labelledby="overview-summary" className="grid gap-3">
        <h3 id="overview-summary" className={HEADING}>
          Summary
        </h3>
        {parseOverview(doc.overview_md).map((parts, i) => (
          <p key={i} className="max-w-[70ch] leading-relaxed [overflow-wrap:anywhere]">
            {parts.map((part, j) =>
              part.kind === "text" ? (
                part.text
              ) : (
                <PickButton
                  key={j}
                  title={model.paperById.get(part.arxivId)?.title}
                  pressed={selection?.kind === "paper" && selection.arxivId === part.arxivId}
                  onClick={() => {
                    select({ kind: "paper", arxivId: part.arxivId });
                  }}
                  className="text-[0.9em]"
                >
                  arXiv:{part.arxivId}
                </PickButton>
              ),
            )}
          </p>
        ))}
        <p className="text-sm text-muted">
          {doc.overview_source === "template"
            ? "This summary is filled in by rule from the counts and the theme names. No model wrote it."
            : "A model wrote this summary from the papers’ stored facts. Each sentence kept names its paper."}
        </p>
      </section>

      <section aria-labelledby="overview-years" className="grid gap-3">
        <h3 id="overview-years" className={HEADING}>
          Papers by year
        </h3>
        <div className="max-w-xl">
          <YearColumns model={model} label="Papers by year" />
        </div>
        <ul aria-label="See the papers of one year" className="flex flex-wrap gap-x-4 gap-y-1">
          {model.years.map(({ year, count }) => (
            <li key={year}>
              <Link to={href({ year }, "papers")} className="text-accent underline">
                {year}: {count} {count === 1 ? "paper" : "papers"}
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="overview-themes" className="grid gap-3">
        <h3 id="overview-themes" className={HEADING}>
          Themes
        </h3>
        <ol className="grid gap-3">
          {model.themes.map((theme) => {
            const count = model.papersByTheme.get(theme.id)?.length ?? 0;
            return (
              <li key={theme.id} className="grid gap-0.5">
                <div className="flex items-baseline gap-2">
                  <Swatch className={themeSwatch(theme.rank)} />
                  <PickButton
                    pressed={selection?.kind === "theme" && selection.rank === theme.rank}
                    onClick={() => {
                      select({ kind: "theme", rank: theme.rank });
                    }}
                  >
                    {theme.title}
                  </PickButton>
                  <span className="flex-none text-sm text-muted">
                    {count} {count === 1 ? "paper" : "papers"}
                  </span>
                </div>
                <p className="pl-[18px] text-sm [overflow-wrap:anywhere] text-muted">
                  {theme.description}
                </p>
              </li>
            );
          })}
        </ol>
      </section>

      <section aria-labelledby="overview-start" className="grid gap-4">
        <h3 id="overview-start" className={HEADING}>
          Papers to start with
        </h3>
        {surveys.length > 0 && (
          <div className="grid gap-2">
            <h4 className="font-medium">Surveys and reviews</h4>
            {paperList(surveys)}
          </div>
        )}
        <div className="grid gap-2">
          <h4 className="font-medium">Closest match to the topic</h4>
          {paperList(closest)}
        </div>
        <p className="flex flex-wrap gap-x-5 gap-y-1">
          <Link to={href({}, "papers")} className="text-accent underline underline-offset-2">
            All {papers.length} papers
          </Link>
          <Link to={href({}, "map")} className="text-accent underline underline-offset-2">
            How they connect, on the map
          </Link>
        </p>
      </section>

      <section aria-labelledby="overview-kinds" className="grid gap-3">
        <h3 id="overview-kinds" className={HEADING}>
          Kinds of paper
        </h3>
        <dl className="grid gap-2">
          {roles.map(({ role, words, count }) => (
            <div key={role} className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-3">
              <dt>
                {words?.name}: {count}
              </dt>
              <dd className="m-0 text-muted">{words?.meaning}</dd>
            </div>
          ))}
        </dl>
      </section>

      {statement !== null && (
        <section aria-labelledby="overview-coverage" className="grid gap-2">
          <h3 id="overview-coverage" className={HEADING}>
            What this covers
          </h3>
          <p className="max-w-[70ch] [overflow-wrap:anywhere]">{statement}</p>
          <p>
            <Link to={href({}, "coverage")} className="text-accent underline underline-offset-2">
              What this map leaves out
            </Link>
          </p>
        </section>
      )}
    </div>
  );
}
