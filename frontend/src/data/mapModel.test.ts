import { describe, expect, it } from "vitest";
import type { Landscape } from "../api/types";
import { landscapeRecording, recorded } from "../test/fixtures";
import { buildGraphModel } from "./graphModel";
import { buildLandscapeModel } from "./landscapeModel";
import {
  allKindsHidden,
  compareConcepts,
  mapModel,
  sharedSets,
  showConcept,
  showPaper,
  type MapFilter,
} from "./mapModel";

const SLUGS = recorded.topics.body.map((t) => t.slug);
const ALL: MapFilter = { hiddenKinds: new Set(), year: null };

function load(slug: string, filter: Partial<MapFilter> = {}, change?: (doc: Landscape) => void) {
  const doc = structuredClone(landscapeRecording("landscape", slug).body) as Landscape;
  change?.(doc);
  const landscape = buildLandscapeModel(doc);
  const graph = buildGraphModel(doc.graph, landscape);
  return { doc, landscape, graph, map: mapModel(graph, landscape, { ...ALL, ...filter }) };
}
const named = (map: ReturnType<typeof mapModel>, label: string) => {
  const found = [...map.conceptById.values()].find((c) => c.label === label);
  if (found === undefined) throw new Error(`no concept ${label}`);
  return found;
};

/** Worked out from the document alone: the distinct papers linked to each concept. */
function papersByConcept(doc: Landscape, year: number | null = null) {
  const inView = new Set(
    doc.papers.filter((p) => year === null || p.year === year).map((p) => `paper:${p.paper_id}`),
  );
  const found = new Map<string, Set<string>>();
  for (const e of doc.graph.edges) {
    if (!e.target.startsWith("concept:") || !inView.has(e.source)) continue;
    found.set(e.target, (found.get(e.target) ?? new Set()).add(e.source));
  }
  return { inView, found };
}

describe("counts", () => {
  const years = [null, 2022, 2024, 2025];
  it.each(SLUGS.flatMap((slug) => years.map((year) => [slug, year] as const)))(
    "%s in %s: papers are counted once and fall in exactly one of three",
    (slug, year) => {
      const { doc, map } = load(slug, { year });
      const { inView, found } = papersByConcept(doc, year);
      const sizes = [...found.values()].map((s) => s.size);
      expect(map.paperIds).toHaveLength(inView.size);
      expect(map.shared).toHaveLength(sizes.filter((n) => n > 1).length);
      expect(map.single).toHaveLength(sizes.filter((n) => n === 1).length);

      const wide = new Set([...found.values()].filter((s) => s.size > 1).flatMap((s) => [...s]));
      const any = new Set([...found.values()].flatMap((s) => [...s]));
      expect(map.reach.shared).toHaveLength(wide.size);
      expect(map.reach.single).toHaveLength(any.size - wide.size);
      expect(map.reach.none).toHaveLength(inView.size - any.size);
      const all = [...map.reach.shared, ...map.reach.single, ...map.reach.none];
      expect([...all].sort()).toEqual([...map.paperIds].sort());
    },
  );

  it("matches the recorded RAG map", () => {
    const { map } = load("rag");
    expect([map.paperIds.length, map.shared.length, map.single.length]).toEqual([40, 10, 21]);
    expect(Object.values(map.reach).map((l) => l.length)).toEqual([32, 5, 3]);
  });

  it("keeps every role of a paper but counts the paper once, and sorts by papers", () => {
    const { map } = load("rag");
    const rag = named(map, "retrieval-augmented generation");
    expect(rag.paperIds).toHaveLength(27);
    expect(rag.links).toHaveLength(28);
    const sizes = map.concepts.map((c) => c.paperIds.length);
    expect(sizes).toEqual([...sizes].sort((a, b) => b - a));
  });

  it("drops a repeated link and a repeated supporting paper", () => {
    const { map } = load("rag", {}, (doc) => {
      doc.graph.edges.push(...structuredClone(doc.graph.edges));
      for (const e of doc.graph.edges) e.support = [...(e.support ?? []), ...(e.support ?? [])];
    });
    const rag = named(map, "retrieval-augmented generation");
    expect([rag.links.length, rag.paperIds.length]).toEqual([28, 27]);
    expect(rag.related[0]?.overall).toHaveLength(3);
  });

  it("does not count a link to another paper as a concept link", () => {
    const { map } = load("rag", {}, (doc) => {
      const none = doc.papers.filter(
        (p) => !doc.graph.edges.some((e) => e.source === `paper:${p.paper_id}`),
      );
      const [a, b] = none;
      const edge = doc.graph.edges[0];
      if (a === undefined || b === undefined || edge === undefined) throw new Error("no papers");
      doc.graph.edges.push({
        ...edge,
        source: `paper:${a.paper_id}`,
        target: `paper:${b.paper_id}`,
        relation: "BUILDS_ON",
      });
    });
    expect(map.paperLinks).toHaveLength(1);
    expect(map.reach.none).toHaveLength(3);
  });
});

