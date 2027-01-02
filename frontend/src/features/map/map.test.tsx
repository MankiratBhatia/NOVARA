import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { describe, expect, it } from "vitest";
import type { GraphEvidence, Landscape, PaperDetail } from "../../api/types";
import { buildGraphModel } from "../../data/graphModel";
import { buildLandscapeModel } from "../../data/landscapeModel";
import { compareConcepts, mapModel } from "../../data/mapModel";
import { landscapeRecording, paperRecording, recorded } from "../../test/fixtures";
import { renderRoute } from "../../test/render";
import { replay, server } from "../../test/server";

const load = (slug: string) => {
  const doc = landscapeRecording("landscape", slug).body as Landscape;
  const model = buildLandscapeModel(doc);
  const graph = buildGraphModel(doc.graph, model);
  const map = (year: number | null = null, hidden: string[] = []) =>
    mapModel(graph, model, { hiddenKinds: new Set(hidden), year });
  const id = (label: string) => {
    const found = graph.concepts.find((c) => c.label === label)?.id;
    if (found === undefined) throw new Error(`no concept ${label}`);
    return found;
  };
  const title = (paper: string) => model.paperById.get(paper)?.title ?? "";
  return { doc, model, graph, map, id, title };
};
const rag = load("rag");
const [RAG, POPQA, HOTPOT, HIRAG] = [
  "retrieval-augmented generation",
  "PopQA",
  "HotpotQA",
  "HIRAG",
].map(rag.id) as [number, number, number, number];
const HIRAG_PAPER = "2507.05714";

/** The Map at this address, once it is drawn. */
async function open(query = "", slug = "rag") {
  const user = userEvent.setup();
  const view = renderRoute(`/l/${slug}/map${query}`);
  await screen.findByRole("group", { name: "View" });
  const search = () => view.router.state.location.search;
  return { user, search, ...view };
}
const inspector = async () =>
  within(await screen.findByRole("complementary", { name: "Inspector" }));
const press = (name: string | RegExp) => screen.getByRole("button", { name });
const field = () => screen.getByRole("combobox", { name: "Find on map" });
const option = (name: RegExp) => screen.findByRole("option", { name });
const pulled = () =>
  [...document.querySelectorAll<HTMLElement>("[data-pulled]")].map((e) =>
    e.dataset.spot?.replace("paper:", ""),
  );

