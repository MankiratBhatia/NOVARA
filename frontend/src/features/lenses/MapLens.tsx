import { Check, ChevronDown, X } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { CONCEPT_KINDS, KIND_NAMES } from "../../data/graphModel";
import { yearOptions } from "../../data/landscapeModel";
import { allKindsHidden } from "../../data/mapModel";
import { count } from "../../lib/count";
import { ComparisonBar } from "../map/ComparisonBar";
import { Desk } from "../map/Desk";
import { FindOnMap } from "../map/FindOnMap";
import { HowToRead } from "../map/HowToRead";
import { MapList, SINGLE_SPOT } from "../map/MapList";
import { MapTour } from "../map/MapTour";
import { Notice } from "../map/Notice";
import { tourSteps } from "../map/tourSteps";
import type { MapView } from "../map/useMapView";
import type { LensProps } from "./lensProps";
import { PaperList } from "./PaperList";

/** One of the two panels under the controls. */
type Panel = "guide" | "reach";

/**
 * The Map: papers and the concepts they introduce, use, address or evaluate on, on a desk
 * (features/map) or as a list. Both show the same projection (`data/mapModel.ts`), and so does
 * the Inspector beside them.
 */
export function MapLens({
  slug,
  version,
  view,
  model,
  graph,
  params,
  selection,
  setParams,
}: Omit<LensProps, "select" | "href"> & {
  slug: string;
  version: number | null;
  view: MapView;
}) {
  const { map, comparison, comparing, detail, pick } = view;
  const [panel, setPanel] = useState<Panel | null>(null);
  const panelId = useId();
  const guideButton = useRef<HTMLButtonElement>(null);
  const steps = useMemo(() => tourSteps(map, model), [map, model]);
  const chosen = JSON.stringify(selection);
  const [tour, setTour] = useState<{ at: number; chosen: string } | null>(null);
  // Whoever picks something has left the tour for the map itself; an emptied map has none.
  if (tour !== null && ((selection !== null && tour.chosen !== chosen) || steps.length === 0)) {
    setTour(null);
  }
  const tourAt = tour === null ? null : Math.min(tour.at, steps.length - 1);
  const drawn = (params.view ?? "drawing") === "drawing";
  const noKinds = allKindsHidden(map);
  const root = useRef<HTMLDivElement>(null);

  // Brings what was asked for into view, once it is on the page (the address follows a click).
  const handled = useRef(view.target);
  useEffect(() => {
    const { target } = view;
    if (target === null || handled.current === target) return;
    const el = root.current?.querySelector<HTMLElement>(`[data-spot="${CSS.escape(target.spot)}"]`);
    if (el == null) return;
    handled.current = target;
    if (el.tabIndex === -1 && el.matches("h3")) el.focus({ preventScroll: true });
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ block: "center", behavior: still ? "auto" : "smooth" });
  });

  const compared =
    comparing && comparison !== null && !comparison.a.hiddenByKind && !comparison.b.hiddenByKind
      ? comparison
      : null;
  const openSet = compared?.sets[detail.set] ?? compared?.sets.both;
  const pair = useMemo(
    () =>
      compared === null || openSet === undefined
        ? null
        : { a: compared.a, b: compared.b, paperIds: openSet },
    [compared, openSet],
  );
  const toggle = (next: Panel, label: ReactNode) => (
    <button
      type="button"
      ref={next === "guide" ? guideButton : undefined}
      className="desk-more"
      aria-expanded={panel === next}
      aria-controls={panel === next ? panelId : undefined}
      onClick={() => {
        setPanel(panel === next ? null : next);
      }}
    >
      {label}
      <ChevronDown size={14} aria-hidden="true" />
    </button>
  );

  return (
    <div
      ref={root}
      className={`grid grid-cols-[minmax(0,1fr)] gap-5 ${tourAt === null ? "" : "desk-touring"}`}
    >
      <div className="grid grid-cols-[minmax(0,1fr)] gap-3">
        <div className="desk-bar">
          <div role="group" aria-label="View" className="desk-pills desk-view">
            {(["drawing", "list"] as const).map((v) => (
              <button
                key={v}
                type="button"
                aria-pressed={drawn === (v === "drawing")}
                onClick={() => {
                  if (v === "list") setTour(null);
                  setParams({ view: v });
                }}
              >
                {v === "drawing" ? "Map" : "List"}
              </button>
            ))}
          </div>
          {map.kinds.length > 0 && (
            <div role="group" aria-label="Concepts shown" className="desk-pills">
              {map.kinds.map((kind) => {
                const off = map.hiddenKinds.includes(kind);
                return (
                  <button
                    key={kind}
                    type="button"
                    aria-pressed={!off}
                    onClick={() => {
                      const hidden = new Set(map.hiddenKinds);
                      if (!hidden.delete(kind)) hidden.add(kind);
                      setParams({ hide: CONCEPT_KINDS.filter((k) => hidden.has(k)) });
                    }}
                  >
                    {!off && <Check size={14} aria-hidden="true" />}
                    {KIND_NAMES[kind].many}
                  </button>
                );
              })}
            </div>
          )}
          <div className="desk-pills desk-year">
            <select
              aria-label="Year"
              value={params.year ?? ""}
              onChange={(e) => {
                setParams({ year: e.target.value === "" ? null : Number(e.target.value) });
              }}
            >
              <option value="">All years</option>
              {yearOptions(model, params.year).map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
            {params.year !== null && (
              <button
                type="button"
                aria-label={`Year ${String(params.year)}, clear filter`}
                onClick={() => {
                  setParams({ year: null });
                }}
              >
                <X size={14} aria-hidden="true" />
              </button>
            )}
          </div>
          <FindOnMap
            slug={slug}
            version={version}
            view={view}
            model={model}
            selected={selection !== null}
          />
        </div>
        <div className="desk-found">
          <div className="flex flex-wrap items-baseline gap-x-1.5">
            <p role="status">
              {count(map.paperIds.length, "paper")}
              {params.year !== null && ` from ${String(params.year)}`} ·{" "}
              {count(map.shared.length, "shared concept")}
            </p>
            <span aria-hidden="true">·</span>
            <button
              type="button"
              onClick={() => {
                setTour(null);
                setParams({ view: "list" });
                view.show(SINGLE_SPOT);
              }}
            >
              {count(map.single.length, "single-paper concept")}
            </button>
          </div>
          {toggle("reach", "Which papers are linked?")}
          {toggle("guide", "How to read this map")}
        </div>
        {panel !== null && (
          <div id={panelId} className="desk-panel">
            {panel === "guide" ? (
              <HowToRead
                coverageHref={view.coverageHref}
                onTour={
                  steps.length === 0
                    ? null
                    : () => {
                        setPanel(null);
                        setTour({ at: 0, chosen });
                        if (!drawn) setParams({ view: "drawing" });
                      }
                }
              />
            ) : (
              <Reach view={view} model={model} selection={selection} />
            )}
          </div>
        )}
      </div>

      {noKinds && (
        <Notice
          action="Show all types"
          onAction={() => {
            view.filter({ hide: [] });
          }}
        >
          All concept types are hidden.
        </Notice>
      )}
      {params.year !== null && map.paperIds.length === 0 && (
        <Notice
          action="Show all years"
          onAction={() => {
            view.filter({ year: null });
          }}
        >
          None of these papers is from {params.year}.
        </Notice>
      )}
      {graph.concepts.length === 0 && <p>No concept is recorded for the papers of this map.</p>}

      {comparing && comparison !== null && (
        <ComparisonBar view={view} comparison={comparison} model={model} list={!drawn} />
      )}

      {drawn ? (
        <Desk
          map={map}
          model={model}
          selection={selection}
          compared={pair}
          pull={tourAt === null ? null : (steps[tourAt]?.pull ?? null)}
          select={pick}
        />
      ) : (
        <div className="desk-list">
          <MapList view={view} model={model} graph={graph} selection={selection} />
        </div>
      )}
      <p className="desk-small">
        A program sorted the papers into groups, and a model read the links from their abstracts.
        Most concepts that only one paper mentions are left out.
      </p>
      {tourAt !== null && drawn && (
        <MapTour
          steps={steps}
          at={tourAt}
          onGo={(at) => {
            setTour({ at, chosen });
          }}
          onEnd={() => {
            setTour(null);
            guideButton.current?.focus();
          }}
          onOpen={({ id }) => {
            setTour(null);
            // Closing the Inspector comes back to the tag, not to a card that is gone.
            const tag = `[data-spot="concept:${String(id)}"]`;
            (root.current?.querySelector<HTMLElement>(tag) ?? guideButton.current)?.focus();
            pick({ kind: "concept", id });
          }}
        />
      )}
    </div>
  );
}

/** The papers in view by what links them, each in one of three lists. */
function Reach({
  view: { map, pick },
  model,
  selection,
}: Pick<LensProps, "model" | "selection"> & { view: MapView }) {
  const { shared, single, none } = map.reach;
  const rows: [string, string, readonly string[]][] = [
    ["shared", "linked to a concept that another paper here shares", shared],
    ["single", "linked only to concepts of their own", single],
    ["none", "with no concept shown", none],
  ];
  return (
    <div className="grid gap-2">
      <p className="desk-small">
        Each of the {count(map.paperIds.length, "paper")} in view is in one of these lists. A paper
        without a link is no less important: its links may be hidden, left out or not recorded.
      </p>
      {rows.map(([id, words, ids]) => (
        <details key={id} className="desk-reach">
          <summary>
            <strong>{ids.length}</strong> {words}
          </summary>
          <div className="pt-2 pb-3 pl-6 text-sm">
            {ids.length === 0 ? (
              <p>None.</p>
            ) : (
              <PaperList ids={ids} model={model} selection={selection} select={pick} />
            )}
          </div>
        </details>
      ))}
    </div>
  );
}
