import {
  clamp,
  geoMix,
  mix,
  must,
  pull,
  segment,
  settle,
  shortTurn,
  smoother,
  tint,
} from "./motion";
import { COLOURS, GROUPS, PAPERS, type GroupFact } from "./papers";

/**
 * Scene 02, "Find the pattern", drawn on a canvas.
 *
 * Every paper is a small title page. The pages lie loose at first; the lens reads three of them;
 * a thread then joins the papers of one group, colours them and pulls them in, where each page
 * folds into one piece of a ring. A piece takes one eighth of a circle, so the shape shows the
 * size of the group: eight papers close the ring, four make half of it.
 *
 * Everything is a function of `s`, the screens scrolled inside the scene, so scrolling back
 * plays it backwards.
 */

/** The film's length, in screens. */
export const FILM = 5.76;
/** How many screens before its own start the next scene is already in place, underneath. */
export const EARLY = 0.75;

/** The film's cues, in screens. */
export const CUE = {
  lens: [0.62, 1.16],
  read: [1.16, 1.4],
  to2: [1.4, 1.68],
  read2: [1.68, 1.9],
  to3: [1.9, 2.18],
  read3: [2.18, 2.42],
  hub: [2.42, 2.95],
  head: [3.56, 4],
  pick: [4.5, 4.88],
  fill: [5.11, 5.34],
  open: [5.21, 5.76],
} as const;
const HOLD = 4.5;

/** Each group in turn: its thread runs, its pages take its colour, then they are pulled in. */
const TURN = { from: 2.3, spread: 0.72, thread: 0.3, wait: 0.24, len: 0.72, file: 0.12 };

const EIGHTH = Math.PI / 4;
/** Height of a page over its width, and the inner over the outer radius of a ring. */
const TALLNESS = 1.36;
const INNER = 0.43;

/** Upright screens: two columns on a phone, three on a tablet, filled from menu to headline. */
const PHONE = [
  [1, 4, 6, 7],
  [2, 3, 5, 8],
];
const TABLET = [
  [1, 4, 7],
  [2, 6, 8],
  [3, 5],
];

/** The three titles the lens reads, and the one it opens at the end. */
const READ = ["Transformers in Vision", "Are Transformers More", "Transformers in Healthcare"];
const PICK = "Introduction to Transformers";

const SERIF = '"Newsreader Variable"';
const SANS = '"Landing Sans"';
/** Loaded before the titles are measured. */
export const CANVAS_FONTS = [`500 20px ${SERIF}`, `600 20px ${SANS}`];

const { paper: PAPER, ink: INK, green: GREEN, glass: GLASS } = COLOURS;

interface Group extends GroupFact {
  k: number;
  pages: Page[];
  /** The name, broken into lines. */
  lines: string[];
  x: number;
  y: number;
  outer: number;
  inner: number;
  /** When its turn starts, in screens. */
  start: number;
}

interface Page {
  id: string;
  title: string;
  date: string;
  group: Group;
  /** Its place in the group, in the order the papers were published. */
  index: number;
  /** The title set on a page 100 wide: its lines, their widths and the type size. */
  lines: string[];
  bars: number[];
  size: number;
  /** The loose field: position, turn, width and nearness. */
  x0: number;
  y0: number;
  r0: number;
  w0: number;
  near: number;
  /** The place in the ring: angle, distance from the centre and width. */
  a1: number;
  d1: number;
  w1: number;
  /** The way in: start angle and distance round the group's centre, and the turns to make. */
  a0: number;
  d0: number;
  swing: number;
  twist: number;
}

/** Where a page is at one moment. */
interface Pose {
  x: number;
  y: number;
  w: number;
  r: number;
  /** How far it is into the ring, how coloured, and how folded, 0 to 1 each. */
  arrived: number;
  coloured: number;
  fold: number;
  quiet: number;
}

/** The lens: its place and radius, the point it looks at and how much it enlarges. */
export interface Lens {
  x: number;
  y: number;
  r: number;
  lookX: number;
  lookY: number;
  zoom: number;
  /** At the end the glass fills with colour, then becomes a hole onto the next scene. */
  filled: number;
  hole: boolean;
}

export interface PatternParts {
  field: HTMLElement;
  canvas: HTMLCanvasElement;
  loose: HTMLElement;
  headline: HTMLElement;
  headlineWords: HTMLElement;
  count: HTMLElement;
}

type Point = [number, number];
type Aim = Omit<Lens, "filled" | "hole">;

const cue = (s: number, key: keyof typeof CUE) => segment(s, CUE[key][0], CUE[key][1]);

