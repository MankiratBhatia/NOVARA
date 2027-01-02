import type { Page } from "@playwright/test";
import type { components } from "../src/api/schema.gen.ts";
import { a11yViolations, expect, recordedBody, test } from "./fixtures.ts";

type Landscape = components["schemas"]["LandscapeDTO"];
type Topic = components["schemas"]["TopicSummary"];

/** The Map's drawing, finder, way back and comparison, in the built app on recorded responses. */
const SLUGS = recordedBody<Topic[]>("GET /api/topics").map((t) => t.slug);
const doc = (slug: string) => recordedBody<Landscape>(`GET /api/landscapes/${slug}`);
const rag = doc("rag");
const conceptId = (label: string) =>
  Number(rag.graph.nodes.find((n) => n.label === label)?.id.replace("concept:", ""));
const papersOf = (label: string) =>
  new Set(
    rag.graph.edges
      .filter((e) => e.target === `concept:${String(conceptId(label))}` && /^paper/.test(e.source))
      .map((e) => e.source),
  );
const titleOf = (id: string) => rag.papers.find((p) => p.paper_id === id)?.title ?? "";
const HIRAG = "2507.05714";
const POPQA = conceptId("PopQA");
const COMPARED = `?concept=${String(POPQA)}&compare=${String(POPQA)}.${String(conceptId("HotpotQA"))}`;

/** Waits for the fonts, for every movement to end and for the lines to be measured after it. */
async function settled(page: Page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    await Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined)));
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  });
}
async function open(page: Page, path: string) {
  await page.goto(path);
  await expect(page.getByRole("group", { name: "View" })).toBeVisible();
  await settled(page);
}
const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

/** How far each pulled sheet, and each lit tag, is from the nearest end of a thread, in pixels. */
const looseEnds = (page: Page) =>
  page.evaluate(() => {
    const ends = Array.from(document.querySelectorAll<SVGPathElement>(".desk-tight"), (path) => {
      const to = path.getScreenCTM();
      return [0, path.getTotalLength()].map((at) =>
        path.getPointAtLength(at).matrixTransform(to ?? undefined),
      );
    });
    const gap = (el: Element, i: 0 | 1) => {
      const box = el.getBoundingClientRect();
      return Math.min(
        ...ends.flatMap((pair) => {
          const p = pair[i];
          if (p === undefined) return [];
          const x = Math.max(box.left - p.x, 0, p.x - box.right);
          const y = Math.max(box.top - p.y, 0, p.y - box.bottom);
          return [Math.hypot(x, y)];
        }),
      );
    };
    const sheets = Array.from(document.querySelectorAll(".sheet[data-pulled] .sheet-face"));
    const tag = document.querySelector('.desk-tag[aria-pressed="true"]');
    return {
      threads: ends.length,
      sheets: sheets.length,
      worst: Math.max(
        ...sheets.map((s) => Math.min(gap(s, 0), gap(s, 1))),
        tag === null ? 0 : Math.min(gap(tag, 0), gap(tag, 1)),
      ),
    };
  });