describe("the Map's counts and filters", () => {
  it("leads from the single-paper count to their names", async () => {
    const { user, search } = await open();
    await user.click(press("21 single-paper concepts"));
    expect(search()).toBe("?view=list");
    const heading = await screen.findByRole("heading", { name: "Single-paper concepts" });
    expect(heading).toHaveFocus();
  });

  it.each([null, 2025])("splits the papers of %s into three lists that add up", async (year) => {
    const { user } = await open(year === null ? "" : `?year=${String(year)}`);
    await user.click(press("Which papers are linked?"));
    const { reach, paperIds } = rag.map(year);
    const rows = [...document.querySelectorAll("details summary strong")].map((e) =>
      Number(e.textContent),
    );
    expect(rows).toEqual([reach.shared.length, reach.single.length, reach.none.length]);
    expect(rows.reduce((a, b) => a + b, 0)).toBe(paperIds.length);
  });

  it("shows a concept's papers of the year, then all of them, and goes back", async () => {
    const { user } = await open(`?year=2025&concept=${String(RAG)}`);
    const pane = await inspector();
    const concept = rag.map(2025).conceptById.get(RAG);
    const own = concept?.paperIds ?? [];
    expect(await pane.findByText(/^10 papers in 2025 · 27 across all years/)).toBeVisible();
    const listed = () =>
      pane
        .getAllByRole("button")
        .map((b) => b.textContent)
        .filter((t) => rag.doc.papers.some((p) => p.title === t));
    expect(new Set(listed())).toEqual(new Set(own.map(rag.title)));
    expect(pulled().sort()).toEqual([...own].sort());

    await user.click(pane.getByRole("button", { name: "Show all 27 here" }));
    expect(new Set(listed()).size).toBe(27);
    // The map itself stays on its year.
    expect(pulled()).toHaveLength(own.length);
    await user.click(pane.getByRole("button", { name: "Show only 2025 here" }));
    expect(new Set(listed()).size).toBe(own.length);
  });

  it("gives an association's support overall and in the year, and opens those papers", async () => {
    const { user, search } = await open(`?year=2025&concept=${String(RAG)}`);
    const pane = await inspector();
    expect(await pane.findByText("3 papers overall · 1 in 2025")).toBeVisible();
    await user.click(pane.getByRole("button", { name: /^See 1 shared paper of/ }));
    expect(search()).toBe(
      `?concept=${String(RAG)}&year=2025&compare=${String(RAG)}.${String(POPQA)}`,
    );
    expect(await pane.findByRole("button", { name: rag.title(HIRAG_PAPER) })).toBeVisible();
    expect(pulled()).toEqual([HIRAG_PAPER]);
  });

  it("says which filter hides the selection and undoes only that one", async () => {
    const { user, search } = await open(`?concept=${String(POPQA)}&hide=task.dataset`);
    const pane = await inspector();
    expect(await pane.findByText("PopQA is hidden by the Datasets filter.")).toBeVisible();
    expect(pulled()).toEqual([]);
    expect(document.querySelector(".desk")).not.toHaveAttribute("data-busy");
    await user.click(pane.getByRole("button", { name: "Show datasets" }));
    expect(search()).toBe(`?concept=${String(POPQA)}&hide=task`);
    await waitFor(() => {
      expect(pulled()).toHaveLength(3);
    });
  });

  it("says that the year hides a paper, a concept and a group", async () => {
    const { router } = await open(`?paper=${HIRAG_PAPER}&year=2022`);
    const pane = await inspector();
    expect(
      await pane.findByText("This paper is from 2025, and the map shows 2022 only."),
    ).toBeVisible();
    await act(() => router.navigate(`/l/rag/map?concept=${String(POPQA)}&year=2022`));
    expect(await pane.findByText(/PopQA has no paper from 2022/)).toBeVisible();
    const away = rag.model.themes.find((t) =>
      rag.model.papersByTheme.get(t.id)?.every((p) => p.year !== 2022),
    );
    await act(() => router.navigate(`/l/rag/map?theme=${String(away?.rank)}&year=2022`));
    expect(await pane.findByText(/This group has no paper from 2022/)).toBeVisible();
  });

  it("tells every type off from a year without papers", async () => {
    const { user, search, router } = await open("?hide=method.technique.task.dataset");
    expect(screen.getByText("All concept types are hidden.")).toBeVisible();
    await user.click(press("Show all types"));
    expect(search()).toBe("");
    expect(screen.queryByText("All concept types are hidden.")).toBeNull();
    await act(() => router.navigate("/l/rag/map?year=1999"));
    expect(screen.getByText("None of these papers is from 1999.")).toBeVisible();
    expect(screen.getByText("0 papers from 1999 · 0 shared concepts")).toBeVisible();
    expect(screen.queryByText("All concept types are hidden.")).toBeNull();
  });

  it("offers no type the topic does not have", async () => {
    await open("", "transformers");
    const kinds = within(screen.getByRole("group", { name: "Concepts shown" }));
    expect(kinds.queryByRole("button", { name: "Datasets" })).toBeNull();
    expect(kinds.getAllByRole("button")).toHaveLength(load("transformers").map().kinds.length);
  });

  it("gives a group its short name, then its full one", async () => {
    const theme = rag.model.themeByRank.get(1);
    await open("?theme=1");
    const pane = await inspector();
    expect(await pane.findByRole("heading", { name: "GraphRAG" })).toBeVisible();
    expect(pane.getByText(`Full name: ${String(theme?.title)}`)).toBeVisible();
  });
});

