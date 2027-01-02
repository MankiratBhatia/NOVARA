import { useQuery } from "@tanstack/react-query";
import { ListFilter, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ComponentType } from "react";
import { landscapeQuery } from "../../api/queries";
import type { TopicSummary } from "../../api/types";
import { Failure } from "../../components/ui/Failure";
import { Modal } from "../../components/ui/Modal";
import { buildGraphModel } from "../../data/graphModel";
import { buildLandscapeModel } from "../../data/landscapeModel";
import { Button, Eyebrow, IconButton } from "../../design/primitives";
import { rememberOpened } from "../../lib/recent";
import { useMediaQuery, WIDE } from "../../lib/useMediaQuery";
import { SignatureStrip } from "../../visuals/charts";
import { LearnLens } from "../learn/LearnLens";
import { CoverageLens } from "../lenses/CoverageLens";
import type { LensProps } from "../lenses/lensProps";
import { MapLens } from "../lenses/MapLens";
import { OverviewLens } from "../lenses/OverviewLens";
import { PapersLens } from "../lenses/PapersLens";
import { ProblemsLens } from "../lenses/ProblemsLens";
import { ThemesLens } from "../lenses/ThemesLens";
import { TimelineLens } from "../lenses/TimelineLens";
import { topicTitle } from "../map/hands";
import { useMapView } from "../map/useMapView";
import { Inspector } from "./Inspector";
import { LENS_INFO, STAGE_NAMES } from "./lenses";
import { LensRail } from "./LensRail";
import { ThemeKey } from "./ThemeKey";
import { useWorkspaceView } from "./useWorkspaceView";
import type { Lens } from "./workspaceUrl";

/** The analysis lenses but the Map, which has view state of its own. */
const DOCUMENT_LENSES: Partial<Record<Lens, ComponentType<LensProps>>> = {
  overview: OverviewLens,
  themes: ThemesLens,
  timeline: TimelineLens,
  papers: PapersLens,
  problems: ProblemsLens,
  coverage: CoverageLens,
};

/**
 * The workspace frame (R5.1): a header band with the landscape's context, the rail (lenses by
 * learning stage, the theme key, the filters), the lens canvas and the Inspector. The rail is a
 * column from 720 px; below that the lenses are a row under the header and the key opens as a
 * sheet. A lens that is not built yet says so.
 */
