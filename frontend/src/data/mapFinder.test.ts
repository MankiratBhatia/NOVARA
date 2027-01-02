import { describe, expect, it } from "vitest";
import type { GraphEvidence, Landscape } from "../api/types";
import { landscapeRecording } from "../test/fixtures";
import { buildGraphModel } from "./graphModel";
import { buildLandscapeModel } from "./landscapeModel";
import { findOnMap, nameMatch, recordedNames } from "./mapFinder";
import { mapModel } from "./mapModel";

const doc = landscapeRecording("landscape", "rag").body as Landscape;
const landscape = buildLandscapeModel(doc);
const graph = buildGraphModel(doc.graph, landscape);
const names = recordedNames(landscapeRecording("evidence", "rag").body as GraphEvidence);
const find = (query: string, hidden: string[] = [], year: number | null = null) =>
  findOnMap(
    query,
    mapModel(graph, landscape, { hiddenKinds: new Set(hidden), year }),
    landscape,
    names,
  );

describe("matching a name", () => {
  it("ignores case, hyphens, spacing and accents", () => {
    for (const q of ["multi-hop", "Multi hop", "MULTIHOP", "multi\u2011hop"]) {
      expect(nameMatch(q, "multi-hop question answering"), q).toBe(1);
    }
    expect(nameMatch("pop qa", "PopQA")).toBe(0);
    expect(nameMatch("cafe", "Café")).toBe(0);
  });

  it("puts the same name before a beginning, a word and a part", () => {
    expect(["rag", "ragas", "a rag test", "GraphRAG"].map((t) => nameMatch("rag", t))).toEqual([
      0, 1, 2, 3,
    ]);
    expect(nameMatch("answering hop", "multi-hop question answering")).toBe(3);
    for (const q of ["", "  ", "-", "zebra"]) expect(nameMatch(q, "PopQA")).toBeNull();
  });
});

describe("finding on the map", () => {
  it("tells a group from a concept of the same name and from titles", () => {
    const found = find("GraphRAG");
    expect(found.concept[0]).toMatchObject({ title: "GraphRAG", detail: "Technique · 2 papers" });
    expect(found.group[0]).toMatchObject({ title: "GraphRAG", detail: "12 papers", why: null });
    expect(found.paper.length).toBeGreaterThan(0);
    for (const p of found.paper) {
      expect(p.why !== null || p.title.toLowerCase().includes("graphrag"), p.title).toBe(true);
    }
    const reasons = found.paper.map((p) => p.why !== null);
    expect(reasons).toEqual([...reasons].sort());
  });

  it("finds every concept, group and paper by its own name", () => {
    for (const c of graph.concepts) {
      expect(find(c.label).concept.map((f) => f.key)).toContain(`concept:${String(c.id)}`);
    }
    for (const t of landscape.themes) {
      expect(find(t.title).group.map((f) => f.key)).toContain(`group:${String(t.rank)}`);
    }
    for (const p of doc.papers) {
      expect(find(p.title).paper[0]?.key).toBe(`paper:${p.paper_id}`);
      expect(find(`arXiv:${p.paper_id}v2`).paper[0]?.key).toBe(`paper:${p.paper_id}`);
    }
  });

  it("uses the recorded words for a concept, and says so", () => {
    const qa = find("QA").concept.find((f) => f.title === "question answering");
    expect(qa?.why).toBe("Recorded as “QA”");
    expect(find("QA").concept[0]?.title).toBe("question answering");
  });

  it("finds what a filter hides, names the filter and gives the change that shows it", () => {
    expect(find("PopQA", ["dataset", "task"]).concept[0]?.hidden).toEqual({
      by: "the Datasets filter",
      patch: { hide: ["task"] },
    });
    expect(find("2507.05714", [], 2022).paper[0]?.hidden).toEqual({
      by: "the year 2022",
      patch: { year: null },
    });
    expect(find("PopQA").concept[0]?.hidden).toBeNull();
  });

  it("finds nothing for nothing", () => {
    for (const q of ["", "   ", "zzzz", "<script>"]) {
      expect(find(q)).toEqual({ concept: [], group: [], paper: [] });
    }
  });
});
