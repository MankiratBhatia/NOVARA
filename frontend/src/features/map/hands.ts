/**
 * Where everything lies on the map's desk. Each group of papers is a hand of sheets fanned open,
 * oldest on the left; hands lie along the top and the bottom with the shared concepts between
 * them. Pure: the page's measures come in as numbers.
 */
import { kindName } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import type { MapConcept, MapModel } from "../../data/mapModel";

export const CARD = { width: 72, height: 94 } as const;
/** How far a sheet is pulled out of its hand, in pixels. */
export const PULL = 24;

export type Side = "top" | "bottom";

export interface Sheet {
  id: string;
  /** Degrees, clockwise. */
  turn: number;
  /** How far the sheet lies outside the middle of its hand's curve, in pixels. */
  sag: number;
}

export interface Hand {
  themeId: number;
  rank: number;
  side: Side;
  sheets: Sheet[];
  /** The same sheets as they are fanned: one row, or several where the desk is narrow. */
  rows: Sheet[][];
}

/** Below this width the hands lie under one another and no thread is drawn (map.css). */
export const NARROW = 640;
const ROW_MOST = 8;

/** The sheets of one hand. A hand at the top is held from above, so its curve is mirrored. */
function fan(ids: readonly string[], side: Side): Sheet[] {
  const middle = (ids.length - 1) / 2;
  const turnMost = Math.min(11, ids.length * 1.4);
  const sagMost = Math.min(18, ids.length * 1.5);
  const sign = side === "top" ? -1 : 1;
  return ids.map((id, i) => {
    const t = middle === 0 ? 0 : (i - middle) / middle;
    return { id, turn: sign * t * turnMost, sag: sign * t * t * sagMost };
  });
}

/** One hand per group that has papers left, large and small groups shared between the rows. */
export function handsOf(map: MapModel, model: LandscapeModel, width: number): Hand[] {
  const narrow = width <= NARROW;
  const shown = new Set(map.paperIds);
  const date = (id: string) => model.paperById.get(id)?.published_at ?? "";
  return model.themes
    .map((theme) => ({
      theme,
      ids: (model.papersByTheme.get(theme.id) ?? [])
        .map((p) => p.paper_id)
        .filter((id) => shown.has(id))
        .sort((a, b) => date(a).localeCompare(date(b)) || a.localeCompare(b)),
    }))
    .filter(({ ids }) => ids.length > 0)
    .map(({ theme, ids }, i) => {
      // On a narrow desk they lie under one another, the largest group first.
      const side: Side = narrow || i % 4 === 0 || i % 4 === 3 ? "top" : "bottom";
      const count = narrow ? Math.ceil(ids.length / ROW_MOST) : 1;
      const most = Math.ceil(ids.length / count);
      const rows = Array.from({ length: count }, (_, r) =>
        fan(ids.slice(r * most, (r + 1) * most), side),
      );
      return { themeId: theme.id, rank: theme.rank, side, sheets: rows.flat(), rows };
    });
}

/** A tag's letter size, in pixels: larger when more papers are linked to the concept. */
export const tagSize = (count: number) => 16 + Math.min(count, 12) * 0.8;
/** About how wide a tag will be: enough to share tags out between rows before they are drawn. */
const tagWidth = (c: MapConcept) =>
  c.label.length * tagSize(c.paperIds.length) * 0.46 + kindName(c.kind).length * 6.5 + 96;

export interface Tags {
  /**
   * Linked to two papers or more: they lie on the desk. In rows, those with most papers in the
   * top hands first, and in a row from left to right like their hands, so few threads cross.
   */
  rows: MapConcept[][];
  /** By paper: the concepts no other paper shown is linked to. They are flags on the sheet. */
  own: Map<string, MapConcept[]>;
}

