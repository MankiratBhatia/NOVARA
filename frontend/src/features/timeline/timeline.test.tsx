import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import type { Graph, History, Landscape } from "../../api/types";
import { buildGraphModel } from "../../data/graphModel";
import { buildLandscapeModel } from "../../data/landscapeModel";
import { buildTimeline, ideasToFollow } from "../../data/timelineModel";
import { landscapeRecording, paperRecording, recorded } from "../../test/fixtures";
import { renderRoute } from "../../test/render";
import { replay, server, takeUnhandled } from "../../test/server";

const SLUGS = recorded.topics.body.map((t) => t.slug);
const docOf = (slug: string) => landscapeRecording("landscape", slug).body as Landscape;
const historyOf = (slug: string) => landscapeRecording("history", slug).body as History;
const rag = docOf("rag");
const ragHistory = historyOf("rag");
const model = buildLandscapeModel(rag);
const graph = buildGraphModel(landscapeRecording("graph", "rag").body as Graph, model);
const LOADED = /NOVARA has the reference lists of/;

/** The Timeline's own part of the page, once the claims and cited works are in. */
async function timeline(): Promise<HTMLElement> {
  await screen.findByText(LOADED);
  return await screen.findByRole("region", { name: "Timeline" });
}
const inspector = async () => await screen.findByRole("complementary", { name: "Inspector" });
const yearsShown = (canvas: HTMLElement) =>
  within(canvas)
    .getAllByRole("region")
    .map((r) => within(r).getByRole("heading", { level: 3 }).textContent);

describe("The whole map", () => {
  it.each(SLUGS)("%s: every paper once, in its year, in date order", async (slug) => {
    const doc = docOf(slug);
    renderRoute(`/l/${slug}/timeline`);
    const canvas = await timeline();
    for (const bucket of doc.timeline.filter((b) => b.count > 0)) {
      const year = within(canvas).getByRole("region", { name: String(bucket.year) });
      const papers = `${String(bucket.count)} ${bucket.count === 1 ? "paper" : "papers"}`;
      expect(
        within(year).getByRole("link", { name: `${papers} from ${String(bucket.year)}` }),
      ).toHaveAttribute("href", `/l/${slug}/papers?year=${String(bucket.year)}`);
      const expected = doc.papers
        .filter((p) => p.year === bucket.year)
        .sort(
          (a, b) =>
            (a.published_at ?? "").localeCompare(b.published_at ?? "") ||
            a.paper_id.localeCompare(b.paper_id),
        );
      const titles = [...year.querySelectorAll(".story-title")].map((t) => t.textContent);
      expect(titles).toEqual(expected.map((p) => p.title));
      for (const { label } of bucket.new_concepts)
        expect(within(year).getByRole("button", { name: label })).toBeInTheDocument();
    }
    expect(canvas).toHaveTextContent("not everything published");
    expect(canvas).toHaveTextContent("It may be much older than that.");
  });

  it.each(SLUGS)("%s: every cited work, apart from the map, with its least count", async (slug) => {
    const history = historyOf(slug);
    const listed = String(history.papers_with_references.length);
    renderRoute(`/l/${slug}/timeline`);
    const canvas = await timeline();
    expect(canvas).toHaveTextContent("It is not a ranking: some of these works are general tools");
    for (const work of history.cited_works) {
      const year = within(canvas).getByRole("region", { name: String(work.year) });
      const box = within(year).getByText("Cited by these papers, not on this map").parentElement;
      const item = [...(box?.querySelectorAll("li") ?? [])].find((li) =>
        li.textContent.includes(work.title),
      );
      expect(item).toHaveTextContent(
        `Cited by at least ${String(work.cited_by.length)} of ${listed}`,
      );
    }
  });

  it("gives a long run of empty years one line", async () => {
    renderRoute("/l/transformers/timeline");
    const canvas = await timeline();
    expect(within(canvas).getByText("1998–2008: none of these papers")).toBeVisible();
  });
});

