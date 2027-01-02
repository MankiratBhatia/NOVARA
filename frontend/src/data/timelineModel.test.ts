import { describe, expect, it } from "vitest";
import type { Graph, History, Landscape } from "../api/types";
import { landscapeRecording } from "../test/fixtures";
import { buildGraphModel } from "./graphModel";
import { buildLandscapeModel } from "./landscapeModel";
import {
  buildTimeline,
  claimsByPaper,
  followed,
  ideasToFollow,
  sameFollow,
  spanOf,
  type Timeline,
} from "./timelineModel";

const SLUGS = [
  "rag",
  "transformers",
  "hyperspectral-image-fusion",
  "text-to-motion-diffusion-model",
];

function world(slug: string) {
  const model = buildLandscapeModel(landscapeRecording("landscape", slug).body as Landscape);
  return {
    model,
    graph: buildGraphModel(landscapeRecording("graph", slug).body as Graph, model),
    history: landscapeRecording("history", slug).body as History,
  };
}

const years = (t: Timeline) => t.stops.flatMap((s) => (s.kind === "year" ? [s] : []));
const papersOf = (t: Timeline) => [...years(t).flatMap((y) => y.papers), ...t.undated.papers];
const worksOf = (t: Timeline) => [...years(t).flatMap((y) => y.works), ...t.undated.works];

describe.each(SLUGS)("%s", (slug) => {
  const { model, graph, history } = world(slug);

  it("has every paper and every cited work once, oldest first, and every year or gap", () => {
    const t = buildTimeline(model, history);
    const papers = papersOf(t);
    expect(papers.map((p) => p.paper_id).sort()).toEqual([...model.paperById.keys()].sort());
    const dates = papers.flatMap((p) => p.published_at ?? []);
    expect(dates).toEqual([...dates].sort());
    expect(
      worksOf(t)
        .map((w) => w.id)
        .sort(),
    ).toEqual(history.cited_works.map((w) => w.id).sort());
    expect(worksOf(t).some((w) => model.paperById.has(w.arxivId ?? ""))).toBe(false);
    // No year between the first and the last is skipped in silence.
    let next: number | null = null;
    for (const stop of t.stops) {
      const [from, to] = stop.kind === "gap" ? [stop.from, stop.to] : [stop.year, stop.year];
      if (next !== null) expect(from).toBe(next);
      next = to + 1;
    }
    expect(t.listed).toBe(history.papers_with_references.length);
  });

  it("shows the papers alone until the history is there", () => {
    const t = buildTimeline(model, undefined);
    expect(papersOf(t)).toHaveLength(model.doc.papers.length);
    expect(worksOf(t)).toEqual([]);
  });

  it("follows one group: its papers, and the works two or more of them cite", () => {
    for (const theme of model.themes) {
      const it = followed({ kind: "theme", rank: theme.rank }, model, graph);
      const t = buildTimeline(model, history, it?.paperIds ?? null);
      expect(papersOf(t).every((p) => p.theme_id === theme.id)).toBe(true);
      expect(papersOf(t)).toHaveLength(model.papersByTheme.get(theme.id)!.length);
      for (const w of worksOf(t)) {
        expect(w.citedBy.length).toBeGreaterThanOrEqual(2);
        expect(w.citedBy.length).toBeLessThanOrEqual(t.listed);
        expect(w.citedBy.every((id) => it?.paperIds.has(id))).toBe(true);
      }
    }
  });
});

describe("following an idea", () => {
  const { model, graph, history } = world("rag");

  it("offers ideas of two papers or more, and keeps the one followed now", () => {
    const offered = ideasToFollow(graph, null);
    expect(offered.length).toBeGreaterThan(0);
    for (const c of offered)
      expect(new Set(c.papers.map((p) => p.paperId)).size).toBeGreaterThanOrEqual(2);
    const single = graph.concepts.find((c) => !offered.includes(c));
    expect(single).toBeDefined();
    expect(ideasToFollow(graph, { kind: "concept", id: single!.id })).toContain(single);
  });

  it("shows its papers once each, and no list of first mentions", () => {
    const idea = ideasToFollow(graph, null)[0]!;
    const it = followed({ kind: "concept", id: idea.id }, model, graph)!;
    const t = buildTimeline(model, history, it.paperIds);
    expect(new Set(papersOf(t).map((p) => p.paper_id))).toEqual(it.paperIds);
    expect(years(t).flatMap((y) => y.ideas)).toEqual([]);
  });

  it("knows nothing of what is not on this map", () => {
    expect(followed({ kind: "concept", id: 999_999 }, model, graph)).toBeNull();
    expect(followed({ kind: "theme", rank: 99 }, model, graph)).toBeNull();
    expect(followed(null, model, graph)).toBeNull();
  });

  it("tells two things followed apart", () => {
    expect(sameFollow(null, null)).toBe(true);
    expect(sameFollow({ kind: "theme", rank: 2 }, { kind: "theme", rank: 2 })).toBe(true);
    expect(sameFollow({ kind: "theme", rank: 2 }, { kind: "concept", id: 2 })).toBe(false);
    expect(sameFollow({ kind: "theme", rank: 2 }, null)).toBe(false);
  });
});

describe("years", () => {
  const { model, history } = world("rag");

  it("keeps one year of both papers and works", () => {
    const t = buildTimeline(model, history, null, 2024);
    expect(years(t).map((y) => y.year)).toEqual([2024]);
    expect(papersOf(t)).toHaveLength(model.years.find((y) => y.year === 2024)!.count);
    expect(buildTimeline(model, history, null, 1950).stops).toEqual([]);
  });

  it("lists a paper without a stated year apart", () => {
    const doc = structuredClone(model.doc);
    const paper = doc.papers[0]!;
    Object.assign(paper, { year: null, published_at: null });
    const t = buildTimeline(buildLandscapeModel(doc), history);
    expect(t.undated.papers.map((p) => p.paper_id)).toEqual([paper.paper_id]);
  });

  it("names a run of years", () => {
    expect(spanOf({ from: 2010, to: 2018 })).toBe("2010–2018");
    expect(spanOf({ from: 2010, to: 2010 })).toBe("2010");
  });

  it("has an entry for every paper's claims", () => {
    expect([...claimsByPaper(history).keys()].sort()).toEqual([...model.paperById.keys()].sort());
    expect(claimsByPaper(undefined).size).toBe(0);
  });
});
