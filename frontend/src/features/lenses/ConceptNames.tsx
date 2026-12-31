import type { GraphModel } from "../../data/graphModel";
import type { Selection } from "../workspace/workspaceUrl";
import { PickButton } from "./PickButton";

/** Concepts by name. One that is on the map opens in the Inspector; any other is plain text. */
export function ConceptNames({
  concepts,
  graph,
  selection = null,
  select,
  className = "grid gap-1.5",
}: {
  concepts: readonly { id: number; label: string }[];
  graph: GraphModel;
  selection?: Selection | null;
  select: (selection: Selection) => void;
  className?: string;
}) {
  return (
    <ul className={className}>
      {concepts.map(({ id, label }) => (
        <li key={id} className="min-w-0 [overflow-wrap:anywhere]">
          {graph.conceptById.has(id) ? (
            <PickButton
              pressed={selection?.kind === "concept" && selection.id === id}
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
      ))}
    </ul>
  );
}
