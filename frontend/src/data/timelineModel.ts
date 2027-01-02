/**
 * The Timeline's years: the papers of the map in date order, and the works they cite most, on
 * one line. Pure. The papers come from the landscape document; the cited works and what each
 * paper says is new come from `/api/landscapes/{slug}/history`, which may still be loading.
 *
 * Nothing is left out without a word: a run of years with nothing in it is one gap, and what has
 * no stated year is listed apart.
 */
import type { History, Landscape, LandscapePaper, MapCitation, PaperClaims } from "../api/types";
import type { Concept, GraphModel } from "./graphModel";
import type { LandscapeModel } from "./landscapeModel";

/** One group or one idea, whose papers are followed across the years. */
export type Follow = { kind: "theme"; rank: number } | { kind: "concept"; id: number };

export const sameFollow = (a: Follow | null, b: Follow | null) =>
  a === b ||
  (a !== null &&
    b !== null &&
    (a.kind === "theme"
      ? b.kind === "theme" && a.rank === b.rank
      : b.kind === "concept" && a.id === b.id));

/** A work outside the map, with those of the papers looked at that cite it. */
export interface CitedWork {
  /** OpenAlex's id. */
  id: string;
  /** Set when NOVARA holds the abstract, so it can be opened. */
  arxivId: string | null;
  title: string;
  year: number | null;
  citedBy: string[];
}

export type Idea = Landscape["timeline"][number]["new_concepts"][number];

export interface Year {
  kind: "year";
  year: number;
  /** Oldest first. */
  papers: LandscapePaper[];
  /** Most cited first. */
  works: CitedWork[];
  /** First mentioned, among these papers, in this year. Empty while one thing is followed. */
  ideas: Idea[];
}
/** Years in a row with nothing in them. */
export interface Gap {
  kind: "gap";
  from: number;
  to: number;
}

export interface Timeline {
  stops: (Year | Gap)[];
  /** Without a stated year. */
  undated: { papers: LandscapePaper[]; works: CitedWork[] };
  /** How many of the papers looked at have a known reference list: the most a count can be. */
  listed: number;
}

/** As the server's rule: a work only one of the papers cites is not one they share. */
const SHARED = 2;

/** What is followed, by name and papers; null when this version of the map does not have it. */
export function followed(
  follow: Follow | null,
  model: LandscapeModel,
  graph: GraphModel,
): { name: string; paperIds: ReadonlySet<string> } | null {
  if (follow === null) return null;
  if (follow.kind === "theme") {
    const theme = model.themeByRank.get(follow.rank);
    if (theme === undefined) return null;
    return {
      name: model.shortTitle.get(theme.id) ?? theme.title,
      paperIds: new Set((model.papersByTheme.get(theme.id) ?? []).map((p) => p.paper_id)),
    };
  }
  const concept = graph.conceptById.get(follow.id);
  return concept === undefined
    ? null
    : { name: concept.label, paperIds: new Set(concept.papers.map((p) => p.paperId)) };
}

/** The ideas worth following: those of two papers or more, and the one followed now. */
export function ideasToFollow(graph: GraphModel, follow: Follow | null): Concept[] {
  return graph.concepts.filter(
    (c) =>
      new Set(c.papers.map((p) => p.paperId)).size >= 2 ||
      (follow?.kind === "concept" && follow.id === c.id),
  );
}

const byDate = (a: LandscapePaper, b: LandscapePaper) =>
  (a.published_at ?? "").localeCompare(b.published_at ?? "") ||
  a.paper_id.localeCompare(b.paper_id);

/**
 * `only` keeps some of the papers (null: all of them), and counts a work's citations among those.
 * `year` keeps one year of both.
 */
export function buildTimeline(
  model: LandscapeModel,
  history: History | undefined,
  only: ReadonlySet<string> | null = null,
  year: number | null = null,
): Timeline {
  const looked = (id: string) => only === null || only.has(id);
  const inYear = (x: { year: number | null }) => year === null || x.year === year;
  const papers = model.doc.papers.filter((p) => looked(p.paper_id) && inYear(p)).sort(byDate);
  const works = (history?.cited_works ?? [])
    .map((w) => ({
      id: w.id,
      arxivId: w.arxiv_id,
      title: w.title,
      year: w.year,
      citedBy: w.cited_by.filter(looked),
    }))
    .filter((w) => w.citedBy.length >= SHARED && inYear(w))
    .sort((a, b) => b.citedBy.length - a.citedBy.length);
  const ideas = new Map(
    only === null ? model.doc.timeline.map((b) => [b.year, b.new_concepts]) : [],
  );

  const years = [...new Set([...papers, ...works].flatMap((x) => x.year ?? []))].sort(
    (a, b) => a - b,
  );
  const stops: Timeline["stops"] = [];
  for (const [i, at] of years.entries()) {
    const before = years[i - 1];
    if (before !== undefined && at - before > 1)
      stops.push({ kind: "gap", from: before + 1, to: at - 1 });
    stops.push({
      kind: "year",
      year: at,
      papers: papers.filter((p) => p.year === at),
      works: works.filter((w) => w.year === at),
      ideas: ideas.get(at) ?? [],
    });
  }
  return {
    stops,
    undated: {
      papers: papers.filter((p) => p.year === null),
      works: works.filter((w) => w.year === null),
    },
    listed: (history?.papers_with_references ?? []).filter(looked).length,
  };
}

/** Fewer links than this on a whole map would say more by what is missing than by what is there. */
const ENOUGH_LINKS = 5;

/** Whether this map has enough citations between its own papers to show them at all. */
export const showsCitations = (history: History | undefined): boolean =>
  (history?.map_citations.length ?? 0) >= ENOUGH_LINKS;

/** The citations from one paper of the map to another, both among those looked at. */
export function mapCitations(
  history: History | undefined,
  only: ReadonlySet<string> | null = null,
): MapCitation[] {
  return (history?.map_citations ?? []).filter(
    (c) => only === null || (only.has(c.citing) && only.has(c.cited)),
  );
}

/** What each paper says it is about, by arXiv id. */
export function claimsByPaper(history: History | undefined): ReadonlyMap<string, PaperClaims> {
  return new Map((history?.claims ?? []).map((c) => [c.paper_id, c]));
}

/** "2024", "2010–2018". */
export const spanOf = ({ from, to }: { from: number; to: number }) =>
  from === to ? String(from) : `${String(from)}–${String(to)}`;
