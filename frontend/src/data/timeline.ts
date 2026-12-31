import type { TimelineBucket } from "../api/types";

/** Years in a row without a paper are one line: "2010–2018". */
export type TimelineRow =
  { kind: "year"; bucket: TimelineBucket } | { kind: "empty"; from: number; to: number };

export function timelineRows(buckets: readonly TimelineBucket[]): TimelineRow[] {
  const rows: TimelineRow[] = [];
  for (const bucket of [...buckets].sort((a, b) => a.year - b.year)) {
    const last = rows[rows.length - 1];
    if (bucket.count > 0) rows.push({ kind: "year", bucket });
    else if (last?.kind === "empty") last.to = bucket.year;
    else rows.push({ kind: "empty", from: bucket.year, to: bucket.year });
  }
  return rows;
}