function buildGroups(): Group[] {
  return Object.entries(GROUPS).map(([key, fact]) => {
    const k = Number(key);
    const group: Group = {
      ...fact,
      k,
      pages: [],
      lines: [],
      x: 0,
      y: 0,
      outer: 1,
      inner: INNER,
      start: 0,
    };
    group.pages = PAPERS.filter((p) => p.group === k)
      .sort((a, b) => a.date.localeCompare(b.date))
      .map((p, index) => ({
        id: p.id,
        title: displayTitle(p.title),
        date: p.date,
        group,
        index,
        lines: [],
        bars: [],
        size: 0,
        x0: 0,
        y0: 0,
        r0: 0,
        w0: 1,
        near: 1,
        a1: 0,
        d1: 1,
        w1: 1,
        a0: 0,
        d0: 1,
        swing: 0,
        twist: 0,
      }));
    return group;
  });
}

/** The title as shown: the one formula as plain letters, and no line ending in ": A". */
export function displayTitle(title: string): string {
  return title.replace("$μ$P", "μP").replace(/: (A|An|The) /, ": $1\u00a0");
}

/** The groups with their papers' titles in order, for people who do not see the drawing. */
export function groupList(): { name: string; titles: string[] }[] {
  return buildGroups().map((g) => ({ name: g.name, titles: g.pages.map((p) => p.title) }));
}

export class PatternScene {
  private readonly groups = buildGroups();
  private readonly pages = this.groups.flatMap((g) => g.pages);
  private readonly read = READ.map((t) => must(this.pages.find((p) => p.title.startsWith(t))));
  private readonly pick = must(this.pages.find((p) => p.title.startsWith(PICK)));
  /** From the farthest page to the nearest, the order they are drawn in. */
  private byDepth: Page[] = [];

  private W = 1;
  private H = 1;
  private dpr = 1;
  private tall = false;
  private unit = 1;
  private lensRadius = 1;
  private labelSize = 12;

  private shown: boolean | null = null;
  private soft = 0;
  private clock = 0;

  private readonly parts: PatternParts;
  private readonly cx: CanvasRenderingContext2D;
  /** Reduced motion: the finished poster stands still. */
  private readonly still: boolean;
  /** Asks for another frame while the film catches up with the scroll. */
  private readonly wake: () => void;

  constructor(parts: PatternParts, cx: CanvasRenderingContext2D, still: boolean, wake: () => void) {
    this.parts = parts;
    this.cx = cx;
    this.still = still;
    this.wake = wake;
  }

  /** Lays the scene out for a window of `W` by `H`. */
  layout(W: number, H: number): void {
    const { cx } = this;
    const { canvas, headline } = this.parts;
    this.W = W;
    this.H = H;
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(W * this.dpr);
    canvas.height = Math.round(H * this.dpr);
    cx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    this.typeset();

    const style = getComputedStyle(headline);
    const tall = W < H * 1.02;
    const pad = parseFloat(style.left);
    const top = tall ? 64 : 78;
    const headTop = headline.offsetTop - parseFloat(style.fontSize) * 0.1;
    const ring = this.ringRadius(pad, top, headTop, tall);
    this.tall = tall;
    this.unit = ring * (tall ? 0.44 : 0.4);
    this.lensRadius = tall ? Math.min(W * 0.37, H * 0.22) : Math.min(H * 0.262, W * 0.2);
    this.labelSize = tall
      ? clamp(W * 0.031, 11.5, 17)
      : H < 540
        ? 10.5
        : clamp(W * 0.0098, 13.5, 19);

    for (const g of this.groups) this.wrapName(g);
    const centres = tall
      ? this.uprightCentres(ring, pad, top, headTop)
      : this.wideCentres(ring, pad, top);
    for (const g of this.groups) this.placeRing(g, ring, must(centres.get(g.k)));
    this.scatter(pad, top);
    this.planWayIn();
  }

  /** Draws the scene for `offset` pixels scrolled into it; null when it is off stage. */
  draw(offset: number): Lens | null {
    const { cx, W, H, still } = this;
    const s = this.follow(offset);
    if (s === null) return null;

    cx.clearRect(0, 0, W, H);
    const edge = H * (1 - clamp(s));
    cx.fillStyle = GREEN;
    cx.fillRect(0, Math.max(0, edge - 2), W, H);

    const poses = new Map(this.pages.map((p) => [p, this.pose(p, s)]));
    const lens = still ? null : this.lensAt(s, poses);
    if (lens !== null) {
      // A page under the lens lies straight, so its title reads level.
      for (const p of [...this.read, this.pick]) {
        const o = must(poses.get(p));
        const away = Math.hypot(o.x - lens.lookX, o.y - lens.lookY) / (o.w * 1.5);
        const straight =
          smoother(clamp(1.7 - away)) * (p === this.pick ? cue(s, "pick") : 1 - cue(s, "hub"));
        o.r = mix(o.r, 0, straight);
      }
    }
    this.drawThreads(s, poses, null);
    this.drawNames(s);
    // A page on its way passes under the rings that are already made.
    const order = [...this.byDepth].sort(
      (a, b) => must(poses.get(a)).fold - must(poses.get(b)).fold,
    );
    for (const p of order) {
      const o = must(poses.get(p));
      if (o.y < H + o.w * 2) this.drawPage(p, o, o.x, o.y, o.w, false);
    }
    this.placeWords(s);
    if (lens !== null) {
      this.cutHole(lens);
      if (s > CUE.lens[0] && !lens.hole) this.drawGlass(s, poses, lens, edge);
    }
    return lens;
  }

