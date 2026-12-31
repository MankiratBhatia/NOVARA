import { useMemo, useState } from "react";
import {
  CONCEPT_KINDS,
  KIND_NAMES,
  kindName,
  relationWords,
  visibleMap,
  type VisibleMap,
} from "../../data/graphModel";
import { Chip } from "../../design/primitives";
import { useMediaQuery, WIDE } from "../../lib/useMediaQuery";
import { ConceptPapers } from "./ConceptPapers";
import type { LensProps } from "./lensProps";
import { MapDrawing } from "./MapDrawing";
import { PaperList } from "./PaperList";
import { PickButton } from "./PickButton";

const HEADING = "text-lg font-semibold";
const count = (n: number, one: string, many: string) => `${String(n)} ${n === 1 ? one : many}`;

/**
 * The Map: papers and the concepts they introduce, use, address or evaluate on, drawn or as a
 * list. Both show the same `visibleMap`, so the list never says less than the drawing.
 */
export function MapLens(props: LensProps) {
  const { model, graph, params, selection, select, setParams } = props;
  const wide = useMediaQuery(WIDE);
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  const [undrawable, setUndrawable] = useState(false);
  const map = useMemo(
    () => visibleMap(graph, model, { hiddenKinds: hidden, year: params.year }),
    [graph, model, hidden, params.year],
  );
  const view = params.view ?? (wide ? "drawing" : "list");
  const drawn = view === "drawing" && !undrawable;
  const kinds = CONCEPT_KINDS.filter((kind) => graph.concepts.some((c) => c.kind === kind));

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <div role="group" aria-label="View" className="flex gap-1.5">
          {(["drawing", "list"] as const).map((v) => (
            <Chip
              key={v}
              pressed={view === v}
              onClick={() => {
                setParams({ view: v });
              }}
            >
              {v === "drawing" ? "Drawing" : "List"}
            </Chip>
          ))}
        </div>
        <div role="group" aria-label="Concepts shown" className="flex flex-wrap gap-1.5">
          {kinds.map((kind) => (
            <Chip
              key={kind}
              pressed={!hidden.has(kind)}
              onClick={() => {
                const next = new Set(hidden);
                if (!next.delete(kind)) next.add(kind);
                setHidden(next);
              }}
            >
              {KIND_NAMES[kind].many}
            </Chip>
          ))}
        </div>
      </div>
      <p role="status" className="text-sm text-muted">
        {count(map.paperIds.length, "paper", "papers")}
        {params.year !== null && ` from ${String(params.year)}`} and{" "}
        {count(map.concepts.length, "concept", "concepts")}
      </p>

      {view === "drawing" && undrawable && (
        <p>This browser could not show the drawing, so here is the same map as a list.</p>
      )}
      {drawn ? (
        <>
          <MapDrawing
            map={map}
            model={model}
            selection={selection}
            select={select}
            onUnavailable={() => {
              setUndrawable(true);
            }}
          />
          <p className="max-w-[70ch] text-sm text-muted">
            Dots are papers, in their theme&rsquo;s colour. Diamonds are concepts, larger when more
            papers are linked to them. A line means the paper introduces, uses, addresses, surveys
            or is evaluated on the concept; a dashed line joins two concepts that often appear
            together. Dots with no line are papers linked to none of the concepts shown. Select
            anything to see what it is linked to. Exact distances carry no meaning.
          </p>
        </>
      ) : (
        <MapList {...props} map={map} />
      )}
      <p className="max-w-[70ch] text-sm text-muted">
        A model read the links from the papers&rsquo; abstracts. Most concepts that only one paper
        mentions are left out.
      </p>
    </div>
  );
}

function MapList({ map, model, graph, selection, select }: LensProps & { map: VisibleMap }) {
  const paper = (id: string) => (
    <PickButton
      pressed={selection?.kind === "paper" && selection.arxivId === id}
      onClick={() => {
        select({ kind: "paper", arxivId: id });
      }}
    >
      {model.paperById.get(id)?.title ?? `arXiv:${id}`}
    </PickButton>
  );
  return (
    <div className="grid max-w-4xl grid-cols-[minmax(0,1fr)] gap-8">
      <section aria-labelledby="map-concepts" className="grid gap-4">
        <h3 id="map-concepts" className={HEADING}>
          Concepts and their papers
        </h3>
        {map.concepts.length === 0 ? (
          <p>No concept is linked to the papers shown.</p>
        ) : (
          <ul className="grid gap-5">
            {map.concepts.map((concept) => (
              <li key={concept.id} className="grid gap-1.5 border-t border-line pt-3">
                <h4 className="flex flex-wrap items-baseline gap-x-2 font-medium">
                  <PickButton
                    pressed={selection?.kind === "concept" && selection.id === concept.id}
                    onClick={() => {
                      select({ kind: "concept", id: concept.id });
                    }}
                  >
                    {concept.label}
                  </PickButton>
                  <span className="text-sm font-normal text-muted">{kindName(concept.kind)}</span>
                </h4>
                <ConceptPapers
                  concept={concept}
                  model={model}
                  graph={graph}
                  selection={selection}
                  select={select}
                />
              </li>
            ))}
          </ul>
        )}
      </section>
      {map.paperLinks.length > 0 && (
        <section aria-labelledby="map-paper-links" className="grid gap-3">
          <h3 id="map-paper-links" className={HEADING}>
            Links between papers
          </h3>
          <ul className="grid gap-2 text-sm">
            {map.paperLinks.map((l) => (
              <li key={`${l.source}>${l.target}>${l.relation}`}>
                {paper(l.source)}{" "}
                <span className="text-muted">
                  {relationWords(l.relation, "paper").toLowerCase()}
                </span>{" "}
                {paper(l.target)}
              </li>
            ))}
          </ul>
        </section>
      )}
      {map.unlinkedPaperIds.length > 0 && (
        <section aria-labelledby="map-unlinked" className="grid gap-3">
          <h3 id="map-unlinked" className={HEADING}>
            Papers linked to none of these concepts
          </h3>
          <div className="text-sm">
            <PaperList
              ids={map.unlinkedPaperIds}
              model={model}
              selection={selection}
              select={select}
            />
          </div>
        </section>
      )}
    </div>
  );
}
