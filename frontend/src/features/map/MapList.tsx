import type { ReactNode } from "react";
import { kindName, relationWords, type GraphModel } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import type { MapConcept } from "../../data/mapModel";
import { themeSwatch } from "../../design/classes";
import { Swatch } from "../../design/primitives";
import { count } from "../../lib/count";
import { ConceptPapers } from "../lenses/ConceptPapers";
import { PaperList } from "../lenses/PaperList";
import { PickButton } from "../lenses/PickButton";
import type { Selection } from "../workspace/workspaceUrl";
import { capital } from "./hands";
import { OftenWith } from "./OftenWith";
import type { MapView } from "./useMapView";

/** Where the count of single-paper concepts leads. */
export const SINGLE_SPOT = "list:single";

function Part({
  id,
  title,
  spot,
  children,
}: {
  id: string;
  title: string;
  spot?: string;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <h3 id={id} tabIndex={spot === undefined ? undefined : -1} data-spot={spot}>
        {title}
      </h3>
      {children}
    </section>
  );
}

/** The same map in words. Everything on the desk is here, and nothing else. */
export function MapList({
  view,
  model,
  graph,
  selection,
}: {
  view: MapView;
  model: LandscapeModel;
  graph: GraphModel;
  selection: Selection | null;
}) {
  const { map, pick } = view;
  const inView = new Set(map.paperIds);
  const unlinked = map.concepts.filter((c) => c.paperIds.length === 0);
  const pressed = selection?.kind === "concept" && !view.comparing ? selection.id : null;

  const paper = (id: string) => (
    <PickButton
      pressed={selection?.kind === "paper" && selection.arxivId === id}
      onClick={() => {
        pick({ kind: "paper", arxivId: id });
      }}
    >
      {model.paperById.get(id)?.title ?? `arXiv:${id}`}
    </PickButton>
  );
  const concepts = (list: readonly MapConcept[]) => (
    <ul className="grid gap-5">
      {list.map((concept) => (
        <li
          key={concept.id}
          data-spot={`concept:${String(concept.id)}`}
          className="grid gap-1.5 border-t border-line pt-3"
        >
          <h4 className="flex flex-wrap items-baseline gap-x-2">
            <PickButton
              pressed={pressed === concept.id}
              onClick={() => {
                pick({ kind: "concept", id: concept.id });
              }}
            >
              {concept.label}
            </PickButton>
            <span className="font-body text-sm text-muted">
              {kindName(concept.kind)} · {count(concept.paperIds.length, "paper")}
            </span>
          </h4>
          <ConceptPapers
            concept={{ papers: concept.links, related: [] }}
            model={model}
            graph={graph}
            selection={selection}
            select={pick}
          />
          <OftenWith
            concept={concept}
            view={view}
            pressed={pressed}
            onPick={(id) => {
              pick({ kind: "concept", id });
            }}
            onCompare={(id) => {
              pick({ kind: "concept", id: concept.id }, { compare: [concept.id, id] });
            }}
          />
        </li>
      ))}
    </ul>
  );

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10">
      <Part id="map-groups" title="Groups of papers">
        <ul className="flex flex-wrap gap-x-6 gap-y-2">
          {model.themes.map((theme) => {
            const size = (model.papersByTheme.get(theme.id) ?? []).filter((p) =>
              inView.has(p.paper_id),
            ).length;
            return (
              <li
                key={theme.id}
                data-spot={`hand:${String(theme.id)}`}
                className="flex items-baseline gap-2"
              >
                <Swatch className={themeSwatch(theme.rank)} />
                <PickButton
                  title={theme.title}
                  pressed={selection?.kind === "theme" && selection.rank === theme.rank}
                  onClick={() => {
                    pick({ kind: "theme", rank: theme.rank });
                  }}
                >
                  {capital(model.shortTitle.get(theme.id) ?? theme.title)}
                </PickButton>
                <span className="text-sm text-muted">{count(size, "paper")}</span>
              </li>
            );
          })}
        </ul>
      </Part>
      <Part id="map-shared" title="Shared concepts">
        {map.shared.length === 0 ? (
          <p>No concept shown is linked to more than one of these papers.</p>
        ) : (
          concepts(map.shared)
        )}
      </Part>
      <Part id="map-single" title="Single-paper concepts" spot={SINGLE_SPOT}>
        {map.single.length === 0 ? (
          <p>Every concept shown is linked to more than one of these papers.</p>
        ) : (
          concepts(map.single)
        )}
      </Part>
      {unlinked.length > 0 && (
        <Part id="map-loose" title="Concepts without a linked paper">
          {concepts(unlinked)}
        </Part>
      )}
      {map.paperLinks.length > 0 && (
        <Part id="map-paper-links" title="Links between papers">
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
        </Part>
      )}
      {map.reach.none.length > 0 && (
        <Part id="map-unlinked" title="Papers with no concept shown">
          <div className="text-sm">
            <PaperList ids={map.reach.none} model={model} selection={selection} select={pick} />
          </div>
        </Part>
      )}
    </div>
  );
}
