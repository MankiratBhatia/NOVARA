/**
 * The figures behind a landscape's coverage statement (`coverage.numbers`). The contract types
 * `coverage` loosely, so each value is checked here: one that is missing or of another kind is
 * null and the screen leaves its line out. The raw model replies that `coverage` also keeps are
 * never read.
 */
import type { Landscape, LandscapePaper } from "../api/types";

export interface CoverageFigures {
  searches: number | null;
  found: number | null;
  ranked: number | null;
  selected: number;
  read: number;
  /** Papers on the map that NOVARA has no facts from, best match first. */
  unread: LandscapePaper[];
  /** Papers ranked without citation counts, as the ranking itself recorded. */
  withoutCitations: boolean;
}

function whole(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : null;
}

function record(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
}

export function coverageFigures(doc: Landscape): CoverageFigures {
  const numbers = record(doc.coverage?.numbers);
  const papers = [...doc.papers].sort((a, b) => a.rank - b.rank);
  return {
    searches: whole(numbers.queries),
    found: whole(numbers.papers_found),
    ranked: whole(numbers.papers_ranked),
    selected: papers.length,
    read: papers.filter((p) => p.usable).length,
    unread: papers.filter((p) => !p.usable),
    withoutCitations:
      papers.length > 0 && papers.every((p) => "influence" in record(p.breakdown.dropped)),
  };
}
