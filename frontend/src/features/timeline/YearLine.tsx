import { useRef, useState, type CSSProperties, type PointerEvent } from "react";
import type { MapCitation } from "../../api/types";
import { themeToken, type LandscapeModel } from "../../data/landscapeModel";
import { spanOf, type CitedWork, type Timeline, type Year } from "../../data/timelineModel";
import { count } from "../../lib/count";
import { Note } from "../map/Desk";
import type { Side } from "../map/hands";
import type { Selection } from "../workspace/workspaceUrl";
import { CitationThreads } from "./CitationThreads";
import { NARROWEST, needs } from "./fit";
import { lineSpot } from "./names";

/** Sheets in one pile before another is started beside it. */
const PILE = 4;
const piles = (year: Year) =>
  Math.max(1, Math.ceil(Math.max(year.papers.length, year.works.length) / PILE));

interface Noted {
  id: string;
  title: string;
  year: number | null;
  roles: string[];
  side: Side;
  x: number;
  top: number;
  bottom: number;
}

/** What the line lights up; null lights everything. */
export interface Lit {
  papers: ReadonlySet<string>;
  works: ReadonlySet<string>;
  /** Years that are in the story below, and so can be gone to. */
  years: ReadonlySet<number>;
}

/**
 * The line of years at a glance: each paper a sheet piled above its year in its group's colour,
 * each work they cite most a dashed sheet hanging below. It always holds the whole map; what is
 * followed is lit. The story below says all of this again, title by title, so the sheets are for
 * the pointer and stay out of the tab order; the years are in it, and lead down the page. Too
 * narrow a page has the story alone (timeline.css).
 */
