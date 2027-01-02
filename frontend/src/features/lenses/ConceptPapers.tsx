import type { ReactNode } from "react";
import {
  byRelation,
  relationWords,
  type Concept,
  type GraphModel,
  type PaperLink,
} from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import { count } from "../../lib/count";
import type { Selection } from "../workspace/workspaceUrl";
import { PaperList } from "./PaperList";
import { PickButton } from "./PickButton";

/** A concept's links: its papers by relation, then the concepts it often appears with. */
export function ConceptPapers({
  concept,
  model,
  graph,
  selection,
  select,
  under,
  counted = false,
}: {
  concept: Pick<Concept, "papers" | "related">;
  model: LandscapeModel;
  graph: GraphModel;
  selection: Selection | null;
  select: (selection: Selection) => void;
  /** Shown under a linked paper's title. */
  under?: (link: PaperLink) => ReactNode;
  /** Gives each relation's number of papers. */
  counted?: boolean;
}) {
  return (
    <dl className="grid gap-2 text-sm">
      {byRelation(concept.papers).map(({ relation, links }) => (
        <div key={relation} className="grid gap-1">
          <dt className="text-muted">
            {relationWords(relation, "concept")}
            {counted && ` · ${count(links.length, "paper")}`}
          </dt>
          <dd className="m-0">
            <PaperList
              ids={links.map((l) => l.paperId)}
              model={model}
              selection={selection}
              select={select}
              under={under && ((paperId) => under({ paperId, relation }))}
            />
          </dd>
        </div>
      ))}
      {concept.related.length > 0 && (
        <div className="grid gap-1">
          <dt className="text-muted">Often appears with</dt>
          <dd className="m-0">
            <ul className="grid gap-1">
              {concept.related.map((r) => (
                <li key={r.id}>
                  <PickButton
                    pressed={selection?.kind === "concept" && selection.id === r.id}
                    onClick={() => {
                      select({ kind: "concept", id: r.id });
                    }}
                  >
                    {graph.conceptById.get(r.id)?.label ?? `Concept ${String(r.id)}`}
                  </PickButton>
                  <span className="text-muted"> in {r.sharedPaperIds.length} papers</span>
                </li>
              ))}
            </ul>
          </dd>
        </div>
      )}
    </dl>
  );
}
