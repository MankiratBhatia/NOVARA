import { describe, expect, it } from "vitest";
import type { Store } from "../../lib/storage";
import { doneCount, parseProgress, serialiseProgress } from "./progress";

describe("lesson progress record", () => {
  it("round-trips, sorted", () => {
    const done = new Set(["what", "before"]);
    expect(serialiseProgress(done)).toBe('{"done":["before","what"]}');
    expect(parseProgress(serialiseProgress(done))).toEqual(done);
  });

  it("treats anything malformed as nothing done, and keeps only lesson ids", () => {
    for (const raw of [null, "", "not json", "null", "42", '"done"', "{}", '{"done":"what"}']) {
      expect(parseProgress(raw)).toEqual(new Set());
    }
    expect(parseProgress('{"done":["what","<b>",7,null,"A","-x","ok-2"]}')).toEqual(
      new Set(["what", "ok-2"]),
    );
  });

  it("counts a topic's lessons in both of its courses", () => {
    const records: Record<string, string> = {
      "novara:learn:v1:rag": '{"done":["what"]}',
      "novara:journey:v1:rag": '{"done":["one","two"]}',
    };
    const store: Store = {
      read: (key) => records[key] ?? null,
      write: () => true,
      available: () => true,
    };
    expect(doneCount("rag", store)).toBe(3);
    expect(doneCount("transformers", store)).toBe(0);
  });

  it("bounds what it reads", () => {
    const many = Array.from({ length: 500 }, (_, i) => `l${String(i)}`);
    expect(parseProgress(JSON.stringify({ done: many })).size).toBe(200);
  });
});