export function YearLine({
  timeline,
  lit,
  links,
  model,
  selection,
  select,
  goTo,
}: {
  timeline: Timeline;
  lit: Lit | null;
  /** Who cites whom, when it is asked for. */
  links: readonly MapCitation[] | null;
  model: LandscapeModel;
  selection: Selection | null;
  select: (selection: Selection) => void;
  goTo: (year: number) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [noted, setNoted] = useState<Noted | null>(null);
  const chosen = selection?.kind === "paper" ? selection.arxivId : null;

  const point = (about: Pick<Noted, "id" | "title" | "year" | "roles" | "side">) => ({
    onPointerEnter: (e: PointerEvent) => {
      const at = box.current?.getBoundingClientRect();
      if (at === undefined || e.pointerType === "touch") return;
      const sheet = e.currentTarget.getBoundingClientRect();
      setNoted({
        ...about,
        x: sheet.left - at.left + sheet.width / 2,
        top: sheet.top - at.top,
        bottom: sheet.bottom - at.top,
      });
    },
    onPointerLeave: () => {
      setNoted(null);
    },
  });

  // The sheet under the pointer first, then the one that is open.
  const active = links === null ? null : (noted?.id ?? chosen);
  const linked = new Set(
    (links ?? []).flatMap((l) =>
      l.citing === active ? [l.cited] : l.cited === active ? [l.citing] : [],
    ),
  );

  const columns = timeline.stops
    .map((s) =>
      s.kind === "gap"
        ? `minmax(${NARROWEST.gap}rem,0.35fr)`
        : `minmax(${NARROWEST.year}rem,${piles(s)}fr)`,
    )
    .join(" ");

  const gaps = timeline.stops.filter((s) => s.kind === "gap").length;
  const all = timeline.stops.reduce((n, s) => n + (s.kind === "gap" ? 0.35 : piles(s)), 0);

  return (
    <div
      className="line"
      ref={box}
      data-needs={needs(timeline.stops.length - gaps, gaps)}
      data-threads={links !== null || undefined}
    >
      {links !== null && <CitationThreads links={links} active={active} />}
      <figure aria-label="Papers by year" className="line-years">
        <div
          className="line-grid"
          style={
            {
              gridTemplateColumns: columns,
              "--all": all,
              "--stops": timeline.stops.length,
            } as CSSProperties
          }
        >
          {timeline.stops.map((stop) =>
            stop.kind === "gap" ? (
              <div
                key={stop.from}
                className="line-stop line-gap"
                title={`${spanOf(stop)}: nothing`}
              >
                <span aria-hidden="true">···</span>
              </div>
            ) : (
              <div
                key={stop.year}
                className="line-stop"
                style={{ "--piles": piles(stop) } as CSSProperties}
              >
                <div className="line-pile">
                  {stop.papers.map((p) => {
                    const theme = model.themeById.get(p.theme_id);
                    return (
                      <button
                        key={p.paper_id}
                        type="button"
                        tabIndex={-1}
                        aria-label={p.title}
                        aria-pressed={chosen === p.paper_id}
                        className="line-sheet"
                        data-spot={lineSpot(p.paper_id)}
                        data-linked={linked.has(p.paper_id) || undefined}
                        data-faint={(lit !== null && !lit.papers.has(p.paper_id)) || undefined}
                        style={{ "--c": `var(--${themeToken(theme?.rank ?? 1)})` } as CSSProperties}
                        onClick={() => {
                          select({ kind: "paper", arxivId: p.paper_id });
                        }}
                        {...point({
                          id: p.paper_id,
                          title: p.title,
                          year: p.year,
                          roles: [
                            theme === undefined ? "" : (model.shortTitle.get(theme.id) ?? ""),
                          ],
                          side: "bottom",
                        })}
                      />
                    );
                  })}
                </div>
                <button
                  type="button"
                  className="line-year"
                  aria-label={`Go to ${String(stop.year)}`}
                  disabled={lit !== null && !lit.years.has(stop.year)}
                  onClick={() => {
                    goTo(stop.year);
                  }}
                >
                  {stop.year}
                </button>
                <div className="line-pile line-works">
                  {stop.works.map((w) => (
                    <WorkSheet
                      key={w.id}
                      work={w}
                      chosen={chosen !== null && chosen === w.arxivId}
                      faint={lit !== null && !lit.works.has(w.id)}
                      onPick={() => {
                        if (w.arxivId !== null) select({ kind: "paper", arxivId: w.arxivId });
                        else goTo(stop.year);
                      }}
                      {...point({
                        id: w.arxivId ?? w.id,
                        title: w.title,
                        year: w.year,
                        roles: [
                          "Not on this map",
                          `Cited by at least ${count(w.citedBy.length, "paper")} here`,
                        ],
                        side: "top",
                      })}
                    />
                  ))}
                </div>
              </div>
            ),
          )}
        </div>
        <figcaption className="line-key">
          <span>
            <i aria-hidden="true" className="line-sheet" /> A paper on this map, in its group’s
            colour
          </span>
          <span>
            <i aria-hidden="true" className="line-sheet line-work" /> A work these papers cite, not
            on this map
          </span>
          {links !== null && (
            <>
              <span>
                <Thread /> Cited by the sheet you point at or open
              </span>
              <span>
                <Thread dashed /> Cites that sheet
              </span>
            </>
          )}
        </figcaption>
      </figure>
      {noted !== null && (
        <Note
          title={noted.title}
          year={noted.year}
          roles={noted.roles}
          side={noted.side}
          x={noted.x}
          top={noted.top}
          bottom={noted.bottom}
        />
      )}
    </div>
  );
}

function Thread({ dashed = false }: { dashed?: boolean }) {
  return (
    <svg viewBox="0 0 26 12" aria-hidden="true" className="line-thread">
      <path className={dashed ? "line-cited" : "line-cites"} d="M1 11C5 1 21 1 25 11" />
    </svg>
  );
}

function WorkSheet({
  work,
  chosen,
  faint,
  onPick,
  ...pointer
}: {
  work: CitedWork;
  chosen: boolean;
  faint: boolean;
  onPick: () => void;
  onPointerEnter: (e: PointerEvent) => void;
  onPointerLeave: () => void;
}) {
  return (
    <button
      type="button"
      tabIndex={-1}
      aria-label={work.title}
      aria-pressed={work.arxivId === null ? undefined : chosen}
      className="line-sheet line-work"
      data-spot={lineSpot(work.arxivId ?? work.id)}
      data-faint={faint || undefined}
      onClick={onPick}
      {...pointer}
    />
  );
}
