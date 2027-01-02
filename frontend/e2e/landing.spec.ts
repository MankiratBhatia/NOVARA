import type { Page } from "@playwright/test";
import { a11yViolations, expect, test } from "./fixtures.ts";

const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

async function open(page: Page) {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/Research\s+papers,/);
}

/** Scrolls through the whole page, so that every part has come into view once. */
async function readThrough(page: Page) {
  await page.evaluate(async () => {
    for (let y = 0; y < document.body.scrollHeight; y += window.innerHeight * 0.7) {
      window.scrollTo({ top: y, behavior: "instant" });
      await new Promise((done) => setTimeout(done, 40));
    }
  });
  await expect(page.locator("[data-wait]")).toHaveCount(0);
}

test.describe("landing page", () => {
  test("reads from top to bottom under the CSP, accessibly, without the API", async ({
    page,
    guard,
  }) => {
    const calls: string[] = [];
    page.on("request", (r) => {
      if (new URL(r.url()).pathname.startsWith("/api/")) calls.push(r.url());
    });
    await open(page);
    // The product shows in the first view, and the page is light whatever the theme.
    await expect(page.getByRole("region", { name: "Try a NOVARA lesson" })).toBeInViewport();
    await page.emulateMedia({ colorScheme: "dark" });
    await expect(page.locator(".landing")).toHaveCSS("background-color", "rgb(245, 244, 241)");
    await readThrough(page);
    expect(await a11yViolations(page)).toEqual([]);
    for (const view of [/Plain language/, /Connected ideas/]) {
      await page.getByRole("tab", { name: view }).click();
      expect(await a11yViolations(page)).toEqual([]);
    }
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    expect(calls).toEqual([]);
    expect(guard.errors).toEqual([]);
  });

  test("fits every window, from a small phone to a large screen", async ({ page }) => {
    for (const [width, height] of [
      [320, 640],
      [360, 740],
      [390, 844],
      [430, 932],
      [768, 1024],
      [1024, 768],
      [1280, 720],
      [1440, 900],
      [1920, 1080],
    ] as const) {
      await page.setViewportSize({ width, height });
      await open(page);
      expect(await overflow(page), String(width)).toBeLessThanOrEqual(0);
      // No headline or button is cut off at either side.
      const cut = await page.locator("h1, h2, h3, .btn, .nav-pill, .idea").evaluateAll((els) =>
        els
          .map((el) => ({ text: el.textContent, box: el.getBoundingClientRect() }))
          .filter(({ box }) => box.width > 0 && (box.left < 0 || box.right > window.innerWidth))
          .map(({ text }) => text),
      );
      expect(cut, String(width)).toEqual([]);
      await expect(page.locator(".demo"), String(width)).toBeInViewport();
    }
  });

  test("the lesson moves its attention, and a word shows its meaning", async ({ page, guard }) => {
    await open(page);
    const demo = page.getByRole("region", { name: "Try a NOVARA lesson" });
    await demo.getByRole("button", { name: "tired" }).click();
    await expect(demo.getByRole("status")).toContainText("from “dog”");
    await expect(demo.getByRole("button", { name: "dog" })).toHaveAttribute("aria-pressed", "true");

    const note = page.getByRole("tooltip", { name: /The share of attention/ });
    const term = demo.getByRole("button", { name: "attention weight" });
    await term.focus();
    await expect(note).toBeVisible();
    // The whole note is inside the window, also beside a phone's edge.
    const box = await note.boundingBox();
    expect(box?.x).toBeGreaterThanOrEqual(0);
    expect((box?.x ?? 0) + (box?.width ?? 0)).toBeLessThanOrEqual(page.viewportSize()?.width ?? 0);
    await page.keyboard.press("Escape");
    await expect(note).toBeHidden();
    await term.blur();
    await term.click();
    await expect(note).toBeVisible();
    expect(guard.errors).toEqual([]);
  });

  test("the tabs answer to the arrows of their own direction", async ({ page }) => {
    await open(page);
    const beside = (page.viewportSize()?.width ?? 0) > 1080;
    await page.getByRole("tab", { name: /Original paper/ }).click();
    await page.keyboard.press(beside ? "ArrowDown" : "ArrowRight");
    await expect(page.getByRole("tab", { name: /Plain language/ })).toBeFocused();
    await expect(page.getByRole("tabpanel")).toContainText("More heads didn’t always mean");
  });

  test("the menu stays in reach and its links show their headings", async ({ page, guard }) => {
    await open(page);
    const small = (page.viewportSize()?.width ?? 0) < 720;
    for (const [name, heading] of [
      ["How it works", "A clearer way to explore research."],
      ["Explore", "See how ideas connect."],
      ["FAQ", "Questions, answered."],
    ] as const) {
      if (small) await page.getByRole("button", { name: "Open the menu" }).click();
      const menu = page.getByRole("navigation", { name: small ? "Sections" : "Main" });
      await menu.getByRole("link", { name, exact: true }).click();
      if (small) await expect(menu).toBeHidden();
      const title = page.getByRole("heading", { name: heading });
      await expect(title).toBeInViewport();
      // The bar has drawn in and covers no part of the heading.
      await expect(page.locator(".nav")).toHaveAttribute("data-compact");
      await expect
        .poll(async () => {
          const bar = await page.locator(".nav-pill").boundingBox();
          const top = (await title.boundingBox())?.y ?? 0;
          return top - ((bar?.y ?? 0) + (bar?.height ?? 0));
        })
        .toBeGreaterThan(0);
    }
    await page.goto("/#faq");
    await expect(page.getByRole("heading", { name: "Questions, answered." })).toBeInViewport();
    expect(guard.errors).toEqual([]);
  });

  test("a closed answer is out of reach, an open one is read", async ({ page }) => {
    await open(page);
    const answer = page.getByText(/^Yes\. Each paper links to its page on arXiv/);
    await expect(answer).toBeHidden();
    await page.getByRole("button", { name: "Can I access the original papers?" }).press("Enter");
    await expect(answer).toBeVisible();
  });

  test("its buttons open real pages, at their top", async ({ page, guard }) => {
    await open(page);
    await page.getByRole("link", { name: "Explore Transformers" }).click();
    await expect(page).toHaveURL(/\/l\/transformers$/);
    await expect(page.getByRole("heading", { level: 1, name: "transformers" })).toBeVisible();
    expect(await page.evaluate(() => window.scrollY)).toBe(0);

    await page.goto("/");
    await page.getByRole("link", { name: "Retrieval-Augmented Generation" }).first().click();
    await expect(page).toHaveURL(/\/l\/rag$/);

    await page.goto("/");
    await page.getByRole("link", { name: /Open the full map/ }).click();
    await expect(page).toHaveURL(/\/l\/transformers\/map$/);

    await page.goto("/");
    await page.getByRole("link", { name: /^Open NOVARA/ }).click();
    await expect(page).toHaveURL(/\/atlas$/);
    await expect(page.getByRole("searchbox", { name: "Research topic" })).toBeVisible();
    // Nothing of the landing page's look stays behind.
    expect(
      await page.evaluate(() => [
        getComputedStyle(document.body).backgroundColor,
        getComputedStyle(document.documentElement).scrollBehavior,
      ]),
    ).toEqual(["rgb(245, 243, 238)", "auto"]);
    expect(guard.errors).toEqual([]);
  });

  test("with reduced motion everything stands finished", async ({ page, guard }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await open(page);
    const faded = await page
      .locator(".reveal, .demo, .hero h1 .line")
      .evaluateAll((els) => els.filter((el) => getComputedStyle(el).opacity !== "1").length);
    expect(faded).toBe(0);
    expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
    expect(await a11yViolations(page)).toEqual([]);
    expect(guard.errors).toEqual([]);
  });
});
