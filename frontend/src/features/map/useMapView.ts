import { useCallback, useMemo, useState } from "react";
import type { GraphModel } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import {
  compareConcepts,
  mapModel,
  type CompareSet,
  type Comparison,
  type FilterPatch,
  type MapModel,
} from "../../data/mapModel";
import type { useWorkspaceView } from "../workspace/useWorkspaceView";
import type { Pair, Selection } from "../workspace/workspaceUrl";

/** How the Inspector's present view is set; it comes back with the view. */
export interface DetailState {
  /** Every year, although the map keeps one. */
  all: boolean;
  /** Only the papers with this relation. */
  relation: string | null;
  /** The comparison's open set. */
  set: CompareSet;
  /** The papers whose sentences are open in the comparison. */
  open: readonly string[];
}
const FRESH: DetailState = { all: false, relation: null, set: "both", open: [] };

/** Where the reader was in the Inspector: how far down, and on which button. */
export interface Place {
  scroll: number;
  /** The button's name, and which of the buttons with that name it was. */
  button: { name: string; nth: number } | null;
}

interface Step {
  key: string;
  selection: Selection;
  compare: Pair | null;
  detail: DetailState;
  label: string;
  place: Place;
}
interface Entry {
  key: string;
  detail: DetailState;
  steps: readonly Step[];
  /** Set when this view was returned to. */
  place: Place | null;
}

const STEPS = 10;
export interface MapPatch extends FilterPatch {
  compare?: Pair | null;
}

/** Something to bring into view on the page, by its `data-spot`. A new object asks again. */
export interface Target {
  spot: string;
}

export interface MapView {
  map: MapModel;
  /** The comparison in the address, when both its concepts are on this map. */
  comparison: Comparison | null;
  /** The Inspector shows the comparison itself, not something opened from it. */
  comparing: boolean;
  /** The address names a comparison this map cannot make. */
  comparisonMissing: boolean;
  detail: DetailState;
  setDetail: (patch: Partial<DetailState>) => void;
  /** From the page: starts afresh, with nothing to go back to. */
  pick: (next: Selection, patch?: MapPatch) => void;
  /** From inside the Inspector: remembers the way back. */
  open: (next: Selection, place: Place, patch?: MapPatch, detail?: Partial<DetailState>) => void;
  /** Another second concept in the open comparison: it takes the place of the last one. */
  replace: (pair: Pair, patch?: FilterPatch) => void;
  back: { label: string; go: () => void } | null;
  /** Where to put the reader after going back. */
  place: Place | null;
  filter: (patch: MapPatch) => void;
  target: Target | null;
  show: (spot: string) => void;
  /** The Coverage lens, with nothing selected. */
  coverageHref: string;
}

/** A paper keeps its key whichever of its sentences is marked. */
function keyOf(base: string, selection: Selection | null, compare: Pair | null): string {
  if (selection === null) return base;
  switch (selection.kind) {
    case "paper":
      return `${base} paper ${selection.arxivId}`;
    case "theme":
      return `${base} group ${String(selection.rank)}`;
    case "concept":
      return compare?.[0] === selection.id
        ? `${base} compare ${compare.join(".")}`
        : `${base} concept ${String(selection.id)}`;
  }
}

/**
 * The Map's own view state on top of the workspace's: its projection, its comparison and the
 * way back through the Inspector. The address stays the one record of what is selected; the way
 * back lives in memory, belongs to the selection it was made for, and is dropped with it, so
 * closing, another topic or a link from outside never shows one.
 */
