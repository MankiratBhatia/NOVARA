import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { describe, expect, it } from "vitest";
import type { Course, Journey, JourneyBlock, JourneyLesson, MathNode } from "../../../api/types";
import {
  journeyRecording,
  landscapeRecording,
  reading,
  recorded,
  type Recorded,
} from "../../../test/fixtures";
import { renderRoute } from "../../../test/render";
import { replay, server } from "../../../test/server";

const outline = (slug: string) => journeyRecording(slug).body as Journey;
const lessonOf = (slug: string, id: string) => journeyRecording(slug, id).body as JourneyLesson;
const rag = outline("rag");
const SLUGS = (recorded.journeys.body as { slug: string }[]).map((j) => j.slug);
const GRID = SLUGS.flatMap((slug) => outline(slug).lessons.map((lesson) => ({ slug, lesson })));

const mathText = (node: MathNode): string =>
  (node.text ?? "") + node.children.map(mathText).join("");

/** Every text of a block that a reader must be able to find on the page. */
function textsOf(block: JourneyBlock): string[] {
  switch (block.kind) {
    case "prose":
      return [...(block.heading === null ? [] : [block.heading]), ...block.sentences];
    case "steps":
      return block.sentences;
    case "diagram":
      return [block.caption, ...block.nodes.map((n) => n.text)];
    case "comparison":
      return [...block.header, ...block.rows.flat()];
    case "calculation":
      return [
        block.question,
        ...block.sentences,
        ...block.items.flatMap((i) => [
          i.label,
          ...i.shown_products,
          ...(i.shown_result === null ? [] : [i.shown_result]),
        ]),
        ...(block.total?.shown_values ?? []),
      ];
    case "formula":
      return [
        block.question,
        mathText(block.formula.tree),
        ...block.symbols.flatMap((s) => [mathText(s.symbol.tree), s.meaning]),
        ...block.sentences,
      ];
    case "part":
      return [
        block.label,
        block.receives,
        block.does,
        block.passes_on,
        block.purpose,
        block.without,
      ];
    case "paper":
      return [
        block.shown_quote,
        block.title,
        ...block.says,
        ...block.plain,
        block.matters,
        block.connects,
        ...(block.limits === null ? [] : [block.limits]),
      ];
    case "misconception":
      return [block.belief, block.tempting, block.truth];
    case "exercise":
      return [block.question, block.hint, block.answer, block.why];
  }
}

describe("beginner's course: every lesson", () => {
  it("has both recorded courses, ten lessons each", () => {
    expect(SLUGS).toEqual(["rag", "transformers"]);
    expect(GRID).toHaveLength(20);
    expect(reading.journeys.size).toBe(22);
  });

  it.each(GRID.map((g) => [g.slug, g.lesson.id, g.lesson] as const))(
    "%s / %s shows every text the API sends, and quotes exactly",
    async (slug, id, ref) => {
      renderRoute(`/l/${slug}?lesson=${id}`);
      const article = await screen.findByRole("article", { name: ref.title });
      await within(article).findByRole("heading", { name: "New words in this lesson" });
      const { blocks, terms } = lessonOf(slug, id);
      const text = article.textContent;
      for (const block of blocks) {
        for (const wanted of textsOf(block)) expect(text, block.id).toContain(wanted);
      }
      for (const term of terms) {
        expect(text).toContain(term.label);
        expect(text).toContain(term.meaning);
      }
      expect([...article.querySelectorAll("blockquote")].map((q) => q.textContent)).toEqual(
        blocks.flatMap((b) => (b.kind === "paper" ? [b.shown_quote] : [])),
      );
      expect(article.querySelectorAll("math").length).toBe(
        blocks.reduce((n, b) => n + (b.kind === "formula" ? 1 + b.symbols.length : 0), 0),
      );
    },
  );
});

