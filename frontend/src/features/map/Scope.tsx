import { kindFilterName, showConcept, type MapConcept } from "../../data/mapModel";
import { count } from "../../lib/count";
import { PickButton } from "../lenses/PickButton";
import { Notice } from "./Notice";
import type { MapView } from "./useMapView";

/** "10 papers in 2025 · 27 across all years", and the way to see the others. */
export function Scope({
  inView,
  overall,
  what = "",
  view,
}: {
  inView: number;
  overall: number;
  /** Which papers, when it is not plain from the title. */
  what?: string;
  view: MapView;
}) {
  const { year } = view.map;
  if (year === null)
    return (
      <p className="text-sm text-muted">
        {count(overall, "paper")}
        {what}
      </p>
    );
  const { all } = view.detail;
  return (
    <p className="text-sm text-muted">
      {count(inView, "paper")}
      {what} in {year} · {overall} across all years
      {inView !== overall && (
        <>
          {" · "}
          <PickButton
            onClick={() => {
              view.setDetail({ all: !all });
            }}
          >
            {all ? `Show only ${String(year)} here` : `Show all ${String(overall)} here`}
          </PickButton>
        </>
      )}
    </p>
  );
}

/** Says which filter keeps a concept off the map, with the step that undoes only that. */
export function WhyHidden({ concepts, view }: { concepts: readonly MapConcept[]; view: MapView }) {
  const { map } = view;
  return concepts.flatMap((c) => {
    const notices = [];
    if (c.hiddenByKind) {
      const name = kindFilterName(c.kind);
      const patch = { hide: showConcept(map, c)?.hide ?? [] };
      notices.push(
        <Notice
          key={`kind ${String(c.id)}`}
          action={`Show ${name.toLowerCase()}`}
          onAction={() => {
            view.filter(patch);
          }}
        >
          {c.label} is hidden by the {name} filter.
        </Notice>,
      );
    }
    if (c.hiddenByYear) {
      notices.push(
        <Notice
          key={`year ${String(c.id)}`}
          action="Show all years"
          onAction={() => {
            view.filter({ year: null });
          }}
        >
          {c.label} has no paper from {map.year}, the year shown.
        </Notice>,
      );
    }
    return notices;
  });
}
