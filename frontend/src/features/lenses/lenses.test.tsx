import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import type { GraphEvidence, Landscape, PaperDetail } from "../../api/types";
import { buildGraphModel, KIND_NAMES, type ConceptKind } from "../../data/graphModel";
import { buildLandscapeModel } from "../../data/landscapeModel";
import { mapModel } from "../../data/mapModel";
import { timelineRows } from "../../data/timeline";
import { landscapeRecording, paperRecording, recorded } from "../../test/fixtures";
import { renderRoute } from "../../test/render";
import { replay, server } from "../../test/server";

const SLUGS = recorded.topics.body.map((t) => t.slug);
const docOf = (slug: string) => landscapeRecording("landscape", slug).body as Landscape;
const rag = docOf("rag");
const model = buildLandscapeModel(rag);
const graph = buildGraphModel(rag.graph, model);
const byRank = [...rag.papers].sort((a, b) => a.rank - b.rank);
const lens = async (name: string) => await screen.findByRole("region", { name });

/** The canvas itself: on Themes, the rail's list of themes is a region of the same name. */
const canvasOf = async (name: string) => {
  const [region] = (await screen.findAllByRole("region", { name })).filter((r) => r.id === "lens");
  if (region === undefined) throw new Error(`no ${name} screen`);
  return region;
};

