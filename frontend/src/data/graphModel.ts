/**
 * The landscape's idea graph (`LandscapeDTO.graph`), indexed for the Map, the Papers table and
 * the Inspector: concepts with the papers linked to them, each paper's concepts, and the links
 * between two papers or two concepts. Pure; it states only the links the document holds, and
 * drops a link whose ends are not both in it.
 */
import type { Graph } from "../api/types";
import type { LandscapeModel } from "./landscapeModel";

export interface PaperLink {
  paperId: string;
  relation: string;
}

export interface Concept {
  id: number;
  label: string;
  /** `method`, `technique`, `task` or `dataset`; null when the document gives none. */
  kind: string | null;
  /** The papers linked to it, by relation, then by the papers' rank in the landscape. */
  papers: PaperLink[];
  /** Concepts that appear with it in several papers (computed by the server, not quoted). */
  related: RelatedConcept[];
}

export interface RelatedConcept {
  id: number;
  /** The papers that mention both. */
  sharedPaperIds: string[];
}

export interface ConceptLink {
  conceptId: number;
  relation: string;
}

export interface CitedLink {
  source: string;
  target: string;
  relation: string;
}

export interface GraphModel {
  /** Most-linked first, then by name. */
  concepts: Concept[];
  conceptById: Map<number, Concept>;
  /** Each paper's concepts, by arXiv id. A paper with none is absent. */
  conceptsByPaper: Map<string, ConceptLink[]>;
  /** Links from one paper of the landscape to another. */
  paperLinks: CitedLink[];
}

/** The order relations are listed in, and the words for each from either end. */
const RELATIONS: Record<string, { paper: string; concept: string }> = {
  INTRODUCES: { paper: "Introduces", concept: "Introduced by" },
  SURVEYS: { paper: "Surveys", concept: "Surveyed by" },
  USES: { paper: "Uses", concept: "Used by" },
  ADDRESSES: { paper: "Addresses", concept: "Addressed by" },
  EVALUATES_ON: { paper: "Evaluates on", concept: "Used for evaluation by" },
  IMPROVES: { paper: "Improves", concept: "Improved by" },
  BUILDS_ON: { paper: "Builds on", concept: "Built on by" },
  CONTRASTS_WITH: { paper: "Contrasts with", concept: "Contrasted with by" },
};
const RELATION_ORDER = Object.keys(RELATIONS);

/** "Uses" (from the paper) or "Used by" (from the concept); a relation not listed is neutral. */
export function relationWords(relation: string, from: "paper" | "concept"): string {
  return RELATIONS[relation]?.[from] ?? "Linked with";
}

function relationRank(relation: string): number {
  const at = RELATION_ORDER.indexOf(relation);
  return at === -1 ? RELATION_ORDER.length : at;
}

export const CONCEPT_KINDS = ["method", "technique", "task", "dataset"] as const;
export type ConceptKind = (typeof CONCEPT_KINDS)[number];
export const KIND_NAMES: Record<ConceptKind, { one: string; many: string }> = {
  method: { one: "Method", many: "Methods" },
  technique: { one: "Technique", many: "Techniques" },
  task: { one: "Task", many: "Tasks" },
  dataset: { one: "Dataset", many: "Datasets" },
};

export function kindName(kind: string | null): string {
  return (KIND_NAMES as Record<string, { one: string } | undefined>)[kind ?? ""]?.one ?? "Concept";
}

/** `paper:2602.18734` → the id; null for anything else. */
function paperIdOf(node: string): string | null {
  return node.startsWith("paper:") ? node.slice("paper:".length) : null;
}

function conceptIdOf(node: string): number | null {
  const match = /^concept:([1-9]\d*)$/.exec(node);
  return match === null ? null : Number(match[1]);
}

