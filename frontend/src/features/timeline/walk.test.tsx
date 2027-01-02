import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { History, Landscape } from "../../api/types";
import { buildLandscapeModel } from "../../data/landscapeModel";
import { mapCitations } from "../../data/timelineModel";
import { buildWalk } from "../../data/timelineWalk";
import { landscapeRecording } from "../../test/fixtures";
import { renderRoute } from "../../test/render";

const HYPER = "hyperspectral-image-fusion";
const world = (slug: string) => {
  const model = buildLandscapeModel(landscapeRecording("landscape", slug).body as Landscape);
  const history = landscapeRecording("history", slug).body as History;
  return { model, history, walk: buildWalk(model, history) };
};
async function timeline(): Promise<HTMLElement> {
  await screen.findByText(/NOVARA has the reference lists of/);
  return await screen.findByRole("region", { name: "Timeline" });
}
const LIST = { name: "Where to start reading" };
const card = () => screen.queryByRole("region", { name: "Walk through the years" });
const ringed = () =>
  [...document.querySelectorAll<HTMLElement>("[data-tour]")].map((el) => el.dataset.spot);

describe("Where to start reading", () => {
  it.each(["rag", HYPER])("%s: lists every stop in order with its reason", async (slug) => {
    const { walk } = world(slug);
    const user = userEvent.setup();
    renderRoute(`/l/${slug}/timeline`);
    const canvas = await timeline();
    await user.click(within(canvas).getByRole("button", LIST));
    const items = [...canvas.querySelectorAll(".walk-list > li")];
    expect(items).toHaveLength(walk.length);
    for (const [i, stop] of walk.entries()) {
      expect(items[i]).toHaveTextContent(stop.title);
      expect(items[i]).toHaveTextContent(stop.why);
      // What has no stored page is named, and is not a button.
      expect(items[i]?.querySelector("button") === null).toBe(stop.arxivId === null);
    }
    expect(canvas).toHaveTextContent("It is a way in, not a list of the best papers.");
  });

  it("walks from stop to stop, each ringed on the line, and gives the focus back", async () => {
    const { walk } = world("rag");
    const user = userEvent.setup();
    renderRoute("/l/rag/timeline");
    const canvas = await timeline();
    await user.click(within(canvas).getByRole("button", LIST));
    await user.click(within(canvas).getByRole("button", { name: "Walk through them" }));
    for (const [i, stop] of walk.entries()) {
      const at = within(card()!);
      expect(at.getByText(`Stop ${String(i + 1)} of ${String(walk.length)}`)).toBeInTheDocument();
      expect(at.getByRole("heading", { name: stop.title })).toBeInTheDocument();
      if (stop.claim !== null) expect(card()).toHaveTextContent(stop.claim.text);
      expect(ringed()).toEqual([`line:${stop.id}`]);
      if (i < walk.length - 1) await user.click(at.getByRole("button", { name: "Next" }));
      else expect(at.queryByRole("button", { name: "Next" })).toBeNull();
    }
    await user.keyboard("{Escape}");
    expect(card()).toBeNull();
    expect(ringed()).toEqual([]);
    expect(within(canvas).getByRole("button", LIST)).toHaveFocus();
  });

  it("opens a stop beside the walk, and the open paper keeps up with it", async () => {
    const { walk } = world("rag");
    const forward = walk.findIndex((s) => s.onMap);
    const user = userEvent.setup();
    const { router } = renderRoute("/l/rag/timeline");
    const canvas = await timeline();
    await user.click(within(canvas).getByRole("button", LIST));
    await user.click(within(canvas).getByRole("button", { name: "Walk through them" }));
    for (let i = 0; i < forward; i++)
      await user.click(within(card()!).getByRole("button", { name: "Next" }));
    await user.click(within(card()!).getByRole("button", { name: "Open it" }));
    const open = () => new URLSearchParams(router.state.location.search).get("paper");
    await waitFor(() => {
      expect(open()).toBe(walk[forward]?.arxivId);
    });
    await user.click(within(card()!).getByRole("button", { name: "Back" }));
    await waitFor(() => {
      expect(open()).toBe(walk[forward - 1]?.arxivId ?? null);
    });
  });

  it("ends when something else is followed, and is not offered for one year", async () => {
    const user = userEvent.setup();
    renderRoute("/l/rag/timeline");
    const canvas = await timeline();
    await user.click(within(canvas).getByRole("button", LIST));
    await user.click(within(canvas).getByRole("button", { name: "Walk through them" }));
    const [, years] = within(canvas).getAllByRole("combobox");
    await user.selectOptions(years!, "2024");
    await waitFor(() => {
      expect(card()).toBeNull();
    });
    expect(within(canvas).queryByRole("button", LIST)).toBeNull();
  });
});

describe("Who cites whom", () => {
  const PILL = { name: "Who cites whom" };

  it.each(["rag", "text-to-motion-diffusion-model"])(
    "%s: is not offered with next to nothing to show, whatever the address says",
    async (slug) => {
      renderRoute(`/l/${slug}/timeline?cites=on`);
      const canvas = await timeline();
      expect(within(canvas).queryByRole("button", PILL)).toBeNull();
      expect(document.querySelector(".line-threads")).toBeNull();
    },
  );

  it("says every link in words under its paper, as the least there can be", async () => {
    const { model, history } = world(HYPER);
    const links = mapCitations(history);
    const user = userEvent.setup();
    const { router } = renderRoute(`/l/${HYPER}/timeline`);
    const canvas = await timeline();
    expect(canvas).not.toHaveTextContent("It is cited by:");
    await user.click(within(canvas).getByRole("button", PILL));
    expect(within(canvas).getByRole("button", PILL)).toHaveAttribute("aria-pressed", "true");
    expect(router.state.location.search).toBe("?cites=on");
    expect(document.querySelectorAll(".line-threads path")).toHaveLength(links.length);
    expect(canvas).toHaveTextContent("not that it came from it");
    for (const id of model.paperById.keys()) {
      const row = canvas.querySelector(`[data-spot="story:${id}"]`);
      const cites = links.filter((l) => l.citing === id).length;
      const citedBy = links.filter((l) => l.cited === id).length;
      const said = (n: number) => `${String(n)} ${n === 1 ? "paper" : "papers"} here`;
      if (cites > 0) expect(row).toHaveTextContent(`Cites ${said(cites)}`);
      if (citedBy > 0) expect(row).toHaveTextContent(`Cited by at least ${said(citedBy)}`);
      if (cites + citedBy === 0) expect(row).not.toHaveTextContent(/Cites \d|Cited by at least/);
    }
  });

  it("lists an open paper's links in its panel, and pulls its threads tight", async () => {
    const { model, history } = world(HYPER);
    const id = "2008.03426";
    const citing = mapCitations(history).filter((l) => l.cited === id);
    renderRoute(`/l/${HYPER}/timeline?cites=on&paper=${id}`);
    await timeline();
    const panel = await screen.findByRole("complementary", { name: "Inspector" });
    const links = await within(panel).findByRole("region", { name: "Citations on this map" });
    expect(links).toHaveTextContent(`Cited by at least ${String(citing.length)} here`);
    for (const l of citing)
      expect(links).toHaveTextContent(model.paperById.get(l.citing)?.title ?? "?");
    expect(document.querySelectorAll(".line-threads .line-cited")).toHaveLength(citing.length);
  });
});