describe("finding on the map", () => {
  it("changes nothing while typing, and opens what is chosen", async () => {
    const { user, search, router } = await open();
    const before = screen.getByText("40 papers · 10 shared concepts");
    await user.type(field(), "graphrag");
    expect(await option(/^GraphRAGTechnique · 2 papers/)).toBeVisible();
    expect(screen.getByRole("option", { name: /^GraphRAG12 papers/ })).toBeVisible();
    expect(search()).toBe("");
    expect(router.state.historyAction).toBe("POP");
    expect(before).toBeVisible();
    expect(field()).toHaveAttribute("aria-expanded", "true");

    await user.keyboard("{ArrowDown}{Enter}");
    expect(search()).toBe("?theme=1");
    expect(field()).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("option", { name: /^GraphRAG/ })).toBeNull();
    const pane = await inspector();
    await user.click(pane.getByRole("button", { name: "Close inspector" }));
    await waitFor(() => {
      expect(field()).toHaveFocus();
    });
    expect(search()).toBe("");
  });

  it("gives a concept of one paper a tag only while it is chosen", async () => {
    const { user, search } = await open();
    const tag = () => screen.queryByRole("button", { name: /^HIRAG\W*Method\W*1\W*paper/ });
    expect(tag()).toBeNull();
    await user.type(field(), "hirag");
    await user.click(await option(/^HIRAGMethod · 1 paper/));
    expect(search()).toBe(`?concept=${String(HIRAG)}`);
    expect(tag()).toBeVisible();
    expect(pulled()).toEqual([HIRAG_PAPER]);
    await user.click((await inspector()).getByRole("button", { name: "Close inspector" }));
    await waitFor(() => {
      expect(tag()).toBeNull();
    });
  });

  it("marks what a filter hides, and shows it when it is chosen", async () => {
    const { user, search } = await open("?hide=dataset&year=2022");
    await user.type(field(), "popqa");
    const found = await option(/^PopQA/);
    expect(found).toHaveTextContent("Hidden by the Datasets filter and the year 2022");
    await user.click(found);
    expect(search()).toBe(`?concept=${String(POPQA)}`);
  });

  it("says when nothing has the name, and closes on Escape without closing the Inspector", async () => {
    const { user, search } = await open(`?concept=${String(POPQA)}`);
    await user.type(field(), "zzzz");
    expect(await screen.findByText(/Nothing on this map has that name/)).toBeVisible();
    await user.keyboard("{Escape}");
    expect(screen.queryByText(/Nothing on this map has that name/)).toBeNull();
    expect(search()).toBe(`?concept=${String(POPQA)}`);
  });

  it("opens a paper without links, says so, and leads to its group", async () => {
    const { reach } = rag.map();
    const bare = reach.none.find((id) => rag.model.paperById.get(id)?.usable);
    const unread = reach.none.find((id) => rag.model.paperById.get(id)?.usable === false);
    const { user, router } = await open(`?paper=${String(bare)}`);
    const pane = await inspector();
    expect(await pane.findByText(/No concept link is shown for this paper/)).toBeVisible();
    expect(pane.getByRole("link", { name: "How coverage works" })).toHaveAttribute(
      "href",
      "/l/rag/coverage",
    );
    await user.click(pane.getByRole("button", { name: "View group" }));
    const rank = rag.model.paperById.get(bare ?? "")?.theme_rank;
    expect(router.state.location.search).toBe(`?theme=${String(rank)}`);
    await act(() => router.navigate(`/l/rag/map?paper=${String(unread)}`));
    expect(await pane.findByText(/No concepts could be read from this paper/)).toBeVisible();
  });

  it("says that the filters hide a paper's links, and brings them back", async () => {
    const { user } = await open(`?paper=${HIRAG_PAPER}&hide=method.technique.task.dataset`);
    const pane = await inspector();
    expect(await pane.findByText("Links are hidden by your filters.")).toBeVisible();
    await user.click(pane.getByRole("button", { name: "Show all types" }));
    expect(await pane.findByRole("region", { name: "On the map" })).toBeVisible();
  });
});

