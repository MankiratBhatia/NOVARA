import { describe, expect, it } from "vitest";
import {
  DEFAULT_LENS,
  EMPTY_PARAMS,
  LENSES,
  buildSearch,
  isArxivId,
  isValidSlug,
  parseLens,
  parseParams,
  selectionOf,
  withSelection,
  workspaceHref,
  type WorkspaceParams,
} from "./workspaceUrl";

const FULL: WorkspaceParams = {
  version: 3,
  paper: "2602.18734",
  span: null,
  concept: null,
  theme: null,
  year: 2024,
  course: null,
  lesson: null,
  level: null,
  step: null,
  view: null,
  hide: [],
  compare: null,
  follow: null,
  cites: false,
};

describe("lens", () => {
  it("defaults to Learn and accepts every known lens", () => {
    expect(parseLens(undefined)).toBe("learn");
    expect(LENSES.slice(0, 3)).toEqual(["learn", "tour", "overview"]);
    for (const lens of LENSES) expect(parseLens(lens)).toBe(lens);
  });

  it("treats an unknown lens as not found, never as another lens", () => {
    for (const bad of ["", "Overview", "maps", "../status", "overview/x", "<b>"]) {
      expect(parseLens(bad)).toBeNull();
    }
  });
});

describe("parseParams", () => {
  it("reads every parameter", () => {
    expect(parseParams("?v=3&paper=2602.18734&year=2024")).toEqual(FULL);
  });

  it("reads the learning parameters and drops what does not validate", () => {
    expect(parseParams("course=papers&lesson=vectorsearch&level=technical&step=12")).toEqual({
      ...EMPTY_PARAMS,
      course: "papers",
      lesson: "vectorsearch",
      level: "technical",
      step: 12,
    });
    for (const bad of [
      "lesson=Vector&level=expert&step=0",
      "lesson=-x&level=BEGINNER&step=100&course=other",
      "lesson=a/b&level=&step=1.5",
      `lesson=${"a".repeat(65)}&step=-1`,
    ]) {
      expect(parseParams(bad)).toEqual(EMPTY_PARAMS);
    }
  });

  it("writes the learning parameters back in canonical order", () => {
    const params = { ...EMPTY_PARAMS, step: 3, level: "intermediate" as const, lesson: "what" };
    expect(buildSearch(params)).toBe("?lesson=what&level=intermediate&step=3");
    expect(parseParams(buildSearch(params))).toEqual(params);
  });

  it("reads the Map's view and drops anything else", () => {
    expect(parseParams("view=list")).toEqual({ ...EMPTY_PARAMS, view: "list" });
    expect(buildSearch({ ...EMPTY_PARAMS, view: "drawing", year: 2024 })).toBe(
      "?year=2024&view=drawing",
    );
    for (const bad of ["view=List", "view=", "view=<b>"]) {
      expect(parseParams(bad)).toEqual(EMPTY_PARAMS);
    }
  });

  it("reads the Map's hidden kinds from a fixed list, in one order", () => {
    expect(parseParams("hide=dataset.method").hide).toEqual(["method", "dataset"]);
    expect(buildSearch(parseParams("hide=dataset.method.dataset&view=list"))).toBe(
      "?view=list&hide=method.dataset",
    );
    // Every kind off is a state of its own; what is not a kind is dropped.
    expect(parseParams("hide=method.technique.task.dataset").hide).toHaveLength(4);
    for (const bad of ["hide=", "hide=Dataset", "hide=<b>", "hide=method,task", "hide=all"]) {
      expect(parseParams(bad)).toEqual(EMPTY_PARAMS);
    }
  });

  it("reads a comparison of two different concepts and drops anything else", () => {
    expect(parseParams("concept=12&compare=12.40").compare).toEqual([12, 40]);
    expect(buildSearch({ ...EMPTY_PARAMS, concept: 12, compare: [12, 40] })).toBe(
      "?concept=12&compare=12.40",
    );
    for (const bad of [
      "12",
      "12.12",
      "12.",
      ".40",
      "12.40.3",
      "0.4",
      "-1.4",
      "1,4",
      "a.b",
      "1e3.4",
    ])
      expect(parseParams(`compare=${bad}`)).toEqual(EMPTY_PARAMS);
  });

  it("carries a comparison in the Map's address only, and not without a selection", () => {
    const params = { ...EMPTY_PARAMS, concept: 12, compare: [12, 40] as const, year: 2025 };
    for (const lens of LENSES) {
      expect(workspaceHref("rag", lens, params).includes("compare")).toBe(lens === "map");
    }
    expect(withSelection(params, null)).toEqual({ ...EMPTY_PARAMS, year: 2025 });
    expect(withSelection(params, { kind: "paper", arxivId: "2507.05714" }).compare).toEqual([
      12, 40,
    ]);
  });

  it("reads what the Timeline follows, and carries it in the Timeline's address only", () => {
    for (const [text, follow] of [
      ["theme.2", { kind: "theme", rank: 2 }],
      ["concept.12", { kind: "concept", id: 12 }],
    ] as const) {
      const params = parseParams(`follow=${text}`);
      expect(params).toEqual({ ...EMPTY_PARAMS, follow });
      for (const lens of LENSES)
        expect(workspaceHref("rag", lens, params).endsWith(`?follow=${text}`)).toBe(
          lens === "timeline",
        );
      // It is a filter: opening or closing a paper keeps it.
      expect(withSelection(params, null).follow).toEqual(follow);
    }
    for (const bad of ["theme", "theme.0", "theme.2.3", "paper.2", ".2", "concept.x", "2"])
      expect(parseParams(`follow=${bad}`)).toEqual(EMPTY_PARAMS);
  });

  it("keeps who cites whom in the Timeline's address only", () => {
    const params = parseParams("cites=on");
    expect(params).toEqual({ ...EMPTY_PARAMS, cites: true });
    for (const lens of LENSES)
      expect(workspaceHref("rag", lens, params).includes("cites")).toBe(lens === "timeline");
    for (const bad of ["cites=", "cites=1", "cites=ON"])
      expect(parseParams(bad)).toEqual(EMPTY_PARAMS);
  });

  it("returns empty params for an empty query", () => {
    expect(parseParams("")).toEqual(EMPTY_PARAMS);
  });

  it("drops what does not validate and keeps the rest", () => {
    const parsed = parseParams(
      "v=0&paper=<script>alert(1)</script>&concept=-4&theme=1.5&year=24&unknown=1",
    );
    expect(parsed).toEqual(EMPTY_PARAMS);
    expect(parseParams("v=abc&theme=7&year=99999")).toEqual({ ...EMPTY_PARAMS, theme: 7 });
  });

  it("accepts both arXiv id shapes and nothing near them", () => {
    for (const ok of ["2602.18734", "1706.03762", "hep-th/9901001", "math.GT/0309136"]) {
      expect(isArxivId(ok)).toBe(true);
    }
    for (const bad of [
      "2602.1",
      "2602.187345",
      "abc",
      "2602.18734v2 ",
      " 2602.18734",
      "a".repeat(41),
    ]) {
      expect(isArxivId(bad)).toBe(false);
    }
  });

  it("keeps one selection: paper, then concept, then theme", () => {
    expect(parseParams("paper=2602.18734&concept=3&theme=2")).toEqual({
      ...EMPTY_PARAMS,
      paper: "2602.18734",
    });
    expect(parseParams("concept=3&theme=2&year=2020")).toEqual({
      ...EMPTY_PARAMS,
      concept: 3,
      year: 2020,
    });
    expect(parseParams("paper=bad&theme=2").theme).toBe(2);
    expect(buildSearch(parseParams("theme=2&paper=2602.18734"))).toBe("?paper=2602.18734");
  });

  it("takes the first of a repeated parameter", () => {
    expect(parseParams("theme=2&theme=3").theme).toBe(2);
  });
});