test.describe("The Map's sheets", () => {
  for (const slug of SLUGS) {
    test(`${slug}: the part of a sheet in sight is the one that answers`, async ({ page }) => {
      await open(page, `/l/${slug}/map`);
      // Every sheet, at three heights of the strip that the next one leaves in sight.
      const wrong = await page.evaluate(() => {
        const found: string[] = [];
        for (const sheet of Array.from(document.querySelectorAll<HTMLElement>(".sheet"))) {
          sheet.scrollIntoView({ block: "center" });
          const { left, top, width } = sheet.getBoundingClientRect();
          const turned = sheet.querySelector(".sheet-face")?.getBoundingClientRect();
          if (turned === undefined) continue;
          const y = (turned.top + turned.bottom) / 2;
          const at = document.elementFromPoint(left + width / 2, y)?.closest<HTMLElement>(".sheet");
          if (at !== sheet) found.push(`${String(sheet.dataset.spot)} at ${String(top)}`);
        }
        return found;
      });
      expect(wrong).toEqual([]);
    });
  }

  test("a sheet opens the paper its title names, by pointer and by keyboard", async ({
    page,
    guard,
  }, info) => {
    await open(page, "/l/rag/map");
    const hand = page.locator(".hand").first();
    for (const i of [0, 1, 5]) {
      const sheet = hand.locator(".sheet").nth(i);
      const id = (await sheet.getAttribute("data-spot"))?.replace("paper:", "") ?? "";
      if (info.project.name === "desktop") {
        await sheet.hover();
        await expect(page.locator(".desk-note")).toContainText(titleOf(id));
      }
      await sheet.click();
      await expect(page).toHaveURL(new RegExp(`paper=${id}$`));
      await expect(page.getByRole("heading", { level: 2, name: titleOf(id) })).toBeVisible();
      await page.getByRole("button", { name: "Close inspector" }).click();
      await expect(page).toHaveURL(/\/map$/);
    }
    const first = hand.locator(".sheet").first();
    await first.focus();
    await page.keyboard.press("ArrowRight");
    const second = (await hand.locator(".sheet").nth(1).getAttribute("data-spot")) ?? "";
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(new RegExp(`${second.replace("paper:", "paper=")}$`));
    expect(guard.errors).toEqual([]);
  });

  test("a sheet's title covers neither the controls nor the sheet, and stays on the screen", async ({
    page,
  }, info) => {
    test.skip(info.project.name === "phone", "No pointer that hovers.");
    await open(page, "/l/rag/map");
    const fans = page.locator(".sheets");
    for (let h = 0; h < (await fans.count()); h += 1) {
      for (const sheet of [
        fans.nth(h).locator(".sheet").first(),
        fans.nth(h).locator(".sheet").last(),
      ]) {
        await sheet.hover();
        const note = page.locator(".desk-note");
        await expect(note).toBeVisible();
        await settled(page);
        const hit = await note.evaluate((el) => {
          const n = el.getBoundingClientRect();
          const over = (o: Element | null) => {
            const b = o?.getBoundingClientRect();
            return (
              b !== undefined &&
              n.left < b.right &&
              n.right > b.left &&
              n.top < b.bottom &&
              n.bottom > b.top
            );
          };
          return {
            controls: [".desk-bar", ".desk-found", ".desk-menu"].filter((s) =>
              over(document.querySelector(s)),
            ),
            sheet: over(document.querySelector(".sheet:hover .sheet-face")),
            out: n.left < 0 || n.right > innerWidth || n.top < 0 || n.bottom > innerHeight,
          };
        });
        expect(hit, `hand ${String(h)}`).toEqual({ controls: [], sheet: false, out: false });
      }
    }
    await page.keyboard.press("Escape");
    await expect(page.locator(".desk-note")).toHaveCount(0);
  });

  for (const motion of ["no-preference", "reduce"] as const) {
    test(`threads stay tied through every change of layout (motion: ${motion})`, async ({
      page,
    }, info) => {
      test.skip(info.project.name === "phone", "A narrow desk has no threads.");
      await page.emulateMedia({ reducedMotion: motion });
      await page.setViewportSize({ width: 1440, height: 900 });
      await open(page, "/l/rag/map");
      const count = papersOf("PopQA").size;
      const tied = async (why: string) => {
        await expect(page.locator(".desk-tight"), why).toHaveCount(count);
        await settled(page);
        await expect.poll(async () => (await looseEnds(page)).worst, why).toBeLessThan(6);
        expect((await looseEnds(page)).sheets, why).toBe(count);
      };
      await page.getByRole("button", { name: /^PopQA\W+Dataset/ }).click();
      await tied("the Inspector is open");
      await page.setViewportSize({ width: 1180, height: 800 });
      await tied("a narrower window");
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.getByRole("group", { name: "View" }).getByRole("button", { name: "List" }).click();
      await page.getByRole("group", { name: "View" }).getByRole("button", { name: "Map" }).click();
      await tied("back from the list");
      await page.getByRole("button", { name: "Close inspector" }).click();
      await expect(page.locator(".desk-tight")).toHaveCount(0);
      await page.getByRole("button", { name: /^PopQA\W+Dataset/ }).click();
      await tied("opened again");
    });
  }
});

test.describe("Finding, reading and comparing", () => {
  test("search, source and back, without losing the place", async ({ page, guard }) => {
    await open(page, "/l/rag/map");
    await page.getByRole("combobox", { name: "Find on map" }).fill("popqa");
    await page.getByRole("option", { name: /^PopQA/ }).click();
    await expect(page).toHaveURL(new RegExp(`concept=${String(POPQA)}$`));
    const read = page.getByRole("button", {
      name: `Read it in its abstract: ${titleOf(HIRAG)}`,
    });
    await read.click();
    await expect(page).toHaveURL(new RegExp(`paper=${HIRAG}&span=1348-1509$`));
    await expect(page.locator("mark")).toContainText("PopQA");
    await expect(page.locator("mark")).toBeInViewport();
    const back = page.getByRole("button", { name: "Back to PopQA" });
    await expect(back).toBeInViewport({ ratio: 1 });
    await back.click();
    await expect(read).toBeFocused();
    await expect(read).toBeInViewport();
    await page.goBack();
    await expect(page).toHaveURL(/\/map$/);
    expect(guard.errors).toEqual([]);
  });

  test("an edited address highlights nothing and says why", async ({ page }) => {
    await open(page, `/l/rag/map?paper=${HIRAG}&span=1340-1400`);
    await expect(page.getByText(/so nothing is highlighted/)).toBeVisible();
    await expect(page.locator("mark")).toHaveCount(0);
  });

  test("two ideas compared by keyboard, read and returned to, then reloaded", async ({
    page,
    guard,
  }) => {
    await open(page, `/l/rag/map?concept=${String(POPQA)}`);
    await page.getByRole("button", { name: "Compare with…" }).focus();
    await page.keyboard.press("Enter");
    await page.keyboard.type("hotpot");
    const inspector = page.locator(".inspector-body");
    await expect(inspector.getByRole("option")).toHaveCount(1);
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(new RegExp(`${COMPARED.replace(/[?.]/g, "\\$&")}$`));
    await expect(inspector.getByRole("button", { name: /^Both\W+2/ })).toBeVisible();
    await inspector.getByRole("button", { name: `Show the sentences: ${titleOf(HIRAG)}` }).click();
    await expect(inspector.locator("blockquote")).toHaveCount(1);
    await inspector.getByRole("button", { name: /^Read it in its abstract/ }).click();
    await expect(page.locator("mark")).toBeVisible();
    await page.reload();
    await page.getByRole("button", { name: "Back to comparison" }).click();
    await expect(page).toHaveURL(new RegExp(`${COMPARED.replace(/[?.]/g, "\\$&")}$`));
    await expect(page.locator(".sheet[data-pulled]")).toHaveCount(2);
    expect(guard.errors).toEqual([]);
  });
});