  /**
   * The film's time. It follows the scroll with a touch of weight, and exactly at both ends,
   * where it meets its neighbours.
   */
  private follow(offset: number): number | null {
    const { H, still } = this;
    const real = still ? HOLD - 0.1 : offset / H;
    const now = performance.now();
    const on = still || (real > 0 && real < FILM);
    if (still || !on || Math.abs(real - this.soft) > 1.1) this.soft = real;
    else this.soft += (real - this.soft) * (1 - Math.exp(-Math.min(50, now - this.clock) / 75));
    this.clock = now;
    if (Math.abs(real - this.soft) * H < 0.3) this.soft = real;
    else this.wake();
    if (this.shown !== on) {
      this.shown = on;
      this.parts.field.style.visibility = on ? "visible" : "hidden";
    }
    if (!on) return null;
    if (still) return real;
    const weight =
      smoother(segment(real, 1, 1.3)) * (1 - smoother(segment(real, FILM - 0.34, FILM - 0.04)));
    return real + (this.soft - real) * weight;
  }

  /** Sets each title on a page 100 wide: the largest size that fits, avoiding short lines. */
  private typeset(): void {
    const { cx } = this;
    cx.font = `500 100px ${SERIF}`;
    const width = (text: string) => cx.measureText(text).width / 100;
    for (const p of this.pages) {
      const words = p.title.split(/(?<=-)| +/);
      let best = -1;
      for (let size = 13.6; size >= 7; size -= 0.3) {
        const lines: string[] = [];
        let line = "";
        words.forEach((word, i) => {
          const glue = i > 0 && !must(words[i - 1]).endsWith("-") ? " " : "";
          const next = line === "" ? word : line + glue + word;
          if (line === "" || width(next) * size <= 80) line = next;
          else {
            lines.push(line);
            line = word;
          }
        });
        lines.push(line);
        const bars = lines.map((l) => width(l) * size);
        if (bars.some((b) => b > 80.5) || lines.length * size * 1.09 > 88) continue;
        const score = size - 4.5 * bars.filter((b) => b < 30).length;
        if (score > best) {
          best = score;
          p.size = size;
          p.lines = lines;
          p.bars = bars;
        }
      }
    }
  }

  private ringRadius(pad: number, top: number, headTop: number, tall: boolean): number {
    const { W, H } = this;
    if (!tall) return Math.min(W * 0.0935, H * 0.158, (headTop - top) * 0.236, (H - 150) / 5.3);
    return W < 640
      ? Math.min(W * 0.168, (headTop - top - W * 0.035 * 9 - 70) / 6.95)
      : Math.min((W - 2 * pad) / 8, (headTop - top - 190) / 5.6);
  }

  /**
   * Wide windows: four columns. The rings share one centre line and the fans one ground line;
   * the paper that stands alone sits by the headline.
   */
  private wideCentres(ring: number, pad: number, top: number): Map<number, Point> {
    const { W, H } = this;
    const side = Math.max(ring, W * 0.06);
    const gap = (W - 2 * pad - 7 * ring - 2 * side) / 3;
    const first = pad + side;
    const big = pad + side + ring + gap + 1.5 * ring;
    const third = big + 1.5 * ring + gap + ring;
    const fourth = W - pad - side;
    const line = top + ring * 1.06;
    const ground = line + ring * 2.62;
    return new Map<number, Point>([
      [2, [first, line]],
      [6, [first, ground]],
      [1, [big, line + ring * 0.62]],
      [3, [third, line]],
      [7, [third, ground]],
      [4, [fourth, line]],
      [5, [fourth, ground]],
      [8, [fourth, H - ring * 0.62]],
    ]);
  }