export function buildGraphModel(graph: Graph, landscape: LandscapeModel): GraphModel {
  const conceptById = new Map<number, Concept>();
  for (const node of graph.nodes) {
    const id = conceptIdOf(node.id);
    if (node.type !== "concept" || id === null) continue;
    conceptById.set(id, {
      id,
      label: node.label,
      kind: node.kind ?? null,
      papers: [],
      related: [],
    });
  }
  const conceptsByPaper = new Map<string, ConceptLink[]>();
  const paperLinks: CitedLink[] = [];

  for (const edge of graph.edges) {
    const fromPaper = paperIdOf(edge.source);
    const toPaper = paperIdOf(edge.target);
    const from = conceptById.get(conceptIdOf(edge.source) ?? -1);
    const to = conceptById.get(conceptIdOf(edge.target) ?? -1);
    if (from !== undefined && to !== undefined) {
      const sharedPaperIds = (edge.support ?? []).map((s) => s.paper_id);
      from.related.push({ id: to.id, sharedPaperIds });
      to.related.push({ id: from.id, sharedPaperIds });
    } else if (fromPaper !== null && landscape.paperById.has(fromPaper)) {
      const { relation } = edge;
      if (to !== undefined) {
        to.papers.push({ paperId: fromPaper, relation });
        const list = conceptsByPaper.get(fromPaper);
        if (list === undefined) conceptsByPaper.set(fromPaper, [{ conceptId: to.id, relation }]);
        else list.push({ conceptId: to.id, relation });
      } else if (toPaper !== null && landscape.paperById.has(toPaper)) {
        paperLinks.push({ source: fromPaper, target: toPaper, relation });
      }
    }
  }

  const rank = (id: string) => landscape.paperById.get(id)?.rank ?? Number.MAX_SAFE_INTEGER;
  const label = (id: number) => conceptById.get(id)?.label ?? "";
  for (const concept of conceptById.values()) {
    concept.papers.sort(
      (a, b) =>
        relationRank(a.relation) - relationRank(b.relation) || rank(a.paperId) - rank(b.paperId),
    );
  }
  for (const list of conceptsByPaper.values()) {
    list.sort(
      (a, b) =>
        relationRank(a.relation) - relationRank(b.relation) ||
        label(a.conceptId).localeCompare(label(b.conceptId), "en"),
    );
  }
  return {
    concepts: [...conceptById.values()].sort(
      (a, b) => b.papers.length - a.papers.length || a.label.localeCompare(b.label, "en"),
    ),
    conceptById,
    conceptsByPaper,
    paperLinks,
  };
}

/** Consecutive links with the same relation, as one group each (the input is in that order). */
export function byRelation<T extends { relation: string }>(
  links: readonly T[],
): { relation: string; links: T[] }[] {
  const groups: { relation: string; links: T[] }[] = [];
  for (const link of links) {
    const last = groups[groups.length - 1];
    if (last?.relation === link.relation) last.links.push(link);
    else groups.push({ relation: link.relation, links: [link] });
  }
  return groups;
}

export interface MapFilter {
  /** Concept kinds left out. */
  hiddenKinds: ReadonlySet<string>;
  year: number | null;
}

export interface VisibleMap {
  /** In landscape rank order. */
  paperIds: string[];
  /** The concepts left, each with only the links to papers that are left. */
  concepts: Concept[];
  paperLinks: CitedLink[];
  /** Papers shown that no shown concept is linked to. */
  unlinkedPaperIds: string[];
}

/**
 * What the Map shows, for the drawing and the list alike, so the two can never differ. A year
 * keeps that year's papers and the concepts still linked to one of them.
 */
export function visibleMap(
  graph: GraphModel,
  landscape: LandscapeModel,
  { hiddenKinds, year }: MapFilter,
): VisibleMap {
  const paperIds = [...landscape.doc.papers]
    .filter((p) => year === null || p.year === year)
    .sort((a, b) => a.rank - b.rank)
    .map((p) => p.paper_id);
  const shown = new Set(paperIds);
  const kept = graph.concepts
    .filter((c) => c.kind === null || !hiddenKinds.has(c.kind))
    .map((c) => ({ ...c, papers: c.papers.filter((l) => shown.has(l.paperId)) }))
    .filter((c) => year === null || c.papers.length > 0);
  const keptIds = new Set(kept.map((c) => c.id));
  const concepts = kept
    .map((c) => ({ ...c, related: c.related.filter((r) => keptIds.has(r.id)) }))
    .sort((a, b) => b.papers.length - a.papers.length || a.label.localeCompare(b.label, "en"));
  const paperLinks = graph.paperLinks.filter((l) => shown.has(l.source) && shown.has(l.target));
  const linked = new Set([
    ...concepts.flatMap((c) => c.papers.map((l) => l.paperId)),
    ...paperLinks.flatMap((l) => [l.source, l.target]),
  ]);
  return {
    paperIds,
    concepts,
    paperLinks,
    unlinkedPaperIds: paperIds.filter((id) => !linked.has(id)),
  };
}