export function useMapView({
  on,
  slug,
  model,
  graph,
  view,
}: {
  /** False on every other lens: nothing is worked out there. */
  on: boolean;
  slug: string;
  model: LandscapeModel | undefined;
  graph: GraphModel | undefined;
  view: ReturnType<typeof useWorkspaceView>;
}): MapView | null {
  const { params, selection, select, setParams } = view;
  const { year, hide, compare } = params;
  const map = useMemo(
    () =>
      on && model !== undefined && graph !== undefined
        ? mapModel(graph, model, { hiddenKinds: new Set(hide), year })
        : null,
    [on, model, graph, hide, year],
  );

  // The view being left and the one being opened: the address follows a moment later.
  const [entries, setEntries] = useState<readonly Entry[]>([]);
  const [target, setTarget] = useState<Target | null>(null);
  const base = `${slug} ${String(params.version)}`;
  // Closed, another lens, topic or version: the way back ends there, for good.
  if (
    entries.length > 0 &&
    (!on || selection === null || entries.some((e) => !e.key.startsWith(`${base} `)))
  ) {
    setEntries([]);
  }
  const key = keyOf(base, selection, compare);
  const entry = entries.find((e) => e.key === key) ?? {
    key,
    detail: FRESH,
    steps: [],
    place: null,
  };

  const comparison = useMemo(
    () => (map === null ? null : compareConcepts(map, compare, entry.detail.all)),
    [map, compare, entry.detail.all],
  );
  const show = useCallback((spot: string) => {
    setTarget({ spot });
  }, []);
  if (map === null || model === undefined) return null;

  const comparing =
    comparison !== null && selection?.kind === "concept" && selection.id === comparison.a.id;

  const labelOf = (at: Selection): string => {
    switch (at.kind) {
      case "paper":
        return model.paperById.get(at.arxivId)?.title ?? `arXiv:${at.arxivId}`;
      case "theme": {
        const theme = model.themeByRank.get(at.rank);
        return (theme && model.shortTitle.get(theme.id)) ?? `group ${String(at.rank)}`;
      }
      case "concept":
        return comparing ? "comparison" : (map.conceptById.get(at.id)?.label ?? "the concept");
    }
  };
  /** A paper keeps the comparison it may have been opened from; anything else ends it. */
  const compareAfter = (next: Selection, patch: MapPatch): Pair | null =>
    patch.compare !== undefined ? patch.compare : next.kind === "paper" ? compare : null;

  const last = entry.steps.at(-1);
  const goBack = (step: Step) => {
    setEntries([
      entry,
      { key: step.key, detail: step.detail, steps: entry.steps.slice(0, -1), place: step.place },
    ]);
    select(step.selection, { compare: step.compare });
  };
  return {
    map,
    comparison,
    comparing,
    comparisonMissing: compare !== null && comparison === null,
    detail: entry.detail,
    setDetail: (patch) => {
      setEntries([{ ...entry, detail: { ...entry.detail, ...patch }, place: null }]);
    },
    pick: (next, patch = {}) => {
      const pair = compareAfter(next, patch);
      setEntries([]);
      select(next, { ...patch, compare: pair });
    },
    replace: (pair, patch = {}) => {
      const next: Selection = { kind: "concept", id: pair[0] };
      const detail = { ...FRESH, all: entry.detail.all };
      setEntries([{ key: keyOf(base, next, pair), detail, steps: entry.steps, place: null }]);
      select(next, { ...patch, compare: pair });
    },
    open: (next, place, patch = {}, detail = {}) => {
      const pair = compareAfter(next, patch);
      const nextKey = keyOf(base, next, pair);
      if (nextKey !== key && selection !== null) {
        const step = {
          key,
          selection,
          compare,
          detail: entry.detail,
          label: labelOf(selection),
          place,
        };
        const steps = [...entry.steps, step];
        // Opening something already on the way back returns to it rather than going round.
        const before = steps.findIndex((s) => s.key === nextKey);
        setEntries([
          entry,
          {
            key: nextKey,
            detail: { ...FRESH, ...detail },
            steps: (before < 0 ? steps : steps.slice(0, before)).slice(-STEPS),
            place: null,
          },
        ]);
      }
      select(next, { ...patch, compare: pair });
    },
    back:
      last !== undefined
        ? {
            label: last.label,
            go: () => {
              goBack(last);
            },
          }
        : // A paper read from a comparison still leads back to it after a reload.
          comparison !== null && !comparing && selection !== null
          ? {
              label: "comparison",
              go: () => {
                setEntries([]);
                select({ kind: "concept", id: comparison.a.id }, { compare });
              },
            }
          : null,
    place: entry.place,
    filter: (patch) => {
      setParams(patch);
    },
    target,
    show,
    coverageHref: view.href({ paper: null, span: null, concept: null, theme: null }, "coverage"),
  };
}