export function tagsOf(map: MapModel, hands: readonly Hand[], width: number): Tags {
  const place = new Map<string, { x: number; top: boolean }>();
  for (const side of ["top", "bottom"] as const) {
    const row = hands.filter((h) => h.side === side);
    // A hand takes room by its papers, and never less than a name needs (map.css).
    const room = row.map((h) => h.sheets.length + 6);
    const all = room.reduce((sum, r) => sum + r, 0);
    let before = 0;
    row.forEach((hand, i) => {
      const x = (before + (room[i] ?? 0) / 2) / all;
      before += room[i] ?? 0;
      for (const sheet of hand.sheets) place.set(sheet.id, { x, top: side === "top" });
    });
  }

  const shared: { concept: MapConcept; x: number; top: number }[] = [];
  const own = new Map<string, MapConcept[]>();
  for (const concept of map.single) {
    const only = concept.paperIds[0] ?? "";
    own.set(only, [...(own.get(only) ?? []), concept]);
  }
  for (const concept of map.shared) {
    const at = concept.paperIds.flatMap((id) => place.get(id) ?? []);
    shared.push({
      concept,
      x: at.reduce((sum, p) => sum + p.x, 0) / at.length,
      top: at.filter((p) => p.top).length / at.length,
    });
  }

  const total = shared.reduce((sum, s) => sum + tagWidth(s.concept), 0);
  const count = Math.max(1, Math.ceil(total / (width * 0.8)));
  const byLabel = (a: MapConcept, b: MapConcept) => a.label.localeCompare(b.label, "en");
  shared.sort((a, b) => b.top - a.top || a.x - b.x || byLabel(a.concept, b.concept));
  const rows: (typeof shared)[] = Array.from({ length: count }, () => []);
  let filled = 0;
  for (const tag of shared) {
    const middle = filled + tagWidth(tag.concept) / 2;
    rows[Math.min(count - 1, Math.floor((middle / total) * count))]?.push(tag);
    filled += tagWidth(tag.concept);
  }
  return {
    rows: rows
      .filter((row) => row.length > 0)
      .map((row) =>
        row.sort((a, b) => a.x - b.x || byLabel(a.concept, b.concept)).map((t) => t.concept),
      ),
    own,
  };
}

export interface Point {
  x: number;
  y: number;
}

export interface Around {
  /** The sheet's top and bottom edge with every lift and pull allowed for. */
  top: number;
  bottom: number;
}

/**
 * Where a sheet's title goes: towards the concepts, where the desk has room, so it covers
 * neither the controls above nor the sheet itself. Away from them only when the first place is
 * off the screen and the second is not. All in the desk's own pixels.
 */
export function noteTop(
  around: Around,
  height: number,
  side: Side,
  screen: { top: number; bottom: number },
): number {
  const gap = 10;
  const below = around.bottom + gap;
  const above = around.top - gap - height;
  // Nothing above the desk's own top is free: the controls are there.
  const fits = (top: number) => top >= Math.max(0, screen.top) && top + height <= screen.bottom;
  const [first, second] = side === "top" ? [below, above] : [above, below];
  return fits(first) || !fits(second) ? first : second;
}

/**
 * Where a thread meets a sheet: the middle of the edge that faces the concepts. `box` is the
 * sheet's place before it is turned; it turns about the middle of its far edge.
 */
export function threadEnd(
  box: { left: number; top: number },
  sheet: Sheet,
  side: Side,
  pulled: boolean,
): Point {
  const angle = (sheet.turn * Math.PI) / 180;
  const reach = CARD.height + (pulled ? PULL : 0);
  const x = box.left + CARD.width / 2;
  return side === "bottom"
    ? {
        x: x + Math.sin(angle) * reach,
        y: box.top + sheet.sag + CARD.height - Math.cos(angle) * reach,
      }
    : { x: x - Math.sin(angle) * reach, y: box.top + sheet.sag + Math.cos(angle) * reach };
}

/** A slack thread between two points: it leaves and arrives upright. */
export function thread(from: Point, to: Point): string {
  const bend = (to.y - from.y) * 0.55;
  const n = (v: number) => String(Math.round(v * 10) / 10);
  return `M${n(from.x)} ${n(from.y)}C${n(from.x)} ${n(from.y + bend)} ${n(to.x)} ${n(to.y - bend)} ${n(to.x)} ${n(to.y)}`;
}

export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** "rag" is an abbreviation; any other topic only starts with a capital. */
export const topicTitle = (topic: string) =>
  /^[a-z]{2,4}$/.test(topic) ? topic.toUpperCase() : capital(topic);