describe("round trip", () => {
  const versions = [null, 1, 12];
  const selections: Pick<WorkspaceParams, "paper" | "concept" | "theme">[] = [
    { paper: null, concept: null, theme: null },
    { paper: "2602.18734", concept: null, theme: null },
    { paper: "hep-th/9901001", concept: null, theme: null },
    { paper: null, concept: 9, theme: null },
    { paper: null, concept: null, theme: 4 },
  ];
  const years = [null, 2019];

  it("serialise then parse gives back every state", () => {
    let count = 0;
    for (const version of versions)
      for (const selection of selections)
        for (const year of years) {
          const state: WorkspaceParams = { ...EMPTY_PARAMS, version, ...selection, year };
          expect(parseParams(buildSearch(state))).toEqual(state);
          count++;
        }
    expect(count).toBe(30);
  });

  it("builds one canonical address per state, for every lens", () => {
    for (const lens of LENSES) {
      const href = workspaceHref("rag", lens, FULL);
      const url = new URL(href, "https://example.test");
      expect(url.pathname).toBe(lens === DEFAULT_LENS ? "/l/rag" : `/l/rag/${lens}`);
      expect(parseParams(url.search)).toEqual(FULL);
    }
    expect(workspaceHref("rag", "learn", EMPTY_PARAMS)).toBe("/l/rag");
    expect(workspaceHref("rag", "overview", EMPTY_PARAMS)).toBe("/l/rag/overview");
    expect(buildSearch(FULL)).toBe("?v=3&paper=2602.18734&year=2024");
  });

  it("encodes the slug in the path", () => {
    expect(workspaceHref("text-to-motion-diffusion-model", "map", EMPTY_PARAMS)).toBe(
      "/l/text-to-motion-diffusion-model/map",
    );
    expect(workspaceHref("a/b", "map", EMPTY_PARAMS)).toBe("/l/a%2Fb/map");
  });
});