  /** Upright windows: columns of rings, spread between the menu and the headline. */
  private uprightCentres(
    ring: number,
    pad: number,
    top: number,
    headTop: number,
  ): Map<number, Point> {
    const { W, labelSize } = this;
    const columns = W < 640 ? PHONE : TABLET;
    const centres = new Map<number, Point>();
    columns.forEach((column, c) => {
      const x =
        c === 0
          ? pad + 1.5 * ring
          : c === columns.length - 1
            ? W - pad - ring
            : (pad + 3 * ring + W - pad - 2 * ring) / 2;
      const parts = column.map((k) => {
        const g = must(this.groups[k - 1]);
        const n = g.pages.length;
        const outer = ring * g.scale;
        const below =
          n > 4
            ? outer * Math.sin(Math.min(Math.PI / 2, (n * EIGHTH) / 2 - Math.PI / 2))
            : n === 4
              ? 0
              : -outer * INNER * Math.sin(Math.PI / 2 - (n * EIGHTH) / 2);
        const name = labelSize * (1.75 + 1.2 * (g.lines.length - 1) + 0.3);
        return { k, outer, height: outer + below + name };
      });
      const used = parts.reduce((sum, p) => sum + p.height, 0);
      const space = Math.min(
        (headTop - 26 - top - used) / (parts.length - 1),
        ring * (columns === PHONE ? 0.9 : 1.1),
      );
      let y = top + 8;
      for (const p of parts) {
        centres.set(p.k, [x, y + p.outer]);
        y += p.height + space;
      }
    });
    return centres;
  }

  private placeRing(g: Group, ring: number, [x, y]: Point): void {
    g.x = x;
    g.y = y;
    g.outer = ring * g.scale;
    g.inner = g.outer * INNER;
    // The paper opened at the end stands upright at the top of its ring.
    const middle = g.pages.includes(this.pick)
      ? g.pages.indexOf(this.pick)
      : (g.pages.length - 1) / 2;
    for (const p of g.pages) {
      p.a1 = -Math.PI / 2 + (p.index - middle) * EIGHTH;
      p.d1 = (g.inner + g.outer) / 2;
      p.w1 = (g.outer * (1 - INNER)) / TALLNESS;
    }
  }

  /**
   * The loose field. Every new page takes the emptiest of many seeded places, and a clearing
   * stays open around the first words. The seed is fixed: the field looks the same every time.
   */
  private scatter(pad: number, top: number): void {
    const { W, H, tall, unit: u } = this;
    let seed = 20;
    const random = () => {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    };
    const box = {
      x0: pad + u,
      x1: W - pad - u,
      y0: top + u * 1.05 + H * 0.022,
      y1: H - (tall ? H * 0.1 : u * 1.5),
    };
    const words = this.parts.loose.getBoundingClientRect();
    const field = this.parts.field.getBoundingClientRect();
    const clearing = {
      x0: words.left - field.left - u * 1.4,
      x1: words.right - field.left + u * 1.6,
      y0: words.top - field.top - u * 1.6,
      y1: words.bottom - field.top + u * 2,
    };
    const seats: Point[] = tall
      ? [
          [0.6, 0.27],
          [0.36, 0.5],
          [0.62, 0.7],
        ]
      : [
          [0.3, 0.4],
          [0.545, 0.6],
          [0.755, 0.41],
        ];
    const turns = [-0.13, 0.16, -0.1];
    const placed: Page[] = [];
    this.read.forEach((p, i) => {
      const seat = must(seats[i]);
      p.near = 1.05;
      p.x0 = W * seat[0];
      p.y0 = H * seat[1];
      p.r0 = must(turns[i]);
      placed.push(p);
    });
    const nearness = [1.45, 0.5, 0.86, 0.36, 1.12, 0.56, 0.72, 0.42];
    const others = this.pages
      .filter((p) => !this.read.includes(p))
      .sort((a, b) => a.id.slice(-3).localeCompare(b.id.slice(-3)));
    others.forEach((p, i) => {
      p.near = p === this.pick ? 1.2 : must(nearness[i % nearness.length]);
      let best = -Infinity;
      for (let k = 0; k < 260; k++) {
        const x = mix(box.x0, box.x1, random());
        const y = mix(box.y0, box.y1, random());
        if (x > clearing.x0 && x < clearing.x1 && y > clearing.y0 && y < clearing.y1) continue;
        let room = Infinity;
        for (const q of placed) {
          const apart = Math.hypot(q.x0 - x, (q.y0 - y) * 0.92);
          room = Math.min(room, apart - u * 0.98 * (q.near + p.near) * 0.8);
        }
        const drift = tall ? 0 : u * 0.7 * Math.sin((x / W) * 5.2 - (y / H) * 4);
        const score = Math.min(room, u * 3.1) + u * 0.9 * random() + drift;
        if (room > u * 0.16 && score > best) {
          best = score;
          p.x0 = x;
          p.y0 = y;
        }
      }
      if (best === -Infinity) {
        p.near = 0.42;
        p.x0 = mix(box.x0, box.x1, random());
        p.y0 = mix(box.y0, box.y0 + (box.y1 - box.y0) * 0.4, random());
      }
      p.r0 = (random() - 0.5) * 1.05;
      placed.push(p);
    });
    this.byDepth = [...this.pages].sort((a, b) => a.near - b.near);
  }