describe("What a paper says is new", () => {
  it("is its own claim, under its title, with its sentence one step away", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/timeline");
    const canvas = await timeline();
    for (const { paper_id, problem, new: fresh } of ragHistory.claims) {
      const title = model.paperById.get(paper_id)?.title ?? "?";
      const item = [...canvas.querySelectorAll(".story-papers > li")].find(
        (li) => li.querySelector(".story-title")?.textContent === title,
      );
      if (fresh === null) {
        expect(item).toHaveTextContent("No statement of what is new could be matched");
        continue;
      }
      const name =
        fresh.field === "novelty_claim" ? "What it says is new" : "What it says it contributes";
      expect(item).toHaveTextContent(`${name}: ${fresh.text}`);
      for (const s of [...fresh.sentences, ...(problem?.sentences ?? [])])
        expect(item?.querySelector("details")?.textContent).toContain(s.text);
    }

    const claim = ragHistory.claims.find((c) => c.new !== null)!;
    const title = model.paperById.get(claim.paper_id)!.title;
    await user.click(
      within(canvas).getAllByRole("button", {
        name: `Read it in its abstract: ${title}`,
        hidden: true,
      })[0]!,
    );
    const sentence = (claim.problem ?? claim.new)!.sentences[0]!;
    expect(router.state.location.search).toBe(
      `?paper=${claim.paper_id}&span=${String(sentence.char_start)}-${String(sentence.char_end)}`,
    );
    const panel = await inspector();
    await waitFor(() => {
      expect(panel.querySelector("mark")).toHaveTextContent(sentence.text);
    });
    expect(panel).toHaveTextContent("The highlighted sentence is the one shown above.");
    expect(panel).toHaveTextContent(claim.new!.text);
  });

  it("does not present any other stretch of an abstract as the paper's claim", async () => {
    const claim = ragHistory.claims.find((c) => c.new !== null)!;
    renderRoute(`/l/rag/timeline?paper=${claim.paper_id}&span=3-9`);
    const panel = await inspector();
    expect(await within(panel).findByText(/so nothing is highlighted/)).toBeVisible();
    expect(panel.querySelector("mark")).toBeNull();
  });
});

describe("A cited work", () => {
  const work = ragHistory.cited_works[0]!;

  it("opens with the papers of this map that cite it", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/timeline");
    const canvas = await timeline();
    const year = within(canvas).getByRole("region", { name: String(work.year) });
    await user.click(within(year).getByRole("button", { name: work.title }));
    expect(router.state.location.search).toBe(`?paper=${work.arxiv_id ?? ""}`);
    const panel = await inspector();
    const cited = await within(panel).findByRole("region", { name: "Cited by" });
    expect(cited).toHaveTextContent("At least 31 of the 37 papers on this map");
    expect(within(cited).getAllByRole("listitem")).toHaveLength(work.cited_by.length);
    expect(panel).toHaveTextContent("stored, not on the map");
    const body = paperRecording(work.arxiv_id!).body as { paper: { abstract: string } };
    await waitFor(() => {
      expect(panel).toHaveTextContent(body.paper.abstract.replace(/\s+/g, " ").trim());
    });
  });

  it("without a stored abstract is named, and is not a button", async () => {
    const [slug, other] = SLUGS.flatMap((s) =>
      historyOf(s)
        .cited_works.filter((w) => w.arxiv_id === null)
        .map((w) => [s, w] as const),
    )[0]!;
    renderRoute(`/l/${slug}/timeline`);
    const canvas = await timeline();
    const year = within(canvas).getByRole("region", { name: String(other.year) });
    expect(within(year).getByText(other.title)).toBeVisible();
    expect(within(year).queryByRole("button", { name: other.title })).toBeNull();
  });
});

