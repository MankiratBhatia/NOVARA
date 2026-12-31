import type { GraphModel } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import type { Lens, Selection, WorkspaceParams } from "../workspace/workspaceUrl";

/** What every analysis lens gets: the landscape, its graph, the view state and how to change it. */
export interface LensProps {
  model: LandscapeModel;
  graph: GraphModel;
  params: WorkspaceParams;
  selection: Selection | null;
  select: (selection: Selection) => void;
  setParams: (patch: Partial<WorkspaceParams>) => void;
  href: (patch?: Partial<WorkspaceParams>, lens?: Lens) => string;
}
