/**
 * The sentence behind a link between a paper and a concept, as the server matched it
 * (`/api/landscapes/{slug}/graph/evidence`). Nothing is matched here: a link is found by its two
 * ends and its relation, and a sentence by its exact place in the abstract.
 */
import type { GraphEvidence, LinkEvidence } from "../api/types";
import { slicePoints } from "../lib/points";

interface Place {
  start: number;
  end: number;
}

/** A part of a sentence, in code points from its start. */
export interface Range {
  from: number;
  to: number;
}

/** The part of a stored sentence its link was read from. */
export const quotedRange = (s: LinkEvidence["sentences"][number]): Range => ({
  from: s.quote_start - s.char_start,
  to: s.quote_end - s.char_start,
});

export function linkEvidence(
  evidence: GraphEvidence,
  paperId: string,
  conceptId: number,
  relation: string,
): LinkEvidence | undefined {
  const target = `concept:${String(conceptId)}`;
  return evidence.links.find(
    (l) => l.source === `paper:${paperId}` && l.target === target && l.relation === relation,
  );
}

/** Where the link's first abstract sentence is; null when it has none (or only the title). */
export function abstractSpan(link: LinkEvidence | undefined): Place | null {
  const sentence = link?.sentences.find((s) => s.source === "abstract");
  return sentence === undefined ? null : { start: sentence.char_start, end: sentence.char_end };
}

/**
 * The concepts linked to this paper by exactly this sentence of its abstract, each once. The
 * abstract must hold the sentence's text there, so an edited address highlights nothing.
 */
export function conceptsReadFrom(
  evidence: GraphEvidence,
  paperId: string,
  place: Place,
  abstract: string,
): number[] {
  const ids = evidence.links
    .filter(
      (l) =>
        l.source === `paper:${paperId}` &&
        l.target.startsWith("concept:") &&
        l.sentences.some(
          (s) =>
            s.source === "abstract" &&
            s.char_start === place.start &&
            s.char_end === place.end &&
            slicePoints(abstract, place.start, place.end) === s.text,
        ),
    )
    .map((l) => Number(l.target.slice("concept:".length)));
  return [...new Set(ids)];
}