  /** The way in: each page curls round the centre of its own group, the largest group first. */
  private planWayIn(): void {
    for (const p of this.pages) {
      const g = p.group;
      p.w0 = this.unit * p.near;
      p.d0 = Math.hypot(p.x0 - g.x, p.y0 - g.y);
      p.a0 = Math.atan2(p.y0 - g.y, p.x0 - g.x);
      p.swing = shortTurn(p.a1 - p.a0);
      p.twist = shortTurn(p.a1 + Math.PI / 2 - p.r0);
    }
    const bySize = [...this.groups].sort((a, b) => b.pages.length - a.pages.length || a.k - b.k);
    bySize.forEach((g, i) => {
      g.start = TURN.from + TURN.spread * (i / (bySize.length - 1));
    });
  }

  private wrapName(g: Group): void {
    const { cx, W } = this;
    cx.font = `600 ${String(this.labelSize)}px ${SANS}`;
    const max = this.tall ? W * 0.31 : W * 0.5;
    g.lines = [];
    let line = "";
    for (const word of g.name.split(" ")) {
      const next = line === "" ? word : `${line} ${word}`;
      if (line !== "" && cx.measureText(next).width > max) {
        g.lines.push(line);
        line = word;
      } else line = next;
    }
    g.lines.push(line);
  }

  private pose(p: Page, s: number): Pose {
    const { W, H } = this;
    const g = p.group;
    const leaves = g.start + TURN.wait + (TURN.file * p.index) / 8;
    const t = segment(s, leaves, leaves + TURN.len);
    const e = t <= 0 ? 0 : t >= 1 ? 1 : pull(t);
    const arrived = clamp(e);

    // The field rises with the page and then drifts, near pages faster than far ones.
    const q = 1 - s;
    const late = (q + Math.sqrt(q * q + 0.012)) / 2;
    const rise = H * late * (1 + 0.55 * p.near);
    const drift = -H * 0.022 * p.near * Math.tanh(Math.max(0, s - 1) * 0.8) * (1 - smoother(t));
    const distance =
      e < 0 ? p.d0 * (1 - e * 0.9) : mix(geoMix(p.d0, p.d1, e), mix(p.d0, p.d1, e), 0.62);
    const angle = p.a0 + p.swing * Math.max(0, e);
    let x = g.x + Math.cos(angle) * distance;
    let y = g.y + Math.sin(angle) * distance + rise + drift;
    if (e !== 0 && s > 1) {
      // A page on its way never leaves the window.
      const margin = mix(p.w0, p.w1, arrived) * 0.78;
      const hold = clamp(Math.abs(e) * (e < 0 ? 25 : 8)) * (1 - smoother(clamp((e - 0.86) * 7.2)));
      x = mix(x, keepInside(x, margin, W - margin), hold);
      y = mix(y, keepInside(y, 58 + margin, H - margin), hold);
    }
    const colours = g.start + (TURN.thread * 0.8 * p.index) / 8;
    return {
      x,
      y,
      w: mix(p.w0, p.w1, arrived),
      r: p.r0 + p.twist * arrived,
      arrived,
      coloured: smoother(segment(s, colours, colours + 0.2)),
      fold: smoother(clamp((e - 0.62) / 0.38)),
      quiet: 1,
    };
  }

  /** The outline of a page; folded, it is one eighth of a ring. */
  private outline(p: Page, scale: number, fold: number): void {
    const { cx } = this;
    const g = p.group;
    const half = 50 * TALLNESS;
    const steps = fold > 0 ? 9 : 1;
    const middle = p.d1 / scale;
    const gap = (g.outer * 0.034) / scale;
    cx.beginPath();
    for (const inside of [false, true]) {
      for (let i = 0; i <= steps; i++) {
        const t = (inside ? 1 - i / steps : i / steps) * 2 - 1;
        const radius = (inside ? g.inner : g.outer) / scale;
        const phi = t * (EIGHTH / 2 - Math.asin(gap / 2 / radius));
        const x = mix(t * 50, radius * Math.sin(phi), fold);
        const y = mix(inside ? half : -half, middle - radius * Math.cos(phi), fold);
        if (inside || i > 0) cx.lineTo(x, y);
        else cx.moveTo(x, y);
      }
    }
    cx.closePath();
  }

