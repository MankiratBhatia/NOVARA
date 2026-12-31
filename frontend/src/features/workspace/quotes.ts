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
