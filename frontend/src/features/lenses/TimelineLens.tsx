import { useQuery } from "@tanstack/react-query";
import { ChevronDown, X } from "lucide-react";
import { useId, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { historyQuery } from "../../api/queries";
import { Failure } from "../../components/ui/Failure";
import { yearOptions } from "../../data/landscapeModel";
import {
  buildTimeline,
  claimsByPaper,
  followed,
  ideasToFollow,
  mapCitations,
  showsCitations,
  type Follow,
} from "../../data/timelineModel";
import { buildWalk, SHORTEST_WALK } from "../../data/timelineWalk";
import { count } from "../../lib/count";
import { capital } from "../map/hands";
import { Notice } from "../map/Notice";
import { yearId } from "../timeline/names";
import { ReadingList, WalkCard } from "../timeline/Walk";
import { YearLine } from "../timeline/YearLine";
import { YearStory } from "../timeline/YearStory";
import type { LensProps } from "./lensProps";
import "../timeline/timeline.css";

const valueOf = (f: Follow | null) =>
  f === null ? "" : `${f.kind}.${String(f.kind === "theme" ? f.rank : f.id)}`;

function followOf(value: string): Follow | null {
  const [kind, id] = value.split(".");
  if (kind === "theme") return { kind, rank: Number(id) };
  return kind === "concept" ? { kind, id: Number(id) } : null;
}

function goTo(year: number) {
  const heading = document.getElementById(yearId(year));
  heading?.focus({ preventScroll: true });
  // jsdom has no scrollIntoView.
  heading?.scrollIntoView?.({ block: "start" });
}

/**
 * The Timeline: every paper of the map in date order with what it says is new, on one line of
 * years with the works these papers cite most. One group or idea can be followed across it, a short walk
 * leads through it, and where enough is known it shows which of its papers cite each other. It
 * says what it is not: the field's output, a ranking of the cited works, or the year an idea was
 * invented.
 */
export function TimelineLens({
  model,
  graph,
  version,
  params,
  selection,
  select,
  setParams,
  href,
}: LensProps) {
  const { doc } = model;
  const { year, follow, cites } = params;
  const history = useQuery(historyQuery(doc.slug, version));
  const only = useMemo(() => followed(follow, model, graph), [follow, model, graph]);
  const whole = useMemo(() => buildTimeline(model, history.data), [model, history.data]);
  const narrowed = only !== null || year !== null;
  const shown = useMemo(
    () => (narrowed ? buildTimeline(model, history.data, only?.paperIds ?? null, year) : whole),
    [narrowed, model, history.data, only, year, whole],
  );
  const claims = useMemo(
    () => (history.data === undefined ? undefined : claimsByPaper(history.data)),
    [history.data],
  );
  const inStory = shown.stops.flatMap((s) => (s.kind === "year" ? [s] : []));
  const papers = [...inStory.flatMap((s) => s.papers), ...shown.undated.papers];
  const works = [...inStory.flatMap((s) => s.works), ...shown.undated.works];
  const ideas = ideasToFollow(graph, follow);

  const offersCitations = showsCitations(history.data);
  const links = useMemo(
    () => (cites && offersCitations ? mapCitations(history.data, only?.paperIds ?? null) : null),
    [cites, offersCitations, history.data, only],
  );

  const walk = useMemo(
    () =>
      history.data === undefined || year !== null
        ? []
        : buildWalk(model, history.data, only?.paperIds ?? null),
    [history.data, year, model, only],
  );
  const offersWalk = walk.length >= SHORTEST_WALK;
  const [listOpen, setListOpen] = useState(false);
  const listId = useId();
  const listButton = useRef<HTMLButtonElement>(null);
  // The walk is the one it was started on: following something else, or one year, ends it.
  const [walking, setWalking] = useState<{ at: number; on: typeof walk } | null>(null);
  if (walking !== null && walking.on !== walk) setWalking(null);
  const at = walking?.at ?? null;

  /** Another stop. A paper that is open gives way to the next one, so the two never disagree. */
  const walkTo = (next: number) => {
    setWalking({ at: next, on: walk });
    if (selection === null) return;
    const arxivId = walk[next]?.arxivId ?? null;
    if (arxivId === null) setParams({ paper: null, span: null, concept: null, theme: null });
    else select({ kind: "paper", arxivId });
  };

  return (
    <div className={`grid grid-cols-[minmax(0,1fr)] gap-5 ${at === null ? "" : "desk-touring"}`}>
      <div className="desk-bar">
        <div className="desk-pills desk-year desk-follow">
          <select
            aria-label="Follow one group or idea"
            value={only === null ? "" : valueOf(follow)}
            onChange={(e) => {
              setParams({ follow: followOf(e.target.value) });
            }}
          >
            <option value="">Follow a group or an idea</option>
            <optgroup label="Groups">
              {model.themes.map((t) => (
                <option key={t.rank} value={valueOf({ kind: "theme", rank: t.rank })}>
                  {capital(model.shortTitle.get(t.id) ?? t.title)}
                </option>
              ))}
            </optgroup>
            {ideas.length > 0 && (
              <optgroup label="Ideas">
                {ideas.map((c) => (
                  <option key={c.id} value={valueOf({ kind: "concept", id: c.id })}>
                    {c.label}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
          {only !== null && (
            <button
              type="button"
              aria-label={`Following ${only.name}, show every paper`}
              onClick={() => {
                setParams({ follow: null });
              }}
            >
              <X size={14} aria-hidden="true" />
            </button>
          )}
        </div>
        <div className="desk-pills desk-year">
          <select
            aria-label="Year"
            value={year ?? ""}
            onChange={(e) => {
              setParams({ year: e.target.value === "" ? null : Number(e.target.value) });
            }}
          >
            <option value="">All years</option>
            {yearOptions(model, year).map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
          {year !== null && (
            <button
              type="button"
              aria-label={`Year ${String(year)}, clear filter`}
              onClick={() => {
                setParams({ year: null });
              }}
            >
              <X size={14} aria-hidden="true" />
            </button>
          )}
        </div>
        {offersCitations && (
          <div className="desk-pills">
            <button
              type="button"
              aria-pressed={cites}
              onClick={() => {
                setParams({ cites: !cites });
              }}
            >
              Who cites whom
            </button>
          </div>
        )}
        <div className="desk-found">
          <p role="status">
            {only === null
              ? count(papers.length, "paper")
              : `${capital(only.name)}: ${String(papers.length)} of ${count(doc.papers.length, "paper")}`}
            {works.length > 0 && `, and ${count(works.length, "work")} they cite`}
          </p>
          {offersWalk && (
            <button
              type="button"
              ref={listButton}
              className="desk-more"
              aria-expanded={listOpen}
              aria-controls={listOpen ? listId : undefined}
              onClick={() => {
                setListOpen(!listOpen);
              }}
            >
              Where to start reading
              <ChevronDown size={14} aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {offersWalk && listOpen && (
        <div id={listId} className="desk-panel">
          <ReadingList
            stops={walk}
            followed={only === null ? null : capital(only.name)}
            selection={selection}
            select={select}
            onWalk={() => {
              setListOpen(false);
              walkTo(0);
            }}
          />
        </div>
      )}

      {follow !== null && only === null && (
        <Notice
          action="Show every paper"
          onAction={() => {
            setParams({ follow: null });
          }}
        >
          The address asks to follow a group or an idea that is not on this map.
        </Notice>
      )}

      <YearLine
        timeline={whole}
        links={links}
        lit={
          at !== null
            ? {
                papers: new Set(walk.map((s) => s.id)),
                works: new Set(
                  whole.stops
                    .flatMap((s) => (s.kind === "year" ? s.works : []))
                    .filter((w) => walk.some((s) => s.id === (w.arxivId ?? w.id)))
                    .map((w) => w.id),
                ),
                years: new Set(inStory.map((s) => s.year)),
              }
            : narrowed
              ? {
                  papers: new Set(papers.map((p) => p.paper_id)),
                  works: new Set(works.map((w) => w.id)),
                  years: new Set(inStory.map((s) => s.year)),
                }
              : null
        }
        model={model}
        selection={selection}
        select={select}
        goTo={goTo}
      />

      {history.data === undefined ? (
        history.error !== null && !history.isPending ? (
          <div className="grid gap-2">
            <p>The papers are all here, without what they say is new and the works they cite.</p>
            <Failure error={history.error} onRetry={() => void history.refetch()} />
          </div>
        ) : (
          <p role="status" className="desk-small">
            Loading what each paper says is new, and the works they cite…
          </p>
        )
      ) : (
        <p className="desk-small">
          Works the papers cite: NOVARA has the reference lists of {shown.listed} of{" "}
          {only === null ? "the" : "these"}{" "}
          {count(only?.paperIds.size ?? doc.papers.length, "paper")}, and the lists (from OpenAlex)
          have gaps, so every count is the least it can be. It is not a ranking: some of these works
          are general tools, not where the topic began.
        </p>
      )}

      {links !== null && (
        <p className="desk-small">
          {links.length === 0
            ? "None of these papers is known to cite another."
            : `${count(links.length, "citation")} between these papers ${links.length === 1 ? "is" : "are"} in the lists NOVARA has; there may be more. Each says that one paper cites the other, not that it came from it. A paper can cite a later one, because papers are revised.`}
        </p>
      )}

      {papers.length === 0 && (
        <p>
          {year === null
            ? "None of these papers has a stated year."
            : `None of these papers is from ${String(year)}.`}
        </p>
      )}
      <YearStory
        timeline={shown}
        claims={claims}
        links={links}
        graph={graph}
        model={model}
        selection={selection}
        select={select}
        papersHref={only === null ? (y) => href({ year: y }, "papers") : null}
      />

      <div className="grid gap-2 border-t border-line pt-4">
        <p className="desk-small">
          What is new is the paper’s own claim, put shortly by a model from the sentence under it.
          NOVARA has not judged whether it is right.
        </p>
        <p className="desk-small">
          These are the {count(doc.papers.length, "paper")} chosen for this map, not everything
          published. NOVARA prefers recent papers, so later years look fuller than they were. An
          idea is listed in the year of the first of these papers that mentions it. It may be much
          older than that. <Link to={href({}, "coverage")}>How these papers were chosen</Link>
        </p>
      </div>
      {at !== null && (
        <WalkCard
          stops={walk}
          at={at}
          onGo={walkTo}
          onEnd={() => {
            setWalking(null);
            listButton.current?.focus();
          }}
          onOpen={(arxivId) => {
            select({ kind: "paper", arxivId });
          }}
        />
      )}
    </div>
  );
}