  /** A title page: bars from far away, words up close. */
  private drawPage(p: Page, o: Pose, x: number, y: number, w: number, glass: boolean): void {
    const { cx, unit } = this;
    const g = p.group;
    const k = w / 100;
    const dark = p === this.pick;
    cx.save();
    cx.translate(x, y);
    cx.rotate(o.r);
    cx.scale(k, k);
    const far = clamp((1.05 - p.near) * 0.95, 0, 0.55) * (1 - o.coloured);
    const fill = dark ? INK : tint(tint(PAPER, GREEN, far), g.fill, o.coloured);
    const ink = dark || (o.coloured > 0.5 && g.ink === PAPER) ? PAPER : INK;
    // The ring's own scale, before the lens enlarges it.
    const scale = o.w / 100;
    this.outline(p, scale, o.fold);
    const lift = (1 - o.fold) * (dark ? 1 : 0.35 + 0.55 * p.near);
    if (lift > 0.02) {
      if (glass) {
        cx.shadowColor = "rgba(54,10,21,.26)";
        cx.shadowBlur = this.lensRadius * 0.12 * this.dpr;
        cx.shadowOffsetY = this.lensRadius * 0.05 * this.dpr;
        cx.fillStyle = fill;
        cx.fill();
        cx.shadowColor = "transparent";
      } else {
        cx.save();
        cx.rotate(-o.r);
        cx.translate((((2 * lift) / k) * unit) / 40, (((4.5 * lift) / k) * unit) / 40);
        cx.rotate(o.r);
        this.outline(p, scale, o.fold);
        cx.fillStyle = `rgba(54,10,21,${(0.15 * lift).toFixed(3)})`;
        cx.fill();
        cx.restore();
        this.outline(p, scale, o.fold);
      }
    }
    cx.fillStyle = fill;
    cx.fill();
    cx.fillStyle = ink;
    const show = (1 - clamp(o.fold * 2.2)) * o.quiet;
    if (show > 0) this.drawTitle(p, o, w, show, dark);
    cx.restore();
  }

  private drawTitle(p: Page, o: Pose, w: number, show: number, dark: boolean): void {
    const { cx } = this;
    const k = w / 100;
    const height = 100 * TALLNESS;
    const leading = p.size * 1.09;
    const first = -height / 2 + 27;
    const reading = this.lensRadius * 1.13;
    const closer = clamp((w - reading * 0.6) / (reading * 0.32));
    const bars = 1 - clamp(closer * 1.9);
    const text = clamp(closer * 1.9 - 0.9);
    if (bars > 0) {
      const strength =
        bars * show * (dark ? 0.9 : mix(clamp(0.3 + 0.5 * p.near, 0, 0.85), 0.85, o.coloured));
      const thickness = Math.max(p.size * 0.4, Math.min(1 / k, 6.4));
      cx.globalAlpha = strength;
      p.bars.forEach((bar, i) => {
        cx.fillRect(-40, first + i * leading + p.size * 0.28, bar, thickness);
      });
      cx.globalAlpha = strength * 0.7;
      cx.fillRect(-40, -height / 2 + 11, 17, thickness * 0.8);
    }
    if (text > 0) {
      cx.globalAlpha = text * show;
      cx.textAlign = "left";
      cx.textBaseline = "alphabetic";
      // Set at its real size, so the display cut of the typeface is used.
      cx.scale(1 / k, 1 / k);
      cx.font = `500 ${String(p.size * k)}px ${SERIF}`;
      cx.letterSpacing = `${(-0.012 * p.size * k).toFixed(2)}px`;
      p.lines.forEach((line, i) => {
        cx.fillText(line, -40 * k, (first + i * leading + p.size * 0.86) * k);
      });
      cx.letterSpacing = "0px";
      cx.font = `600 ${String(6.7 * k)}px ${SANS}`;
      cx.fillText(p.date.slice(0, 4), -40 * k, (17 - height / 2) * k);
      cx.fillText(`arXiv ${p.id}`, -40 * k, (height / 2 - 10) * k);
    }
  }

