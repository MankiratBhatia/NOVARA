import type cytoscape from "cytoscape";
import type { Core, ElementDefinition, StylesheetJson } from "cytoscape";
import { Maximize2, Minus, Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { VisibleMap } from "../../data/graphModel";
import { themeToken, THEME_TOKENS, type LandscapeModel } from "../../data/landscapeModel";
import { IconButton } from "../../design/primitives";
import type { Selection } from "../workspace/workspaceUrl";
import { startPositions } from "./mapLayout";

const PADDING = 28;
const ZOOM_STEP = 1.35;
/** With more linked items than this, their names would cover each other; the Inspector lists them. */
const MAX_NEAR_LABELS = 12;

/** The drawing library, loaded when a map is first drawn so no other screen pays for it. */
let library: Promise<typeof cytoscape> | null = null;
function loadLibrary() {
  library ??= Promise.all([import("cytoscape"), import("cytoscape-fcose")]).then(
    ([core, fcose]) => {
      core.default.use(fcose.default);
      return core.default;
    },
    (error: unknown) => {
      // A failed download may work the next time the map is opened.
      library = null;
      throw error;
    },
  );
  return library;
}

function canDraw(): boolean {
  return document.createElement("canvas").getContext("2d") !== null;
}

function elementsOf(map: VisibleMap, model: LandscapeModel): ElementDefinition[] {
  const at = startPositions(map, model);
  const line = (source: string, target: string, related = false): ElementDefinition => ({
    data: { id: `${source}>${target}`, source, target },
    classes: related ? "related" : "",
  });
  return [
    ...map.paperIds.map((id) => {
      const paper = model.paperById.get(id);
      const rank = model.themeById.get(paper?.theme_id ?? -1)?.rank ?? 1;
      return {
        data: { id: `paper:${id}`, label: paper?.title ?? id },
        position: { ...(at.get(`paper:${id}`) ?? { x: 0, y: 0 }) },
        classes: `paper ${themeToken(rank)}`,
      };
    }),
    ...map.concepts.map((c) => ({
      data: {
        id: `concept:${String(c.id)}`,
        label: c.label,
        size: 14 + 5 * Math.sqrt(c.papers.length),
      },
      position: { ...(at.get(`concept:${String(c.id)}`) ?? { x: 0, y: 0 }) },
      classes: "concept",
    })),
    // Two relations between the same pair (it uses and surveys it) are one line.
    ...map.concepts.flatMap((c) =>
      [...new Set(c.papers.map((l) => l.paperId))].map((id) =>
        line(`paper:${id}`, `concept:${String(c.id)}`),
      ),
    ),
    ...map.concepts.flatMap((c) =>
      // Each pair is stored on both concepts; draw it once.
      c.related
        .filter((r) => c.id < r.id)
        .map((r) => line(`concept:${String(c.id)}`, `concept:${String(r.id)}`, true)),
    ),
    ...[...new Map(map.paperLinks.map((l) => [`${l.source}>${l.target}`, l])).values()].map((l) =>
      line(`paper:${l.source}`, `paper:${l.target}`),
    ),
  ];
}

/** The drawing's styles in the current theme's colours, read from the design tokens. */
function styles(container: HTMLElement): StylesheetJson {
  const computed = getComputedStyle(container);
  const token = (name: string) => computed.getPropertyValue(`--${name}`).trim();
  return [
    {
      selector: "node",
      style: {
        color: token("ink"),
        "font-family": computed.fontFamily,
        "font-size": 11,
        "text-valign": "bottom",
        "text-margin-y": 3,
        "text-wrap": "ellipsis",
        "text-max-width": "150px",
        "text-background-color": token("surface"),
        "text-background-opacity": 0.85,
        "text-background-padding": "1px",
        "min-zoomed-font-size": 7,
        "overlay-opacity": 0,
      },
    },
    { selector: ".paper", style: { shape: "ellipse", width: 13, height: 13 } },
    ...THEME_TOKENS.map((name) => ({
      selector: `.paper.${name}`,
      style: { "background-color": token(name) },
    })),
    {
      selector: ".concept",
      style: {
        shape: "diamond",
        width: "data(size)",
        height: "data(size)",
        "background-color": token("concept"),
        label: "data(label)",
      },
    },
    {
      selector: "edge",
      style: {
        width: 1,
        "line-color": token("muted"),
        "line-opacity": 0.4,
        "curve-style": "haystack",
        "overlay-opacity": 0,
      },
    },
    { selector: "edge.related", style: { "line-style": "dashed" } },
    { selector: ".dim", style: { opacity: 0.22 } },
    { selector: ".near", style: { label: "data(label)", "z-index": 5 } },
    { selector: "edge.near", style: { "line-opacity": 0.9, label: "" } },
    {
      selector: ".chosen",
      style: {
        label: "data(label)",
        "border-width": 3,
        "border-color": token("nova"),
        "font-size": 13,
        "text-wrap": "wrap",
        "text-max-width": "220px",
        "z-index": 10,
      },
    },
  ];
}

/** Marks what is selected and its neighbours. A theme marks its papers. */
function mark(cy: Core, selection: Selection | null, model: LandscapeModel): void {
  cy.batch(() => {
    cy.elements().removeClass("dim near chosen");
    if (selection === null) return;
    if (selection.kind === "theme") {
      const theme = model.themeByRank.get(selection.rank);
      const papers = cy
        .nodes()
        .filter((n) => theme?.paper_ids.some((id) => n.id() === `paper:${id}`) === true);
      if (papers.empty()) return;
      cy.elements().not(papers.closedNeighborhood()).addClass("dim");
      return;
    }
    const chosen = cy.getElementById(
      selection.kind === "paper" ? `paper:${selection.arxivId}` : `concept:${String(selection.id)}`,
    );
    if (chosen.empty()) return;
    const near = chosen.closedNeighborhood();
    cy.elements().not(near).addClass("dim");
    near.edges().addClass("near");
    const others = near.nodes().not(chosen);
    if (others.length <= MAX_NEAR_LABELS) others.addClass("near");
    chosen.addClass("chosen");
  });
}

/**
 * The map drawn on a canvas (Cytoscape): papers as dots in their theme's colour, concepts as
 * diamonds, a line for each link. It is a second way to see what the list holds, so it is one
 * labelled image to assistive technology; the list has every item as a button.
 */
export function MapDrawing({
  map,
  model,
  selection,
  select,
  onUnavailable,
}: {
  map: VisibleMap;
  model: LandscapeModel;
  selection: Selection | null;
  select: (selection: Selection) => void;
  /** Called when this browser cannot draw (no canvas) or the drawing code did not load. */
  onUnavailable: () => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const drawing = useRef<Core | null>(null);
  /** True once the reader has moved or zoomed: a resize then leaves their view alone. */
  const moved = useRef(false);
  const [ready, setReady] = useState(false);

  const latest = useRef({ select, selection, onUnavailable });
  useEffect(() => {
    latest.current = { select, selection, onUnavailable };
  });

  useEffect(() => {
    const box = container.current;
    if (box === null) return;
    if (!canDraw()) {
      latest.current.onUnavailable();
      return;
    }
    let stopped = false;
    let cleanUp = () => undefined as void;
    loadLibrary().then(
      (createDrawing) => {
        if (stopped) return;
        const cy = createDrawing({
          container: box,
          elements: elementsOf(map, model),
          style: styles(box),
          layout: { name: "preset" },
          autoungrabify: true,
          boxSelectionEnabled: false,
          selectionType: "single",
          // The wheel scrolls the page; the buttons zoom.
          userZoomingEnabled: false,
          minZoom: 0.2,
          maxZoom: 4,
        });
        // `randomize: false` keeps the drawing the same on every visit (see mapLayout.ts).
        const layout = {
          name: "fcose",
          randomize: false,
          animate: false,
          quality: "proof",
          idealEdgeLength: 85,
          nodeRepulsion: 9000,
          nodeSeparation: 90,
          padding: PADDING,
        };
        cy.layout(layout).run();
        cy.fit(undefined, PADDING);
        moved.current = false;
        mark(cy, latest.current.selection, model);

        cy.on("tap", "node", (event) => {
          const id = (event.target as { id: () => string }).id();
          if (id.startsWith("paper:")) {
            latest.current.select({ kind: "paper", arxivId: id.slice("paper:".length) });
          } else {
            latest.current.select({ kind: "concept", id: Number(id.slice("concept:".length)) });
          }
        });
        cy.on("mouseover", "node", (event) => {
          (event.target as { addClass: (c: string) => void }).addClass("near");
          box.classList.add("cursor-pointer");
        });
        cy.on("mouseout", "node", () => {
          box.classList.remove("cursor-pointer");
          mark(cy, latest.current.selection, model);
        });
        cy.on("dragpan", () => {
          moved.current = true;
        });

        const resized = new ResizeObserver(() => {
          cy.resize();
          if (!moved.current) cy.fit(undefined, PADDING);
        });
        resized.observe(box);
        const recolour = () => {
          cy.style(styles(box));
        };
        const themed = new MutationObserver(recolour);
        themed.observe(document.documentElement, { attributeFilter: ["data-theme"] });
        const system = window.matchMedia("(prefers-color-scheme: dark)");
        system.addEventListener("change", recolour);

        drawing.current = cy;
        setReady(true);
        cleanUp = () => {
          resized.disconnect();
          themed.disconnect();
          system.removeEventListener("change", recolour);
          drawing.current = null;
          cy.destroy();
        };
      },
      () => {
        if (!stopped) latest.current.onUnavailable();
      },
    );
    return () => {
      stopped = true;
      cleanUp();
    };
  }, [map, model]);

  useEffect(() => {
    if (drawing.current !== null) mark(drawing.current, selection, model);
  }, [selection, model]);

  const zoom = (factor: number) => {
    const cy = drawing.current;
    if (cy === null) return;
    moved.current = true;
    cy.zoom({
      level: cy.zoom() * factor,
      renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
    });
  };

  return (
    <div className="relative rounded-card border border-line bg-surface">
      {/* Cytoscape adds a <style> to the page unless an element with this id exists, and the
          site's security policy blocks added styles. The one rule it holds is `relative` below. */}
      <span id="__________cytoscape_stylesheet" hidden />
      <div
        ref={container}
        role="img"
        aria-label={`Drawing of ${String(map.paperIds.length)} papers and ${String(
          map.concepts.length,
        )} concepts. The list view has the same content as text.`}
        className="relative h-[min(70dvh,620px)] w-full overflow-hidden rounded-card"
      />
      {!ready && (
        <p role="status" className="absolute inset-x-0 top-1/2 text-center text-muted">
          Drawing the map…
        </p>
      )}
      <div className="absolute top-2 right-2 grid gap-1 rounded-control border border-line bg-surface">
        <IconButton
          label="Zoom in"
          onClick={() => {
            zoom(ZOOM_STEP);
          }}
        >
          <Plus size={16} aria-hidden="true" />
        </IconButton>
        <IconButton
          label="Zoom out"
          onClick={() => {
            zoom(1 / ZOOM_STEP);
          }}
        >
          <Minus size={16} aria-hidden="true" />
        </IconButton>
        <IconButton
          label="Show the whole map"
          onClick={() => {
            moved.current = false;
            drawing.current?.fit(undefined, PADDING);
          }}
        >
          <Maximize2 size={15} aria-hidden="true" />
        </IconButton>
      </div>
    </div>
  );
}
