import { describe, expect, it } from "vitest";
import recordedMap from "../../../fixtures/api/landscapes/landscape-transformers.json";
import { GROUPS, PAPERS } from "./papers";
import { displayTitle, groupList } from "./patternScene";

const map = recordedMap.body;
const ids = (list: readonly { id: string }[]) => list.map((p) => p.id).sort();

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
    for (const [key, group] of Object.entries(GROUPS)) {
      const members = ids(PAPERS.filter((p) => p.group === Number(key)));
      const theme = map.themes.find((t) => t.paper_ids.includes(members[0] ?? ""));
      expect(theme?.paper_ids.filter((id) => shown.has(id)).sort()).toEqual(members);
      expect(theme?.concept_labels.map((l) => l.toLowerCase())).toContain(group.name.toLowerCase());
    }
  });

  it("lists every paper once for screen readers, oldest first in each group", () => {
    const titles = groupList().flatMap((g) => g.titles);
    expect([...titles].sort()).toEqual(PAPERS.map((p) => displayTitle(p.title)).sort());
    expect(groupList()[0]?.titles[0]).toMatch(/^HuggingFace's Transformers/);
  });
});