  /** One thread per group, page to page in the order the papers were published. */
  private drawThreads(
    s: number,
    poses: Map<Page, Pose>,
    view: ((x: number, y: number) => Point) | null,
  ): void {
    const { cx } = this;
    cx.lineCap = "round";
    for (const g of this.groups) {
      const n = g.pages.length;
      if (n < 2) continue;
      const foot = (p: Page): Point => {
        const o = must(poses.get(p));
        const k = (p.d1 - g.inner * 0.86) * o.arrived;
        return [o.x - Math.sin(o.r) * k, o.y + Math.cos(o.r) * k];
      };
      // Eight papers close the ring, so their thread closes too.
      const joins = n === 8 ? 8 : n - 1;
      for (let i = 0; i < joins; i++) {
        const a = must(g.pages[i]);
        const b = must(g.pages[(i + 1) % n]);
        const start = g.start + (TURN.thread * 0.8 * i) / 8 + (i === 7 ? 0.5 : 0);
        const d = smoother(segment(s, start, start + 0.2));
        if (d <= 0) continue;
        let [ax, ay] = foot(a);
        let [bx, by] = foot(b);
        const bow = 0.207;
        let qx = (ax + bx) / 2 + (by - ay) * bow;
        let qy = (ay + by) / 2 - (bx - ax) * bow;
        if (view !== null) {
          [ax, ay] = view(ax, ay);
          [bx, by] = view(bx, by);
          [qx, qy] = view(qx, qy);
        }
        // Only the first part of the curve while the thread is still travelling.
        const mx = mix(ax, qx, d);
        const my = mix(ay, qy, d);
        const ex = mix(mx, mix(qx, bx, d), d);
        const ey = mix(my, mix(qy, by, d), d);
        const both = Math.min(must(poses.get(a)).arrived, must(poses.get(b)).arrived);
        cx.globalAlpha = mix(0.62, 1, both);
        cx.strokeStyle = INK;
        cx.lineWidth = mix(1.25, 1.5, both) * (view === null ? 1 : 1.5);
        cx.beginPath();
        cx.moveTo(ax, ay);
        cx.quadraticCurveTo(mx, my, ex, ey);
        cx.stroke();
      }
    }
    cx.globalAlpha = 1;
  }

  /** Each name rises into place once its ring is made. */
  private drawNames(s: number): void {
    const { cx, W, labelSize } = this;
    cx.textAlign = "center";
    cx.textBaseline = "alphabetic";
    for (const g of this.groups) {
      const made = g.start + TURN.wait + TURN.file + TURN.len - 0.16;
      const t = settle(segment(s, made, made + 0.3));
      if (t <= 0) continue;
      const reach = Math.max(
        ...g.pages.flatMap((p) =>
          [p.a1 - EIGHTH / 2, p.a1, p.a1 + EIGHTH / 2].flatMap((a) => [
            Math.sin(a) * g.outer,
            Math.sin(a) * g.inner,
          ]),
        ),
      );
      const baseline =
        g.y + Math.max(reach, g.pages.length === 1 ? -g.inner : 0) + labelSize * 1.75;
      const n = g.lines.length;
      cx.save();
      cx.beginPath();
      cx.rect(
        g.x - W * 0.3,
        baseline - labelSize * 1.05,
        W * 0.6,
        labelSize * 1.22 * n + labelSize * 0.35,
      );
      cx.clip();
      cx.fillStyle = INK;
      cx.font = `600 ${String(labelSize)}px ${SANS}`;
      g.lines.forEach((line, i) => {
        cx.fillText(line, g.x, baseline + i * labelSize * 1.2 + (1 - t) * labelSize * 1.6 * n);
      });
      cx.restore();
    }
  }

  private lensAt(s: number, poses: Map<Page, Pose>): Lens {
    const { W, H, tall, lensRadius: R } = this;
    const diagonal = Math.hypot(W, H);
    const over = (p: Page, x?: number, y?: number): Aim => {
      const o = must(poses.get(p));
      return {
        x: x ?? clamp(o.x, R * 1.24, W - R * 1.24),
        y: y ?? clamp(o.y, R * 1.2 + (tall ? 46 : 34), H - R * 1.24),
        r: R,
        lookX: o.x,
        lookY: o.y,
        zoom: (R * 1.13) / o.w,
      };
    };
    const go = (a: Aim, b: Aim, t: number, lift = 0): Aim => {
      const e = smoother(t);
      return {
        x: mix(a.x, b.x, e),
        y: mix(a.y, b.y, e),
        r: geoMix(a.r, b.r, e) * (1 - lift * Math.sin(Math.PI * e)),
        lookX: mix(a.lookX, b.lookX, e),
        lookY: mix(a.lookY, b.lookY, e),
        zoom: geoMix(a.zoom, b.zoom, e),
      };
    };
    const plain = (aim: Aim): Lens => ({ ...aim, filled: 0, hole: false });
    const [first, second, third] = this.read.map((p) => over(p));
    const p1 = must(first);
    const p2 = must(second);
    const p3 = must(third);
    if (s < CUE.lens[1]) {
      const whole = { x: W / 2, y: H / 2, r: diagonal * 0.57, lookX: W / 2, lookY: H / 2, zoom: 1 };
      return plain(go(whole, p1, cue(s, "lens")));
    }
    if (s < CUE.read[1]) return plain(p1);
    if (s < CUE.read2[1]) return plain(go(p1, p2, cue(s, "to2"), 0.13));
    if (s < CUE.read3[1]) return plain(go(p2, p3, cue(s, "to3"), 0.13));

    const g = must(this.groups[0]);
    const hub = { x: g.x, y: g.y, r: g.inner * 0.62, lookX: g.x, lookY: g.y, zoom: 1.02 };
    if (s < CUE.pick[0]) return plain(go(p3, hub, cue(s, "hub")));
    const y = tall ? Math.max(R * 1.22 + 56, H * 0.34) : H * 0.46;
    const last = go(hub, over(this.pick, tall ? W / 2 : g.x, y), cue(s, "pick"));
    if (s < CUE.fill[0]) return plain(last);
    const filled = smoother(cue(s, "fill"));
    const open = smoother(cue(s, "open"));
    return {
      ...last,
      x: mix(last.x, W / 2, open),
      y: mix(last.y, H / 2, open),
      zoom: last.zoom * mix(1, 2.15, filled),
      r: geoMix(last.r, diagonal * 0.6, open),
      hole: filled >= 1,
      filled,
    };
  }

