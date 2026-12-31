/**
 * Where the map's drawing starts from: papers around the centre of their theme, themes around a
 * circle, and each concept at the middle of its papers. The layout then moves everything from
 * here with no random step, so the same landscape always gives the same drawing.
 */
import type { VisibleMap } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";

export interface Point {
  x: number;
  y: number;
}

const RING = 320;
/** The golden angle: successive points spread evenly and never coincide. */
const TURN = Math.PI * (3 - Math.sqrt(5));

function spiral(index: number, step: number): Point {
  const r = step * Math.sqrt(index);
  return { x: r * Math.cos(index * TURN), y: r * Math.sin(index * TURN) };
}

/** Positions by drawing id (`paper:<arXiv id>`, `concept:<id>`). */
export function startPositions(map: VisibleMap, model: LandscapeModel): Map<string, Point> {
  const out = new Map<string, Point>();
  const placed = new Map<number, number>();
  for (const id of map.paperIds) {
    const themeId = model.paperById.get(id)?.theme_id ?? -1;
    const at = model.themes.findIndex((t) => t.id === themeId);
    const angle = (2 * Math.PI * Math.max(at, 0)) / Math.max(model.themes.length, 1);
    const n = placed.get(themeId) ?? 0;
    placed.set(themeId, n + 1);
    const offset = spiral(n, 45);
    out.set(`paper:${id}`, {
      x: RING * Math.cos(angle) + offset.x,
      y: RING * Math.sin(angle) + offset.y,
    });
  }
  map.concepts.forEach((concept, i) => {
    const points = concept.papers.flatMap((l) => out.get(`paper:${l.paperId}`) ?? []);
    const middle = (axis: "x" | "y") =>
      points.length === 0 ? 0 : points.reduce((sum, p) => sum + p[axis], 0) / points.length;
    const offset = spiral(i + 1, 12);
    out.set(`concept:${String(concept.id)}`, {
      x: middle("x") + offset.x,
      y: middle("y") + offset.y,
    });
  });
  return out;
}
