import { readFile } from "node:fs/promises";
import type { Page } from "@playwright/test";
import type { components } from "../src/api/schema.gen.ts";
import { a11yViolations, expect, recordedBody, test } from "./fixtures.ts";

type Landscape = components["schemas"]["LandscapeDTO"];
type Topic = components["schemas"]["TopicSummary"];

/** The analysis screens on recorded responses, in the built app under its CSP. */
const SLUGS = recordedBody<Topic[]>("GET /api/topics").map((t) => t.slug);
const doc = (slug: string) => recordedBody<Landscape>(`GET /api/landscapes/${slug}`);

async function sidewaysOverflow(page: Page): Promise<number> {
  return await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
}

const LENSES = [
  ["overview", (p: Page) => p.getByRole("region", { name: "Summary" })],
  ["papers", (p: Page) => p.getByRole("table")],
  ["themes", (p: Page) => p.getByRole("heading", { level: 4, name: "Papers" }).first()],
  ["timeline", (p: Page) => p.getByRole("figure", { name: "Papers by year" })],
  ["problems", (p: Page) => p.locator("blockquote").first()],
  ["coverage", (p: Page) => p.getByRole("region", { name: "What this map leaves out" })],
  ["map?view=list", (p: Page) => p.getByRole("region", { name: "Concepts and their papers" })],
  ["map?view=drawing", (p: Page) => p.getByRole("img", { name: /^Drawing of/ })],
] as const;

