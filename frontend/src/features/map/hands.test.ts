import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import type { Landscape } from "../../api/types";
import { buildGraphModel } from "../../data/graphModel";
import { buildLandscapeModel } from "../../data/landscapeModel";
import { mapModel } from "../../data/mapModel";
import { contrast, tokensOf } from "../../design/contrast";
import { landscapeRecording, recorded } from "../../test/fixtures";
import { CARD, handsOf, noteTop, tagsOf, threadEnd, topicTitle } from "./hands";

const SLUGS = recorded.topics.body.map((t) => t.slug);
function load(slug: string, width = 1300) {
  const model = buildLandscapeModel(landscapeRecording("landscape", slug).body as Landscape);
  const map = mapModel(buildGraphModel(model.doc.graph, model), model, {
    hiddenKinds: new Set(),
    year: null,
  });
  const hands = handsOf(map, model, width);
  return { model, map, hands, tags: tagsOf(map, hands, width) };
}

describe("the map's hands and tags", () => {
  it.each(SLUGS)("%s: nothing is lost and papers run from old to new", (slug) => {
    for (const width of [1300, 360]) {
      const { model, map, hands, tags } = load(slug, width);
      expect(hands.flatMap((h) => h.sheets.map((s) => s.id)).sort()).toEqual(
        [...map.paperIds].sort(),
      );
      for (const hand of hands) {
        const dates = hand.sheets.map((s) => model.paperById.get(s.id)?.published_at ?? "");
        expect(dates).toEqual([...dates].sort());
        expect(hand.rows).toHaveLength(width > 640 ? 1 : Math.ceil(hand.sheets.length / 8));
      }
      const own = [...tags.own.values()].flat();
      const placed = [...tags.rows.flat(), ...own].map((c) => c.id).sort();
      const linked = map.concepts.filter((c) => c.paperIds.length > 0).map((c) => c.id);
      expect(placed).toEqual(linked.sort());
    }
  });

  it("ends a thread on the edge that faces the concepts", () => {
    const box = { left: 100, top: 200 };
    const flat = { id: "a", turn: 0, sag: 0 };
    expect(threadEnd(box, flat, "bottom", false)).toEqual({ x: 100 + CARD.width / 2, y: 200 });
    expect(threadEnd(box, flat, "top", false).y).toBe(200 + CARD.height);
    expect(threadEnd(box, flat, "top", true).y).toBeGreaterThan(200 + CARD.height);
    expect(threadEnd(box, { ...flat, turn: 10 }, "bottom", false).x).toBeGreaterThan(136);
  });

  it("puts a sheet's title towards the concepts, never over the controls or the sheet", () => {
    const screen = { top: -300, bottom: 800 };
    const sheet = { top: 10, bottom: 150 };
    expect(noteTop(sheet, 100, "top", screen)).toBe(160);
    expect(noteTop({ top: 500, bottom: 640 }, 100, "bottom", screen)).toBe(390);
    // No room there: the other side, unless that would lie over the controls above the desk.
    expect(noteTop({ top: 500, bottom: 640 }, 100, "bottom", { top: 450, bottom: 900 })).toBe(650);
    expect(noteTop({ top: 400, bottom: 540 }, 100, "top", { top: 0, bottom: 600 })).toBe(290);
    expect(noteTop(sheet, 100, "top", { top: -300, bottom: 200 })).toBe(160);
  });

  it("writes a topic's name as a title", () => {
    expect(["rag", "transformers"].map(topicTitle)).toEqual(["RAG", "Transformers"]);
  });
});

describe("the map's colours", () => {
  const css = readFileSync(resolve(process.cwd(), "src/features/map/map.css"), "utf8");
  const light = tokensOf(css, ".look-desk");
  const dark = tokensOf(css, ':root[data-theme="dark"] .look-desk');

  it("keeps the two dark blocks the same", () => {
    expect(tokensOf(css, ':root:not([data-theme="light"]) .look-desk')).toEqual(dark);
    expect(Object.keys(dark).sort()).toEqual(Object.keys(light).sort());
  });

  it.each([
    ["light", light],
    ["dark", dark],
  ])("%s: text and shapes can be told from their ground", (_, t) => {
    const of = (name: string) => t[name] ?? "";
    for (const ground of ["bg", "surface", "sunk", "surface-2"]) {
      for (const text of ["ink", "muted", "nova-ink"]) {
        expect(contrast(of(text), of(ground)), `${text} on ${ground}`).toBeGreaterThanOrEqual(4.5);
      }
    }
    for (const c of ["nova", "t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8"]) {
      expect(contrast(of(c), of("surface")), c).toBeGreaterThanOrEqual(3);
    }
    expect(contrast(of("on-night-soft"), of("night"))).toBeGreaterThanOrEqual(4.5);
  });
});
