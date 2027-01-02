import type { Comparison } from "../../data/mapModel";
import { setsOf } from "./compareWords";
import type { MapView } from "./useMapView";

/** Both, only the one, only the other: each with its number of papers. */
export function SetButtons({ comparison, view }: { comparison: Comparison; view: MapView }) {
  const shown = setsOf(comparison).some((s) => s.id === view.detail.set) ? view.detail.set : "both";
  return (
    <div role="group" aria-label="Papers to show" className="desk-pills">
      {setsOf(comparison).map(({ id, name, ids }) => (
        <button
          key={id}
          type="button"
          aria-pressed={id === shown}
          onClick={() => {
            view.setDetail({ set: id });
          }}
        >
          <span>{name}</span> <strong>{ids.length}</strong>
        </button>
      ))}
    </div>
  );
}
