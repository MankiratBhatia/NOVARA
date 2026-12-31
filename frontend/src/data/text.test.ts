import { describe, expect, it } from "vitest";
import { csvHref, toCsv } from "./csv";
import { parseOverview } from "./overview";

describe("parseOverview", () => {
  it("splits paragraphs, text and citations, and loses nothing", () => {
    const text = "One [arXiv:2602.18734].\n\nTwo [arXiv:hep-th/9901001] and more.";
    expect(parseOverview(text)).toEqual([
      [
        { kind: "text", text: "One " },
        { kind: "cite", arxivId: "2602.18734" },
        { kind: "text", text: "." },
      ],
      [
        { kind: "text", text: "Two " },
        { kind: "cite", arxivId: "hep-th/9901001" },
        { kind: "text", text: " and more." },
      ],
    ]);
  });

  it("leaves markup and invalid markers as plain text", () => {
    const text = "<b>x</b> [arXiv:javascript:alert(1)] **bold** [link](http://x)";
    expect(parseOverview(text)).toEqual([[{ kind: "text", text }]]);
    expect(parseOverview(" \n\n ")).toEqual([]);
  });
});

describe("toCsv", () => {
  it("quotes text, doubles quotes and keeps numbers", () => {
    expect(
      toCsv([
        ["a", 'say "hi", ok', 3],
        [null, "line\nbreak", 0],
      ]),
    ).toBe('"a","say ""hi"", ok",3\r\n"","line\nbreak",0');
  });

  it("stops a spreadsheet from running a title as a formula", () => {
    for (const bad of ["=1+1", "+1", "-1", "@SUM(A1)", " =1", "\t=1"]) {
      expect(toCsv([[bad]])).toBe(`"'${bad}"`);
    }
  });

  it("makes a UTF-8 download address", () => {
    const href = csvHref('"é#"');
    expect(href.startsWith("data:text/csv;charset=utf-8,")).toBe(true);
    expect(decodeURIComponent(href.split(",")[1] ?? "")).toBe('\uFEFF"é#"');
  });
});
