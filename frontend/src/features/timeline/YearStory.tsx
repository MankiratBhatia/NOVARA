import type { CSSProperties } from "react";
import { Link } from "react-router";
import type { LandscapePaper, PaperClaims } from "../../api/types";
import type { GraphModel } from "../../data/graphModel";
import { themeToken, type LandscapeModel } from "../../data/landscapeModel";
import { spanOf, type CitedWork, type Timeline } from "../../data/timelineModel";
import { count } from "../../lib/count";
import { ConceptNames } from "../lenses/ConceptNames";
import { PickButton } from "../lenses/PickButton";
import { capital } from "../map/hands";
import type { Selection } from "../workspace/workspaceUrl";
import { ClaimSentences } from "./ClaimText";
import { CLAIM_NAMES, yearId } from "./names";

const MONTH = new Intl.DateTimeFormat("en-GB", { month: "short", timeZone: "UTC" });

interface Shared {
  model: LandscapeModel;
  selection: Selection | null;
  select: (selection: Selection) => void;
}

/** The years one under another: every paper with what it says is new, and the works they cite. */
export function YearStory({
  timeline,
  claims,
  graph,
  papersHref,
  ...shared
}: Shared & {
  timeline: Timeline;
  /** Undefined while they are loading, and when they could not be loaded. */
  claims: ReadonlyMap<string, PaperClaims> | undefined;
  graph: GraphModel;
  /** The Papers screen for one year; null while only some of the papers are followed. */
  papersHref: ((year: number) => string) | null;
}) {
  const { undated, listed } = timeline;
  return (
    <ol className="story">
      {timeline.stops.map((stop) =>
        stop.kind === "gap" ? (
          <li key={stop.from} className="story-gap">
            {spanOf(stop)}: none of these papers
          </li>
        ) : (
          <li key={stop.year}>
            <section aria-labelledby={yearId(stop.year)} className="story-year">
              <header>
                <h3 id={yearId(stop.year)} tabIndex={-1}>
                  {stop.year}
                </h3>
                {stop.papers.length > 0 &&
                  (papersHref === null ? (
                    <p>{count(stop.papers.length, "paper")}</p>
                  ) : (
                    <Link
                      to={papersHref(stop.year)}
                      aria-label={`${count(stop.papers.length, "paper")} from ${String(stop.year)}`}
                    >
                      {count(stop.papers.length, "paper")}
                    </Link>
                  ))}
              </header>
              <div className="grid min-w-0 gap-4">
                <Papers papers={stop.papers} claims={claims} {...shared} />
                {stop.ideas.length > 0 && (
                  <div className="story-ideas">
                    <h4>Ideas first mentioned here</h4>
                    <ConceptNames
                      concepts={stop.ideas}
                      graph={graph}
                      selection={shared.selection}
                      select={shared.select}
                      className="flex flex-wrap gap-x-4 gap-y-1"
                    />
                  </div>
                )}
                <Works works={stop.works} listed={listed} {...shared} />
              </div>
            </section>
          </li>
        ),
      )}
      {undated.papers.length + undated.works.length > 0 && (
        <li>
          <section aria-labelledby="story-undated" className="story-year">
            <header>
              <h3 id="story-undated" className="story-undated">
                Year not stated
              </h3>
            </header>
            <div className="grid min-w-0 gap-4">
              <Papers papers={undated.papers} claims={claims} {...shared} />
              <Works works={undated.works} listed={listed} {...shared} />
            </div>
          </section>
        </li>
      )}
    </ol>
  );
}

function Papers({
  papers,
  claims,
  model,
  selection,
  select,
}: Shared & {
  papers: readonly LandscapePaper[];
  claims: ReadonlyMap<string, PaperClaims> | undefined;
}) {
  if (papers.length === 0) return null;
  return (
    <ul className="story-papers">
      {papers.map((p) => {
        const theme = model.themeById.get(p.theme_id);
        const said = claims?.get(p.paper_id);
        const { problem = null, new: fresh = null } = said ?? {};
        return (
          <li
            key={p.paper_id}
            style={{ "--c": `var(--${themeToken(theme?.rank ?? 1)})` } as CSSProperties}
          >
            <span aria-hidden="true" className="line-sheet" />
            <div className="grid min-w-0 gap-1.5">
              <PickButton
                className="story-title"
                pressed={selection?.kind === "paper" && selection.arxivId === p.paper_id}
                onClick={() => {
                  select({ kind: "paper", arxivId: p.paper_id });
                }}
              >
                {p.title}
              </PickButton>
              <p className="story-meta">
                {p.published_at !== null && <span>{MONTH.format(new Date(p.published_at))}</span>}
                {theme !== undefined && (
                  <span>Group: {capital(model.shortTitle.get(theme.id) ?? theme.title)}</span>
                )}
              </p>
              {fresh !== null && (
                <p className="story-claim">
                  <span className="text-muted">{CLAIM_NAMES[fresh.field]}:</span> {fresh.text}
                </p>
              )}
              {said !== undefined && fresh === null && (
                <p className="text-sm text-muted">
                  No statement of what is new could be matched to this paper’s own words.
                </p>
              )}
              {(problem !== null || fresh !== null) && (
                <details className="story-words">
                  <summary>
                    {problem === null
                      ? "The paper’s own words"
                      : "The problem, and the paper’s own words"}
                    <span className="sr-only">: {p.title}</span>
                  </summary>
                  <div className="grid gap-3 pt-2">
                    {problem !== null && (
                      <>
                        <p>
                          <span className="text-muted">{CLAIM_NAMES.problem}:</span> {problem.text}
                        </p>
                        <ClaimSentences
                          claim={problem}
                          paperId={p.paper_id}
                          title={p.title}
                          select={select}
                        />
                      </>
                    )}
                    {fresh !== null && (
                      <>
                        {problem !== null && (
                          <p className="text-muted">{CLAIM_NAMES[fresh.field]}, in its words:</p>
                        )}
                        <ClaimSentences
                          claim={fresh}
                          paperId={p.paper_id}
                          title={p.title}
                          select={select}
                        />
                      </>
                    )}
                  </div>
                </details>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

function Works({
  works,
  listed,
  selection,
  select,
}: Shared & { works: readonly CitedWork[]; listed: number }) {
  if (works.length === 0) return null;
  return (
    <div className="story-works">
      <h4>Cited by these papers, not on this map</h4>
      <ul>
        {works.map((w) => {
          const { arxivId } = w;
          return (
            <li key={w.id}>
              <span aria-hidden="true" className="line-sheet line-work" />
              <div className="min-w-0">
                {arxivId === null ? (
                  <span className="[overflow-wrap:anywhere]">{w.title}</span>
                ) : (
                  <PickButton
                    pressed={selection?.kind === "paper" && selection.arxivId === arxivId}
                    onClick={() => {
                      select({ kind: "paper", arxivId });
                    }}
                  >
                    {w.title}
                  </PickButton>
                )}
                <p className="story-meta">
                  Cited by at least {w.citedBy.length} of {listed}
                </p>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
