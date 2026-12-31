import type { Course } from "../../api/types";
import { slicePoints } from "../../lib/points";
import type { Span } from "./workspaceUrl";

/**
 * Whether the course quotes exactly this sentence of this paper: the offsets match an evidence
 * sentence of the course and the abstract holds that sentence's text there. Only then is the
 * span highlighted as "quoted in the course"; a hand-edited address cannot make the Inspector
 * present any other stretch of the abstract as a quote.
 */
export function quotedInCourse(
  course: Course,
  paperId: string,
  span: Span,
  abstract: string,
): boolean {
  const evidence = [
    ...course.lessons.flatMap((l) => l.levels.flatMap((v) => v.evidence)),
    ...course.concepts.flatMap((c) => c.evidence),
  ];
  return evidence.some(
    (e) =>
      e.paper_id === paperId &&
      e.char_start === span.start &&
      e.char_end === span.end &&
      slicePoints(abstract, span.start, span.end) === e.text,
  );
}

/** The text cut at each quote that stands in it word for word, in order; overlaps once. */
export function markQuotes(
  text: string,
  quotes: readonly string[],
): { text: string; marked: boolean }[] {
  const places = quotes
    .map((q) => ({ start: q === "" ? -1 : text.indexOf(q), length: q.length }))
    .filter((p) => p.start >= 0)
    .sort((a, b) => a.start - b.start || b.length - a.length);
  const parts: { text: string; marked: boolean }[] = [];
  let at = 0;
  for (const { start, length } of places) {
    if (start < at) continue;
    if (start > at) parts.push({ text: text.slice(at, start), marked: false });
    parts.push({ text: text.slice(start, start + length), marked: true });
    at = start + length;
  }
  if (at < text.length) parts.push({ text: text.slice(at), marked: false });
  return parts;
}