describe("the filters", () => {
  it("narrow a concept's papers by year and keep its whole-topic papers beside them", () => {
    const { map } = load("rag", { year: 2025 });
    expect(map.paperIds).toHaveLength(14);
    const rag = named(map, "retrieval-augmented generation");
    expect([rag.paperIds.length, rag.allPaperIds.length]).toEqual([10, 27]);
  });

  it("narrow what supports an association without touching the server's own list", () => {
    const { graph, landscape, map } = load("rag", { year: 2025 });
    const popqa = named(map, "PopQA");
    expect(popqa.related.map((r) => [r.overall.length, r.visible])).toEqual([[3, ["2507.05714"]]]);
    const stored = graph.conceptById.get(popqa.id)?.related[0]?.sharedPaperIds;
    expect(stored).toHaveLength(3);
    const again = mapModel(graph, landscape, ALL);
    expect(named(again, "PopQA").related[0]?.visible).toHaveLength(3);
  });

  it("leave no support in view when either end is hidden", () => {
    const { map } = load("rag", { hiddenKinds: new Set(["dataset"]) });
    expect(named(map, "PopQA").related[0]?.visible).toEqual([]);
    expect(named(map, "retrieval-augmented generation").related[0]?.visible).toEqual([]);
    expect(named(map, "retrieval-augmented generation").related[0]?.overall).toHaveLength(3);
  });

  it("say which one hides a concept or a paper, and how to undo only that", () => {
    const hiddenKinds = new Set(["dataset", "task"]);
    const { map } = load("rag", { hiddenKinds, year: 2022 });
    const popqa = named(map, "PopQA");
    expect([popqa.hiddenByKind, popqa.hiddenByYear]).toEqual([true, true]);
    expect(showConcept(map, popqa)).toEqual({ hide: ["task"], year: null });
    expect(showPaper(map, "2507.05714")).toEqual({ year: null });
    const inYear = map.paperIds[0] ?? "";
    expect(showPaper(map, inYear)).toBeNull();
    const { map: open } = load("rag");
    expect(showConcept(open, named(open, "PopQA"))).toBeNull();
  });

  it("tell every kind switched off from a topic without concepts and a year without papers", () => {
    const every = new Set(["method", "technique", "task", "dataset"]);
    const { map: off } = load("transformers", { hiddenKinds: every });
    expect(off.kinds).not.toContain("dataset");
    expect([allKindsHidden(off), off.concepts.length]).toEqual([true, 0]);
    expect(off.reach.none).toHaveLength(off.paperIds.length);
    const { map: empty } = load("rag", {}, (doc) => {
      doc.graph = { ...doc.graph, nodes: [], edges: [] };
    });
    expect([allKindsHidden(empty), empty.concepts.length]).toEqual([false, 0]);
    const { map: noYear } = load("rag", { year: 1999 });
    expect([noYear.paperIds.length, noYear.concepts.length]).toEqual([0, 0]);
  });
});

describe("two concepts compared", () => {
  it("puts each paper in exactly one set", () => {
    expect(sharedSets(["a", "b", "b", "c"], ["c", "d"])).toEqual({
      both: ["c"],
      onlyA: ["a", "b"],
      onlyB: ["d"],
    });
    expect(sharedSets([], [])).toEqual({ both: [], onlyA: [], onlyB: [] });
  });

  it("matches the recorded maps", () => {
    const { map } = load("rag");
    const pair = (a: string, b: string) =>
      compareConcepts(map, [named(map, a).id, named(map, b).id]);
    const qa = pair("PopQA", "HotpotQA");
    expect(qa?.sets.both).toHaveLength(2);
    expect(qa?.association).toBeNull();
    const rag = pair("PopQA", "retrieval-augmented generation");
    expect(rag?.association?.visible).toHaveLength(3);
    expect(rag?.sets.often).toBeNull();

    const { map: tr } = load("transformers");
    const found = compareConcepts(tr, [
      named(tr, "self-attention").id,
      named(tr, "object detection").id,
    ]);
    expect(found?.sets.both).toHaveLength(3);
    expect(found?.sets.onlyB).toHaveLength(0);
    expect(found?.sets.onlyA).toHaveLength(
      (found?.a.paperIds.length ?? 0) - (found?.sets.both.length ?? 0),
    );
  });

  it("follows the year, or every year when asked", () => {
    const { map } = load("rag", { year: 2025 });
    const pair = [named(map, "PopQA").id, named(map, "retrieval-augmented generation").id] as const;
    expect(compareConcepts(map, pair)?.sets.both).toEqual(["2507.05714"]);
    expect(compareConcepts(map, pair, true)?.sets.both).toHaveLength(3);
  });

  it("shows the server's support apart when it is not the same papers", () => {
    const { map } = load("rag", {}, (doc) => {
      for (const e of doc.graph.edges) if (e.support) e.support = e.support.slice(0, 2);
    });
    const ids = [named(map, "PopQA").id, named(map, "retrieval-augmented generation").id] as const;
    const found = compareConcepts(map, ids);
    expect(found?.sets.both).toHaveLength(3);
    expect(found?.sets.often).toHaveLength(2);
  });

  it("refuses a pair that is not two concepts of this map", () => {
    const { map } = load("rag");
    const { id } = named(map, "PopQA");
    for (const pair of [null, [id, id], [id, 999999], [999999, id]] as const) {
      expect(compareConcepts(map, pair)).toBeNull();
    }
  });
});
