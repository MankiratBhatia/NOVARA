import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import type { GraphEvidence, Landscape, PaperDetail } from "../../api/types";
import { landscapeRecording, paperRecording, recorded } from "../../test/fixtures";
import { renderRoute } from "../../test/render";
import { replay, server } from "../../test/server";

const SLUGS = recorded.topics.body.map((t) => t.slug);
const docOf = (slug: string) => landscapeRecording("landscape", slug).body as Landscape;
const rag = docOf("rag");
const byRank = [...rag.papers].sort((a, b) => a.rank - b.rank);
const lens = async (name: string) => await screen.findByRole("region", { name });

const WIDTH = window.innerWidth;
afterEach(() => {
  window.innerWidth = WIDTH;
});

/** The titles in the Papers table, in the order shown. */
const titles = () =>
  screen.getAllByRole("rowheader").map((c) => within(c).getByRole("button").textContent);

describe("Overview", () => {
  it.each(SLUGS)("%s: shows the stored summary word for word, and the coverage", async (slug) => {
    const doc = docOf(slug);
    renderRoute(`/l/${slug}/overview`);
    const summary = await screen.findByRole("region", { name: "Summary" });
    const text = [...summary.querySelectorAll("p")].slice(0, -1).map((p) => p.textContent);
    expect(text.join("\n\n")).toBe(doc.overview_md.replace(/\[(arXiv:[^\]]+)\]/g, "$1"));
    expect(summary).toHaveTextContent("No model wrote it.");
    expect(screen.getByText(String(doc.coverage?.statement))).toBeVisible();
  });

  it("opens a cited paper and a theme in the Inspector", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/overview");
    const summary = await screen.findByRole("region", { name: "Summary" });
    await user.click(within(summary).getByRole("button", { name: "arXiv:2509.21336" }));
    expect(router.state.location.search).toBe("?paper=2509.21336");
    const theme = [...rag.themes].sort((a, b) => a.rank - b.rank)[1];
    await user.click(
      within(await lens("Overview")).getByRole("button", { name: theme?.title ?? "" }),
    );
    expect(router.state.location.search).toBe("?theme=2");
  });

  it("links each year to its papers", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/overview");
    await user.click(await screen.findByRole("link", { name: "2024: 8 papers" }));
    expect(router.state.location.pathname + router.state.location.search).toBe(
      "/l/rag/papers?year=2024",
    );
    expect(await screen.findByText("8 of 40 papers")).toBeVisible();
  });
});

describe("Papers", () => {
  it.each(SLUGS)("%s: lists every paper, best match first", async (slug) => {
    const doc = docOf(slug);
    renderRoute(`/l/${slug}/papers`);
    await screen.findByRole("table");
    expect(titles()).toEqual([...doc.papers].sort((a, b) => a.rank - b.rank).map((p) => p.title));
  });

  it("searches titles and concepts, filters by theme and year, and orders", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/papers");
    await screen.findByRole("table");

    await user.type(screen.getByRole("searchbox"), "bm25");
    // BM25 is in no title: these papers are found by the concept.
    expect(rag.papers.some((p) => /bm25/i.test(p.title))).toBe(false);
    expect(titles().length).toBeGreaterThan(0);
    await user.clear(screen.getByRole("searchbox"));

    await user.selectOptions(screen.getByRole("combobox", { name: "Theme" }), "3");
    const theme = rag.themes.find((t) => t.rank === 3);
    expect([...titles()].sort()).toEqual(
      rag.papers
        .filter((p) => p.theme_id === theme?.id)
        .map((p) => p.title)
        .sort(),
    );
    await user.selectOptions(screen.getByRole("combobox", { name: "Theme" }), "");

    await user.selectOptions(screen.getByRole("combobox", { name: "Year" }), "2024");
    expect(router.state.location.search).toBe("?year=2024");
    expect(titles()).toEqual(byRank.filter((p) => p.year === 2024).map((p) => p.title));

    await user.selectOptions(screen.getByRole("combobox", { name: "Order" }), "oldest");
    expect(titles()).toEqual(
      byRank
        .filter((p) => p.year === 2024)
        .sort((a, b) => String(a.published_at).localeCompare(String(b.published_at)))
        .map((p) => p.title),
    );

    await user.type(screen.getByRole("searchbox"), "zzzz");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.getByText(/No paper matches/)).toBeVisible();
    expect(screen.queryByRole("link", { name: /CSV/ })).not.toBeInTheDocument();
  });

  it("downloads exactly the rows shown", async () => {
    renderRoute("/l/rag/papers?year=2022");
    const link = await screen.findByRole("link", { name: "Download these as CSV" });
    const csv = decodeURIComponent(link.getAttribute("href")?.split(",")[1] ?? "");
    const lines = csv.split("\r\n");
    const only = rag.papers.filter((p) => p.year === 2022);
    expect(lines).toHaveLength(only.length + 1);
    expect(lines[1]).toContain(only[0]?.title);
    expect(lines[1]).toContain(`https://arxiv.org/abs/${only[0]?.paper_id ?? ""}`);
  });

  it("says which paper has no extracted facts", async () => {
    renderRoute("/l/rag/papers");
    await screen.findByRole("table");
    const unread = rag.papers.filter((p) => !p.usable);
    const notes = screen.getAllByText("NOVARA has no extracted facts for this paper.");
    expect(notes).toHaveLength(unread.length);
    expect(notes[0]?.closest("th")).toHaveTextContent(unread[0]?.title ?? "");
  });

  it("says when the landscape cannot be loaded, and retries", async () => {
    server.use(http.get("*/api/landscapes/rag", () => HttpResponse.error()));
    renderRoute("/l/rag/papers");
    const alert = await within(await lens("Papers")).findByRole("alert");
    server.resetHandlers();
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("table")).toBeVisible();
  });
});