describe("selection", () => {
  it("prefers paper, then concept, then theme", () => {
    const all = { ...FULL, concept: 12, theme: 2 };
    expect(selectionOf(all)).toEqual({ kind: "paper", arxivId: "2602.18734", span: null });
    expect(selectionOf({ ...all, paper: null })).toEqual({ kind: "concept", id: 12 });
    expect(selectionOf({ ...all, paper: null, concept: null })).toEqual({
      kind: "theme",
      rank: 2,
    });
    expect(selectionOf(EMPTY_PARAMS)).toBeNull();
  });

  it("sets exactly one selection and keeps the filters", () => {
    const next = withSelection(FULL, { kind: "theme", rank: 5 });
    expect(next).toEqual({ ...FULL, paper: null, concept: null, theme: 5 });
    expect(withSelection(FULL, null)).toEqual({ ...FULL, paper: null, concept: null, theme: null });
  });

  it("carries a quoted sentence with its paper, and drops it with the paper", () => {
    const span = { start: 0, end: 42 };
    const quoted = withSelection(FULL, { kind: "paper", arxivId: "2005.11401", span });
    expect(quoted).toMatchObject({ paper: "2005.11401", span });
    expect(buildSearch(quoted)).toBe("?v=3&paper=2005.11401&span=0-42&year=2024");
    expect(parseParams(buildSearch(quoted))).toEqual(quoted);
    expect(selectionOf(quoted)).toEqual({ kind: "paper", arxivId: "2005.11401", span });
    expect(withSelection(quoted, { kind: "theme", rank: 1 }).span).toBeNull();
    // Without a paper a span means nothing: it is neither kept nor written.
    expect(parseParams("span=0-42")).toEqual(EMPTY_PARAMS);
    expect(buildSearch({ ...EMPTY_PARAMS, span })).toBe("");
  });

  it("drops a span that is not a forward range of offsets", () => {
    for (const bad of ["42-0", "5-5", "-1-4", "01-4", "1-123456", "a-b", "1_4", "1-4-9", " 1-4"]) {
      expect(parseParams(`paper=2005.11401&span=${encodeURIComponent(bad)}`).span).toBeNull();
    }
  });
});

describe("slug", () => {
  it("accepts topic slugs and rejects anything else", () => {
    expect(isValidSlug("rag")).toBe(true);
    expect(isValidSlug("text-to-motion-diffusion-model")).toBe(true);
    for (const bad of [undefined, "", "-a", "a--b", "A", "a b", "a/b", "<x>", "a".repeat(1001)]) {
      expect(isValidSlug(bad)).toBe(false);
    }
  });
});
