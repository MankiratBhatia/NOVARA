import { describe, expect, it } from "vitest";
import type { Graph, GraphEvidence, PaperDetail } from "../api/types";
import { slicePoints } from "../lib/points";
import { landscapeRecording, paperRecording, recorded } from "../test/fixtures";
import { abstractSpan, conceptsReadFrom, linkEvidence } from "./linkEvidence";

const SLUGS = recorded.topics.body.map((t) => t.slug);
const evidenceOf = (slug: string) => landscapeRecording("evidence", slug).body as GraphEvidence;
const paperOf = (source: string) =>
  (paperRecording(source.replace("paper:", "")).body as PaperDetail).paper;

describe.each(SLUGS)("%s: the sentence behind every link", (slug) => {
  const { links } = evidenceOf(slug);

  it("covers every stored link of the graph, once, and only those", () => {
    const key = (l: { source: string; target: string; relation: string }) =>
      `${l.source} ${l.relation} ${l.target}`;
    const graph = landscapeRecording("graph", slug).body as Graph;
    const stored = graph.edges.filter((e) => e.derived !== true);
    expect(links.map(key)).toEqual(stored.map(key));
    expect(new Set(links.map(key)).size).toBe(links.length);
  });

  it("quotes the paper word for word, and holds the words the link was read from", () => {
    for (const link of links) {
      expect(link.sentences.length, `${link.source} → ${link.target}`).toBeGreaterThan(0);
      const paper = paperOf(link.source);
      for (const s of link.sentences) {
        expect(slicePoints(paper[s.source], s.char_start, s.char_end)).toBe(s.text);
        expect(s.quote_start).toBeGreaterThanOrEqual(s.char_start);
        expect(s.quote_end).toBeLessThanOrEqual(s.char_end);
        expect(s.quote_end).toBeGreaterThan(s.quote_start);
      }
    }
  });
});

describe("looking a sentence up", () => {
  const evidence = evidenceOf("rag");
  const link = evidence.links.find((l) => l.sentences[0]?.source === "abstract");
  if (link === undefined) throw new Error("no link with an abstract sentence");
  const paperId = link.source.replace("paper:", "");
  const conceptId = Number(link.target.replace("concept:", ""));
  const { abstract } = paperOf(link.source);

  it("finds a link by its ends and relation only", () => {
    expect(linkEvidence(evidence, paperId, conceptId, link.relation)).toBe(link);
    expect(linkEvidence(evidence, paperId, conceptId, "CONTRASTS_WITH")).toBeUndefined();
    expect(linkEvidence(evidence, "0000.00000", conceptId, link.relation)).toBeUndefined();
  });

  it("confirms a place only when it is exactly a link's sentence in this abstract", () => {
    const at = abstractSpan(link);
    if (at === null) throw new Error("no place");
    expect(conceptsReadFrom(evidence, paperId, at, abstract)).toContain(conceptId);
    expect(conceptsReadFrom(evidence, paperId, { ...at, end: at.end - 1 }, abstract)).toEqual([]);
    expect(conceptsReadFrom(evidence, paperId, at, `x${abstract}`)).toEqual([]);
    expect(abstractSpan(undefined)).toBeNull();
  });
});
