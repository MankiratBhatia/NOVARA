/**
 * A walk through the years: where to start reading, in an order. Pure, and made by the rules
 * below from what is stored, so every stop can say why it is there. It is a way in, not a list of
 * the best papers.
 *
 * The stops, in the order of their years:
 *
 * 1. Up to two works that at least half of the papers with a known reference list cite.
 * 2. The survey these papers cite most, on the map or not: a survey by its title, as the ranker's
 *    rule has it.
 * 3. One paper for each period: the one the other papers here cite most, else the
 *    closest match to the topic. Surveys are passed over, and so is a paper whose own statement
 *    of what it adds could not be matched to its words, unless the period has nothing else.
 */
import type { Claim, History, LandscapePaper } from "../api/types";
import { count } from "../lib/count";
import type { LandscapeModel } from "./landscapeModel";
import { buildTimeline, claimsByPaper, mapCitations, spanOf } from "./timelineModel";

export interface WalkStop {
  part: "start" | "survey" | "forward";
  /** Its arXiv id, or OpenAlex's for a work without one here. */
  id: string;
  /** Set when it can be opened. */
  arxivId: string | null;
  title: string;
  year: number | null;
  onMap: boolean;
  why: string;
  claim: Claim | null;
}

const STARTS = 2;
const PERIODS = 5;
/** Fewer citations than this from the other papers say nothing about which to read. */
const CITED = 2;
/** A walk of one or two stops is no walk. */
export const SHORTEST_WALK = 3;
const SURVEY = /\b(survey|review|overview)\b/i;

/**
 * Neighbouring years put together into at most `most` periods of about as many papers each: of
 * all ways to cut them, the one with the smallest sum of squared sizes.
 */
export function periodsOf(
  years: readonly { year: number; count: number }[],
  most = PERIODS,
): { from: number; to: number }[] {
  if (years.length <= most) return years.map(({ year }) => ({ from: year, to: year }));
  // best[n]: the cheapest cut of the first n years into the number of periods reached so far.
  let best: { cost: number; cuts: number[] }[] = years.map(() => ({ cost: Infinity, cuts: [] }));
  best = [{ cost: 0, cuts: [] }, ...best];
  for (let made = 0; made < most; made++) {
    best = best.map((_, end) => {
      let found = { cost: Infinity, cuts: [] as number[] };
      let size = 0;
      for (let start = end - 1; start >= 0; start--) {
        size += years[start]?.count ?? 0;
        const before = best[start];
        const cost = (before?.cost ?? Infinity) + size * size;
        if (cost < found.cost) found = { cost, cuts: [...(before?.cuts ?? []), start] };
      }
      return found;
    });
  }
  const cuts = best[years.length]?.cuts ?? [];
  return cuts.map((start, i) => ({
    from: years[start]?.year ?? 0,
    to: years[(cuts[i + 1] ?? years.length) - 1]?.year ?? 0,
  }));
}

/** `only` keeps some of the papers (null: all), and every count is then among those. */
export function buildWalk(
  model: LandscapeModel,
  history: History,
  only: ReadonlySet<string> | null = null,
): WalkStop[] {
  const timeline = buildTimeline(model, history, only);
  const years = timeline.stops.flatMap((s) => (s.kind === "year" ? [s] : []));
  const papers = years.flatMap((y) => y.papers);
  const works = [...years.flatMap((y) => y.works), ...timeline.undated.works];
  const claims = claimsByPaper(history);
  const cited = new Map<string, number>();
  for (const link of mapCitations(history, only))
    cited.set(link.cited, (cited.get(link.cited) ?? 0) + 1);
  const citedBy = (p: LandscapePaper) => cited.get(p.paper_id) ?? 0;
  const best = (list: readonly LandscapePaper[]) =>
    [...list].sort(
      (a, b) =>
        (citedBy(b) >= CITED ? citedBy(b) : 0) - (citedBy(a) >= CITED ? citedBy(a) : 0) ||
        a.rank - b.rank,
    )[0];
  const ofMap = (p: LandscapePaper, part: WalkStop["part"], why: string): WalkStop => ({
    part,
    id: p.paper_id,
    arxivId: p.paper_id,
    title: p.title,
    year: p.year,
    onMap: true,
    why,
    claim: claims.get(p.paper_id)?.new ?? null,
  });

  const byCount = [...works].sort((a, b) => b.citedBy.length - a.citedBy.length);
  const stops: WalkStop[] = byCount
    .filter((w) => !SURVEY.test(w.title) && w.citedBy.length * 2 >= timeline.listed)
    .slice(0, STARTS)
    .map((w) => ({
      part: "start",
      id: w.arxivId ?? w.id,
      arxivId: w.arxivId,
      title: w.title,
      year: w.year,
      onMap: false,
      why: `Cited by at least ${String(w.citedBy.length)} of the ${String(timeline.listed)} papers here whose reference lists NOVARA has. It is not on this map.`,
      claim: null,
    }));

  const survey = best(papers.filter((p) => SURVEY.test(p.title)));
  const outside = byCount.find((w) => SURVEY.test(w.title));
  if (outside !== undefined && outside.citedBy.length > (survey ? citedBy(survey) : 0)) {
    stops.push({
      part: "survey",
      id: outside.arxivId ?? outside.id,
      arxivId: outside.arxivId,
      title: outside.title,
      year: outside.year,
      onMap: false,
      why: `Its title says it is a survey or review. Cited by at least ${String(outside.citedBy.length)} of the ${String(timeline.listed)} papers here whose reference lists NOVARA has. It is not on this map.`,
      claim: null,
    });
  } else if (survey !== undefined) {
    const n = citedBy(survey);
    stops.push(
      ofMap(
        survey,
        "survey",
        `Its title says it is a survey or review. ${
          n >= CITED
            ? `Cited by at least ${String(n)} of the papers here.`
            : "Of those here, the closest match to the topic."
        }`,
      ),
    );
  }

  const counts = years
    .filter((y) => y.papers.length > 0)
    .map((y) => ({ year: y.year, count: y.papers.length }));
  for (const period of periodsOf(counts)) {
    const all = papers.filter((p) => (p.year ?? 0) >= period.from && (p.year ?? 0) <= period.to);
    const open = all.filter((p) => !SURVEY.test(p.title));
    const pick = best(open.filter((p) => claims.get(p.paper_id)?.new != null)) ?? best(open);
    if (pick === undefined) continue;
    const when = spanOf(period);
    const n = citedBy(pick);
    stops.push(
      ofMap(
        pick,
        "forward",
        all.length === 1
          ? `The only paper here from ${when}.`
          : `One of ${count(all.length, "paper")} here from ${when}, ${
              n >= CITED
                ? `picked because at least ${String(n)} of the papers here cite it.`
                : "picked as a close match to the topic."
            }`,
      ),
    );
  }
  // The sort is stable: within a year, a work they share, then the survey, then the map's paper.
  return stops.sort((a, b) => (a.year ?? 0) - (b.year ?? 0));
}