  /** What the glass shows. */
  private drawGlass(s: number, poses: Map<Page, Pose>, lens: Lens, edge: number): void {
    const { cx } = this;
    const { x: lx, y: ly, r, zoom } = lens;
    cx.save();
    cx.beginPath();
    cx.arc(lx, ly, r * 1.005, 0, 7);
    cx.clip();
    cx.fillStyle = tint(GREEN, GLASS, smoother(segment(s, 0.98, 1.25)));
    cx.fillRect(lx - r * 1.1, Math.max(ly - r * 1.1, edge), r * 2.2, r * 2.2);
    if (zoom > 1.1 || s < CUE.read[1]) {
      const view = (x: number, y: number): Point => [
        lx + (x - lens.lookX) * zoom,
        ly + (y - lens.lookY) * zoom,
      ];
      const picking = s > CUE.pick[0];
      if (s < CUE.pick[0]) this.drawThreads(s, poses, view);
      for (const p of this.byDepth) {
        const o = must(poses.get(p));
        let [x, y] = view(o.x, o.y);
        const w = o.w * zoom;
        let seen = o;
        if (p === this.pick) {
          const unfold = smoother(segment(s, CUE.pick[0] + 0.08, CUE.pick[1]));
          seen = {
            ...o,
            fold: o.fold * (1 - unfold),
            quiet: 1 - smoother(clamp(lens.filled * 1.7)),
          };
        } else if (picking) {
          // The other papers make room for the one that opens.
          const away = 1 + 2.4 * smoother(cue(s, "pick"));
          x = lx + (x - lx) * away;
          y = ly + (y - ly) * away;
        }
        if (Math.hypot(x - lx, y - ly) < r + w * 0.9) this.drawPage(p, seen, x, y, w, true);
      }
    }
    cx.restore();
  }

  /** The words inherit their visibility when shown, so they leave the stage with the scene. */
  private placeWords(s: number): void {
    const { still } = this;
    const { loose, headlineWords, count } = this.parts;
    const first = still
      ? 0
      : settle(segment(s, 1.12, 1.36)) * (1 - smoother(segment(s, 2.34, 2.6)));
    loose.style.opacity = first.toFixed(3);
    loose.style.visibility = first > 0.002 ? "" : "hidden";
    const up = still ? 1 : settle(cue(s, "head"));
    headlineWords.style.transform = `translateY(${((1 - up) * 112).toFixed(2)}%)`;
    headlineWords.style.visibility = up > 0 ? "" : "hidden";
    count.style.opacity = (still ? 1 : settle(segment(s, 3.82, 4.12))).toFixed(3);
  }

  /** At the end the lens is a hole through which the next scene, already in place, shows. */
  private cutHole(lens: Lens): void {
    const { W, H } = this;
    const { style } = this.parts.field;
    if (!lens.hole) {
      style.clipPath = "none";
      return;
    }
    const r = Math.max(0, lens.r * 0.995);
    const d = r.toFixed(1);
    const across = (2 * r).toFixed(1);
    style.clipPath =
      `path(evenodd,"M0 0H${String(W)}V${String(H)}H0Z` +
      `M${(lens.x - r).toFixed(1)} ${lens.y.toFixed(1)}` +
      `a${d} ${d} 0 1 0 ${across} 0a${d} ${d} 0 1 0 -${across} 0Z")`;
  }
}

/** Bends a coordinate back softly as it nears either edge. */
function keepInside(v: number, min: number, max: number): number {
  const centre = (min + max) / 2;
  const half = (max - min) / 2;
  const d = (v - centre) / half;
  const q = Math.abs(d);
  if (q < 0.8) return v;
  return centre + Math.sign(d) * half * (0.8 + 0.2 * Math.tanh((q - 0.8) / 0.2));
}
