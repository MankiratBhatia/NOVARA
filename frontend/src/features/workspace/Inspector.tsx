import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { paperQuery } from "../../api/queries";
import { Modal } from "../../components/ui/Modal";
import type { GraphModel } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import { Button, Eyebrow, IconButton, Swatch } from "../../design/primitives";
import { themeSwatch } from "../../design/classes";
import { capital } from "../map/hands";
import { ComparisonDetail } from "../map/ComparisonDetail";
import { MapConceptDetail, MapGroupDetail, MapPaperDetail } from "../map/MapDetail";
import { Notice } from "../map/Notice";
import { presentPlace, returnTo } from "../map/place";
import type { DetailState, MapPatch, MapView } from "../map/useMapView";
import { FollowButton, TimelinePaperDetail, type TimelineView } from "../timeline/TimelineDetail";
import { PaperEvidence } from "./PaperEvidence";
import { ConceptDetail, ThemeDetail } from "./SelectionDetail";
import type { Selection } from "./workspaceUrl";

interface Described {
  eyebrow: string;
  title: string;
  /** The stored title, when the one above is its short form. */
  full?: string;
  /** The theme's colour, for a theme. */
  swatch: string | null;
}

/**
 * What the selection is, in words the API supports: a paper's title (from the landscape
 * document, else from the paper's own detail, since a quoted paper need not be on the map), a
 * theme's title, a concept's label. Until one of them arrives (or for an id none holds) the
 * identifier is shown instead; nothing is guessed.
 */
function describe(
  selection: Selection,
  model: LandscapeModel | undefined,
  graph: GraphModel | undefined,
  paperTitle: string | undefined,
): Described {
  switch (selection.kind) {
    case "paper": {
      const onMap = model?.paperById.has(selection.arxivId) === true;
      return {
        eyebrow: `Paper · arXiv:${selection.arxivId}${
          model === undefined ? "" : onMap ? " · on the map" : " · stored, not on the map"
        }`,
        title:
          model?.paperById.get(selection.arxivId)?.title ??
          paperTitle ??
          `arXiv:${selection.arxivId}`,
        swatch: null,
      };
    }
    case "concept": {
      let label = graph?.conceptById.get(selection.id)?.label;
      for (const theme of label === undefined ? (model?.themes ?? []) : []) {
        const at = theme.concept_ids.indexOf(selection.id);
        if (at >= 0) {
          label = theme.concept_labels[at];
          break;
        }
      }
      return {
        eyebrow: "Concept",
        title: label ?? `Concept ${String(selection.id)}`,
        swatch: null,
      };
    }
    case "theme": {
      const theme = model?.themeByRank.get(selection.rank);
      return {
        eyebrow: `Theme ${String(selection.rank)}`,
        title: theme?.title ?? `Theme ${String(selection.rank)}`,
        swatch: theme === undefined ? null : themeSwatch(theme.rank),
      };
    }
  }
}

/** On the Map and the Timeline a group has its short name, and a comparison names both. */
function describeOnDesk(
  selection: Selection,
  model: LandscapeModel,
  view: MapView | null,
): Described | null {
  if (view?.comparing === true && view.comparison !== null) {
    const { a, b } = view.comparison;
    return { eyebrow: "Comparison", title: `${a.label} and ${b.label}`, swatch: null };
  }
  const theme = selection.kind === "theme" ? model.themeByRank.get(selection.rank) : undefined;
  if (theme === undefined) return null;
  const title = capital(model.shortTitle.get(theme.id) ?? theme.title);
  return {
    eyebrow: `Group ${String(theme.rank)}`,
    title,
    full: title.toLowerCase() === theme.title.toLowerCase() ? undefined : theme.title,
    swatch: themeSwatch(theme.rank),
  };
}

/** What the open problems quote from this paper, as stored. */
function problemQuotes(model: LandscapeModel | undefined, arxivId: string): string[] {
  return (model?.doc.open_problems ?? [])
    .flatMap((p) => p.members)
    .filter((m) => m.paper_id === arxivId)
    .map((m) => m.quote);
}