export function WorkspaceLayout({
  slug,
  lens,
  topic,
}: {
  slug: string;
  lens: Lens;
  topic: TopicSummary;
}) {
  const view = useWorkspaceView(slug);
  const wide = useMediaQuery(WIDE);
  // The Atlas's "Your work" lists what this browser opened (local only).
  useEffect(() => {
    rememberOpened(slug);
  }, [slug]);
  const [keyOpen, setKeyOpen] = useState(false);
  const info = LENS_INFO.find((l) => l.id === lens);
  const current = view.params.version === null || view.params.version === topic.version;

  // The current version is asked for without `?version`, so it shares one cache entry.
  const version = current ? null : view.params.version;
  const doc = useQuery(landscapeQuery(slug, version));
  const model = useMemo(
    () => (doc.data === undefined ? undefined : buildLandscapeModel(doc.data)),
    [doc.data],
  );
  const graph = useMemo(
    () => (model === undefined ? undefined : buildGraphModel(model.doc.graph, model)),
    [model],
  );
  const DocumentLens = DOCUMENT_LENSES[lens];
  const mapView = useMapView({ on: lens === "map", slug, model, graph, view });
  // The Map and the Timeline have the landing page's look: a menu on top in place of the rail,
  // and controls of their own.
  const onMap = lens === "map";
  const desk = onMap || lens === "timeline";

  // Changing between the two frames replaces the links that led here, and the focus with them: it
  // goes to this screen's link in the new one. A frame later, when the palette's dialog is closed.
  const frame = useRef<HTMLDivElement>(null);
  const drawn = useRef(desk);
  useEffect(() => {
    if (drawn.current === desk) return;
    drawn.current = desk;
    const wait = requestAnimationFrame(() => {
      if (document.activeElement !== null && document.activeElement !== document.body) return;
      frame.current
        ?.querySelector<HTMLElement>('nav a[aria-current="page"]')
        ?.focus({ preventScroll: true });
    });
    return () => {
      cancelAnimationFrame(wait);
    };
  }, [desk]);

  const key = (
    <ThemeKey
      model={model}
      status={{ pending: doc.isPending, error: doc.error }}
      onRetry={() => void doc.refetch()}
      params={view.params}
      selection={view.selection}
      onSelect={(selection) => {
        setKeyOpen(false);
        view.select(selection);
      }}
      onClearYear={() => {
        view.setParams({ year: null });
      }}
    />
  );

  const years = model?.years ?? [];
  const span =
    years.length === 0
      ? null
      : `${String(years[0]?.year)}–${String(years[years.length - 1]?.year)}`;

  return (
    <div ref={frame} className="flex flex-1 flex-col">
      {desk ? (
        <header className="desk-head">
          <LensRail current={lens} hrefFor={view.href} menu />
          <div>
            <h1>{topicTitle(topic.topic)}</h1>
            <p className="desk-lede">
              {current ? topic.paper_count : "The"} papers
              {model !== undefined && (
                <>
                  {span !== null && <> from {span.replace("–", " to ")}</>}, sorted into{" "}
                  {model.themes.length} groups
                </>
              )}
              .{" "}
              {onMap
                ? "Pick a concept to pull out every paper that is linked to it."
                : "See what each one says is new, and the works they cite most."}
            </p>
          </div>
        </header>
      ) : (
        <header className="grid grid-cols-[minmax(0,1fr)] gap-1 border-b border-line bg-surface px-4 pt-4 min-[720px]:px-(--pad) min-[720px]:pb-4">
          <Eyebrow>Landscape</Eyebrow>
          <h1 className="text-2xl leading-tight font-bold min-[720px]:text-[28px]">
            {topic.topic}
          </h1>
          <p className="text-[13.5px] text-muted">
            {current ? (
              <>
                Version {topic.version} · {topic.paper_count} papers
                {model !== undefined && (
                  <>
                    {" "}
                    · {model.themes.length} themes{span !== null && <> · {span}</>}
                  </>
                )}
              </>
            ) : (
              <>Version {view.params.version} requested</>
            )}
          </p>
          {model !== undefined && (
            <div className="mt-1 max-w-xl">
              <SignatureStrip model={model} label="Papers by theme" />
            </div>
          )}
          {!wide && (
            <div className="mt-1">
              <LensRail current={lens} hrefFor={view.href} />
            </div>
          )}
        </header>
      )}

      <div
        className={`grid flex-1 ${
          desk
            ? view.selection === null
              ? ""
              : "min-[1100px]:grid-cols-[minmax(0,1fr)_25rem]"
            : `min-[720px]:grid-cols-[15rem_minmax(0,1fr)] ${
                view.selection === null ? "" : "min-[1100px]:grid-cols-[15rem_minmax(0,1fr)_23rem]"
              }`
        }`}
      >
        {wide && !desk && (
          <aside
            aria-label="Workspace rail"
            className="grid content-start gap-6 border-r border-line bg-surface p-3"
          >
            <LensRail current={lens} hrefFor={view.href} />
            <div className="px-1">{key}</div>
          </aside>
        )}

        <section
          id="lens"
          aria-labelledby="lens-title"
          className={`grid min-w-0 content-start gap-3 ${
            desk ? "px-4 pt-3 pb-12 min-[720px]:px-8 min-[1100px]:px-11" : "p-4 min-[720px]:p-6"
          }`}
        >
          <div className={desk ? "sr-only" : "flex items-center justify-between gap-3"}>
            <div className="grid gap-0.5">
              {info !== undefined && <Eyebrow>{STAGE_NAMES[info.stage]}</Eyebrow>}
              <h2 id="lens-title" className="text-xl font-semibold">
                {info?.label}
              </h2>
            </div>
            {!wide && !desk && (
              <Button
                size="sm"
                onClick={() => {
                  setKeyOpen(true);
                }}
              >
                <ListFilter size={15} aria-hidden="true" />
                Themes and filters
              </Button>
            )}
          </div>
          {lens === "learn" ? (
            <LearnLens
              // A new topic is a new course: its opening lesson is chosen afresh.
              key={slug}
              slug={slug}
              params={view.params}
              href={view.href}
              selection={view.selection}
              select={view.select}
            />
          ) : DocumentLens !== undefined || onMap ? (
            model !== undefined && graph !== undefined && mapView !== null ? (
              <MapLens
                key={slug}
                slug={slug}
                version={version}
                view={mapView}
                model={model}
                graph={graph}
                params={view.params}
                selection={view.selection}
                setParams={view.setParams}
              />
            ) : model !== undefined && graph !== undefined && DocumentLens !== undefined ? (
              <DocumentLens
                // Another topic starts with its own filters.
                key={slug}
                model={model}
                graph={graph}
                version={version}
                params={view.params}
                selection={view.selection}
                select={view.select}
                setParams={view.setParams}
                href={view.href}
              />
            ) : doc.error !== null && !doc.isPending ? (
              <Failure error={doc.error} onRetry={() => void doc.refetch()} />
            ) : (
              <p role="status" className="text-muted">
                Loading the landscape…
              </p>
            )
          ) : (
            <div className="grid gap-1 rounded-card border border-dashed border-line bg-sunk p-6 text-muted">
              <p className="text-ink">{info?.summary}</p>
              <p>This view is not available in this version of NOVARA yet.</p>
            </div>
          )}
        </section>

        {view.selection !== null && (
          <Inspector
            slug={slug}
            version={version}
            selection={view.selection}
            onClose={view.closeInspector}
            select={view.select}
            model={model}
            graph={graph}
            markProblems={lens === "problems"}
            onMap={onMap}
            mapView={mapView}
            timeline={
              lens === "timeline"
                ? {
                    follow: view.params.follow,
                    setFollow: (follow) => {
                      view.setParams({ follow });
                    },
                  }
                : null
            }
            variant={wide ? "pane" : "sheet"}
          />
        )}
      </div>

      <Modal
        open={keyOpen && !wide}
        onClose={() => {
          setKeyOpen(false);
        }}
        label="Themes and filters"
        placement="bottom"
      >
        <div className="grid max-h-[75dvh] gap-3 overflow-y-auto p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold">Themes and filters</h2>
            <IconButton
              label="Close themes and filters"
              onClick={() => {
                setKeyOpen(false);
              }}
            >
              <X size={16} aria-hidden="true" />
            </IconButton>
          </div>
          {key}
        </div>
      </Modal>
    </div>
  );
}