describe("the way back", () => {
  it("returns from a source to the concept, its button and its filter", async () => {
    const { user, search, router } = await open();
    await user.click(press(/^PopQA\W*Dataset\W*3\W*papers/));
    const pane = await inspector();
    const read = `Read it in its abstract: ${rag.title(HIRAG_PAPER)}`;
    await user.click(await pane.findByRole("button", { name: read }));
    expect(search()).toBe(`?paper=${HIRAG_PAPER}&span=1348-1509`);
    const { paper } = paperRecording(HIRAG_PAPER).body as PaperDetail;
    await waitFor(() => {
      expect(document.querySelector("mark")?.textContent).toBe(
        [...(paper.abstract ?? "")].slice(1348, 1509).join(""),
      );
    });
    await user.click(pane.getByRole("button", { name: "Back to PopQA" }));
    expect(search()).toBe(`?concept=${String(POPQA)}`);
    await waitFor(() => {
      expect(pane.getByRole("button", { name: read })).toHaveFocus();
    });
    expect(pane.queryByRole("button", { name: /^Back to/ })).toBeNull();
    // One entry was added for the whole walk, so the browser's Back closes the Inspector.
    await act(() => router.navigate(-1));
    expect(search()).toBe("");
  });

  it("keeps the relation that was picked, and does not go round in circles", async () => {
    const { user } = await open(`?concept=${String(RAG)}`);
    const pane = await inspector();
    const papers = within(await pane.findByRole("group", { name: "Papers listed below" }));
    await user.click(papers.getByRole("button", { name: /^Surveyed by/ }));
    expect(pane.queryByText(/^Used by · /)).toBeNull();
    const first = rag
      .map()
      .conceptById.get(RAG)
      ?.links.find((l) => l.relation === "SURVEYS");
    await user.click(pane.getByRole("button", { name: rag.title(first?.paperId ?? "") }));
    const label = "retrieval-augmented generation";
    await user.click(await pane.findByRole("button", { name: `Back to ${label}` }));
    expect(
      within(pane.getByRole("group", { name: "Papers listed below" })).getByRole("button", {
        name: /^Surveyed by/,
      }),
    ).toHaveAttribute("aria-pressed", "true");

    // Forward again, and on to the same concept: that is a return, not a longer way.
    await user.click(pane.getByRole("button", { name: rag.title(first?.paperId ?? "") }));
    await user.click(await pane.findByRole("button", { name: label }));
    expect(pane.queryByRole("button", { name: /^Back to/ })).toBeNull();
  });

  it("does not come back with the browser's Forward once the Inspector was closed", async () => {
    const { user, search, router } = await open();
    await user.click(press(/^PopQA\W*Dataset/));
    const pane = await inspector();
    await user.click(await pane.findByRole("button", { name: rag.title(HIRAG_PAPER) }));
    expect(pane.getByRole("button", { name: "Back to PopQA" })).toBeVisible();
    await act(() => router.navigate(-1));
    expect(search()).toBe("");
    await act(() => router.navigate(1));
    expect(search()).toBe(`?paper=${HIRAG_PAPER}`);
    const again = await inspector();
    expect(await again.findByRole("heading", { name: rag.title(HIRAG_PAPER) })).toBeVisible();
    expect(again.queryByRole("button", { name: /^Back to/ })).toBeNull();
  });

  it("is not made up for a link from outside, and ends when something else is picked", async () => {
    const { user } = await open(`?paper=${HIRAG_PAPER}`);
    const pane = await inspector();
    await user.click(await pane.findByRole("button", { name: "PopQA" }));
    expect(pane.getByRole("button", { name: /^Back to HIRAG/ })).toBeVisible();
    await user.click(press(/^question answering\W*Task/));
    expect(pane.queryByRole("button", { name: /^Back to/ })).toBeNull();
  });
});

