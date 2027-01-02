/**
 * Finding things on the Map by name: its concepts, groups and papers, hidden ones included. Pure.
 * It only locates what the map holds; likeness of names is never turned into a link.
 */
import type { GraphEvidence } from "../api/types";
import { count } from "../lib/count";
import { kindName } from "./graphModel";
import type { LandscapeModel } from "./landscapeModel";
import {
  kindFilterName,
  showConcept,
  showPaper,
  type FilterPatch,
  type MapConcept,
  type MapModel,
} from "./mapModel";

export type FoundKind = "concept" | "group" | "paper";

export interface Found {
  kind: FoundKind;
  /** `concept:12`, `group:3` (the group's rank) or `paper:2602.18734`. */
  key: string;
  title: string;
  /** "Dataset · 3 papers", "12 papers", "2025 · GraphRAG". */
  detail: string;
  /** Why it matched, when its title alone does not show it. */
  why: string | null;
  /** What hides it now, and the change that shows it again. */
  hidden: { by: string; patch: FilterPatch } | null;
}

/** Letter case, accents, hyphens and spacing do not make a different name. */
export function plainName(text: string): string {
  return text
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[-\s_/\u2010-\u2015]+/g, " ")
    .trim();
}
const tight = (plain: string) => plain.replaceAll(" ", "");

/** 0 the same name, 1 begins with it, 2 a word does, 3 holds it; null for no match. */
export function nameMatch(query: string, text: string): number | null {
  const q = plainName(query);
  const t = plainName(text);
  if (q === "") return null;
  const [q1, t1] = [tight(q), tight(t)];
  if (t1 === q1) return 0;
  if (t1.startsWith(q1)) return 1;
  if (` ${t}`.includes(` ${q}`)) return 2;
  if (q1.length < 2) return null;
  return t1.includes(q1) || q.split(" ").every((word) => t.includes(word)) ? 3 : null;
}

/** An arXiv id, or the start of one, as people paste it: `arXiv:2507.05714v2`. */
const idQuery = (query: string) => {
  const id = query
    .trim()
    .replace(/^arxiv:\s*/i, "")
    .replace(/v\d+$/i, "");
  return /^(?:\d{4}\.\d*|[a-z-]+(?:\.[A-Z]{2})?\/\d+)$/.test(id) ? id : null;
};

/** The words the papers use for each concept, as recorded with its sentences. */
export function recordedNames(evidence: GraphEvidence | undefined): Map<number, string[]> {
  const names = new Map<number, string[]>();
  for (const { target, read_as } of evidence?.links ?? []) {
    if (!target.startsWith("concept:")) continue;
    const id = Number(target.slice("concept:".length));
    names.set(id, [...new Set([...(names.get(id) ?? []), ...read_as])]);
  }
  return names;
}

function hiddenConcept(map: MapModel, c: MapConcept): Found["hidden"] {
  const patch = showConcept(map, c);
  if (patch === null) return null;
  const by = [
    ...(c.hiddenByKind ? [`the ${kindFilterName(c.kind)} filter`] : []),
    ...(c.hiddenByYear ? [`the year ${String(map.year)}`] : []),
  ];
  return { by: by.join(" and "), patch };
}

/** What a concept is called in a list: its kind and its papers in view. */
export const conceptDetail = (c: MapConcept) =>
  `${kindName(c.kind)} · ${count(c.paperIds.length, "paper")}`;

/** The best direct match among a thing's own names, then among incidental ones. */
function best(query: string, names: readonly { text: string; why: string | null }[]) {
  let found: { score: number; why: string | null } | null = null;
  for (const { text, why } of names) {
    const score = nameMatch(query, text);
    if (score !== null && (found === null || score < found.score)) found = { score, why };
  }
  return found;
}

export function findOnMap(
  query: string,
  map: MapModel,
  landscape: LandscapeModel,
  names: ReadonlyMap<number, string[]> = new Map(),
): Record<FoundKind, Found[]> {
  const concepts: { score: number; size: number; found: Found }[] = [];
  const score = new Map<number, number>();
  for (const c of map.conceptById.values()) {
    const match = best(query, [
      { text: c.label, why: null },
      ...(names.get(c.id) ?? []).map((text) => ({ text, why: `Recorded as “${text}”` })),
    ]);
    if (match === null) continue;
    score.set(c.id, match.score);
    concepts.push({
      score: match.score,
      size: c.paperIds.length,
      found: {
        kind: "concept",
        key: `concept:${String(c.id)}`,
        title: c.label,
        detail: conceptDetail(c),
        why: match.why,
        hidden: hiddenConcept(map, c),
      },
    });
  }

  const inView = new Set(map.paperIds);
  const groups: typeof concepts = [];
  for (const theme of landscape.themes) {
    const short = landscape.shortTitle.get(theme.id) ?? theme.title;
    const match = best(query, [
      { text: short, why: null },
      { text: theme.title, why: `Full name: ${theme.title}` },
    ]);
    if (match === null) continue;
    const papers = landscape.papersByTheme.get(theme.id) ?? [];
    const size = papers.filter((p) => inView.has(p.paper_id)).length;
    groups.push({
      score: match.score,
      size,
      found: {
        kind: "group",
        key: `group:${String(theme.rank)}`,
        title: short,
        detail: count(size, "paper"),
        why: match.why,
        hidden:
          size === 0 && map.year !== null
            ? { by: `the year ${String(map.year)}`, patch: { year: null } }
            : null,
      },
    });
  }

  const id = idQuery(query);
  const papers: typeof concepts = [];
  for (const p of landscape.doc.papers) {
    const title = nameMatch(query, p.title);
    const byId = id !== null && p.paper_id.startsWith(id);
    // A paper whose own title does not match is found through a concept it is recorded with.
    const through =
      title !== null || byId
        ? undefined
        : [...map.conceptById.values()].find(
            (c) => (score.get(c.id) ?? 9) < 3 && c.allPaperIds.includes(p.paper_id),
          );
    if (title === null && !byId && through === undefined) continue;
    const theme = landscape.themeById.get(p.theme_id);
    const group = theme && (landscape.shortTitle.get(theme.id) ?? theme.title);
    const patch = showPaper(map, p.paper_id);
    papers.push({
      score: byId ? 0 : (title ?? 4),
      size: -p.rank,
      found: {
        kind: "paper",
        key: `paper:${p.paper_id}`,
        title: p.title,
        detail: [p.year ?? "Year not stated", group].filter((x) => x !== undefined).join(" · "),
        why: byId
          ? `arXiv:${p.paper_id}`
          : through !== undefined
            ? `Linked to ${through.label}`
            : null,
        hidden: patch && { by: `the year ${String(map.year)}`, patch },
      },
    });
  }
  const sorted = (list: typeof concepts) =>
    list
      .sort(
        (a, b) =>
          a.score - b.score || b.size - a.size || a.found.title.localeCompare(b.found.title, "en"),
      )
      .map((x) => x.found);
  return { concept: sorted(concepts), group: sorted(groups), paper: sorted(papers) };
}