function Body({
  slug,
  version,
  selection,
  model,
  graph,
  markProblems,
  waiting,
  mapView,
  timeline,
  select,
  onClose,
  closeRef,
}: {
  slug: string;
  version: number | null;
  selection: Selection;
  model: LandscapeModel | undefined;
  graph: GraphModel | undefined;
  markProblems: boolean;
  /** Beside the Map, before its view state is there. */
  waiting: boolean;
  mapView: MapView | null;
  timeline: TimelineView | null;
  select: (selection: Selection) => void;
  onClose: () => void;
  closeRef?: React.Ref<HTMLButtonElement>;
}) {
  const paperId = selection.kind === "paper" ? selection.arxivId : null;
  // Shares the cache entry PaperEvidence reads; asks nothing for a concept or a theme.
  const paper = useQuery({ ...paperQuery(paperId ?? ""), enabled: paperId !== null });
  const { eyebrow, title, full, swatch } =
    (model !== undefined && (mapView !== null || timeline !== null)
      ? describeOnDesk(selection, model, mapView)
      : null) ?? describe(selection, model, graph, paper.data?.paper.title);
  const onMap =
    mapView !== null && model !== undefined && graph !== undefined
      ? {
          view: mapView,
          model,
          graph,
          open: (next: Selection, patch?: MapPatch, detail?: Partial<DetailState>) => {
            mapView.open(next, presentPlace(), patch, detail);
          },
        }
      : null;
  const canFollow =
    selection.kind === "theme"
      ? model?.themeByRank.has(selection.rank) === true
      : selection.kind === "concept" && graph?.conceptById.has(selection.id) === true;
  return (
    <div className="min-w-0">
      {/* It stays in sight however far down the abstract the reader is. */}
      {mapView?.back != null && (
        <div className="inspector-back sticky z-10 bg-raised">
          <Button size="sm" variant="ghost" onClick={mapView.back.go} className="max-w-full">
            <ArrowLeft size={14} aria-hidden="true" className="flex-none" />
            <span className="truncate">Back to {mapView.back.label}</span>
          </Button>
        </div>
      )}
      <div className="inspector-body grid content-start gap-3">
        <div className="flex items-start justify-between gap-3">
          <div className="grid min-w-0 gap-1">
            <Eyebrow>{eyebrow}</Eyebrow>
            <h2 className="flex items-baseline gap-2 text-lg leading-snug font-semibold [overflow-wrap:anywhere]">
              {swatch !== null && <Swatch className={swatch} />}
              <span>{title}</span>
            </h2>
            {full !== undefined && (
              <p className="text-sm [overflow-wrap:anywhere] text-muted">Full name: {full}</p>
            )}
          </div>
          <IconButton ref={closeRef} label="Close inspector" onClick={onClose} data-autofocus="">
            <X size={16} aria-hidden="true" />
          </IconButton>
        </div>
        {mapView?.comparisonMissing === true && (
          <Notice
            action="Leave it out"
            onAction={() => {
              mapView.filter({ compare: null });
            }}
          >
            The address asks for a comparison of concepts that are not both on this map.
          </Notice>
        )}
        {timeline !== null && canFollow && selection.kind !== "paper" && (
          <FollowButton
            view={timeline}
            what={
              selection.kind === "theme"
                ? { kind: "theme", rank: selection.rank }
                : { kind: "concept", id: selection.id }
            }
          />
        )}
        {onMap !== null ? (
          onMap.view.comparing && onMap.view.comparison !== null ? (
            <ComparisonDetail
              comparison={onMap.view.comparison}
              slug={slug}
              version={version}
              view={onMap.view}
              model={onMap.model}
              select={onMap.open}
            />
          ) : selection.kind === "paper" ? (
            <MapPaperDetail selection={selection} slug={slug} version={version} {...onMap} />
          ) : selection.kind === "concept" ? (
            <MapConceptDetail id={selection.id} slug={slug} version={version} {...onMap} />
          ) : (
            <MapGroupDetail rank={selection.rank} {...onMap} />
          )
        ) : waiting && selection.kind === "concept" ? (
          <p role="status" className="text-sm text-muted">
            Loading the landscape…
          </p>
        ) : timeline !== null && selection.kind === "paper" ? (
          <TimelinePaperDetail
            selection={selection}
            slug={slug}
            version={version}
            model={model}
            graph={graph}
            select={select}
          />
        ) : selection.kind === "paper" ? (
          <PaperEvidence
            slug={slug}
            version={version}
            arxivId={selection.arxivId}
            span={selection.span ?? null}
            problems={markProblems ? problemQuotes(model, selection.arxivId) : []}
            graph={graph}
            select={select}
          />
        ) : selection.kind === "concept" ? (
          <ConceptDetail
            id={selection.id}
            slug={slug}
            version={version}
            model={model}
            graph={graph}
            select={select}
          />
        ) : (
          <ThemeDetail rank={selection.rank} model={model} graph={graph} select={select} />
        )}
      </div>
    </div>
  );
}

