/**
 * What the Map shows: one pure projection of the landscape and its graph, read by the drawing,
 * the list, the finder, the comparison and the Map's Inspector, so none of them can differ.
 *
 * Papers are counted by arXiv id, each once; a paper linked to a concept in two ways is one
 * paper with two links. The whole-topic figures stay beside the ones in view, and the server's
 * "often appears with" support is only ever narrowed for display, never worked out again.
 */
import {
  CONCEPT_KINDS,
  KIND_NAMES,
  type CitedLink,
  type ConceptKind,
  type ConceptLink,
  type GraphModel,
  type PaperLink,
} from "./graphModel";
import type { LandscapeModel } from "./landscapeModel";

export interface MapFilter {
  /** Concept kinds left out. */
  hiddenKinds: ReadonlySet<string>;
  year: number | null;
}

/** A concept the server says often appears with another, with the papers that support it. */
export interface MapRelated {
  id: number;
  /** The server's supporting papers, each once, whatever the filters. */
  overall: string[];
  /** Those of them in view and linked to both concepts there. */
  visible: string[];
}

export interface MapConcept {
  id: number;
  label: string;
  kind: string | null;
  /** Its links to papers in view, every relation kept. */
  links: PaperLink[];
  /** The papers in view it is linked to, each once. */
  paperIds: string[];
  allLinks: PaperLink[];
  allPaperIds: string[];
  related: MapRelated[];
  /** Its kind is switched off. */
  hiddenByKind: boolean;
  /** It has papers, but none of the year asked for. */
  hiddenByYear: boolean;
}

export interface MapModel {
  year: number | null;
  /** The kinds this topic has, and those of them switched off. */
  kinds: ConceptKind[];
  hiddenKinds: ConceptKind[];
  /** In landscape rank order. */
  paperIds: string[];
  /** Every concept of the graph, hidden ones included. */
  conceptById: Map<number, MapConcept>;
  /** The concepts shown: most papers first, then by name. */
  concepts: MapConcept[];
  /** Shown and linked to two papers in view or more. */
  shared: MapConcept[];
  /** Shown and linked to exactly one paper in view. */
  single: MapConcept[];
  /** Each paper's shown concepts. A paper with none is absent. */
  conceptsByPaper: Map<string, ConceptLink[]>;
  paperLinks: CitedLink[];
  /** The papers in view, each in exactly one of three. A link to another paper does not count. */
  reach: { shared: string[]; single: string[]; none: string[] };
}

const unique = (links: readonly PaperLink[]) => [...new Set(links.map((l) => l.paperId))];

