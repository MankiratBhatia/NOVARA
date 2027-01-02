interface Box {
  left: number;
  top: number;
  width: number;
}

/** How much room the highest arc needs above the sheets it joins, in pixels. */
export const HEADROOM = 88;

/** An arch from the top of one sheet to the top of another, higher for papers further apart. */
export function arc(from: Box, to: Box): string {
  const a = { x: from.left + from.width / 2, y: from.top };
  const b = { x: to.left + to.width / 2, y: to.top };
  // The top of the curve is three quarters of the way to its handles.
  const rise = Math.min(HEADROOM, 22 + Math.abs(a.x - b.x) * 0.12) / 0.75;
  const n = (v: number) => String(Math.round(v * 10) / 10);
  return `M${n(a.x)} ${n(a.y)}C${n(a.x)} ${n(a.y - rise)} ${n(b.x)} ${n(b.y - rise)} ${n(b.x)} ${n(b.y)}`;
}
