import type { GraphModel } from "../../data/graphModel";
import { kindName } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import { ConceptPapers } from "../lenses/ConceptPapers";
import { PaperList } from "../lenses/PaperList";
import { PickButton } from "../lenses/PickButton";
import type { Selection } from "./workspaceUrl";

interface Props {
  model: LandscapeModel | undefined;
  graph: GraphModel | undefined;
  select: (selection: Selection) => void;
}

const LOADING = (
  <p role="status" className="text-sm text-muted">
    Loading the landscape…
  </p>
);

/** The Inspector's concept: what kind it is and which papers it is linked to. */
export function ConceptDetail({ id, model, graph, select }: Props & { id: number }) {
  if (model === undefined || graph === undefined) return LOADING;
  const concept = graph.conceptById.get(id);
  if (concept === undefined) {
    return (
      <p className="text-sm text-muted">
        This concept is not on the map. Most concepts that only one paper mentions are left out.
      </p>
    );
  }
  return (
    <div className="grid gap-3">
      <p className="text-sm text-muted">{kindName(concept.kind)}</p>
      <ConceptPapers
        concept={concept}
        model={model}
        graph={graph}
        selection={{ kind: "concept", id }}
        select={select}
      />
    </div>
  );
}

/** The Inspector's theme: its description, its papers and the concepts they share. */
export function ThemeDetail({ rank, model, graph, select }: Props & { rank: number }) {
  if (model === undefined || graph === undefined) return LOADING;
  const theme = model.themeByRank.get(rank);
  if (theme === undefined) {
    return <p className="text-sm text-muted">This landscape has no theme with this number.</p>;
  }
  const papers = model.papersByTheme.get(theme.id) ?? [];
  return (
    <div className="grid gap-4 text-sm">
      {theme.label_source === "fallback" ? (
        <p className="text-muted">
          This theme&rsquo;s name is made by rule from its concepts. No model wrote it.
        </p>
      ) : (
        <p className="[overflow-wrap:anywhere]">{theme.description}</p>
      )}
      {theme.distinguishes_from != null && (
        <p className="[overflow-wrap:anywhere]">{theme.distinguishes_from}</p>
      )}
      <section aria-labelledby="theme-papers" className="grid gap-2">
        <h3 id="theme-papers" className="font-medium">
          Papers
        </h3>
        <PaperList ids={papers.map((p) => p.paper_id)} model={model} select={select} />
      </section>
      {theme.concept_ids.length > 0 && (
        <section aria-labelledby="theme-concepts" className="grid gap-2">
          <h3 id="theme-concepts" className="font-medium">
            Concepts
          </h3>
          <ul className="grid gap-1.5">
            {theme.concept_ids.map((id, i) => {
              const label = theme.concept_labels[i] ?? `Concept ${String(id)}`;
              return (
                <li key={id} className="[overflow-wrap:anywhere]">
                  {graph.conceptById.has(id) ? (
                    <PickButton
                      onClick={() => {
                        select({ kind: "concept", id });
                      }}
                    >
                      {label}
                    </PickButton>
                  ) : (
                    label
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}
