import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { renderRoute } from "../../test/render";
import { PAPERS } from "./data/papers";
// The route loads the page lazily; loading it here keeps a slow first load out of the waits.
import "./Landing";

// The page asks the API for nothing: an unanswered request would fail the test (test/setup.ts).
// jsdom has no layout; what needs one is checked in e2e/landing.spec.ts.

async function open() {
  const view = renderRoute("/");
  await screen.findByRole("heading", { level: 1 });
  return view;
}

describe("landing page", () => {
  it("is the front page, on its own, without the app bar", async () => {
    await open();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Research papers, made understandable.",
    );
    expect(screen.queryByRole("link", { name: "NOVARA home" })).not.toBeInTheDocument();
    expect(document.title).toBe("NOVARA");
  });

  it("has every section, in order", async () => {
    await open();
    const titles = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(titles).toEqual([
      "How one word finds the words it needs",
      "From a research paper to a lesson.",
      "A clearer way to explore research.",
      "See how ideas connect.",
      "What would you like to understand?",
      "Always connected to the source.",
      "Questions, answered.",
      "Your next discovery starts here.",
    ]);
  });

  it("links only to real places", async () => {
    await open();
    const hrefs = screen.getAllByRole("link").map((a) => a.getAttribute("href") ?? "");
    for (const href of hrefs) {
      if (href.startsWith("#")) {
        expect(document.getElementById(href.slice(1)), href).not.toBeNull();
      } else {
        expect(href).toMatch(
          /^(\/atlas|\/l\/(transformers|rag|diffusion-models)(\/map)?|https:\/\/arxiv\.org\/abs\/\d{4}\.\d{4,5})$/,
        );
      }
    }
    for (const name of [/^Open NOVARA/, /^Explore NOVARA/, /^Start exploring NOVARA/]) {
      expect(screen.getByRole("link", { name })).toHaveAttribute("href", "/atlas");
    }
    for (const name of [/^Try Transformers/, /^Explore Transformers/]) {
      expect(screen.getByRole("link", { name })).toHaveAttribute("href", "/l/transformers");
    }
    expect(screen.getByRole("link", { name: "Diffusion Models" })).toHaveAttribute(
      "href",
      "/l/diffusion-models/map",
    );
  });

  it("lets a visitor change a word in the lesson and see the attention move", async () => {
    const user = userEvent.setup();
    await open();
    const demo = screen.getByRole("region", { name: "Try a NOVARA lesson" });
    expect(within(demo).getByRole("status")).toHaveTextContent(/two thirds .* from “ball”/);
    await user.click(within(demo).getByRole("button", { name: "tired" }));
    expect(within(demo).getByRole("status")).toHaveTextContent(/two thirds .* from “dog”/);
    const shares = within(demo).getByRole("list", { name: /shares out its attention/ });
    expect(within(shares).getAllByRole("listitem")[0]).toHaveTextContent("dog0.67");
    await user.click(within(demo).getByRole("button", { name: "dropped" }));
    expect(within(demo).getByRole("status")).toHaveTextContent(/smallest share/);
    // The numbers are the lesson's, and the page says so.
    expect(demo).toHaveTextContent(/scores made up for this lesson\. No model produced them/);
  });

  it("explains a technical word on focus, and hides the note on Escape", async () => {
    const user = userEvent.setup();
    await open();
    const term = screen.getByRole("button", { name: "attention weight" });
    expect(term).toHaveAccessibleDescription(/The share of attention one word gives another/);
    const note = document.getElementById(term.getAttribute("aria-describedby") ?? "");
    term.focus();
    await vi.waitFor(() => {
      expect(note).toHaveAttribute("data-open");
    });
    await user.keyboard("{Escape}");
    expect(note).not.toHaveAttribute("data-open");
  });

  it("shows one finding three ways by keyboard, and keeps its citation", async () => {
    const user = userEvent.setup();
    await open();
    const tabs = screen.getByRole("tablist", { name: "Three views of one finding" });
    await user.click(within(tabs).getByRole("tab", { name: /Original paper/ }));
    expect(screen.getByRole("tabpanel")).toHaveTextContent(
      "quality also drops off with too many heads.",
    );
    const cite = screen.getAllByText("arXiv:1706.03762").length;
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tabpanel")).toHaveTextContent(
      "More heads didn’t always mean better results.",
    );
    await user.keyboard("{ArrowRight}");
    const panel = screen.getByRole("tabpanel");
    await user.click(within(panel).getByRole("button", { name: "Self-attention" }));
    expect(panel).toHaveTextContent("Self-attention is attention within one text.");
    expect(screen.getAllByText("arXiv:1706.03762")).toHaveLength(cite);
  });

  it("opens every paper of the map from its list, with a link to the paper", async () => {
    const user = userEvent.setup();
    await open();
    const map = screen.getByRole("region", { name: "See how ideas connect." });
    expect(map).toHaveTextContent(`${String(PAPERS.length)} real papers`);
    const themes = within(map).getByRole("group", { name: "Themes" });
    const counts = within(themes)
      .getAllByRole("button")
      .map((b) => Number(/\d+$/.exec(b.textContent)?.[0]));
    expect(counts.reduce((a, b) => a + b, 0)).toBe(PAPERS.length);
    await user.click(within(themes).getByRole("button", { name: /^Clinical diagnosis/ }));
    const list = within(map).getByRole("list", { name: "Grouped under Clinical diagnosis" });
    await user.click(within(list).getByRole("button", { name: /Transformers in Healthcare/ }));
    expect(within(map).getByRole("status")).toHaveTextContent("Transformers in Healthcare");
    expect(within(map).getByRole("link", { name: /Read it on arXiv/ })).toHaveAttribute(
      "href",
      `https://arxiv.org/abs/${PAPERS.find((p) => p.title.startsWith("Transformers in Healthcare"))?.id ?? ""}`,
    );
  });

  it("answers a question when asked", async () => {
    const user = userEvent.setup();
    await open();
    const question = screen.getByRole("button", { name: "Do I need an API key?" });
    expect(question).toHaveAttribute("aria-expanded", "false");
    await user.click(question);
    expect(question).toHaveAttribute("aria-expanded", "true");
    expect(document.getElementById(question.getAttribute("aria-controls") ?? "")).toHaveTextContent(
      /^Not to explore maps or read lessons/,
    );
  });

  it("opens and closes the small menu, and gives the focus back on Escape", async () => {
    const user = userEvent.setup();
    await open();
    await user.click(screen.getByRole("button", { name: "Open the menu" }));
    const menu = screen.getByRole("navigation", { name: "Sections" });
    expect(within(menu).getAllByRole("link")).toHaveLength(3);
    await user.keyboard("{Escape}");
    expect(menu).not.toBeVisible();
    expect(screen.getByRole("button", { name: "Open the menu" })).toHaveFocus();
  });

  it("opens the app at the top of the page", async () => {
    const user = userEvent.setup();
    const scrollTo = vi.spyOn(window, "scrollTo");
    const { router } = await open();
    await user.click(screen.getByRole("link", { name: /^Open NOVARA/ }));
    expect(router.state.location.pathname).toBe("/atlas");
    expect(await screen.findByRole("searchbox", { name: "Research topic" })).toBeVisible();
    expect(scrollTo).toHaveBeenLastCalledWith({ top: 0, left: 0, behavior: "instant" });
    scrollTo.mockRestore();
  });

  it.each(["topic=origami%20folding", "sort=papers", "problems=1"])(
    "sends Atlas addresses from before it existed (?%s) to the Atlas, with their parameters",
    async (query) => {
      const { router } = renderRoute(`/?${query}`);
      const search = await screen.findByRole("searchbox", { name: "Research topic" });
      if (query.startsWith("topic")) expect(search).toHaveValue("origami folding");
      expect(router.state.location.pathname).toBe("/atlas");
      expect(router.state.location.search).toBe(`?${query}`);
    },
  );
});
