import { Check, X } from "lucide-react";
import { useMemo, useState } from "react";
import {
  CONCEPT_KINDS,
  KIND_NAMES,
  kindName,
  relationWords,
  visibleMap,
  type VisibleMap,
} from "../../data/graphModel";
import { Desk } from "../map/Desk";
import { ConceptPapers } from "./ConceptPapers";
import type { LensProps } from "./lensProps";
import { PaperList } from "./PaperList";
import { PickButton } from "./PickButton";

const HEADING = "text-lg font-semibold";
const count = (n: number, one: string, many: string) => `${String(n)} ${n === 1 ? one : many}`;

/**
 * The Map: papers and the concepts they introduce, use, address or evaluate on, on a desk
 * (features/map) or as a list. Both show the same `visibleMap`, so the list never says less.
 */
export function MapLens(props: LensProps) {
  const { model, graph, params, selection, select, setParams } = props;
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  const map = useMemo(
    () => visibleMap(graph, model, { hiddenKinds: hidden, year: params.year }),
    [graph, model, hidden, params.year],
  );
  const view = params.view ?? "drawing";
  const kinds = CONCEPT_KINDS.filter((kind) => graph.concepts.some((c) => c.kind === kind));

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <div className="desk-bar">
        <div role="group" aria-label="View" className="desk-pills desk-view">
          {(["drawing", "list"] as const).map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={view === v}
              onClick={() => {
                setParams({ view: v });
              }}
            >
              {v === "drawing" ? "Map" : "List"}
            </button>
          ))}
        </div>
        <div role="group" aria-label="Concepts shown" className="desk-pills">
          {kinds.map((kind) => (
            <button
              key={kind}
              type="button"
              aria-pressed={!hidden.has(kind)}
              onClick={() => {
                const next = new Set(hidden);
                if (!next.delete(kind)) next.add(kind);
                setHidden(next);
              }}
            >
              {!hidden.has(kind) && <Check size={14} aria-hidden="true" />}
              {KIND_NAMES[kind].many}
            </button>
          ))}
        </div>
        {params.year !== null && (
          <div className="desk-pills">
            <button
              type="button"
              aria-label={`Year ${String(params.year)}, clear filter`}
              onClick={() => {
                setParams({ year: null });
              }}
            >
              Year {params.year}
              <X size={14} aria-hidden="true" />
            </button>
          </div>
        )}
        <p role="status" className="desk-found">
          {count(map.paperIds.length, "paper", "papers")}
          {params.year !== null && ` from ${String(params.year)}`} and{" "}
          {count(map.concepts.length, "concept", "concepts")}
        </p>
      </div>

      {view === "drawing" ? (
        <div>
          <Desk map={map} model={model} selection={selection} select={select} />
          <ul className="desk-key">
            <li>
              <svg viewBox="0 0 26 24" aria-hidden="true">
                <rect x="6" y="2" width="14" height="19" rx="1.5" />
                <path d="M9.500 7h5M9.500 11h7M9.500 15h7" />
              </svg>
              A paper, the oldest on the left
            </li>
            <li>
              <svg viewBox="0 0 26 24" aria-hidden="true">
                <path d="M9 3h8v18l-4-4.500-4 4.500z" />
              </svg>
              It has a concept no other paper here shares
            </li>
            <li>
              <svg viewBox="0 0 26 24" aria-hidden="true">
                <path d="M2 19C12 19 13 5 24 5" />
              </svg>
              Joins a concept to its papers, thicker for more
            </li>
          </ul>
        </div>
      ) : (
        <div className="desk-list">
          <MapList {...props} map={map} />
        </div>
      )}
      <p className="desk-small">
        A program sorted the papers into groups, and a model read the links from their abstracts.
        Most concepts that only one paper mentions are left out. Distances carry no meaning.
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