test("the tour shows each thing clear of its own card, from the guide to a source", async ({
  page,
  guard,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const slug of SLUGS) {
    await open(page, `/l/${slug}/map`);
    await page.getByRole("button", { name: "How to read this map" }).click();
    await page.getByRole("button", { name: "Take the tour" }).click();
    const card = page.getByRole("region", { name: "Tour of this map" });
    const next = card.getByRole("button", { name: "Next" });
    for (let step = 1; ; step += 1) {
      await expect(card.getByText(new RegExp(`^Step ${String(step)} of`))).toBeVisible();
      await settled(page);
      const seen = await page.evaluate(() => {
        const box = (s: string) => document.querySelector(s)?.getBoundingClientRect();
        const ring = box(".sheet[data-tour] .sheet-face") ?? box("[data-tour]");
        const tour = box(".desk-tour");
        const bar = box("header");
        if (ring === undefined || tour === undefined || bar === undefined) return null;
        const beside = ring.left >= tour.right || ring.right <= tour.left;
        return {
          clearOfCard: beside || ring.bottom <= tour.top,
          clearOfBar: ring.top >= bar.bottom,
          cardFits: tour.left >= 0 && tour.right <= innerWidth && tour.bottom <= innerHeight,
        };
      });
      expect(seen, `${slug}, step ${String(step)}`).toEqual({
        clearOfCard: true,
        clearOfBar: true,
        cardFits: true,
      });
      expect(await overflow(page)).toBeLessThanOrEqual(0);
      if ((await next.count()) === 0) break;
      await next.click();
    }
    if (slug === "rag") {
      for (const colorScheme of ["light", "dark"] as const) {
        await page.emulateMedia({ colorScheme });
        expect(await a11yViolations(page), colorScheme).toEqual([]);
      }
    }
    await card.getByRole("button", { name: /^Open / }).click();
    await expect(card).toHaveCount(0);
    await expect(page.locator("blockquote").first()).toBeVisible();
  }
  expect(guard.errors).toEqual([]);
});

const STATES = [
  ["the map", ""],
  [
    "a concept in one year",
    `?year=2025&concept=${String(conceptId("retrieval-augmented generation"))}`,
  ],
  ["a hidden selection", `?concept=${String(POPQA)}&hide=dataset`],
  ["every type off", "?hide=method.technique.task.dataset"],
  ["a comparison", COMPARED],
  ["a comparison in the list", `${COMPARED}&view=list`],
  ["a paper", `?paper=${HIRAG}`],
  ["a group", "?theme=2"],
] as const;

for (const [width, height] of [
  [1440, 900],
  [820, 1100],
  [390, 844],
  [320, 640],
] as const) {
  test(`${String(width)} px: every state fits and is accessible in both themes`, async ({
    page,
    guard,
  }, info) => {
    const phone = info.project.name === "phone";
    test.skip(phone !== width < 720, "Each width on its own kind of device.");
    test.setTimeout(120_000);
    await page.setViewportSize({ width, height });
    for (const [name, query] of STATES) {
      await open(page, `/l/rag/map${query}`);
      expect(await overflow(page), name).toBeLessThanOrEqual(0);
      for (const colorScheme of ["light", "dark"] as const) {
        await page.emulateMedia({ colorScheme });
        expect(await a11yViolations(page), `${name}, ${colorScheme}`).toEqual([]);
      }
    }
    // What opens on request: the guide, the three lists and the finder's results.
    await open(page, "/l/rag/map");
    for (const panel of ["How to read this map", "Which papers are linked?"]) {
      await page.getByRole("button", { name: panel }).click();
      expect(await overflow(page), panel).toBeLessThanOrEqual(0);
      expect(await a11yViolations(page), panel).toEqual([]);
    }
    await page.getByRole("combobox", { name: "Find on map" }).fill("graphrag");
    await expect(page.getByRole("option", { name: /^GraphRAG/ }).first()).toBeVisible();
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    expect(await a11yViolations(page), "finder").toEqual([]);
    expect(guard.errors).toEqual([]);
  });
}
