/**
 * The landscape's overview (`overview_md`): paragraphs of plain text with `[arXiv:ID]` markers.
 * It is split into text and citations here; nothing in it is read as Markdown or HTML. A marker
 * whose id is not a valid arXiv id stays plain text.
 */
import { isArxivId } from "../features/workspace/workspaceUrl";

export type OverviewPart = { kind: "text"; text: string } | { kind: "cite"; arxivId: string };

const MARKER = /\[arXiv:([^\]\s]{1,40})\]/g;

export function parseOverview(text: string): OverviewPart[][] {
  return text
    .split(/\n\s*\n/)
    .map((paragraph) => paragraph.trim())
    .filter((paragraph) => paragraph !== "")
    .map((paragraph) => {
      const parts: OverviewPart[] = [];
      let at = 0;
      for (const match of paragraph.matchAll(MARKER)) {
        const id = match[1] ?? "";
        if (!isArxivId(id)) continue;
        if (match.index > at) parts.push({ kind: "text", text: paragraph.slice(at, match.index) });
        parts.push({ kind: "cite", arxivId: id });
        at = match.index + match[0].length;
      }
      if (at < paragraph.length) parts.push({ kind: "text", text: paragraph.slice(at) });
      return parts;
    });
}
