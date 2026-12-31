import type { Page } from "@playwright/test";
import type { components } from "../src/api/schema.gen.ts";
import { a11yViolations, bodyOf, expect, test, useRecording, useSequence } from "./fixtures.ts";

type Accepted = components["schemas"]["CourseBuildAccepted"];
type Build = components["schemas"]["CourseBuildDTO"];

/** Making a course with one's own key, on recorded answers (FIXTURE-ONLY, a made-up key). */
const KEY = "sk-ant-example-not-a-real-key";
const idOf = (name: string) => bodyOf<Build>(`own-key-${name}`).build_id;

async function sidewaysOverflow(page: Page): Promise<number> {
  return await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
}

async function follow(page: Page, ...names: string[]) {
  const id = idOf(names[0] ?? "");
  await useSequence(
    page,
    `/api/course-builds/${id}`,
    names.map((n) => `own-key-${n}`),
  );
  return `/make/${id}`;
}

test.describe("Make a course with your own key", () => {
  for (const width of [390, 1280]) {
    test(`the form sends the order and keeps the key nowhere (${String(width)} px)`, async ({
      page,
      guard,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await useRecording(page, "own-key-options");
      await useRecording(page, "own-key-accepted");
      const address = await follow(page, "checking-key");
      await page.goto("/make?topic=hyperspectral%20image%20fusion");
      await expect(page.getByRole("radio", { name: /Sonnet/ })).toBeChecked();
      expect(await a11yViolations(page)).toEqual([]);
      expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
      await page.getByLabel("Your Anthropic API key").fill(KEY);
      await page.getByRole("checkbox", { name: /will be public/ }).check();
      await page.getByRole("button", { name: "Make this course" }).click();
      await expect(page.getByText(/Checking your key/)).toBeVisible();
      expect(new URL(page.url()).pathname).toBe(address);
      const kept = await page.evaluate(() =>
        JSON.stringify([
          { ...localStorage },
          { ...sessionStorage },
          document.cookie,
          location.href,
          history.state,
          new XMLSerializer().serializeToString(document),
        ]),
      );
      expect(kept).not.toContain(KEY);
      expect(kept).not.toContain(bodyOf<Accepted>("own-key-accepted").cancel_token);
      expect(await page.context().cookies()).toEqual([]);
      expect(guard.errors).toEqual([]);
    });

    test(`a build is followed and read before it ends (${String(width)} px)`, async ({
      page,
      guard,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      const address = await follow(page, "running-lessons");
      await useRecording(page, "own-key-draft-lesson");
      await page.goto(address);
      await expect(page.getByRole("heading", { name: "Lessons" })).toBeVisible();
      expect(await a11yViolations(page)).toEqual([]);
      expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
      await page.getByRole("link", { name: "Rehearsal lesson on the starting point" }).click();
      await expect(page.getByRole("heading", { name: "New words in this lesson" })).toBeVisible();
      expect(await a11yViolations(page)).toEqual([]);
      expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
      expect(guard.errors).toEqual([]);
    });
  }

  test("the finished course is one click away", async ({ page, guard }) => {
    await page.goto(await follow(page, "complete"));
    await expect(page.getByRole("link", { name: "Open the course" })).toHaveAttribute(
      "href",
      "/l/hyperspectral-image-fusion",
    );
    expect(await a11yViolations(page)).toEqual([]);
    expect(guard.errors).toEqual([]);
  });

  test("a failed build says why, and what to do", async ({ page, guard }) => {
    await page.goto(await follow(page, "failed-weak"));
    await expect(page.getByRole("alert")).toContainText("The lessons were not good enough");
    await expect(page.getByRole("link", { name: "Write it again" })).toBeVisible();
    expect(await a11yViolations(page)).toEqual([]);
    expect(guard.errors).toEqual([]);
  });

  test("without the offer, the form takes no key", async ({ page, guard }) => {
    await page.goto("/make");
    await expect(page.getByRole("status", { name: "Not available" })).toBeVisible();
    await expect(page.locator("input")).toHaveCount(0);
    expect(guard.errors).toEqual([]);
  });
});
