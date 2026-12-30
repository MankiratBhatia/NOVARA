import type { Page } from "@playwright/test";
import { a11yViolations, expect, test } from "./fixtures.ts";

/** Scrolls to `screens` screens into the section `id` and lets the film settle. */
async function scrollInto(page: Page, id: string, screens: number) {
  await page.evaluate(
    ([section, n]) => {
      const top = document.getElementById(section)?.offsetTop ?? 0;
      window.scrollTo(0, top + n * window.innerHeight);
    },
    [id, screens] as const,
  );
  await page.waitForTimeout(500);
}

const clipOf = (page: Page, selector: string) =>
  page.locator(selector).evaluate((el) => getComputedStyle(el).clipPath);

const ready = (page: Page) => expect(page.locator("#ring")).toBeVisible();

test.describe("landing page", () => {
  test("plays from the first word to the last scene under the CSP, without the API", async ({
    page,
    guard,
  }) => {
    const calls: string[] = [];
    page.on("request", (r) => {
      if (new URL(r.url()).pathname.startsWith("/api/")) calls.push(r.url());
    });
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: "NOVARA" })).toBeVisible();
    await ready(page);
    expect(await a11yViolations(page)).toEqual([]);

    // Scene 02: the drawing is on stage, then the headline has risen.
    await scrollInto(page, "papers", 4.3);
    await expect(page.locator("#field")).toBeVisible();
    await expect(page.locator("#fp b")).toBeVisible();
    const painted = await page.locator("#pattern-canvas").evaluate((el) => {
      const canvas = el as HTMLCanvasElement;
      const cx = canvas.getContext("2d");
      const data = cx?.getImageData(0, 0, canvas.width, canvas.height).data ?? [];
      const seen = new Set<number>();
      for (let i = 0; i < data.length; i += 404) {
        seen.add(((data[i] ?? 0) << 16) | ((data[i + 1] ?? 0) << 8) | (data[i + 2] ?? 0));
      }
      return [0x360a15, 0xea4b2a, 0xf4ec9c, 0xfbdcd2, 0xbcd8bd].filter((c) => seen.has(c)).length;
    });
    expect(painted).toBe(5);

    // Scene 03: plain language has replaced the quote.
    await scrollInto(page, "focus", 2.3);
    await expect(page.locator("#field")).toBeHidden();
    expect(await clipOf(page, "#plain")).toMatch(/^circle\(\d{3,}/);

    await scrollInto(page, "end", 0.5);
    await expect(page.getByRole("link", { name: /Open Transformers/ })).toBeInViewport();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
    expect(calls).toEqual([]);
    expect(guard.errors).toEqual([]);
  });

  test("shows a word's meaning in the lens by keyboard and by pointer", async ({ page, guard }) => {
    await page.goto("/");
    await ready(page);
    const lens = page.locator("#mean");
    await page.getByRole("button", { name: /^vector:/ }).focus();
    await expect(lens).toHaveText(/vectorAn ordered list of numbers\./);
    await expect(lens).toHaveCSS("opacity", "1");
    await page.keyboard.press("Escape");
    await expect(lens).toHaveCSS("opacity", "0");
    await page.getByRole("button", { name: /^benchmark:/ }).click();
    await expect(lens).toHaveText(/A fixed test that lets different models be compared\./);
    await expect(lens).toHaveCSS("opacity", "1");
    expect(guard.errors).toEqual([]);
  });

  test("its buttons open real pages, at their top", async ({ page, guard }) => {
    await page.goto("/");
    await ready(page);
    await scrollInto(page, "end", 0.5);
    await page.getByRole("link", { name: /Open Transformers/ }).click();
    await expect(page).toHaveURL(/\/l\/transformers$/);
    await expect(page.getByRole("heading", { level: 1, name: "transformers" })).toBeVisible();
    expect(await page.evaluate(() => window.scrollY)).toBe(0);
    await page.goto("/");
    await page.getByRole("link", { name: /Open the app/ }).click();
    await expect(page).toHaveURL(/\/atlas$/);
    await expect(page.getByRole("searchbox", { name: "Research topic" })).toBeVisible();
    // Nothing of the landing page's look stays behind.
    expect(await page.evaluate(() => getComputedStyle(document.body).backgroundColor)).toBe(
      "rgb(245, 243, 238)",
    );
    expect(guard.errors).toEqual([]);
  });

  test("with reduced motion the scenes stand finished, one after another", async ({
    page,
    guard,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: "NOVARA" })).toBeVisible();
    await expect(page.locator("#ring")).toBeHidden();
    await expect(page.getByRole("heading", { name: "Find the pattern" })).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "More heads didn’t always mean better results." }),
    ).toBeVisible();
    expect(await clipOf(page, "#plain")).toBe("none");
    expect(await a11yViolations(page)).toEqual([]);
    expect(guard.errors).toEqual([]);
  });

  test("a jump out of scene 02 leaves none of its words over the next scene", async ({ page }) => {
    await page.goto("/");
    await ready(page);
    await scrollInto(page, "papers", 5.45);
    await expect(page.locator("#fp b")).toBeVisible();
    await scrollInto(page, "focus", 0.95);
    await expect(page.locator("#fp b")).toBeHidden();
    await expect(page.locator("#loose")).toBeHidden();
  });

  test("the quote's closing mark stays on its word's line", async ({ page }) => {
    for (const width of [320, 390, 768]) {
      await page.setViewportSize({ width, height: 780 });
      await page.goto("/");
      const lines = await page.locator(".quote > span:last-child").evaluate((el) => {
        const line = parseFloat(getComputedStyle(el).lineHeight);
        return Math.round(el.getBoundingClientRect().height / line);
      });
      expect(lines).toBe(1);
    }
  });
});
