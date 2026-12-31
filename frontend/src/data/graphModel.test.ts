import { describe, expect, it } from "vitest";
import type { Graph, Landscape } from "../api/types";
import { landscapeRecording, recorded } from "../test/fixtures";
import { startPositions } from "../features/lenses/mapLayout";
import { buildGraphModel, byRelation, visibleMap } from "./graphModel";
import { buildLandscapeModel } from "./landscapeModel";

const SLUGS = recorded.topics.body.map((t) => t.slug);
const load = (slug: string) => {
  const doc = landscapeRecording("landscape", slug).body as Landscape;
  const model = buildLandscapeModel(doc);
  return { doc, model, graph: buildGraphModel(doc.graph, model) };
};
const ALL = { hiddenKinds: new Set<string>(), year: null };

describe.each(SLUGS)("the idea graph of %s", (slug) => {
  const { doc, model, graph } = load(slug);

  it("is the graph the graph endpoint serves", () => {
    const served = landscapeRecording("graph", slug).body as Graph;
    expect(doc.graph.nodes).toEqual(served.nodes);
    expect(doc.graph.edges).toEqual(served.edges);
  });

  it("keeps every node and every link, once", () => {
    const concepts = doc.graph.nodes.filter((n) => n.type === "concept");
    expect(graph.concepts.map((c) => c.label).sort()).toEqual(concepts.map((n) => n.label).sort());
    const links = [
      ...graph.concepts.flatMap((c) =>
        c.papers.map((l) => `paper:${l.paperId} ${l.relation} concept:${String(c.id)}`),
      ),
      ...graph.paperLinks.map((l) => `paper:${l.source} ${l.relation} paper:${l.target}`),
    ];
    const stored = doc.graph.edges
      .filter((e) => !e.derived)
      .map((e) => `${e.source} ${e.relation} ${e.target}`);
    expect(links.sort()).toEqual(stored.sort());
    const related = graph.concepts.reduce((n, c) => n + c.related.length, 0);
    expect(related).toBe(2 * doc.graph.edges.filter((e) => e.derived).length);
    const byPaper = [...graph.conceptsByPaper.values()].reduce((n, l) => n + l.length, 0);
    expect(byPaper + graph.paperLinks.length).toBe(stored.length);
  });

  it("shows every paper, linked or not, when nothing is filtered", () => {
    const map = visibleMap(graph, model, ALL);
    expect(map.paperIds).toHaveLength(doc.papers.length);
    const linked = new Set(map.concepts.flatMap((c) => c.papers.map((l) => l.paperId)));
    for (const id of map.unlinkedPaperIds) expect(linked.has(id)).toBe(false);
    expect(linked.size + map.unlinkedPaperIds.length).toBe(doc.papers.length);
  });

  it("starts the drawing from the same distinct places every time", () => {
    const map = visibleMap(graph, model, ALL);
    const first = startPositions(map, model);
    expect([...startPositions(map, model)]).toEqual([...first]);
    expect(first.size).toBe(map.paperIds.length + map.concepts.length);
    const places = new Set([...first.values()].map((p) => `${p.x.toFixed(3)} ${p.y.toFixed(3)}`));
    expect(places.size).toBe(first.size);
  });
});

describe("filters", () => {
  const { model, graph } = load("rag");

  it("leaves out a kind of concept, and links to it", () => {
    const map = visibleMap(graph, model, { hiddenKinds: new Set(["technique"]), year: null });
    expect(map.concepts.some((c) => c.kind === "technique")).toBe(false);
    const ids = new Set(map.concepts.map((c) => c.id));
    for (const c of map.concepts) for (const r of c.related) expect(ids.has(r.id)).toBe(true);
  });

  it("keeps one year's papers and only the concepts linked to them", () => {
    const map = visibleMap(graph, model, { ...ALL, year: 2024 });
    expect(map.paperIds).toHaveLength(8);
    for (const c of map.concepts) {
      expect(c.papers.length).toBeGreaterThan(0);
      for (const l of c.papers) expect(model.paperById.get(l.paperId)?.year).toBe(2024);
    }
    expect(visibleMap(graph, model, { ...ALL, year: 1999 })).toEqual({
      paperIds: [],
      concepts: [],
      paperLinks: [],
      unlinkedPaperIds: [],
    });
  });

  it("drops a link whose ends are not in the document", () => {
    const doc = model.doc;
    const edge = doc.graph.edges.find((e) => e.source.startsWith("paper:"));
    if (edge === undefined) throw new Error("no paper link recorded");
    const edges = [
      { ...edge, target: "concept:999999" },
      { ...edge, source: "paper:0000.00000" },
      { ...edge, target: "nonsense" },
    ];
    const cut = buildGraphModel({ ...doc.graph, edges }, model);
    expect(cut.conceptsByPaper.size).toBe(0);
    expect(cut.paperLinks).toEqual([]);
  });

  it("groups links by relation in order", () => {
    const groups = byRelation([
      { relation: "USES", n: 1 },
      { relation: "USES", n: 2 },
      { relation: "ADDRESSES", n: 3 },
    ]);
    expect(groups.map((g) => [g.relation, g.links.length])).toEqual([
      ["USES", 2],
      ["ADDRESSES", 1],
    ]);
  });
});