describe("Map", () => {
  it.each(SLUGS)("%s: the list holds every concept, paper and link", async (slug) => {
    const doc = docOf(slug);
    renderRoute(`/l/${slug}/map?view=list`);
    const concepts = await screen.findByRole("region", { name: "Concepts and their papers" });
    const stored = doc.graph.nodes.filter((n) => n.type === "concept");
    expect(within(concepts).getAllByRole("heading", { level: 4 })).toHaveLength(stored.length);
    for (const n of stored) {
      expect(within(concepts).getAllByRole("button", { name: n.label })[0]).toBeVisible();
    }
    const canvas = await lens("Map");
    for (const p of doc.papers) {
      expect(within(canvas).getAllByRole("button", { name: p.title }).length).toBeGreaterThan(0);
    }
  });

  it("falls back to the list, and says so, where nothing can be drawn", async () => {
    // jsdom has no canvas, like a browser with canvas switched off.
    renderRoute("/l/rag/map");
    expect(await screen.findByText(/could not show the drawing/)).toBeVisible();
    expect(screen.getByRole("region", { name: "Concepts and their papers" })).toBeVisible();
  });

  it("opens on the list on a phone, and the choice is in the address", async () => {
    window.innerWidth = 390;
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/map");
    const view = await screen.findByRole("group", { name: "View" });
    expect(within(view).getByRole("button", { name: "List" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await user.click(within(view).getByRole("button", { name: "Drawing" }));
    expect(router.state.location.search).toBe("?view=drawing");
  });

  it("hides a kind of concept, and keeps one year", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/map?view=list&year=2024");
    expect(await screen.findByText(/^8 papers from 2024 and \d+ concepts$/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Year 2024, clear filter" }));
    expect(router.state.location.search).toBe("?view=list");
    expect(await screen.findByText("40 papers and 31 concepts")).toBeVisible();
    const kinds = screen.getByRole("group", { name: "Concepts shown" });
    await user.click(within(kinds).getByRole("button", { name: "Methods" }));
    expect(screen.getByText("40 papers and 10 concepts")).toBeVisible();
  });
});

describe("the Inspector's concept and theme", () => {
  it("walks from a concept to a paper and keeps focus in the Inspector", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/map?view=list&concept=37");
    const inspector = await screen.findByRole("complementary", { name: "Inspector" });
    expect(await within(inspector).findByRole("heading", { name: "GraphRAG" })).toBeVisible();
    const papers = rag.graph.edges.filter(
      (e) => e.target === "concept:37" && e.source.startsWith("paper:"),
    );
    const buttons = within(inspector)
      .getAllByRole("button")
      .filter((b) => rag.papers.some((p) => p.title === b.textContent));
    expect(buttons).toHaveLength(papers.length);
    await user.click(buttons[0] as HTMLElement);
    expect(router.state.location.search).toMatch(/^\?paper=/);
    await waitFor(() => {
      expect(within(inspector).getByRole("button", { name: "Close inspector" })).toHaveFocus();
    });
  });

  it.each(SLUGS)("%s: every concept shows the sentence of each of its papers", async (slug) => {
    const doc = docOf(slug);
    const { links } = landscapeRecording("evidence", slug).body as GraphEvidence;
    const concepts = doc.graph.nodes.filter((n) => n.type === "concept");
    const at = (id: string) => `/l/${slug}/overview?${id.replace(":", "=")}`;
    // One page, walked through every concept: reloading it for each would take seconds.
    const { router } = renderRoute(at(concepts[0]?.id ?? ""));
    const inspector = await screen.findByRole("complementary", { name: "Inspector" });
    for (const node of concepts) {
      await act(() => router.navigate(at(node.id)));
      const expected = links
        .filter((l) => l.target === node.id)
        .flatMap((l) => l.sentences.map((s) => s.text));
      await waitFor(() => {
        const shown = [...inspector.querySelectorAll("blockquote")].map((q) => q.textContent);
        expect(shown.sort()).toEqual(expected.sort());
      });
    }
  });

  it("goes from a concept to its sentence, highlighted in the paper's abstract", async () => {
    const user = userEvent.setup();
    const { links } = landscapeRecording("evidence", "rag").body as GraphEvidence;
    // "question answering", which this paper only calls "QA".
    const link = links.find((l) => l.source === "paper:2601.16503" && l.target === "concept:54");
    const sentence = link?.sentences[0];
    if (sentence === undefined) throw new Error("no recorded sentence");
    const { paper } = paperRecording("2601.16503").body as PaperDetail;

    const { router } = renderRoute("/l/rag/map?view=list&concept=54");
    const inspector = await screen.findByRole("complementary", { name: "Inspector" });
    expect(await within(inspector).findByText("Recorded as “QA”")).toBeVisible();
    await user.click(
      within(inspector).getByRole("button", { name: `Read it in its abstract: ${paper.title}` }),
    );
    expect(router.state.location.search).toContain(
      `paper=2601.16503&span=${String(sentence.char_start)}-${String(sentence.char_end)}`,
    );
    await waitFor(() => {
      expect(inspector.querySelector("mark")?.textContent).toBe(sentence.text);
    });
    expect(inspector).toHaveTextContent(
      /The highlighted sentence links this paper to: .*question answering/,
    );
  });

  it("lists what a paper is linked to, and shows the sentence for each", async () => {
    const user = userEvent.setup();
    const { links } = landscapeRecording("evidence", "rag").body as GraphEvidence;
    const own = links.filter((l) => l.source === "paper:2601.16503");
    renderRoute("/l/rag/map?view=list&paper=2601.16503");
    const inspector = await screen.findByRole("complementary", { name: "Inspector" });
    const section = await within(inspector).findByRole("region", { name: "On the map" });
    const show = await within(section).findAllByRole("button", { name: /^Show the sentence for/ });
    expect(show).toHaveLength(own.length);
    for (const button of show) {
      await user.click(button);
      expect(button).toHaveAttribute("aria-pressed", "true");
      const marked = await waitFor(() => {
        const text = inspector.querySelector("mark")?.textContent;
        if (text === undefined) throw new Error("nothing is highlighted");
        return text;
      });
      expect(own.some((l) => l.sentences.some((s) => s.text === marked))).toBe(true);
    }
  });

  it("says when a link has no stored sentence", async () => {
    const recording = landscapeRecording("evidence", "rag");
    const { links } = recording.body as GraphEvidence;
    server.use(
      http.get("*/api/landscapes/rag/graph/evidence", () =>
        replay({
          ...recording,
          body: { links: links.map((l) => ({ ...l, read_as: [], sentences: [] })) },
        }),
      ),
    );
    renderRoute("/l/rag/map?view=list&concept=54");
    const inspector = await screen.findByRole("complementary", { name: "Inspector" });
    const none = await within(inspector).findAllByText("No sentence is stored for this link.");
    expect(none).toHaveLength(links.filter((l) => l.target === "concept:54").length);
    expect(inspector.querySelector("blockquote")).toBeNull();
  });

  it("keeps the links when the sentences cannot be loaded, and retries", async () => {
    const user = userEvent.setup();
    let calls = 0;
    server.use(
      http.get("*/api/landscapes/rag/graph/evidence", () => {
        calls += 1;
        return calls === 1 ? replay(recorded.landscapeNotFound) : undefined;
      }),
    );
    renderRoute("/l/rag/map?view=list&concept=54");
    const inspector = await screen.findByRole("complementary", { name: "Inspector" });
    const alert = await within(inspector).findByRole("alert");
    expect(within(inspector).getByText("Addressed by")).toBeVisible();
    await user.click(within(alert).getByRole("button", { name: /again|retry/i }));
    await waitFor(() => {
      expect(inspector.querySelectorAll("blockquote").length).toBeGreaterThan(0);
    });
  });

  it("lists a theme's papers and says how its name was made", async () => {
    renderRoute("/l/rag/overview?theme=7");
    const inspector = await screen.findByRole("complementary", { name: "Inspector" });
    const theme = rag.themes.find((t) => t.rank === 7);
    const list = await within(inspector).findByRole("region", { name: "Papers" });
    expect(within(list).getAllByRole("button")).toHaveLength(theme?.paper_ids.length ?? -1);
    expect(inspector).toHaveTextContent("No model wrote it.");
  });

  it("says when a concept or theme is not in the landscape", async () => {
    const view = renderRoute("/l/rag/map?view=list&concept=999999");
    expect(await screen.findByText(/This concept is not on the map/)).toBeVisible();
    view.unmount();
    renderRoute("/l/rag/overview?theme=99");
    expect(await screen.findByText(/no theme with this number/)).toBeVisible();
  });
});
