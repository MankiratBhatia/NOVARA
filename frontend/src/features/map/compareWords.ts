import type { Comparison, CompareSet } from "../../data/mapModel";

/** The sets of a comparison with their names, in order, for the buttons that open them. */
export function setsOf({
  a,
  b,
  sets,
}: Comparison): { id: CompareSet; name: string; ids: string[] }[] {
  return [
    { id: "both", name: "Both", ids: sets.both },
    { id: "onlyA", name: `Only ${a.label}`, ids: sets.onlyA },
    { id: "onlyB", name: `Only ${b.label}`, ids: sets.onlyB },
    ...(sets.often === null
      ? []
      : [{ id: "often" as const, name: "Often appears with", ids: sets.often }]),
  ];
}

/** The open set; a set that is gone (another year, another pair) falls back to the first. */
export const openSet = (comparison: Comparison, id: CompareSet) => {
  const all = setsOf(comparison);
  return all.find((s) => s.id === id) ?? all[0];
};
