import type { LandscapeModel } from "../../data/landscapeModel";
import type { Comparison } from "../../data/mapModel";
import { Button } from "../../design/primitives";
import { count } from "../../lib/count";
import { PaperList } from "../lenses/PaperList";
import { openSet } from "./compareWords";
import { SetButtons } from "./SetButtons";
import type { MapView } from "./useMapView";

/** The open comparison, above the map or the list: which papers are pulled out, and the way out. */
export function ComparisonBar({
  view,
  comparison,
  model,
  list,
}: {
  view: MapView;
  comparison: Comparison;
  model: LandscapeModel;
  /** In the list there is no desk to pull papers out of, so their titles are given here. */
  list: boolean;
}) {
  const { a, b } = comparison;
  const open = openSet(comparison, view.detail.set);
  return (
    <section aria-label="Comparison" className="desk-compare">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <p className="min-w-0 [overflow-wrap:anywhere]">
          Comparing <strong>{a.label}</strong> and <strong>{b.label}</strong>
        </p>
        <SetButtons comparison={comparison} view={view} />
        <Button
          size="sm"
          variant="ghost"
          onClick={() => {
            view.pick({ kind: "concept", id: a.id }, { compare: null });
          }}
        >
          Stop comparing
        </Button>
      </div>
      {list && open !== undefined && (
        <div className="grid gap-2 text-sm">
          <p className="text-muted">
            {open.name}: {count(open.ids.length, "paper")}
          </p>
          <PaperList ids={open.ids} model={model} select={view.pick} />
        </div>
      )}
    </section>
  );
}