/** Each (paper, relation) once. */
function distinct(links: readonly PaperLink[]): PaperLink[] {
  const seen = new Set<string>();
  return links.filter(({ paperId, relation }) => {
    const key = `${relation} ${paperId}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

export function mapModel(
  graph: GraphModel,
  landscape: LandscapeModel,
  { hiddenKinds, year }: MapFilter,
): MapModel {
  const paperIds = [...landscape.doc.papers]
    .filter((p) => year === null || p.year === year)
    .sort((a, b) => a.rank - b.rank)
    .map((p) => p.paper_id);
  const inView = new Set(paperIds);
  const kinds = CONCEPT_KINDS.filter((kind) => graph.concepts.some((c) => c.kind === kind));

  const conceptById = new Map<number, MapConcept>();
  for (const { id, label, kind, papers } of graph.concepts) {
    const allLinks = distinct(papers);
    const links = allLinks.filter((l) => inView.has(l.paperId));
    conceptById.set(id, {
      id,
      label,
      kind,
      links,
      paperIds: unique(links),
      allLinks,
      allPaperIds: unique(allLinks),
      related: [],
      hiddenByKind: kind !== null && hiddenKinds.has(kind),
      hiddenByYear: year !== null && links.length === 0,
    });
  }
  const shows = (c: MapConcept) => !c.hiddenByKind && !c.hiddenByYear;
  for (const concept of conceptById.values()) {
    const own = new Set(concept.paperIds);
    for (const { id, sharedPaperIds } of graph.conceptById.get(concept.id)?.related ?? []) {
      const other = conceptById.get(id);
      if (other === undefined) continue;
      const overall = [...new Set(sharedPaperIds)];
      const both = shows(concept) && shows(other);
      concept.related.push({
        id,
        overall,
        visible: both ? overall.filter((p) => own.has(p) && other.paperIds.includes(p)) : [],
      });
    }
  }

  const concepts = [...conceptById.values()]
    .filter(shows)
    .sort((a, b) => b.paperIds.length - a.paperIds.length || a.label.localeCompare(b.label, "en"));
  const shared = concepts.filter((c) => c.paperIds.length > 1);
  const inShared = new Set(shared.flatMap((c) => c.paperIds));

  const conceptsByPaper = new Map<string, ConceptLink[]>();
  for (const id of paperIds) {
    const links = (graph.conceptsByPaper.get(id) ?? []).filter((l) => {
      const concept = conceptById.get(l.conceptId);
      return concept !== undefined && shows(concept);
    });
    if (links.length > 0) conceptsByPaper.set(id, links);
  }
  return {
    year,
    kinds,
    hiddenKinds: kinds.filter((k) => hiddenKinds.has(k)),
    paperIds,
    conceptById,
    concepts,
    shared,
    single: concepts.filter((c) => c.paperIds.length === 1),
    conceptsByPaper,
    paperLinks: graph.paperLinks.filter((l) => inView.has(l.source) && inView.has(l.target)),
    reach: {
      shared: paperIds.filter((id) => inShared.has(id)),
      single: paperIds.filter((id) => !inShared.has(id) && conceptsByPaper.has(id)),
      none: paperIds.filter((id) => !conceptsByPaper.has(id)),
    },
  };
}

/** Whether every kind this topic has is switched off. */
export const allKindsHidden = (map: MapModel) =>
  map.kinds.length > 0 && map.hiddenKinds.length === map.kinds.length;

/** "Datasets" for the filter that hides a concept. */
export const kindFilterName = (kind: string | null) =>
  (KIND_NAMES as Record<string, { many: string } | undefined>)[kind ?? ""]?.many ?? "Concepts";

/** The change to the filters that brings a concept, or a paper, back into view; null for none. */
export interface FilterPatch {
  hide?: ConceptKind[];
  year?: null;
}

export function showConcept(map: MapModel, concept: MapConcept): FilterPatch | null {
  const patch: FilterPatch = {};
  if (concept.hiddenByKind) patch.hide = map.hiddenKinds.filter((k) => k !== concept.kind);
  if (concept.hiddenByYear) patch.year = null;
  return Object.keys(patch).length === 0 ? null : patch;
}

export function showPaper(map: MapModel, paperId: string): FilterPatch | null {
  return map.paperIds.includes(paperId) ? null : { year: null };
}

/* ---- Two concepts side by side ---- */

export interface SharedSets {
  both: string[];
  onlyA: string[];
  onlyB: string[];
}

/** The papers of two concepts, each paper in exactly one of three sets. */
export function sharedSets(a: readonly string[], b: readonly string[]): SharedSets {
  const inA = new Set(a);
  const inB = new Set(b);
  return {
    both: [...inA].filter((id) => inB.has(id)),
    onlyA: [...inA].filter((id) => !inB.has(id)),
    onlyB: [...inB].filter((id) => !inA.has(id)),
  };
}

export const COMPARE_SETS = ["both", "onlyA", "onlyB", "often"] as const;
export type CompareSet = (typeof COMPARE_SETS)[number];

export interface Comparison {
  a: MapConcept;
  b: MapConcept;
  /** `often` is there only when the server's association rests on other papers than `both`. */
  sets: SharedSets & { often: string[] | null };
  /** The server's association of the two, if it stored one. */
  association: MapRelated | null;
}

/** Two concepts of this map compared, in view or over every year; null unless both are on it. */
export function compareConcepts(
  map: MapModel,
  pair: readonly [number, number] | null,
  allYears = false,
): Comparison | null {
  const a = map.conceptById.get(pair?.[0] ?? -1);
  const b = map.conceptById.get(pair?.[1] ?? -1);
  if (a === undefined || b === undefined || a === b) return null;
  const of = (c: MapConcept) => (allYears ? c.allPaperIds : c.paperIds);
  const sets = sharedSets(of(a), of(b));
  const association = a.related.find((r) => r.id === b.id) ?? null;
  const support =
    association === null ? null : allYears ? association.overall : association.visible;
  const same =
    support === null ||
    (support.length === sets.both.length && support.every((id) => sets.both.includes(id)));
  // A concept whose kind is off has no support in view; that is not a different support.
  const hidden = !allYears && (a.hiddenByKind || b.hiddenByKind);
  return { a, b, association, sets: { ...sets, often: same || hidden ? null : support } };
}
