import type { ReactNode } from "react";
import type { LandscapeModel } from "../../data/landscapeModel";
import type { Selection } from "../workspace/workspaceUrl";
import { PickButton } from "./PickButton";

/** Papers by id, each with its year first and its title as the button that opens it. */
export function PaperList({
  ids,
  model,
  selection = null,
  select,
  under,
}: {
  ids: readonly string[];
  model: LandscapeModel;
  selection?: Selection | null;
  select: (selection: Selection) => void;
  /** Shown under a paper's title. */
  under?: (id: string) => ReactNode;
}) {
  return (
    <ul className="grid gap-1.5">
      {ids.map((id) => {
        const paper = model.paperById.get(id);
        return (
          <li key={id} className="grid grid-cols-[2.25rem_minmax(0,1fr)] items-start gap-2">
            <span className="text-[13px] text-muted tabular-nums">
              {paper?.year ?? <span className="sr-only">Year not stated</span>}
            </span>
            <div>
              <PickButton
                pressed={selection?.kind === "paper" && selection.arxivId === id}
                onClick={() => {
                  select({ kind: "paper", arxivId: id });
                }}
              >
                {paper?.title ?? `arXiv:${id}`}
              </PickButton>
              {under?.(id)}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
