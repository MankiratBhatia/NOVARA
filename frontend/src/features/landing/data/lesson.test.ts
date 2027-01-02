import { describe, expect, it } from "vitest";
import journey from "../../../../fixtures/api/journeys/journey-transformers.json";
import rag from "../../../../fixtures/api/journeys/journey-rag.json";
import lesson2 from "../../../../fixtures/api/journeys/journey-transformers-before-and-the-idea.json";
import lesson3 from "../../../../fixtures/api/journeys/journey-transformers-how-a-word-finds-words.json";
import lesson8 from "../../../../fixtures/api/journeys/journey-transformers-choices-and-costs.json";
import lesson9 from "../../../../fixtures/api/journeys/journey-transformers-reading-the-paper.json";
import paper from "../../../../fixtures/api/papers/paper-1706.03762.json";
import topics from "../../../../fixtures/api/topics.json";
import { LEVEL_TITLES } from "../../learn/journey/labels";
import {
  ATTENTION_PAPER,
  DISTANCE_QUOTE,
  HEADS_QUOTE,
  IDEAS,
  LESSONS,
  LESSON_COUNT,
  LEVELS,
  SHARES,
  TRANSFORMER_QUOTE,
} from "./lesson";
import { TOPICS } from "./topics";

const quotesOf = (lesson: { body: { blocks: readonly object[] } }) =>
  lesson.body.blocks.flatMap((b) =>
    "shown_quote" in b ? [(b as { shown_quote: string }).shown_quote] : [],
  );

describe("the landing page's lesson material, against the recorded Transformers course", () => {
  it("quotes the paper as the course does, word for word", () => {
    const { before, mark, after } = DISTANCE_QUOTE;
    expect(quotesOf(lesson3)).toContain(before + mark + after);
    expect(quotesOf(lesson9)).toContain(HEADS_QUOTE.before + HEADS_QUOTE.mark);
    expect(quotesOf(lesson2)).toContain(TRANSFORMER_QUOTE.map((p) => p.text).join(""));
    expect(JSON.stringify(lesson3.body)).toContain(DISTANCE_QUOTE.plain);
  });

  it("names the paper and its authors as they are stored", () => {
    const stored = paper.body.paper;
    expect(ATTENTION_PAPER.title).toBe(stored.title);
    expect(ATTENTION_PAPER.year).toBe(stored.year);
    expect(ATTENTION_PAPER.authors).toEqual(stored.authors);
  });

  it("shows the course's real lessons and levels", () => {
    expect(journey.body.lessons).toHaveLength(LESSON_COUNT);
    for (const lesson of LESSONS) {
      const stored = journey.body.lessons.find((l) => l.number === lesson.number);
      expect(stored).toMatchObject(lesson);
    }
    for (const level of [1, 2, 3] as const) expect(LEVEL_TITLES[level]).toContain(LEVELS[level]);
  });

  it("uses the lesson's own numbers and definitions", () => {
    const shares = lesson3.body.blocks.find((b) => b.id === "shares");
    expect(shares?.items?.map((i) => "shown_result" in i && i.shown_result)).toEqual(
      [SHARES.some, SHARES.least, SHARES.most].map(String),
    );
    const terms = [lesson2, lesson8, lesson9].flatMap((l) => l.body.terms);
    for (const { label, meaning } of Object.values(IDEAS)) {
      expect(terms.find((t) => t.label.toLowerCase() === label.toLowerCase())?.meaning).toBe(
        meaning,
      );
    }
  });

  it("states what is stored for the topics with lessons", () => {
    for (const topic of TOPICS.filter((t) => t.lessons > 0)) {
      const stored = topics.body.find((t) => t.slug === topic.slug);
      expect(stored?.paper_count).toBe(topic.papers);
      const course = topic.slug === "rag" ? rag : journey;
      expect(course.body.lessons).toHaveLength(topic.lessons);
    }
  });
});
