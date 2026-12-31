/**
 * `text[start:end]` counted the way the server counts its offsets: Python string indexes, which
 * are code points. JavaScript's `slice` counts UTF-16 units, so a character outside the Basic
 * Multilingual Plane (a math letter, an emoji) before the sentence would shift every offset.
 */
export function slicePoints(text: string, start: number, end?: number): string {
  return Array.from(text).slice(start, end).join("");
}
