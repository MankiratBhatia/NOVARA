import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { contrast, tokensOf } from "../../../design/contrast";

const css = readFileSync("src/features/landing/styles/tokens.css", "utf8");
const token = tokensOf(css, ".landing");
const colour = (name: string) => token[name] ?? "";

describe("the landing page's colours", () => {
  it.each([
    ["ink", "desk"],
    ["ink", "sheet"],
    ["ink", "orange-wash"],
    ["soft", "desk"],
    ["soft", "sheet"],
    ["soft", "sunk"],
    ["orange-text", "sheet"],
    ["violet-text", "desk"],
    ["violet-text", "sheet"],
    ["sage-text", "sheet"],
    ["on-night", "night"],
    ["on-night-soft", "night"],
    ["orange-night", "night"],
  ])("sets small text in %s on %s at 4.5:1 or better", (text, ground) => {
    expect(contrast(colour(text), colour(ground))).toBeGreaterThanOrEqual(4.5);
  });

  it.each(["orange", "violet", "sage"])("keeps large %s type and shapes at 3:1", (name) => {
    expect(contrast(colour(name), colour("sheet"))).toBeGreaterThanOrEqual(3);
  });

  it("reaches nothing outside the page", () => {
    for (const file of ["tokens.css", "landing.css"]) {
      const text = readFileSync(`src/features/landing/styles/${file}`, "utf8");
      const top = [...text.matchAll(/^([^\s/@}*][^{]*) \{/gm)].map((m) => m[1]);
      expect(top.length).toBeGreaterThan(0);
      for (const selector of top) expect(selector).toMatch(/\.landing\b/);
      for (const m of text.matchAll(/@keyframes ([\w-]+)/g)) expect(m[1]).toMatch(/^landing-/);
      expect(text).not.toMatch(/url\(|@import/);
    }
  });
});