describe("comparing two concepts", () => {
  const address = `?concept=${String(POPQA)}&compare=${String(POPQA)}.${String(HOTPOT)}`;
  const sets = async () =>
    within((await inspector()).getByRole("group", { name: "Papers to show" }))
      .getAllByRole("button")
      .map((b) => b.textContent);

  it("picks a second concept by name and splits the papers", async () => {
    const { user, search } = await open(`?concept=${String(POPQA)}`);
    const pane = await inspector();
    await user.click(await pane.findByRole("button", { name: "Compare with…" }));
    const box = pane.getByRole("combobox", { name: "Compare with which concept?" });
    expect(box).toHaveFocus();
    expect(pane.getAllByRole("option")).toHaveLength(rag.graph.concepts.length - 1);
    await user.type(box, "hotpot");
    await user.keyboard("{Enter}");
    expect(search()).toBe(address);
    const found = compareConcepts(rag.map(), [POPQA, HOTPOT]);
    expect(await sets()).toEqual([
      `Both ${String(found?.sets.both.length)}`,
      `Only PopQA ${String(found?.sets.onlyA.length)}`,
      `Only HotpotQA ${String(found?.sets.onlyB.length)}`,
    ]);
    // No association is recorded for the two, and the overlap is not called one.
    expect(pane.getByText(/records no “often appears with” for these two/)).toBeVisible();
    expect(pulled().sort()).toEqual([...(found?.sets.both ?? [])].sort());

    await user.click(pane.getByRole("button", { name: /^Only PopQA/ }));
    expect(pulled()).toEqual(found?.sets.onlyA);
    await user.click(pane.getByRole("button", { name: /^Only HotpotQA/ }));
    expect(pane.getByText("None.")).toBeVisible();
  });

  it("shows a sentence both links were read from once, with both roles", async () => {
    const { user } = await open(address);
    const pane = await inspector();
    const title = rag.title(HIRAG_PAPER);
    await user.click(await pane.findByRole("button", { name: `Show the sentences: ${title}` }));
    const quotes = document.querySelectorAll("blockquote");
    expect(quotes).toHaveLength(1);
    const { links } = landscapeRecording("evidence", "rag").body as GraphEvidence;
    const stored = links.find(
      (l) => l.source === `paper:${HIRAG_PAPER}` && l.target === `concept:${String(POPQA)}`,
    );
    expect(quotes[0]?.textContent).toBe(stored?.sentences[0]?.text);
    expect(pane.getByText("Evaluates on PopQA · Evaluates on HotpotQA")).toBeVisible();
  });

  it("keeps one side's sentence when the other has none", async () => {
    const recording = landscapeRecording("evidence", "rag");
    const { links } = recording.body as GraphEvidence;
    const cut = links.map((l) =>
      l.target === `concept:${String(HOTPOT)}` ? { ...l, sentences: [], read_as: [] } : l,
    );
    server.use(
      http.get("*/api/landscapes/rag/graph/evidence", () =>
        replay({ ...recording, body: { links: cut } }),
      ),
    );
    const { user } = await open(address);
    const pane = await inspector();
    await user.click(
      await pane.findByRole("button", { name: `Show the sentences: ${rag.title(HIRAG_PAPER)}` }),
    );
    expect(document.querySelectorAll("blockquote")).toHaveLength(1);
    expect(
      pane.getByText("Evaluates on HotpotQA: no sentence is stored for this link."),
    ).toBeVisible();
  });

  it("leads back from the abstract with the sentences still open, also after a reload", async () => {
    const { user, search, unmount } = await open(address);
    let pane = await inspector();
    const title = rag.title(HIRAG_PAPER);
    await user.click(await pane.findByRole("button", { name: `Show the sentences: ${title}` }));
    await user.click(pane.getByRole("button", { name: `Read it in its abstract: ${title}` }));
    const reading = search();
    expect(reading).toContain(`compare=${String(POPQA)}.${String(HOTPOT)}`);
    await user.click(await pane.findByRole("button", { name: "Back to comparison" }));
    expect(search()).toBe(address);
    expect(pane.getByRole("button", { name: `Hide the sentences: ${title}` })).toBeVisible();
    unmount();

    const again = await open(reading);
    pane = await inspector();
    await again.user.click(await pane.findByRole("button", { name: "Back to comparison" }));
    expect(again.search()).toBe(address);
  });

  it("changes the second concept, and ends", async () => {
    const { user, search } = await open(address);
    const pane = await inspector();
    await user.click(await pane.findByRole("button", { name: "Change HotpotQA" }));
    await user.type(pane.getByRole("combobox"), "bm25{Enter}");
    expect(search()).toBe(
      `?concept=${String(POPQA)}&compare=${String(POPQA)}.${String(rag.id("BM25"))}`,
    );
    await user.click(press("Stop comparing"));
    expect(search()).toBe(`?concept=${String(POPQA)}`);
  });

  it("gives the same sets in the list, and leaves the comparison out of other lenses", async () => {
    await open(`${address}&view=list`);
    const bar = within(await screen.findByRole("region", { name: "Comparison" }));
    const found = compareConcepts(rag.map(), [POPQA, HOTPOT]);
    for (const id of found?.sets.both ?? []) {
      expect(bar.getByRole("button", { name: rag.title(id) })).toBeVisible();
    }
    for (const link of within(screen.getByRole("navigation", { name: /lens/i })).getAllByRole(
      "link",
    )) {
      const on = link.getAttribute("aria-current") !== null;
      expect(link.getAttribute("href")?.includes("compare=")).toBe(on);
    }
  });

  it("explains a pair that is not on this map, and drops what is not a pair", async () => {
    const { user, search, router } = await open(
      `?concept=${String(POPQA)}&compare=${String(POPQA)}.999999`,
    );
    const pane = await inspector();
    expect(await pane.findByText(/concepts that are not both on this map/)).toBeVisible();
    await user.click(pane.getByRole("button", { name: "Leave it out" }));
    expect(search()).toBe(`?concept=${String(POPQA)}`);
    await act(() =>
      router.navigate(`/l/rag/map?concept=${String(POPQA)}&compare=${String(POPQA)}.x`),
    );
    expect(pane.getByRole("heading", { name: "PopQA" })).toBeVisible();
    expect(pane.queryByText(/not both on this map/)).toBeNull();
  });

  it("works as a sheet on a phone, without the page behind it", async () => {
    const width = window.innerWidth;
    window.innerWidth = 390;
    try {
      const { user } = await open(`?concept=${String(POPQA)}`);
      const sheet = within(await screen.findByRole("dialog", { name: "Inspector" }));
      await user.click(await sheet.findByRole("button", { name: "Compare with…" }));
      await user.type(sheet.getByRole("combobox"), "hotpotqa{Enter}");
      expect(await sheet.findByRole("heading", { name: "PopQA and HotpotQA" })).toBeVisible();
      await user.click(sheet.getByRole("button", { name: /^Only PopQA/ }));
      await user.click(sheet.getByRole("button", { name: "Open PopQA alone" }));
      expect(await sheet.findByRole("heading", { name: "PopQA" })).toBeVisible();
      // That is where the comparison began, so it is the end of the way back.
      expect(sheet.queryByRole("button", { name: /^Back to/ })).toBeNull();
    } finally {
      window.innerWidth = width;
    }
  });

  it("finds the three shared papers of a recorded association", async () => {
    const tr = load("transformers");
    const pair = [tr.id("self-attention"), tr.id("object detection")] as const;
    await open(`?concept=${String(pair[0])}&compare=${pair.join(".")}`, "transformers");
    const found = compareConcepts(tr.map(), pair);
    expect(found?.sets.both).toHaveLength(3);
    const pane = await inspector();
    expect(pane.getByText(/also records that these two often appear together/)).toBeVisible();
    for (const id of found?.sets.both ?? []) {
      expect(pane.getByRole("button", { name: tr.title(id) })).toBeVisible();
    }
    expect(pane.queryByText(/implement/i)).toBeNull();
  });
});

describe("when the sentences fail to load", () => {
  it("keeps the comparison, says so, and tries again", async () => {
    let calls = 0;
    server.use(
      http.get("*/api/landscapes/rag/graph/evidence", () => {
        calls += 1;
        return calls === 1 ? replay(recorded.landscapeNotFound) : undefined;
      }),
    );
    const { user } = await open(
      `?concept=${String(POPQA)}&compare=${String(POPQA)}.${String(HOTPOT)}`,
    );
    const pane = await inspector();
    const alert = await pane.findByRole("alert");
    expect(pane.getByRole("button", { name: rag.title(HIRAG_PAPER) })).toBeVisible();
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(
      await pane.findByRole("button", {
        name: `Show the sentences: ${rag.title(HIRAG_PAPER)}`,
      }),
    ).toBeVisible();
  });
});
