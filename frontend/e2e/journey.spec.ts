import type { Page } from "@playwright/test";
import type { components } from "../src/api/schema.gen.ts";
import { a11yViolations, expect, recordedBody, test } from "./fixtures.ts";

type Journey = components["schemas"]["JourneyDTO"];
type Lesson = components["schemas"]["JourneyLessonDTO"];

/** The beginner's courses on recorded responses (docs/TEACHING_METHOD_V2.md). */
const SLUGS = ["rag", "transformers"];
const journey = (slug: string) => recordedBody<Journey>(`GET /api/journeys/${slug}`);
const lesson = (slug: string, id: string) =>
  recordedBody<Lesson>(`GET /api/journeys/${slug}/lessons/${id}`);

async function sidewaysOverflow(page: Page): Promise<number> {
  return await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
}

test.describe("Beginner's course", () => {
  for (const slug of SLUGS) {
    test(`${slug}: contents and every lesson render, accessible, with no sideways scroll`, async ({
      page,
      guard,
    }) => {
      test.setTimeout(120_000);
      const course = journey(slug);
      await page.goto(`/l/${slug}`);
      await expect(page.getByRole("link", { name: "Start with lesson 1" })).toBeVisible();
      expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
      expect(await a11yViolations(page)).toEqual([]);
      for (const ref of course.lessons) {
        await page.goto(`/l/${slug}?lesson=${ref.id}`);
        const article = page.getByRole("article", { name: ref.title });
        await expect(
          article.getByRole("heading", { name: "New words in this lesson" }),
        ).toBeVisible();
        await expect(article.locator("blockquote")).toHaveText(
          lesson(slug, ref.id).blocks.flatMap((b) => (b.kind === "paper" ? [b.shown_quote] : [])),
        );
        // Open every hint, answer and optional part, so what they hold is checked too.
        await article.locator("details").evaluateAll((all) => {
          for (const d of all) (d as HTMLDetailsElement).open = true;
        });
        expect(await sidewaysOverflow(page), ref.id).toBeLessThanOrEqual(0);
        expect(await a11yViolations(page), ref.id).toEqual([]);
      }
      expect(guard.errors).toEqual([]);
    });
  }

  test("a formula is drawn as mathematics, in dark too", async ({ page, guard }) => {
    await page.emulateMedia({ colorScheme: "dark" });
    await page.goto("/l/transformers?lesson=the-attention-formula");
    const formula = page.locator("math").first();
    await expect(formula).toBeVisible();
    expect(await formula.evaluate((e) => e.namespaceURI)).toBe(
      "http://www.w3.org/1998/Math/MathML",
    );
    expect(await a11yViolations(page)).toEqual([]);
    expect(guard.errors).toEqual([]);
  });

  test("reading: start, mark done, next, and the course continues there", async ({
    page,
    guard,
  }) => {
    const [first, second] = journey("rag").lessons;
    await page.goto("/l/rag");
    await page.getByRole("link", { name: "Start with lesson 1" }).click();
    await expect(page.getByRole("heading", { name: first?.title })).toBeFocused();
    await page.getByRole("button", { name: "Lesson done" }).click();
    await page.getByRole("link", { name: `Next lesson: ${second?.title ?? ""}` }).click();
    await expect(page.getByRole("heading", { name: second?.title })).toBeFocused();
    await expect(page.getByRole("heading", { name: second?.title })).toBeInViewport();
    await page.goto("/l/rag");
    await expect(page.getByRole("link", { name: "Continue with lesson 2" })).toBeVisible();
    expect(guard.errors).toEqual([]);
  });
});