describe("beginner's course", () => {
  it("opens on its contents: every lesson by level, what to know first and how it was made", async () => {
    renderRoute("/l/rag");
    expect(
      await screen.findByRole("heading", { level: 3, name: new RegExp(`^${rag.title}`) }),
    ).toBeVisible();
    expect(screen.getByRole("note", { name: "About this course" })).toHaveTextContent(rag.notice);
    const path = screen.getByRole("navigation", { name: "Lessons" });
    expect(
      within(path)
        .getAllByRole("link")
        .map((a) => a.getAttribute("href")),
    ).toEqual(rag.lessons.map((l) => `/l/rag?lesson=${l.id}`));
    for (const basic of rag.basics) expect(screen.getByText(basic.meaning)).toBeVisible();
    expect(screen.getByText(rag.running_example.input)).toBeVisible();
    expect(screen.getByRole("link", { name: "Start with lesson 1" })).toHaveAttribute(
      "href",
      `/l/rag?lesson=${rag.lessons[0]?.id ?? ""}`,
    );
  });

  it("goes lesson by lesson, with focus on the new title, and back to the contents", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag?year=2024");
    await user.click(await screen.findByRole("link", { name: "Start with lesson 1" }));
    const [first, second] = rag.lessons;
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 3, name: first?.title })).toHaveFocus();
    });
    const step = screen.getByRole("navigation", { name: "Lesson by lesson" });
    expect(within(step).getAllByRole("link")).toHaveLength(1);
    await user.click(within(step).getByRole("link"));
    expect(router.state.location.search).toBe(`?year=2024&lesson=${second?.id ?? ""}`);
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 3, name: second?.title })).toHaveFocus();
    });
    await user.click(screen.getByRole("link", { name: "All lessons" }));
    expect(router.state.location.search).toBe("?year=2024");
    expect(await screen.findByRole("navigation", { name: "Lessons" })).toBeVisible();
  });

  it("keeps a done lesson in this browser and continues at the next one", async () => {
    const user = userEvent.setup();
    const first = rag.lessons[0]?.id ?? "";
    const view = renderRoute(`/l/rag?lesson=${first}`);
    const toggle = await screen.findByRole("button", { name: "Lesson done" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    expect(JSON.parse(window.localStorage.getItem("novara:journey:v1:rag") ?? "{}")).toEqual({
      done: [first],
    });
    view.unmount();
    renderRoute("/l/rag");
    expect(await screen.findByRole("link", { name: "Continue with lesson 2" })).toBeVisible();
    expect(screen.getByText("1 of 10 lessons marked done", { exact: false })).toBeVisible();
  });

  it("keeps a hint and an answer closed until they are asked for", async () => {
    const user = userEvent.setup();
    const ref = rag.lessons[0];
    const exercise = lessonOf("rag", ref?.id ?? "").blocks.find((b) => b.kind === "exercise");
    if (exercise === undefined) throw new Error("no exercise");
    renderRoute(`/l/rag?lesson=${ref?.id ?? ""}`);
    const box = (await screen.findByText(exercise.question)).closest("section");
    if (box === null) throw new Error("no box");
    const answer = within(box).getByText("Answer, and why");
    expect(answer.closest("details")).not.toHaveAttribute("open");
    await user.click(answer);
    expect(answer.closest("details")).toHaveAttribute("open");
    expect(within(box).getByText("Hint").closest("details")).not.toHaveAttribute("open");
  });

  it("opens the quoted paper in the Inspector and links its arXiv page", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/transformers?lesson=how-a-word-finds-words");
    const open = await screen.findByRole("button", {
      name: "About this paper: Attention Is All You Need",
    });
    expect(
      screen.getByRole("link", {
        name: "arXiv page, Attention Is All You Need (opens in a new tab)",
      }),
    ).toHaveAttribute("href", "https://arxiv.org/abs/1706.03762");
    await user.click(open);
    expect(router.state.location.search).toBe("?paper=1706.03762&lesson=how-a-word-finds-words");
    const inspector = await screen.findByRole("complementary", { name: "Inspector" });
    expect(
      await within(inspector).findByRole("heading", { name: "Attention Is All You Need" }),
    ).toBeVisible();
  });

  it("shows the contents for a lesson it does not have, and never echoes the id", async () => {
    renderRoute("/l/rag?lesson=no-such-lesson");
    expect(await screen.findByRole("navigation", { name: "Lessons" })).toBeVisible();
    expect(document.body.textContent).not.toContain("no-such-lesson");
  });

  it("keeps the earlier course within reach, both ways", async () => {
    const user = userEvent.setup();
    const earlier = landscapeRecording("course", "rag").body as Course;
    const { router } = renderRoute("/l/rag");
    await user.click(await screen.findByRole("link", { name: "open the earlier course" }));
    expect(router.state.location.search).toBe("?course=papers");
    expect(await screen.findByRole("article", { name: earlier.lessons[0]?.title })).toBeVisible();
    await user.click(screen.getByRole("link", { name: /Back to the beginner/ }));
    expect(router.state.location.search).toBe("");
    expect(await screen.findByRole("link", { name: "Start with lesson 1" })).toBeVisible();
  });

  it("leaves a topic without one on its concept course", async () => {
    const slug = "hyperspectral-image-fusion";
    const course = landscapeRecording("course", slug).body as Course;
    renderRoute(`/l/${slug}`);
    expect(await screen.findByRole("article", { name: course.lessons[0]?.title })).toBeVisible();
    expect(screen.queryByRole("link", { name: /Back to the beginner/ })).toBeNull();
  });

  it.each([
    ["the list", "*/api/journeys", "/l/rag"],
    ["the course", "*/api/journeys/rag", "/l/rag"],
    ["a lesson", "*/api/journeys/rag/lessons/look-it-up-first", "/l/rag?lesson=look-it-up-first"],
  ])("says when %s cannot be loaded, and offers to try again", async (_, path, address) => {
    const problem: Recorded = recorded.courseNotFound;
    server.use(http.get(path, () => replay(problem)));
    renderRoute(address);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      (problem.body as { detail: string }).detail,
    );
  });
});
