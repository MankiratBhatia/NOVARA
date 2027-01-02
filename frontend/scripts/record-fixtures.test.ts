// @vitest-environment node
import { describe, expect, it } from "vitest";
import {
  assertLoopback,
  fileName,
  journeyPaperIds,
  journeyRecordings,
  landscapeRecordings,
  citedPaperIds,
  coursePaperIds,
  paperIds,
  ON_REQUEST,
  RECORDINGS,
} from "./record-fixtures.ts";

const READ_ONLY =
  /^\/api\/(health|topics|landscapes\/[^/?]+(\/(graph(\/evidence)?|history|course))?|papers\/[^/?]+|journeys(\/[^/?]+(\/lessons\/[^/?]+)?)?)(\?|$)/;

describe("fixture recorder safety", () => {
  it("records from loopback addresses only", () => {
    expect(assertLoopback("http://127.0.0.1:8000").hostname).toBe("127.0.0.1");
    expect(assertLoopback("http://localhost:8000").hostname).toBe("localhost");
    expect(() => assertLoopback("https://api.example.org")).toThrow(/only a local API/);
    expect(() => assertLoopback("http://10.0.0.5:8000")).toThrow(/only a local API/);
  });

  it("only ever requests read endpoints", () => {
    for (const path of Object.values({ ...RECORDINGS, ...ON_REQUEST }))
      expect(path).toMatch(READ_ONLY);
    for (const path of Object.values(landscapeRecordings("rag"))) expect(path).toMatch(READ_ONLY);
    for (const path of Object.values(journeyRecordings("rag", { lessons: [{ id: "a-b" }] })))
      expect(path).toMatch(READ_ONLY);
  });
});

describe("beginner's courses", () => {
  it("names the contents and every lesson they list, and the papers a lesson quotes", () => {
    expect(journeyRecordings("rag", { lessons: [{ id: "one" }, { id: 7 }] })).toEqual({
      "journey-rag": "/api/journeys/rag",
      "journey-rag-one": "/api/journeys/rag/lessons/one",
    });
    expect(
      journeyPaperIds({ blocks: [{ paper_id: "2005.11401" }, {}, { paper_id: "2005.11401" }] }),
    ).toEqual(["2005.11401"]);
  });
});

describe("landscape reading set", () => {
  it("names the document, graph, link sentences and course of a landscape", () => {
    expect(landscapeRecordings("text-to-motion")).toEqual({
      "landscape-text-to-motion": "/api/landscapes/text-to-motion",
      "graph-text-to-motion": "/api/landscapes/text-to-motion/graph",
      "evidence-text-to-motion": "/api/landscapes/text-to-motion/graph/evidence",
      "history-text-to-motion": "/api/landscapes/text-to-motion/history",
      "course-text-to-motion": "/api/landscapes/text-to-motion/course",
    });
  });

  it("takes each paper id once, in document order, and ignores anything else", () => {
    const doc = {
      papers: [
        { paper_id: "2005.11401" },
        { paper_id: 7 },
        { paper_id: "2005.11401" },
        { paper_id: "1706.03762" },
      ],
    };
    expect(paperIds(doc)).toEqual(["2005.11401", "1706.03762"]);
    expect(paperIds({})).toEqual([]);
  });

  it("takes the cited works that have a stored paper", () => {
    const works = [{ arxiv_id: "2005.11401" }, { arxiv_id: null }, {}];
    expect(citedPaperIds({ cited_works: works })).toEqual(["2005.11401"]);
    expect(citedPaperIds({})).toEqual([]);
  });

  it("collects every paper a course quotes, each once", () => {
    const course = {
      lessons: [
        { levels: [{ evidence: [{ paper_id: "2005.11401" }] }, { evidence: [] }] },
        { levels: [{ evidence: [{ paper_id: "1706.03762" }, { paper_id: "2005.11401" }] }] },
      ],
      concepts: [{ evidence: [{ paper_id: "cs/0112017" }, { paper_id: 7 }] }],
    };
    expect(coursePaperIds(course)).toEqual(["2005.11401", "1706.03762", "cs/0112017"]);
    expect(coursePaperIds({})).toEqual([]);
  });

  it("makes an old-style arXiv id a safe file name", () => {
    expect(fileName("paper-cs/0112017")).toBe("paper-cs_0112017.json");
    expect(fileName("paper-2005.11401")).toBe("paper-2005.11401.json");
  });
});
