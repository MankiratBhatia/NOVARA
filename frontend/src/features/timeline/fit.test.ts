import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { needs } from "./fit";

it("asks for more room the more years there are, in steps the stylesheet knows", () => {
  expect(needs(3, 0)).toBe(32.5);
  expect(needs(19, 3)).toBe(47.2);
  expect(needs(40, 0)).toBe(54);
  const css = readFileSync("src/features/timeline/timeline.css", "utf8");
  for (const step of [32.5, 37.5, 42.5, 47.2, 54]) {
    expect(css).toContain(`@container line (max-width: ${String(step)}rem)`);
    if (step > 32.5) expect(css).toContain(`[data-needs="${String(step)}"]`);
  }
});