test.describe("The analysis screens", () => {
  for (const slug of SLUGS) {
    test(`${slug}: every screen renders, accessible in both themes, no sideways scroll`, async ({
      page,
      guard,
    }) => {
      test.setTimeout(90_000);
      for (const [path, content] of LENSES) {
        await page.goto(`/l/${slug}/${path}`);
        await expect(content(page)).toBeVisible();
        await expect(page.getByText("Drawing the map…")).toBeHidden();
        expect(await sidewaysOverflow(page), path).toBeLessThanOrEqual(0);
        for (const colorScheme of ["light", "dark"] as const) {
          await page.emulateMedia({ colorScheme });
          expect(await a11yViolations(page), `${path} ${colorScheme}`).toEqual([]);
        }
      }
      expect(guard.errors).toEqual([]);
    });
  }

  test("a paper on the drawing opens when it is clicked", async ({ page, guard }) => {
    await page.goto("/l/rag/map?view=drawing");
    const drawing = page.getByRole("img", { name: /^Drawing of 40 papers and 31 concepts/ });
    await expect(page.getByText("Drawing the map…")).toBeHidden();
    await drawing.scrollIntoViewIfNeeded();
    // Finds a dot by its colour: the middle of a run of pixels in theme 1's colour.
    const find = () =>
      drawing.evaluate((box) => {
        const colour = getComputedStyle(box).getPropertyValue("--t1").trim();
        const rgb = [1, 3, 5].map((i) => parseInt(colour.slice(i, i + 2), 16));
        for (const canvas of Array.from(box.querySelectorAll("canvas"))) {
          const { width, height } = canvas;
          const data = canvas.getContext("2d")?.getImageData(0, 0, width, height).data;
          if (data === undefined) continue;
          const is = (x: number, y: number) =>
            rgb.every((v, i) => Math.abs((data[(y * width + x) * 4 + i] ?? 0) - v) < 3) &&
            data[(y * width + x) * 4 + 3] === 255;
          for (let y = 3; y < height - 3; y++) {
            for (let x = 3; x < width - 3; x++) {
              if (is(x, y) && is(x + 2, y) && is(x, y + 2) && is(x + 2, y + 2)) {
                const scale = canvas.getBoundingClientRect().width / width;
                return { x: (x + 1) * scale, y: (y + 1) * scale };
              }
            }
          }
        }
        return null;
      });
    await expect.poll(find).not.toBeNull();
    const at = await find();
    if (at === null) throw new Error("no paper was drawn");
    await drawing.click({ position: at });
    await expect(page).toHaveURL(/paper=/);
    const id = new URL(page.url()).searchParams.get("paper");
    const paper = doc("rag").papers.find((p) => p.paper_id === id);
    const theme = doc("rag").themes.find((t) => t.rank === 1);
    expect(paper?.theme_id).toBe(theme?.id);
    await expect(page.getByRole("heading", { level: 2, name: paper?.title })).toBeVisible();
    expect(guard.errors).toEqual([]);
  });

  test("an open problem leads to its words in the paper's abstract", async ({ page, guard }) => {
    const problem = doc("rag").open_problems[0];
    if (problem === undefined) throw new Error("rag has no open problem");
    const { quote, paper_id } = problem.representative;
    const title = doc("rag").papers.find((p) => p.paper_id === paper_id)?.title ?? "";
    await page.goto("/l/rag/problems");
    await page.getByRole("button", { name: title }).click();
    const mark = page.locator("mark");
    await expect(mark).toHaveText(quote);
    await expect(mark).toBeInViewport();
    expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      expect(await a11yViolations(page), colorScheme).toEqual([]);
    }
    expect(guard.errors).toEqual([]);
  });

  test("a concept leads to the paper's exact sentence", async ({ page, guard }) => {
    const { links } = recordedBody<components["schemas"]["GraphEvidenceDTO"]>(
      "GET /api/landscapes/rag/graph/evidence",
    );
    const link = links.find((l) => l.source === "paper:2601.16503" && l.target === "concept:54");
    const text = link?.sentences[0]?.text ?? "";
    expect(text).not.toBe("");
    await page.goto("/l/rag/map?view=list&concept=54");
    await expect(page.locator("blockquote", { hasText: text })).toBeVisible();
    expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      expect(await a11yViolations(page), `concept ${colorScheme}`).toEqual([]);
    }
    const title = doc("rag").papers.find((p) => p.paper_id === "2601.16503")?.title ?? "";
    await page.getByRole("button", { name: `Read it in its abstract: ${title}` }).click();
    const mark = page.locator("mark");
    await expect(mark).toHaveText(text);
    await expect(mark).toBeInViewport();
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      expect(await a11yViolations(page), `paper ${colorScheme}`).toEqual([]);
    }
    expect(guard.errors).toEqual([]);
  });

  test("the drawing is the same on every visit, and zooms by its buttons", async ({
    page,
    guard,
  }) => {
    const drawing = page.getByRole("img", { name: /^Drawing of/ });
    // The canvases' own pixels, so the buttons lying over the drawing are not part of it.
    const pixels = () =>
      drawing.evaluate((box) =>
        Array.from(box.querySelectorAll("canvas"), (c) => c.toDataURL()).join("\n"),
      );
    const picture = async () => {
      await page.goto("/l/transformers/map?view=drawing");
      await expect(page.getByText("Drawing the map…")).toBeHidden();
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(300);
      return await pixels();
    };
    const first = await picture();
    expect((await picture()) === first).toBe(true);
    await page.getByRole("button", { name: "Zoom in" }).click();
    await expect.poll(async () => (await pixels()) === first).toBe(false);
    await page.getByRole("button", { name: "Show the whole map" }).click();
    await expect.poll(async () => (await pixels()) === first).toBe(true);
    expect(guard.errors).toEqual([]);
  });

  test("the papers shown download as a CSV file", async ({ page, guard }) => {
    await page.goto("/l/rag/papers?year=2024");
    const started = page.waitForEvent("download");
    await page.getByRole("link", { name: "Download these as CSV" }).click();
    const download = await started;
    expect(download.suggestedFilename()).toBe("novara-papers.csv");
    const text = await readFile(await download.path(), "utf8");
    const papers = doc("rag").papers.filter((p) => p.year === 2024);
    expect(text.trim().split("\r\n")).toHaveLength(papers.length + 1);
    for (const p of papers) expect(text).toContain(p.title);
    expect(guard.errors).toEqual([]);
  });

  test("the papers table never widens the page, with a paper open or not", async ({ page }) => {
    for (const width of [360, 720, 900, 1100, 1280]) {
      await page.setViewportSize({ width, height: 800 });
      for (const query of ["", "?paper=2602.18734"]) {
        await page.goto(`/l/rag/papers${query}`);
        await expect(page.getByRole("table", { includeHidden: true })).toBeAttached();
        expect(await sidewaysOverflow(page), `${String(width)}${query}`).toBeLessThanOrEqual(0);
      }
    }
  });

  test("concept to paper by keyboard, in the list", async ({ page, guard }) => {
    await page.goto("/l/rag/map?view=list");
    const concept = page.getByRole("button", { name: "GraphRAG", exact: true });
    await concept.focus();
    await page.keyboard.press("Enter");
    const close = page.getByRole("button", { name: "Close inspector" });
    await expect(close).toBeFocused();
    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/paper=/);
    await expect(close).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(close).toBeHidden();
    expect(guard.errors).toEqual([]);
  });
});