describe("Following one thing", () => {
  it("shows a group's papers alone, says how many, and lets go again", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/timeline");
    const canvas = await timeline();
    const theme = model.themeByRank.get(2)!;
    const papers = model.papersByTheme.get(theme.id)!;
    await user.selectOptions(
      within(canvas).getByRole("combobox", { name: "Follow one group or idea" }),
      "theme.2",
    );
    expect(router.state.location.search).toBe("?follow=theme.2");
    const titles = () => [...canvas.querySelectorAll(".story-title")].map((t) => t.textContent);
    expect(titles().sort()).toEqual(papers.map((p) => p.title).sort());
    expect(within(canvas).getByRole("status")).toHaveTextContent(
      `${String(papers.length)} of 40 papers`,
    );
    // The line still holds the whole map: what is not followed is faint, not gone.
    const sheets = [...canvas.querySelectorAll(".line-pile:not(.line-works) .line-sheet")];
    expect(sheets).toHaveLength(40);
    expect(sheets.filter((s) => !s.hasAttribute("data-faint"))).toHaveLength(papers.length);
    // The works, and their counts, are those of the papers followed.
    const t = buildTimeline(model, ragHistory, new Set(papers.map((p) => p.paper_id)));
    expect(canvas).toHaveTextContent(`reference lists of ${String(t.listed)} of these`);
    const works = t.stops.flatMap((s) => (s.kind === "year" ? s.works : []));
    expect(canvas.querySelectorAll(".story-works li")).toHaveLength(works.length);

    await user.click(within(canvas).getByRole("button", { name: /show every paper$/ }));
    expect(router.state.location.search).toBe("");
    expect(titles()).toHaveLength(40);
  });

  it("follows an idea from its own panel, and keeps it when the panel closes", async () => {
    const user = userEvent.setup();
    const idea = ideasToFollow(graph, null)[0]!;
    const ids = new Set(idea.papers.map((p) => p.paperId));
    const { router } = renderRoute(`/l/rag/timeline?concept=${String(idea.id)}`);
    const canvas = await timeline();
    const panel = await inspector();
    await user.click(within(panel).getByRole("button", { name: "Follow it through the years" }));
    expect(canvas.querySelectorAll(".story-title")).toHaveLength(ids.size);
    await user.click(within(panel).getByRole("button", { name: "Close inspector" }));
    expect(router.state.location.search).toBe(`?follow=concept.${String(idea.id)}`);
    expect(canvas.querySelectorAll(".story-title")).toHaveLength(ids.size);
  });

  it("says so when the address follows something that is not on this map", async () => {
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/timeline?follow=concept.999999");
    const canvas = await timeline();
    expect(canvas.querySelectorAll(".story-title")).toHaveLength(40);
    expect(within(canvas).getByText(/not on this map\.$/)).toBeVisible();
    await user.click(within(canvas).getByRole("button", { name: "Show every paper" }));
    expect(router.state.location.search).toBe("");
  });
});

describe("Years", () => {
  it("keeps the year in the address, and says when it has no paper", async () => {
    const view = renderRoute("/l/rag/timeline?year=2024");
    expect(yearsShown(await timeline())).toEqual(["2024"]);
    view.unmount();
    renderRoute("/l/rag/timeline?year=2021");
    expect(await screen.findByText("None of these papers is from 2021.")).toBeVisible();
  });

  it("goes from the line to a year's papers by keyboard", async () => {
    const user = userEvent.setup();
    renderRoute("/l/rag/timeline");
    const canvas = await timeline();
    within(canvas).getByRole("button", { name: "Go to 2025" }).focus();
    await user.keyboard("{Enter}");
    expect(within(canvas).getByRole("heading", { level: 3, name: "2025" })).toHaveFocus();
    // The sheets repeat the titles below, so they are not forty more stops on the way there.
    for (const sheet of canvas.querySelectorAll("button.line-sheet"))
      expect(sheet).toHaveAttribute("tabindex", "-1");
  });
});

describe("Without the history", () => {
  it("shows every paper all the same, and can ask again", async () => {
    const user = userEvent.setup();
    let fail = true;
    server.use(
      http.get("*/api/landscapes/rag/history", () =>
        fail
          ? HttpResponse.text("bad gateway", { status: 502 })
          : replay(landscapeRecording("history", "rag")),
      ),
    );
    renderRoute("/l/rag/timeline");
    const canvas = await screen.findByRole("region", { name: "Timeline" });
    expect(
      await within(canvas).findByText(/^The papers are all here/, {}, { timeout: 8000 }),
    ).toBeVisible();
    expect(canvas.querySelectorAll(".story-title")).toHaveLength(40);
    expect(canvas).not.toHaveTextContent("No statement of what is new");
    fail = false;
    await user.click(within(canvas).getByRole("button", { name: /try again|retry/i }));
    expect(await screen.findByText(LOADED)).toBeVisible();
    expect(takeUnhandled()).toEqual([]);
  }, 15_000);
});
