import type { MapConcept, MapRelated } from "../../data/mapModel";
import { count } from "../../lib/count";
import { PickButton } from "../lenses/PickButton";
import type { MapView } from "./useMapView";

/** "3 papers overall · 1 in 2025"; one figure when no year is asked for. */
function support({ overall, visible }: MapRelated, view: MapView, hidden: boolean): string {
  const { year } = view.map;
  const all = count(overall.length, "paper");
  if (hidden) return `${all} overall`;
  if (year === null) return all;
  return `${all} overall · ${visible.length === 0 ? "none" : String(visible.length)} in ${String(year)}`;
}

/** The concepts the server says it often appears with, and the papers behind each. */
export function OftenWith({
  concept,
  view,
  pressed,
  onPick,
  onCompare,
}: {
  concept: MapConcept;
  view: MapView;
  /** The concept open in the Inspector. */
  pressed: number | null;
  onPick: (id: number) => void;
  /** Opens the two side by side, on the papers the server names. */
  onCompare: (id: number) => void;
}) {
  if (concept.related.length === 0) return null;
  return (
    <div className="grid gap-1 text-sm">
      <p className="text-muted">Often appears with</p>
      <ul className="grid gap-1.5">
        {concept.related.map((r) => {
          const other = view.map.conceptById.get(r.id);
          if (other === undefined) return null;
          const hidden = other.hiddenByKind || concept.hiddenByKind;
          const shared = view.detail.all && pressed === concept.id ? r.overall : r.visible;
          return (
            <li key={r.id} className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
              <PickButton
                pressed={pressed === r.id}
                onClick={() => {
                  onPick(r.id);
                }}
              >
                {other.label}
              </PickButton>
              <span className="text-[13px] text-muted">{support(r, view, hidden)}</span>
              {shared.length > 0 && (
                <PickButton
                  className="text-[13px]"
                  label={`See ${count(shared.length, "shared paper")} of ${concept.label} and ${other.label}`}
                  onClick={() => {
                    onCompare(r.id);
                  }}
                >
                  See {count(shared.length, "shared paper")}
                </PickButton>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
