import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { OwnKeyAccepted, OwnKeyBuild } from "../../api/types";
import { pageMarkup } from "../../test/dom";
import { ownKeyRecording, recorded } from "../../test/fixtures";
import { renderRoute } from "../../test/render";
import { recordedHandler, sequenceHandler, server, type Seen } from "../../test/server";
import { rememberBuild } from "../build/buildSessions";
import { readLastBuild } from "./lastBuild";
import { dollars, parseMaximum } from "./money";

const KEY = "sk-ant-example-not-a-real-key";
const statusOf = (name: string) => ownKeyRecording(name).body as OwnKeyBuild;

function secure(value: boolean) {
  Object.defineProperty(window, "isSecureContext", { value, configurable: true });
}

beforeEach(() => {
  secure(true);
});
afterEach(() => {
  vi.useRealTimers();
});

async function tick(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

function offer() {
  server.use(recordedHandler(ownKeyRecording("options")));
}

/** Opens the form and fills it like the recorded request. */
async function fill(path = "/make?topic=hyperspectral%20image%20fusion") {
  offer();
  const view = renderRoute(path);
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Your Anthropic API key"), ` ${KEY} `);
  await user.click(screen.getByRole("checkbox", { name: /will be public/ }));
  return { user, ...view };
}

function follow(name: string, ...rest: string[]) {
  const { build_id: id } = statusOf(name);
  const sequence = sequenceHandler(
    `/api/course-builds/${id}`,
    [name, ...rest].map(ownKeyRecording),
  );
  server.use(sequence.handler);
  return { id, sequence, open: (query = "") => renderRoute(`/make/${id}${query}`) };
}

describe("the order form", () => {
  it("recommends the stronger model, with its cost, and says the result is public", async () => {
    offer();
    renderRoute("/make");
    expect(
      await screen.findByRole("radio", { name: /Sonnet.*about \$2\.00 to \$3\.00/ }),
    ).toBeChecked();
    expect(screen.getByRole("radio", { name: /Haiku/ })).not.toBeChecked();
    expect(screen.getByLabelText(/most you want to spend/)).toHaveValue("4.00");
    expect(screen.getByRole("checkbox", { name: /will be public/ })).not.toBeChecked();
    expect(screen.getByLabelText("Your Anthropic API key")).toHaveAttribute("type", "password");
    await userEvent.click(screen.getByRole("radio", { name: /Haiku/ }));
    expect(screen.getByLabelText(/most you want to spend/)).toHaveValue("0.75");
  });

  it("sends the order once, opens the build, and leaves the key nowhere", async () => {
    const seen: Seen[] = [];
    const accepted = ownKeyRecording("accepted");
    server.use(recordedHandler(accepted, { seen }));
    const { build_id: id, cancel_token: token } = accepted.body as OwnKeyAccepted;
    follow("checking-key");
    const { user, router, client } = await fill();
    await user.click(screen.getByRole("button", { name: "Make this course" }));
    expect(await screen.findByText(/Checking your key/)).toBeVisible();
    expect(router.state.location.pathname).toBe(`/make/${id}`);
    expect(seen).toHaveLength(1);

    const kept = [
      JSON.stringify(
        client
          .getQueryCache()
          .getAll()
          .map((q) => [q.queryKey, q.state]),
      ),
      JSON.stringify(
        client
          .getMutationCache()
          .getAll()
          .map((m) => m.state),
      ),
      JSON.stringify({ ...window.localStorage }) + JSON.stringify({ ...window.sessionStorage }),
      JSON.stringify(router.state.location),
      pageMarkup(),
    ].join();
    expect(kept).not.toContain(KEY);
    expect(kept).not.toContain(token);
    expect(readLastBuild()).toEqual({ id, topic: "hyperspectral image fusion" });
  });

  it("asks for what is missing before it sends anything", async () => {
    offer();
    renderRoute("/make");
    const user = userEvent.setup();
    const send = await screen.findByRole("button", { name: "Make this course" });
    await user.click(send);
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a topic first.");
    await user.type(screen.getByLabelText("Topic"), "model merging");
    const maximum = screen.getByLabelText(/most you want to spend/);
    await user.clear(maximum);
    await user.type(maximum, "0.10");
    await user.click(send);
    expect(screen.getByRole("alert")).toHaveTextContent("from $1.50 to $10.00");
    await user.clear(maximum);
    await user.type(maximum, "4");
    await user.click(send);
    expect(screen.getByRole("alert")).toHaveTextContent("Enter your Anthropic API key.");
    await user.type(screen.getByLabelText("Your Anthropic API key"), KEY);
    await user.click(send);
    expect(screen.getByRole("alert")).toHaveTextContent("may be public");
  });

  it.each(["refused-exists", "refused-key", "refused-insecure"])(
    "shows the server's own sentence for %s, and keeps the form",
    async (name) => {
      const refusal = ownKeyRecording(name);
      server.use(recordedHandler(refusal, { matchBody: false }));
      const { user } = await fill();
      await user.click(screen.getByRole("button", { name: "Make this course" }));
      const { detail } = refusal.body as { detail: string };
      expect(await screen.findByRole("alert")).toHaveTextContent(detail);
      expect(screen.getByRole("button", { name: "Make this course" })).toBeEnabled();
    },
  );

  it("takes no key where the site does not offer it, or the page is not secure", async () => {
    const off = renderRoute("/make");
    expect(await screen.findByRole("status", { name: "Not available" })).toBeVisible();
    expect(screen.queryByLabelText("Your Anthropic API key")).not.toBeInTheDocument();
    off.unmount();

    secure(false);
    offer();
    renderRoute("/make");
    expect(await screen.findByRole("status", { name: "Connection not secure" })).toBeVisible();
    expect(screen.queryByLabelText("Your Anthropic API key")).not.toBeInTheDocument();
  });
});

describe("the build page", () => {
  it("shows the place in the queue", async () => {
    follow("waiting").open();
    expect(await screen.findByText("Waiting: 1 course comes before yours.")).toBeVisible();
    expect(screen.getByText(/You can close this page/)).toBeVisible();
  });

  it("follows a build to its published course, then stops asking", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { sequence, open } = follow("running-lessons", "complete");
    server.use(recordedHandler(recorded.journeys));
    open();
    const lessons = await screen.findByRole("region", { name: "Lessons" });
    expect(
      within(lessons)
        .getAllByRole("listitem")
        .map((l) => l.textContent),
    ).toEqual([
      "1Rehearsal lesson on the starting pointReady to read",
      "2Rehearsal lesson on the joining stepBeing written",
      "3Rehearsal lesson on the checking stepWritten; it opens when the lesson before it is ready",
      "4Rehearsal lesson on the reading planWritten; it opens when the lesson before it is ready",
    ]);
    expect(screen.getByText(/Spent so far: \$0\.32 of your \$4\.00 maximum/)).toBeVisible();
    await tick(3100);
    expect(await screen.findByRole("link", { name: "Open the course" })).toHaveAttribute(
      "href",
      "/l/hyperspectral-image-fusion",
    );
    expect(screen.getByText(/4 of 4 lessons passed our checks/)).toBeVisible();
    await tick(20_000);
    expect(sequence.count()).toBe(2);
  });

  it("opens a ready lesson before the course is published", async () => {
    const { open } = follow("running-lessons");
    server.use(recordedHandler(ownKeyRecording("draft-lesson")));
    open();
    await userEvent.click(
      await screen.findByRole("link", { name: "Rehearsal lesson on the starting point" }),
    );
    expect(await screen.findByRole("heading", { name: "New words in this lesson" })).toBeVisible();
    expect(screen.getByRole("note")).toHaveTextContent(/An early look.*not checked by a person/);
  });

  it("says why a build failed, and offers to write the lessons again", async () => {
    follow("failed-weak").open();
    const alert = await screen.findByRole("alert", { name: "The lessons were not good enough" });
    expect(within(alert).getByRole("link", { name: "Write it again" })).toHaveAttribute(
      "href",
      "/make?topic=hyperspectral%20image%20fusion&again=1",
    );
  });

  it("offers a plain new start after a refused key", async () => {
    follow("failed-key").open();
    const { error } = statusOf("failed-key");
    const alert = await screen.findByRole("alert", { name: error?.title ?? "" });
    expect(alert).toHaveTextContent(error?.detail ?? "");
    expect(within(alert).getByRole("link", { name: "Start again" })).not.toHaveAttribute(
      "href",
      expect.stringContaining("again=1"),
    );
  });

  it("stops the build with this tab's token, and says so", async () => {
    const accepted = ownKeyRecording("accepted-second").body as OwnKeyAccepted;
    rememberBuild(accepted.build_id, { cancelToken: accepted.cancel_token, joined: false });
    const seen: Seen[] = [];
    server.use(recordedHandler(ownKeyRecording("cancel-accepted"), { seen }));
    follow("waiting", "cancelled").open();
    await userEvent.click(await screen.findByRole("button", { name: "Stop this build" }));
    expect(await screen.findByText("You stopped this build.")).toBeVisible();
    expect(seen.map((s) => s.cancelToken)).toEqual([accepted.cancel_token]);
  });

  it("cannot stop a build from another tab", async () => {
    follow("waiting").open();
    expect(await screen.findByText(/Only the tab that started this build/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Stop this build" })).not.toBeInTheDocument();
  });

  it("explains a build the server no longer knows", async () => {
    const missing = ownKeyRecording("not-found");
    server.use(recordedHandler(missing));
    renderRoute(missing.request.path.replace("/api/course-builds", "/make"));
    expect(
      await screen.findByRole("heading", { name: "No build is running at this address" }),
    ).toBeVisible();
    expect(screen.getByText(/the server has restarted/)).toBeVisible();
  });
});

describe("the ways in", () => {
  it("the Atlas offers it only where the site does", async () => {
    const off = renderRoute("/atlas?topic=model+merging");
    await screen.findByRole("heading", { level: 1 });
    await waitFor(() => {
      expect(off.client.isFetching()).toBe(0);
    });
    expect(screen.queryByRole("link", { name: /your own API key/ })).not.toBeInTheDocument();
    off.unmount();

    offer();
    renderRoute("/atlas?topic=model+merging");
    expect(await screen.findByRole("link", { name: /your own API key/ })).toHaveAttribute(
      "href",
      "/make?topic=model%20merging",
    );
  });
});

describe("money", () => {
  it("reads and writes dollars", () => {
    expect([0, 0.004, 0.5, 4].map(dollars)).toEqual(["$0.00", "less than $0.01", "$0.50", "$4.00"]);
    expect(parseMaximum(" 2.5 ", 1.5, 10)).toBe(2.5);
    for (const bad of ["", "abc", "1.499", "-3", "11", "1e1", "1.4"]) {
      expect(parseMaximum(bad, 1.5, 10), bad).toBeNull();
    }
  });
});
