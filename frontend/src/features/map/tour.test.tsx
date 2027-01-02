import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Landscape } from "../../api/types";
import { buildGraphModel } from "../../data/graphModel";
import { buildLandscapeModel } from "../../data/landscapeModel";
import { mapModel } from "../../data/mapModel";
import { landscapeRecording, recorded } from "../../test/fixtures";
import { renderRoute } from "../../test/render";
import { tourSteps } from "./tourSteps";

const SLUGS = recorded.topics.body.map((t) => t.slug);
function load(slug: string, year: number | null = null, hidden: string[] = []) {
  const model = buildLandscapeModel(landscapeRecording("landscape", slug).body as Landscape);
  const map = mapModel(buildGraphModel(model.doc.graph, model), model, {
    hiddenKinds: new Set(hidden),
    year,
  });
  return { map, steps: tourSteps(map, model) };
}
const EVERY = ["method", "technique", "task", "dataset"];

describe("the tour's steps", () => {
  it.each(SLUGS)("%s: are about things on this map, with their real numbers", (slug) => {
    const { map, steps } = load(slug);
    expect(steps).toHaveLength(6);
    for (const { spot, narrowSpot } of steps) {
      for (const s of [spot, narrowSpot ?? spot]) {
        const [kind, id] = s.split(":");
        if (kind === "paper") expect(map.paperIds).toContain(id);
        if (kind === "concept") expect(map.shared.map((c) => String(c.id))).toContain(id);
      }
    }
    const example = map.conceptById.get(steps.find((s) => s.pull !== undefined)?.pull ?? -1);
    expect(steps[1]?.text).toContain(example?.label);
    expect(steps[1]?.text).toContain(`${String(example?.paperIds.length)} papers`);
  });

  it("leave out what a filter hides, and are none on an empty map", () => {
    expect(load("rag", null, EVERY).steps.map((s) => s.spot.split(":")[0])).toEqual([
      "hand",
      "find",
    ]);
    expect(load("rag", 1999).steps).toEqual([]);
  });
});

describe("taking the tour", () => {
  async function start(query = "") {
    const user = userEvent.setup();
    const { router } = renderRoute(`/l/rag/map${query}`);
    await user.click(await screen.findByRole("button", { name: "How to read this map" }));
    await user.click(screen.getByRole("button", { name: "Take the tour" }));
    const card = within(await screen.findByRole("region", { name: "Tour of this map" }));
    return { user, router, card, search: () => router.state.location.search };
  }
  const ringed = () => document.querySelectorAll("[data-tour]");

  it("points at each thing in turn, selects nothing, then opens the example", async () => {
    const { user, card, search } = await start();
    const { steps } = load("rag");
    expect(card.getByRole("heading")).toHaveFocus();
    for (const [i, step] of steps.entries()) {
      expect(card.getByText(`Step ${String(i + 1)} of ${String(steps.length)}`)).toBeVisible();
      expect(card.getByRole("heading", { name: step.title })).toBeVisible();
      expect(ringed()).toHaveLength(1);
      expect(ringed()[0]).toHaveAttribute("data-spot", step.spot);
      const pulled = document.querySelectorAll(".sheet[data-pulled]").length;
      expect(pulled > 0).toBe(step.pull !== undefined);
      expect(search()).toBe("");
      if (i < steps.length - 1) await user.click(card.getByRole("button", { name: "Next" }));
    }
    const open = steps.at(-1)?.open;
    await user.click(card.getByRole("button", { name: `Open ${String(open?.label)}` }));
    expect(search()).toBe(`?concept=${String(open?.id)}`);
    expect(screen.queryByRole("region", { name: "Tour of this map" })).toBeNull();
    expect(ringed()).toHaveLength(0);
    await user.click(await screen.findByRole("button", { name: "Close inspector" }));
    await waitFor(() => {
      expect(document.activeElement).toHaveAttribute("data-spot", `concept:${String(open?.id)}`);
    });
  });

  it("goes back a step, and ends on Escape where it began", async () => {
    const { user, card } = await start();
    await user.click(card.getByRole("button", { name: "Next" }));
    await user.click(card.getByRole("button", { name: "Back" }));
    expect(card.getByText(/^Step 1 of/)).toBeVisible();
    expect(card.getByRole("heading")).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(ringed()).toHaveLength(0);
    expect(screen.getByRole("button", { name: "How to read this map" })).toHaveFocus();
  });

  it("starts from the list on the drawing, and ends when something is picked", async () => {
    const { user, search } = await start("?view=list");
    expect(search()).toBe("?view=drawing");
    await user.click(await screen.findByRole("button", { name: /^question answering\W*Task/ }));
    expect(screen.queryByRole("region", { name: "Tour of this map" })).toBeNull();
    expect(ringed()).toHaveLength(0);
  });

  it("is not offered when the map has no papers", async () => {
    const user = userEvent.setup();
    renderRoute("/l/rag/map?year=1999");
    await user.click(await screen.findByRole("button", { name: "How to read this map" }));
    expect(screen.queryByRole("button", { name: "Take the tour" })).toBeNull();
  });
});
