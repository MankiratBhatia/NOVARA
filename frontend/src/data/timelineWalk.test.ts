import { describe, expect, it } from "vitest";
import type { History, Landscape } from "../api/types";
import { landscapeRecording } from "../test/fixtures";
import { buildLandscapeModel } from "./landscapeModel";
import { mapCitations, showsCitations } from "./timelineModel";
import { buildWalk, periodsOf, SHORTEST_WALK } from "./timelineWalk";

const SLUGS = [
  "rag",
  "transformers",
  "hyperspectral-image-fusion",
  "text-to-motion-diffusion-model",
];

const world = (slug: string) => ({
  model: buildLandscapeModel(landscapeRecording("landscape", slug).body as Landscape),
  history: landscapeRecording("history", slug).body as History,
});

describe.each(SLUGS)("%s: the walk", (slug) => {
  const { model, history } = world(slug);
  const walk = buildWalk(model, history);

  it("visits a few things once each: works they share, a survey, a paper for each period, by year", () => {
    expect(walk.length).toBeGreaterThanOrEqual(SHORTEST_WALK);
    expect(walk.length).toBeLessThanOrEqual(8);
    expect(new Set(walk.map((s) => s.id)).size).toBe(walk.length);
    const years = walk.map((s) => s.year ?? 0);
    expect(years).toEqual([...years].sort((a, b) => a - b));
    const of = (part: string) => walk.filter((s) => s.part === part);
    expect(of("start").length).toBeLessThanOrEqual(2);
    expect(of("survey").length).toBeLessThanOrEqual(1);
    expect(new Set(of("forward").map((s) => s.year)).size).toBe(of("forward").length);
    for (const stop of walk) expect(stop.onMap).toBe(model.paperById.has(stop.id));
  });

  it("gives a reason that the stored lists bear out", () => {
    const listed = history.papers_with_references.length;
    for (const stop of walk) {
      const work = history.cited_works.find((w) => (w.arxiv_id ?? w.id) === stop.id);
      if (stop.part === "start") expect(work!.cited_by.length * 2).toBeGreaterThanOrEqual(listed);
      if (!stop.onMap)
        expect(stop.why).toContain(
          `at least ${String(work?.cited_by.length)} of the ${String(listed)} papers`,
        );
      const said = /at least (\d+) of the papers here/.exec(stop.why)?.[1];
      if (said !== undefined)
        expect(history.map_citations.filter((c) => c.cited === stop.id)).toHaveLength(Number(said));
      if (stop.part === "forward") {
        expect(stop.claim).not.toBeNull();
        expect(stop.title).not.toMatch(/\b(survey|review|overview)\b/i);
      }
    }
  });

  it("can be made for one group, from its own papers", () => {
    for (const theme of model.themes) {
      const ids = new Set(model.papersByTheme.get(theme.id)!.map((p) => p.paper_id));
      for (const stop of buildWalk(model, history, ids))
        if (stop.onMap) expect(ids.has(stop.id)).toBe(true);
    }
  });
});

it("starts RAG at the paper that named it, and has the survey most of these papers cite", () => {
  const { model, history } = world("rag");
  const walk = buildWalk(model, history);
  expect(walk[0]).toMatchObject({ part: "start", arxivId: "2005.11401", year: 2020 });
  expect(walk.find((s) => s.part === "survey")).toMatchObject({ arxivId: "2312.10997" });
});

describe("periods", () => {
  const of = (...counts: number[]) => counts.map((count, i) => ({ year: 2000 + i, count }));

  it("is each year, while they are few", () => {
    expect(periodsOf(of(1, 8, 14))).toEqual([2000, 2001, 2002].map((y) => ({ from: y, to: y })));
    expect(periodsOf([])).toEqual([]);
  });

  it("joins neighbouring years into even periods, leaving none out", () => {
    expect(periodsOf(of(1, 1, 1, 1, 4, 4, 4, 4))).toEqual([
      { from: 2000, to: 2003 },
      ...[2004, 2005, 2006, 2007].map((y) => ({ from: y, to: y })),
    ]);
    const cut = periodsOf(of(1, 1, 1, 1, 2, 2, 4, 2, 6, 7, 7, 6));
    expect(cut).toHaveLength(5);
    expect(cut[0]?.from).toBe(2000);
    expect(cut.at(-1)?.to).toBe(2011);
    for (const [i, p] of cut.entries()) if (i > 0) expect(p.from).toBe((cut[i - 1]?.to ?? 0) + 1);
  });
});

describe("who cites whom", () => {
  it("is shown where a map has enough of it, and kept to the papers looked at", () => {
    expect(SLUGS.filter((s) => showsCitations(world(s).history))).toEqual([
      "transformers",
      "hyperspectral-image-fusion",
    ]);
    expect(showsCitations(undefined)).toBe(false);
    const { model, history } = world("hyperspectral-image-fusion");
    const all = mapCitations(history);
    for (const { citing, cited } of all) {
      expect(model.paperById.has(citing) && model.paperById.has(cited)).toBe(true);
      expect(citing).not.toBe(cited);
    }
    const ids = new Set(all.slice(0, 1).flatMap((c) => [c.citing, c.cited]));
    for (const c of mapCitations(history, ids))
      expect(ids.has(c.citing) && ids.has(c.cited)).toBe(true);
  });
});
