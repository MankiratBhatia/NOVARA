import type { WalkStop } from "../../data/timelineWalk";
import { Button } from "../../design/primitives";
import { PickButton } from "../lenses/PickButton";
import { TourCard } from "../map/TourCard";
import type { Selection } from "../workspace/workspaceUrl";
import { CLAIM_NAMES, lineSpot, storySpot } from "./names";

/** The walk as a reading list, with the way into it stop by stop. */
export function ReadingList({
  stops,
  followed,
  selection,
  select,
  onWalk,
}: {
  stops: readonly WalkStop[];
  /** The group or idea it is made for; null for the whole map. */
  followed: string | null;
  selection: Selection | null;
  select: (selection: Selection) => void;
  onWalk: () => void;
}) {
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <p className="max-w-[60ch] min-w-0 flex-1 basis-64">
          {followed === null ? "A short way into the topic" : `A short way into ${followed}`}, in
          the order of the years: {stops.length} things to read, and why each one is here.
        </p>
        <Button size="sm" variant="primary" onClick={onWalk}>
          Walk through them
        </Button>
      </div>
      <ol className="walk-list">
        {stops.map((stop) => {
          const { arxivId } = stop;
          return (
            <li key={stop.id}>
              <span className="walk-year">{stop.year ?? "No year"}</span>
              <div className="grid min-w-0 gap-0.5">
                {arxivId === null ? (
                  <span className="story-title">{stop.title}</span>
                ) : (
                  <PickButton
                    className="story-title"
                    pressed={selection?.kind === "paper" && selection.arxivId === arxivId}
                    onClick={() => {
                      select({ kind: "paper", arxivId });
                    }}
                  >
                    {stop.title}
                  </PickButton>
                )}
                <p className="text-sm text-muted">{stop.why}</p>
              </div>
            </li>
          );
        })}
      </ol>
      <p className="desk-small">
        Picked by rules, not by a person, from the papers on this map and the works they cite: what
        at least half of them cite, the survey they cite most, and one paper for each period. Where
        citations do not decide, the closest match to the topic is taken. It is a way in, not a list
        of the best papers.
      </p>
    </div>
  );
}

/** One stop of the walk, pointed out on the line of years or, where there is none, in the story. */
export function WalkCard({
  stops,
  at,
  onGo,
  onEnd,
  onOpen,
}: {
  stops: readonly WalkStop[];
  at: number;
  onGo: (at: number) => void;
  onEnd: () => void;
  onOpen: (arxivId: string) => void;
}) {
  const stop = stops[at];
  if (stop === undefined) return null;
  const { arxivId, claim } = stop;
  return (
    <TourCard
      label="Walk through the years"
      word="Stop"
      at={at}
      of={stops.length}
      spot={lineSpot(stop.id)}
      narrowSpot={storySpot(stop.id)}
      wideOnly=".line-grid"
      title={stop.title}
      onGo={onGo}
      onEnd={onEnd}
      endLabel="End walk"
      action={
        arxivId !== null && (
          <Button
            size="sm"
            onClick={() => {
              onOpen(arxivId);
            }}
          >
            Open it
          </Button>
        )
      }
    >
      <p className="text-muted">
        {stop.year ?? "Year not stated"}. {stop.why}
      </p>
      {claim !== null && (
        <p className="[overflow-wrap:anywhere]">
          <span className="text-muted">{CLAIM_NAMES[claim.field]}:</span> {claim.text}
        </p>
      )}
    </TourCard>
  );
}
