import { readFile } from "node:fs/promises";
import type { Page } from "@playwright/test";
import type { components } from "../src/api/schema.gen.ts";
import { a11yViolations, expect, recordedBody, test } from "./fixtures.ts";

type Landscape = components["schemas"]["LandscapeDTO"];
type History = components["schemas"]["HistoryDTO"];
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
  ["timeline", (p: Page) => p.getByText(/^What it says/).first()],
  ["problems", (p: Page) => p.locator("blockquote").first()],
  ["coverage", (p: Page) => p.getByRole("region", { name: "What this map leaves out" })],
  ["map?view=list", (p: Page) => p.getByRole("region", { name: "Shared concepts" })],
  [
    "map?view=drawing",
    (p: Page) => p.getByRole("group", { name: "Concepts that several papers share" }),
  ],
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
        expect(await sidewaysOverflow(page), path).toBeLessThanOrEqual(0);
        for (const colorScheme of ["light", "dark"] as const) {
          await page.emulateMedia({ colorScheme });
          expect(await a11yViolations(page), `${path} ${colorScheme}`).toEqual([]);
        }
      }
      expect(guard.errors).toEqual([]);
    });
  }

  test("a concept pulls out its papers, and one of them opens", async ({ page, guard }, info) => {
    const { graph, papers } = doc("rag");
    const concept = graph.nodes.find((n) => n.label === "question answering");
    const ids = new Set(
      graph.edges
        .filter((e) => e.target === concept?.id && e.source.startsWith("paper:"))
        .map((e) => e.source),
    );
    await page.goto("/l/rag/map");
    await page.getByRole("button", { name: /^question answering\W+Task\W+5/ }).click();
    await expect(page).toHaveURL(
      new RegExp(`concept=${concept?.id.replace("concept:", "") ?? ""}$`),
    );
    await expect(page.locator(".sheet[data-pulled]")).toHaveCount(ids.size);
    // What slides under a pointer that has not moved does not take over.
    await expect(page.locator(".desk-tag[aria-pressed=true]")).toHaveAttribute("data-lit", "true");
    const threads = page.locator(".desk-tight");
    if (info.project.name === "phone") {
      await expect(threads.first()).toBeHidden();
      await page.getByRole("button", { name: "Close inspector" }).click();
    } else await expect(threads).toHaveCount(ids.size);

    const id = [...ids][0]?.replace("paper:", "") ?? "";
    await page.locator(`[data-spot="paper:${id}"]`).click({ position: { x: 8, y: 50 } });
    await expect(page).toHaveURL(new RegExp(`paper=${id}$`));
    const title = papers.find((p) => p.paper_id === id)?.title;
    await expect(page.getByRole("heading", { level: 2, name: title })).toBeVisible();
    expect(guard.errors).toEqual([]);
  });

  test("the timeline leads from a year to a paper's own words", async ({ page, guard }, info) => {
    const history = recordedBody<History>("GET /api/landscapes/rag/history");
    const first = doc("rag")
      .papers.filter((p) => p.year === 2024)
      .sort((a, b) => (a.published_at ?? "").localeCompare(b.published_at ?? ""))[0];
    const claim = history.claims.find((c) => c.paper_id === first?.paper_id)?.new;
    await page.goto("/l/rag/timeline");
    const year = page.getByRole("region", { name: "2024" });
    await expect(year.getByText(claim?.text ?? "?")).toBeVisible();
    const line = page.locator(".line-grid");
    if (info.project.name === "phone") await expect(line).toBeHidden();
    else {
      // Every sheet of the line has one size, and none lies over another.
      const sheets = await line.locator(".line-sheet").evaluateAll((all) =>
        all.map((el) => {
          const r = el.getBoundingClientRect();
          return { x: r.x, y: r.y, w: r.width, h: r.height };
        }),
      );
      expect(sheets).toHaveLength(doc("rag").papers.length + history.cited_works.length);
      const widths = sheets.map((s) => s.w);
      expect(Math.max(...widths) - Math.min(...widths)).toBeLessThan(1);
      for (const [i, a] of sheets.entries())
        for (const b of sheets.slice(i + 1))
          expect(
            a.x + a.w <= b.x + 0.5 ||
              b.x + b.w <= a.x + 0.5 ||
              a.y + a.h <= b.y + 0.5 ||
              b.y + b.h <= a.y + 0.5,
          ).toBe(true);
      await page.getByRole("button", { name: "Go to 2024" }).click();
      await expect(page.getByRole("heading", { name: "2024", exact: true })).toBeInViewport();
      await expect(page.getByRole("heading", { name: "2024", exact: true })).toBeFocused();
    }
    await year.locator("summary").first().click();
    await year
      .getByRole("button", { name: /^Read it in its abstract/ })
      .last()
      .click();
    await expect(page.locator("mark")).toHaveText(claim?.sentences[0]?.text ?? "?");
    expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
    expect(guard.errors).toEqual([]);
  });

  test("the timeline walks through the years and shows who cites whom", async ({
    page,
    guard,
  }, info) => {
    await page.goto("/l/hyperspectral-image-fusion/timeline");
    await page.getByRole("button", { name: "Who cites whom" }).click();
    const threads = page.locator(".line-threads");
    if (info.project.name === "phone") await expect(threads).toBeHidden();
    else {
      // A thread starts and ends at the top of the sheets it joins.
      const history = recordedBody<History>(
        "GET /api/landscapes/hyperspectral-image-fusion/history",
      );
      await expect(threads.locator("path")).toHaveCount(history.map_citations.length);
      const off = await page.evaluate(() => {
        const svg = document.querySelector(".line-threads")!.getBoundingClientRect();
        const tops = Array.from(document.querySelectorAll('[data-spot^="line:"]')).map((el) => {
          const r = el.getBoundingClientRect();
          return { x: r.left + r.width / 2 - svg.left, y: r.top - svg.top };
        });
        return Array.from(document.querySelectorAll<SVGPathElement>(".line-threads path"))
          .flatMap((p) => [p.getPointAtLength(0), p.getPointAtLength(p.getTotalLength())])
          .filter((e) => !tops.some((t) => Math.hypot(t.x - e.x, t.y - e.y) < 2)).length;
      });
      expect(off).toBe(0);
    }
    expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);

    await page.getByRole("button", { name: "Where to start reading" }).click();
    expect(await a11yViolations(page)).toEqual([]);
    await page.getByRole("button", { name: "Walk through them" }).click();
    const card = page.getByRole("region", { name: "Walk through the years" });
    const stops = Number(/of (\d+)/.exec((await card.textContent()) ?? "")?.[1]);
    for (let i = 1; i <= stops; i++) {
      await expect(card.getByText(`Stop ${String(i)} of ${String(stops)}`)).toBeVisible();
      // What the stop is about is in view, clear of the card.
      await expect
        .poll(() =>
          page.evaluate(() => {
            const ring = document.querySelector("[data-tour]")?.getBoundingClientRect();
            const at = document.querySelector(".desk-tour")?.getBoundingClientRect();
            if (ring === undefined || at === undefined) return "missing";
            const beside = ring.left >= at.right || ring.right <= at.left;
            return ring.top >= 0 && (beside ? ring.bottom <= innerHeight : ring.top < at.top);
          }),
        )
        .toBe(true);
      if (i < stops) await card.getByRole("button", { name: "Next" }).click();
    }
    expect(await a11yViolations(page)).toEqual([]);
    await page.keyboard.press("Escape");
    await expect(card).toBeHidden();
    await expect(page.getByRole("button", { name: "Where to start reading" })).toBeFocused();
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

  test("the map is the same on every visit, and no paper hides another", async ({
    page,
    guard,
  }) => {
    const places = async (slug: string) => {
      await page.goto(`/l/${slug}/map`);
      await expect(page.locator(".sheet").first()).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished)));
      return await page
        .locator(".sheets")
        .evaluateAll((hands) =>
          hands.map((hand) =>
            Array.from(hand.querySelectorAll<HTMLElement>(".sheet"), (s) => s.offsetLeft),
          ),
        );
    };
    for (const slug of SLUGS) {
      const hands = await places(slug);
      expect(hands.flat()).toHaveLength(doc(slug).papers.length);
      for (const lefts of hands) {
        lefts.slice(1).forEach((left, i) => {
          expect(left - (lefts[i] ?? 0), slug).toBeGreaterThanOrEqual(11);
        });
      }
    }
    expect(await places("rag")).toEqual(await places("rag"));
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
    // A group has the same name: the concept is the one among the shared concepts.
    const concept = page
      .getByRole("region", { name: "Shared concepts" })
      .getByRole("button", { name: "GraphRAG", exact: true });
    await concept.focus();
    await page.keyboard.press("Enter");
    const close = page.getByRole("button", { name: "Close inspector" });
    await expect(close).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "Compare with…" })).toBeFocused();
    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/paper=/);
    await expect(close).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(close).toBeHidden();
    expect(guard.errors).toEqual([]);
  });
});
