/** The narrowest a year, a gap between years and the space between them can be, in rem. */
export const NARROWEST = { year: 1.95, gap: 0.9, space: 0.35 };

/** The widths, in rem, at which timeline.css can give the line up for the story alone. */
const STEPS = [32.5, 37.5, 42.5, 47.2, 54] as const;

/** How wide the page must be for a line of so many years and gaps. */
export function needs(years: number, gaps: number): number {
  const width =
    years * NARROWEST.year + gaps * NARROWEST.gap + (years + gaps - 1) * NARROWEST.space;
  return STEPS.find((step) => step >= width) ?? STEPS[4];
}