/**
 * The Inspector. As a pane (720 px and wider) it is a non-modal region: the page behind it stays
 * usable, Escape and the close button close it, and focus moves in on open and back on close.
 * Below 720 px it is a bottom sheet on the native dialog: a real focus trap, the page behind it
 * inert, Escape and a drag handle's worth of space to see it is a sheet (R3 finding 5).
 */
export function Inspector({
  slug,
  version = null,
  selection,
  onClose,
  select,
  model,
  graph,
  markProblems = false,
  onMap = false,
  mapView = null,
  timeline = null,
  variant = "pane",
}: {
  slug: string;
  /** The landscape version shown; null for the current one. */
  version?: number | null;
  selection: Selection;
  onClose: () => void;
  /** Shows another paper, concept or theme in place of this one. */
  select: (selection: Selection) => void;
  model?: LandscapeModel;
  graph?: GraphModel;
  /** Highlights the words listed under Open problems in a paper's abstract. */
  markProblems?: boolean;
  /** Beside the Map, whose own view state follows once the landscape is loaded. */
  onMap?: boolean;
  /** The Map's view state; every other lens shows the whole topic. */
  mapView?: MapView | null;
  /** Beside the Timeline: what it follows. */
  timeline?: TimelineView | null;
  variant?: "pane" | "sheet";
}) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  // The opener is what had focus when the Inspector first rendered (before the sheet's dialog
  // or the pane takes it). Closing gives focus back to it if it is still there. The sheet needs
  // this too: it is removed with its dialog still open, so the browser never restores focus.
  const [opener] = useState(() => document.activeElement);
  useEffect(() => {
    if (variant === "pane") closeRef.current?.focus();
    return () => {
      if (opener instanceof HTMLElement && opener !== document.body && opener.isConnected) {
        opener.focus();
      }
    };
  }, [variant, opener]);

  // Following a link inside the Inspector removes that link: focus goes to the new content's
  // top instead of being lost. Focus elsewhere on the page is left alone.
  const comparing = mapView?.comparing === true;
  const subject = comparing
    ? `comparison ${String(mapView.comparison?.a.id)}.${String(mapView.comparison?.b.id)}`
    : selection.kind === "paper"
      ? selection.arxivId
      : `${selection.kind} ${String(selection.kind === "theme" ? selection.rank : selection.id)}`;
  useEffect(() => {
    if (document.activeElement === null || document.activeElement === document.body) {
      closeRef.current?.focus();
    }
  }, [subject]);

  // On the Map, what is opened starts at its top, and what is returned to is where it was left.
  const scroller = useRef<HTMLElement | null>(null);
  const place = mapView?.place ?? null;
  useEffect(() => {
    if (onMap && scroller.current !== null) returnTo(scroller.current, place);
  }, [onMap, subject, place]);

  useEffect(() => {
    if (variant !== "pane") return;
    function onKeyDown(event: KeyboardEvent) {
      // A modal dialog (the palette, a sheet) has its own Escape.
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (document.querySelector("dialog[open]") !== null) return;
      onCloseRef.current();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [variant]);

  if (variant === "sheet") {
    return (
      <Modal open onClose={onClose} label="Inspector" placement="bottom">
        <div
          ref={(el) => {
            scroller.current = el;
          }}
          className="grid max-h-[72dvh] gap-2 overflow-y-auto px-4 pt-2 pb-5"
        >
          <span aria-hidden="true" className="mx-auto h-1 w-10 rounded-full bg-line" />
          <Body
            // On the Map nothing of the last view (an open picker, its focus) stays behind.
            key={onMap ? subject : undefined}
            slug={slug}
            version={version}
            selection={selection}
            model={model}
            graph={graph}
            markProblems={markProblems}
            waiting={onMap && mapView === null}
            mapView={mapView}
            timeline={timeline}
            select={select}
            onClose={onClose}
            closeRef={closeRef}
          />
        </div>
      </Modal>
    );
  }

  return (
    <aside
      ref={scroller}
      aria-label="Inspector"
      className="inspector fixed inset-y-0 right-0 z-40 w-[360px] overflow-y-auto border-l border-line bg-raised p-4 shadow-raised min-[1100px]:static min-[1100px]:z-auto min-[1100px]:w-auto min-[1100px]:shadow-none"
    >
      <Body
        key={onMap ? subject : undefined}
        slug={slug}
        version={version}
        selection={selection}
        model={model}
        graph={graph}
        markProblems={markProblems}
        waiting={onMap && mapView === null}
        mapView={mapView}
        timeline={timeline}
        select={select}
        onClose={onClose}
        closeRef={closeRef}
      />
    </aside>
  );
}
