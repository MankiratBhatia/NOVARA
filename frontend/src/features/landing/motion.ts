/** Small numeric helpers shared by the landing page's scenes. */

export const clamp = (v: number, min = 0, max = 1) => Math.min(max, Math.max(min, v));
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;
/** Geometric mix, for sizes: equal steps look like equal steps. */
export const geoMix = (a: number, b: number, t: number) => a * Math.pow(b / a, t);
/** How far `v` has come from `a` to `b`, 0 to 1. */
export const segment = (v: number, a: number, b: number) => clamp((v - a) / (b - a));

export const smoothBetween = (v: number, a: number, b: number) => {
  const t = segment(v, a, b);
  return t * t * (3 - 2 * t);
};
export const smoother = (t: number) => t * t * t * (t * (6 * t - 15) + 10);
export const settle = (t: number) => 1 - Math.pow(1 - t, 3.2);
export const cubicInOut = (t: number) =>
  t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
/** A small breath back, then a long glide in. */
export const pull = (t: number) =>
  (1 - Math.cos(Math.PI * t)) / 2 - 0.045 * Math.pow(Math.sin(Math.PI * clamp(t / 0.4)), 2);

/** The same angle between -PI and PI. */
export function shortTurn(angle: number): number {
  let a = angle;
  while (a > Math.PI) a -= 2 * Math.PI;
  while (a < -Math.PI) a += 2 * Math.PI;
  return a;
}

type Rgb = readonly [number, number, number];

function rgb(colour: string): Rgb {
  const parts = colour.startsWith("#")
    ? [1, 3, 5].map((i) => parseInt(colour.slice(i, i + 2), 16))
    : (colour.match(/\d+/g) ?? []).map(Number);
  return [parts[0] ?? 0, parts[1] ?? 0, parts[2] ?? 0];
}

/** Mixes two colours, each `#rrggbb` or `rgb(r,g,b)`. */
export function tint(from: string, to: string, t: number): string {
  const a = rgb(from);
  const b = rgb(to);
  const channel = (i: 0 | 1 | 2) => String(Math.round(mix(a[i], b[i], t)));
  return `rgb(${channel(0)},${channel(1)},${channel(2)})`;
}

/** An element that must exist; the pages of a scene are fixed data, so a gap is a bug. */
export function must<T>(value: T | null | undefined): T {
  if (value === null || value === undefined) throw new Error("landing page: missing part");
  return value;
}