/** The Map's screen, once its desk is there. */
const deskOf = async () => {
  await screen.findByRole("group", { name: "Concepts that several papers share" });
  return await canvasOf("Map");
};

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
    const shared = await screen.findByRole("region", { name: "Shared concepts" });
    const single = screen.getByRole("region", { name: "Single-paper concepts" });
    const stored = doc.graph.nodes.filter((n) => n.type === "concept");
    for (const n of stored) {
      const papers = new Set(
        doc.graph.edges
          .filter((e) => e.target === n.id && e.source.startsWith("paper:"))
          .map((e) => e.source),
      );
      const part = papers.size > 1 ? shared : single;
      const heading = within(part)
        .getAllByRole("heading", { level: 4 })
        .find((h) => within(h).getByRole("button").textContent === n.label);
      expect(heading, n.label).toHaveTextContent(
        papers.size === 1 ? "· 1 paper" : `· ${String(papers.size)} papers`,
      );
    }
    expect(screen.getAllByRole("heading", { level: 4 })).toHaveLength(stored.length);
    const canvas = await lens("Map");
    for (const p of doc.papers) {
      expect(within(canvas).getAllByRole("button", { name: p.title }).length).toBeGreaterThan(0);
    }
  });

  it.each(SLUGS)("%s: the desk holds every paper, theme and concept", async (slug) => {
    const doc = docOf(slug);
    renderRoute(`/l/${slug}/map`);
    const canvas = await deskOf();
    const tags = within(canvas).getByRole("group", {
      name: "Concepts that several papers share",
    });
    for (const theme of doc.themes) {
      const heading = within(canvas).getByTitle(theme.title);
      const hand = heading.closest("section");
      if (hand === null) throw new Error("no hand");
      const sheets = [...hand.querySelectorAll(".sheet")].map((e) =>
        e.querySelector(".sr-only")?.textContent.replace(/, \d+ single-paper concepts?$/, ""),
      );
      const papers = doc.papers.filter((p) => p.theme_id === theme.id);
      expect(sheets.sort()).toEqual(papers.map((p) => `${p.title}, ${String(p.year)}`).sort());
      // One stop for Tab in each hand; the arrow keys do the rest.
      expect(hand.querySelectorAll('.sheet[tabindex="0"]')).toHaveLength(1);
    }
    // A concept of several papers is a tag; one of a single paper is a flag on its sheet.
    const linked = doc.graph.nodes
      .filter((n) => n.type === "concept")
      .map((n) => ({
        label: n.label,
        kind: KIND_NAMES[n.kind as ConceptKind].one,
        papers: new Set(
          doc.graph.edges
            .filter((e) => e.target === n.id && e.source.startsWith("paper:"))
            .map((e) => e.source),
        ),
      }));
    const shared = linked.filter((c) => c.papers.size > 1);
    expect(
      within(tags)
        .getAllByRole("button")
        .map((b) => b.textContent)
        .sort(),
    ).toEqual(shared.map((c) => `${c.label}, ${c.kind}, ${String(c.papers.size)} papers`).sort());
    const flagged = new Set(
      linked.filter((c) => c.papers.size === 1).flatMap((c) => [...c.papers]),
    );
    expect(canvas.querySelectorAll(".sheet-flag")).toHaveLength(flagged.size);
  });

  it("pulls out a concept's papers, and a theme's", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/map");
    const canvas = await deskOf();
    await user.click(
      within(canvas).getByRole("button", { name: /^question answering\W*Task\W*5\W*papers/ }),
    );
    expect(router.state.location.search).toMatch(/^\?concept=\d+$/);
    const concept = rag.graph.nodes.find((n) => n.label === "question answering");
    const ids = rag.graph.edges
      .filter((e) => e.target === concept?.id && e.source.startsWith("paper:"))
      .map((e) => e.source);
    const pulled = [...canvas.querySelectorAll<HTMLElement>("[data-pulled]")];
    expect(pulled.map((e) => e.dataset.spot).sort()).toEqual([...new Set(ids)].sort());

    const theme = rag.themes[1];
    if (theme === undefined) throw new Error("rag has one theme");
    await user.click(within(canvas).getByTitle(theme.title));
    expect(router.state.location.search).toBe(`?theme=${String(theme.rank)}`);
    expect(canvas.querySelectorAll("[data-pulled]")).toHaveLength(0);
    expect(canvas.querySelectorAll("section[data-lit]")).toHaveLength(1);
  });

  it("walks a hand with the arrow keys and opens a sheet", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/map");
    const canvas = await deskOf();
    const sheets = [
      ...(canvas.querySelector("section.hand")?.querySelectorAll("button.sheet") ?? []),
    ];
    act(() => {
      (sheets[0] as HTMLElement).focus();
    });
    await user.keyboard("{ArrowRight}{ArrowRight}{ArrowLeft}");
    expect(sheets[1]).toHaveFocus();
    await user.keyboard("{End}");
    expect(sheets.at(-1)).toHaveFocus();
    await user.keyboard("{Enter}");
    const id = (sheets.at(-1) as HTMLElement).dataset.spot?.replace("paper:", "") ?? "";
    expect(router.state.location.search).toBe(`?paper=${id}`);
  });

  it("opens as the map on a phone too, and the choice is in the address", async () => {
    window.innerWidth = 390;
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/map");
    const view = await screen.findByRole("group", { name: "View" });
    expect(within(view).getByRole("button", { name: "Map" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await user.click(within(view).getByRole("button", { name: "List" }));
    expect(router.state.location.search).toBe("?view=list");
  });

  it("hides a kind of concept, and keeps one year", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/map?view=list&year=2024");
    expect(await screen.findByText(/^8 papers from 2024 · \d+ shared concepts?$/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Year 2024, clear filter" }));
    expect(router.state.location.search).toBe("?view=list");
    expect(await screen.findByText("40 papers · 10 shared concepts")).toBeVisible();
    expect(screen.getByRole("button", { name: "21 single-paper concepts" })).toBeVisible();
    const kinds = screen.getByRole("group", { name: "Concepts shown" });
    await user.click(within(kinds).getByRole("button", { name: "Methods" }));
    const left = mapModel(graph, model, { hiddenKinds: new Set(["method"]), year: null });
    expect(
      screen.getByText(`40 papers · ${String(left.shared.length)} shared concepts`),
    ).toBeVisible();
    expect(
      screen.getByRole("button", {
        name: `${String(left.single.length)} single-paper concepts`,
      }),
    ).toBeVisible();
    // The choice is in the address, so it survives a reload and the switch to the drawing.
    expect(router.state.location.search).toBe("?view=list&hide=method");
  });
});

describe("Themes", () => {
  it.each(SLUGS)("%s: lists every theme with all its papers", async (slug) => {
    const doc = docOf(slug);
    renderRoute(`/l/${slug}/themes`);
    const canvas = await canvasOf("Themes");
    for (const theme of doc.themes) {
      const group = await within(canvas).findByRole("region", { name: theme.title });
      for (const id of theme.paper_ids) {
        const title = doc.papers.find((p) => p.paper_id === id)?.title ?? "";
        expect(within(group).getByRole("button", { name: title })).toBeInTheDocument();
      }
      for (const label of theme.concept_labels) expect(group).toHaveTextContent(label);
    }
    // Every recorded name is made by rule, and the screen says so.
    expect(canvas).toHaveTextContent("No model wrote the names.");
  });

  it("keeps one year's papers, and says when a theme has none", async () => {
    renderRoute("/l/rag/themes?year=2022");
    const canvas = await canvasOf("Themes");
    await within(canvas).findAllByRole("heading", { name: "Papers from 2022" });
    const only = rag.papers.filter((p) => p.year === 2022);
    const shown = rag.papers.filter(
      (p) => within(canvas).queryByRole("button", { name: p.title }) !== null,
    );
    expect(shown.map((p) => p.paper_id)).toEqual(only.map((p) => p.paper_id));
    expect(within(canvas).getAllByText("None of its papers is from 2022.")).toHaveLength(
      rag.themes.length - new Set(only.map((p) => p.theme_id)).size,
    );
  });

  it("shows a model's own description, and says a model wrote it", async () => {
    const recording = landscapeRecording("landscape", "rag");
    const themes = rag.themes.map((t) => ({
      ...t,
      label_source: t.rank === 1 ? ("fallback" as const) : ("llm" as const),
      fallback_basis: t.rank === 1 ? ("concepts" as const) : null,
      description: `Description ${String(t.rank)}`,
    }));
    server.use(
      http.get("*/api/landscapes/rag", () =>
        replay({ ...recording, body: { ...rag, themes } satisfies Landscape }),
      ),
    );
    renderRoute("/l/rag/themes");
    expect(await screen.findByText("Description 2")).toBeVisible();
    expect(screen.queryByText("Description 1")).not.toBeInTheDocument();
    expect(screen.getByText(/A model wrote .*, except 1 name made by rule\./)).toBeVisible();
  });
});

describe("Timeline", () => {
  it.each(SLUGS)("%s: shows every year with papers, and what is new in it", async (slug) => {
    const doc = docOf(slug);
    renderRoute(`/l/${slug}/timeline`);
    const canvas = await lens("Timeline");
    for (const bucket of doc.timeline.filter((b) => b.count > 0)) {
      const year = await within(canvas).findByRole("region", { name: String(bucket.year) });
      const papers = `${String(bucket.count)} ${bucket.count === 1 ? "paper" : "papers"}`;
      expect(
        within(year).getByRole("link", { name: `${papers} from ${String(bucket.year)}` }),
      ).toHaveAttribute("href", `/l/${slug}/papers?year=${String(bucket.year)}`);
      for (const id of bucket.top_paper_ids) {
        expect(year).toHaveTextContent(doc.papers.find((p) => p.paper_id === id)?.title ?? "?");
      }
      for (const { label } of bucket.new_concepts) {
        expect(within(year).getByRole("button", { name: label })).toBeInTheDocument();
      }
    }
    expect(canvas).toHaveTextContent("not everything published");
    expect(canvas).toHaveTextContent("It may be much older than that.");
  });

  it("closes a run of years without a paper into one line, and never hides it", async () => {
    renderRoute("/l/transformers/timeline");
    expect(await screen.findByText("2010–2018: none of these papers")).toBeVisible();
    expect(
      timelineRows([2010, 2011, 2013].map((year) => ({ ...rag.timeline[0]!, year, count: 0 }))),
    ).toHaveLength(1);
  });

  it("keeps the year in the address, and says when it has no paper", async () => {
    const view = renderRoute("/l/rag/timeline?year=2024");
    const canvas = await lens("Timeline");
    expect(await within(canvas).findAllByRole("region")).toHaveLength(1);
    view.unmount();
    renderRoute("/l/rag/timeline?year=2023");
    expect(await screen.findByText("None of these papers is from 2023.")).toBeVisible();
  });
});

describe("Open problems", () => {
  it.each(SLUGS)("%s: quotes each problem, and marks it in its paper's abstract", async (slug) => {
    const user = userEvent.setup();
    const doc = docOf(slug);
    renderRoute(`/l/${slug}/problems`);
    const canvas = await lens("Open problems");
    for (const { text, representative } of doc.open_problems) {
      expect(await within(canvas).findByText(`“${representative.quote}”`)).toBeVisible();
      expect(canvas).toHaveTextContent(`The model’s wording: ${text}`);
      const title = doc.papers.find((p) => p.paper_id === representative.paper_id)?.title ?? "";
      await user.click(within(canvas).getByRole("button", { name: title }));
      const inspector = await screen.findByRole("complementary", { name: "Inspector" });
      const { paper } = paperRecording(representative.paper_id).body as PaperDetail;
      await waitFor(() => {
        expect(inspector.querySelector("mark")?.textContent).toBe(representative.quote);
      });
      expect(inspector).toHaveTextContent("the ones listed under Open problems");
      expect(paper.abstract).toContain(representative.quote);
      expect(inspector).toHaveTextContent(paper.abstract.replace(/\s+/g, " ").trim());
    }
  });

  it("marks nothing in the same paper on another screen", async () => {
    const id = rag.open_problems[0]?.representative.paper_id ?? "";
    renderRoute(`/l/rag/papers?paper=${id}`);
    const inspector = await screen.findByRole("complementary", { name: "Inspector" });
    await within(inspector).findByText("Evidence: the abstract");
    expect(inspector.querySelector("mark")).toBeNull();
  });

  it("shows every paper that names the same problem", async () => {
    const recording = landscapeRecording("landscape", "rag");
    const [first, second] = rag.open_problems;
    if (first === undefined || second === undefined) throw new Error("rag needs two problems");
    const both = { ...first, frequency: 2, members: [...first.members, ...second.members] };
    server.use(
      http.get("*/api/landscapes/rag", () =>
        replay({ ...recording, body: { ...rag, open_problems: [both] } satisfies Landscape }),
      ),
    );
    renderRoute("/l/rag/problems");
    expect(await screen.findByText("Similar words, from 2 papers in all")).toBeVisible();
    expect(screen.getByText(`“${second.representative.quote}”`)).toBeVisible();
    expect(screen.getByText(/Problems that more papers name come first/)).toBeVisible();
  });

  it("says when there is none, for the map or for the year", async () => {
    const view = renderRoute("/l/rag/problems?year=2022");
    expect(
      await screen.findByText("None of these problems comes from a paper of 2022."),
    ).toBeVisible();
    view.unmount();
    const recording = landscapeRecording("landscape", "rag");
    server.use(
      http.get("*/api/landscapes/rag", () =>
        replay({ ...recording, body: { ...rag, open_problems: [] } satisfies Landscape }),
      ),
    );
    renderRoute("/l/rag/problems");
    expect(await screen.findByText(/found no limitation stated/)).toBeVisible();
  });
});

describe("Coverage", () => {
  it.each(SLUGS)("%s: gives the document's own figures and what is left out", async (slug) => {
    const doc = docOf(slug);
    const numbers = doc.coverage?.numbers as Record<string, number>;
    renderRoute(`/l/${slug}/coverage`);
    const found = await screen.findByRole("region", { name: "From search to map" });
    const figures = within(found)
      .getAllByRole("listitem")
      .map((li) => Number(li.firstElementChild?.textContent));
    expect(figures).toEqual([
      numbers.queries,
      numbers.papers_found,
      numbers.papers_ranked,
      doc.papers.length,
      doc.papers.filter((p) => p.usable).length,
    ]);
    const missing = screen.getByRole("region", { name: "What this map leaves out" });
    expect(missing).toHaveTextContent("How often a paper is cited was not known.");
    expect(screen.getByText(String(doc.coverage?.statement))).toBeVisible();

    const unread = doc.papers.filter((p) => !p.usable);
    const list = screen.queryByRole("region", { name: "On the map, but without facts" });
    expect(list === null ? 0 : within(list).getAllByRole("button").length).toBe(unread.length);
    for (const p of unread) expect(list).toHaveTextContent(p.title);
  });

  it("leaves out a figure the document does not give, and never shows rejected replies", async () => {
    const recording = landscapeRecording("landscape", "rag");
    const coverage = {
      numbers: { queries: "four", papers_found: -1 },
      labels: { themes: [{ raw: { title: "REJECTED" } }] },
    };
    server.use(
      http.get("*/api/landscapes/rag", () =>
        replay({ ...recording, body: { ...rag, coverage } satisfies Landscape }),
      ),
    );
    renderRoute("/l/rag/coverage");
    const found = await screen.findByRole("region", { name: "From search to map" });
    expect(within(found).getAllByRole("listitem")).toHaveLength(2);
    expect(screen.queryByRole("region", { name: "The full record" })).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent("REJECTED");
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
    expect(within(inspector).getByText(/^Addressed by · \d papers$/)).toBeVisible();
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
