import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { renderRoute } from "../../test/render";
// The route loads the page lazily; loading it here keeps a slow first load out of the waits.
import "./Landing";
import { TERMS } from "./papers";

// The page asks the API for nothing: an unanswered request would fail the test (test/setup.ts).
// jsdom has no canvas and does not scroll; the film itself is checked in e2e/landing.spec.ts.

describe("landing page", () => {
  it("is the front page, on its own, without the app bar", async () => {
    renderRoute("/");
    expect(await screen.findByRole("heading", { level: 1, name: "NOVARA" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "NOVARA home" })).not.toBeInTheDocument();
    expect(document.title).toBe("NOVARA");
  });

  it("links to the Atlas and to the stored Transformers landscape", async () => {
    renderRoute("/");
    expect(await screen.findByRole("link", { name: /Open the app/ })).toHaveAttribute(
      "href",
      "/atlas",
    );
    for (const name of [/Start reading/, /Open Transformers/]) {
      expect(screen.getByRole("link", { name })).toHaveAttribute("href", "/l/transformers");
    }
  });

  it("gives every word its meaning, and every paper its group, without the drawing", async () => {
    renderRoute("/");
    for (const { term, meaning } of TERMS) {
      expect(await screen.findByRole("button", { name: `${term}: ${meaning}` })).toBeVisible();
    }
    const groups = screen.getByRole("list", { name: "The papers, by group" });
    expect(within(groups).getAllByRole("listitem")).toHaveLength(8);
  });

  it("opens the app at the top of the page", async () => {
    const user = userEvent.setup();
    const scrollTo = vi.spyOn(window, "scrollTo");
    const { router } = renderRoute("/");
    await user.click(await screen.findByRole("link", { name: /Open the app/ }));
    expect(router.state.location.pathname).toBe("/atlas");
    expect(await screen.findByRole("searchbox", { name: "Research topic" })).toBeVisible();
    expect(scrollTo).toHaveBeenLastCalledWith(0, 0);
    scrollTo.mockRestore();
  });

  it("sends Atlas addresses from before it existed to the Atlas, with their parameters", async () => {
    const { router } = renderRoute("/?topic=origami%20folding");
    expect(await screen.findByRole("searchbox", { name: "Research topic" })).toHaveValue(
      "origami folding",
    );
    expect(router.state.location.pathname).toBe("/atlas");
  });
});
