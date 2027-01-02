import { describe, expect, it } from "vitest";
import recordedMap from "../../../../fixtures/api/landscapes/landscape-transformers.json";
import { GROUPS, PAPER_GROUPS, PAPERS, SPAN } from "./papers";
import { PROBLEMS } from "./problems";

const map = recordedMap.body;
const ids = (list: readonly { id: string }[]) => list.map((p) => p.id).sort();

const recordings = import.meta.glob<{ body: unknown }>("../../../../fixtures/api/papers/*.json", {
  eager: true,
  import: "default",
});
const storedProblem = (id: string): string | null => {
  const body = recordings[`../../../../fixtures/api/papers/paper-${id}.json`]?.body as {
    insight: { problem: string | null } | null;
    insights: readonly { problem: string | null }[];
  };
  return (body.insight ?? body.insights[0])?.problem ?? null;
};

describe("the landing page's facts, against the recorded Transformers map", () => {
  it("shows the map's own papers: every one since 2019, with its title and date", () => {
    const since2019 = map.papers.filter((p) => p.year >= 2019);
    expect(ids(PAPERS)).toEqual(since2019.map((p) => p.paper_id).sort());
    for (const paper of PAPERS) {
      const stored = since2019.find((p) => p.paper_id === paper.id);
      expect(stored?.title).toBe(paper.title);
      expect(stored?.published_at.slice(0, 10)).toBe(paper.date);
    }
  });

  it("groups them as the map does, under a term stored for that theme", () => {
    const shown = new Set(PAPERS.map((p) => p.id));
    for (const [key, name] of Object.entries(GROUPS)) {
      const members = ids(PAPERS.filter((p) => p.group === Number(key)));
      const theme = map.themes.find((t) => t.paper_ids.includes(members[0] ?? ""));
      expect(theme?.paper_ids.filter((id) => shown.has(id)).sort()).toEqual(members);
      expect(theme?.concept_labels.map((l) => l.toLowerCase())).toContain(name.toLowerCase());
    }
  });

  it("lists every paper once, oldest first in each group, and reads the span from them", () => {
    expect(ids(PAPER_GROUPS.flatMap((g) => g.papers))).toEqual(ids(PAPERS));
    for (const { papers } of PAPER_GROUPS) {
      expect(papers.map((p) => p.date)).toEqual(papers.map((p) => p.date).sort());
    }
    expect(SPAN).toBe("2019–2026");
  });

  it("gives a paper's problem exactly as stored, and none where none is stored", () => {
    for (const { id } of PAPERS) expect(PROBLEMS[id] ?? null, id).toBe(storedProblem(id));
    expect(Object.keys(PROBLEMS).length).toBeGreaterThan(30);
  });
});
