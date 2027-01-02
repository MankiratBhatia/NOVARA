import type { LinkEvidence } from "../../api/types";
import { quotedRange, type Range } from "../../data/linkEvidence";
import { slicePoints } from "../../lib/points";
import { PickButton } from "../lenses/PickButton";
import type { Selection } from "./workspaceUrl";

/** Letter case, hyphens and spacing are not a different name. */
const plain = (name: string) => name.toLowerCase().replace(/[-\s]+/g, " ");

/** The sentence cut at every edge of the ranges; the ranges may overlap. */
function pieces(length: number, ranges: readonly Range[]) {
  const edges = [...new Set([0, length, ...ranges.flatMap((r) => [r.from, r.to])])]
    .filter((e) => e >= 0 && e <= length)
    .sort((a, b) => a - b);
  return edges.slice(1).map((to, i) => {
    const from = edges[i] ?? 0;
    return { from, to, marked: ranges.some((r) => r.from <= from && r.to >= to) };
  });
}

/** One stored sentence, word for word, with the parts links were read from underlined. */
export function StoredSentence({
  sentence: s,
  ranges,
  paperId,
  title,
  note = null,
  select,
}: {
  sentence: LinkEvidence["sentences"][number];
  /** What to underline, in code points from the sentence's start. */
  ranges: readonly Range[];
  paperId: string;
  title: string;
  /** Said under the quotation, never in it. */
  note?: string | null;
  select: (selection: Selection) => void;
}) {
  return (
    <figure className="m-0 grid gap-1">
      <blockquote className="m-0 border-l-2 border-line pl-2.5 leading-relaxed [overflow-wrap:anywhere] text-ink">
        {pieces([...s.text].length, ranges).map(({ from, to, marked }) =>
          marked ? (
            <span key={from} className="underline decoration-nova decoration-2 underline-offset-2">
              {slicePoints(s.text, from, to)}
            </span>
          ) : (
            slicePoints(s.text, from, to)
          ),
        )}
      </blockquote>
      <figcaption className="grid gap-0.5 pl-3 text-[13px] text-muted">
        {s.source === "title" ? (
          "From the paper’s title"
        ) : (
          <span>
            <PickButton
              label={`Read it in its abstract: ${title}`}
              onClick={() => {
                select({
                  kind: "paper",
                  arxivId: paperId,
                  span: { start: s.char_start, end: s.char_end },
                });
              }}
            >
              Read it in its abstract
            </PickButton>
          </span>
        )}
        {note !== null && <span>{note}</span>}
      </figcaption>
    </figure>
  );
}

/** The words recorded from the paper, when they are not the concept's name. */
export function RecordedAs({ evidence, label }: { evidence: LinkEvidence; label: string }) {
  if (evidence.read_as.some((r) => plain(r) === plain(label))) return null;
  return (
    <p className="pl-3 text-[13px] [overflow-wrap:anywhere] text-muted">
      Recorded as {evidence.read_as.map((r) => `“${r}”`).join(", ")}
    </p>
  );
}

/**
 * The sentence behind one link, word for word, with the part the link was read from underlined.
 * When the words recorded from the paper differ from the concept's name (an abbreviation, a
 * synonym) they are given too. A link with no matched sentence says so.
 */
export function LinkSentences({
  evidence,
  label,
  paperId,
  title,
  note,
  select,
}: {
  evidence: LinkEvidence | undefined;
  /** The concept's name. */
  label: string;
  paperId: string;
  title: string;
  /** What to say about the source's own formatting, if anything. */
  note?: (text: string) => string | null;
  select: (selection: Selection) => void;
}) {
  if (evidence === undefined || evidence.sentences.length === 0) {
    return <p className="mt-1 text-[13px] text-muted">No sentence is stored for this link.</p>;
  }
  return (
    <div className="mt-1 mb-2 grid gap-1.5">
      {evidence.sentences.map((s) => (
        <StoredSentence
          key={`${s.source}-${String(s.char_start)}`}
          sentence={s}
          ranges={[quotedRange(s)]}
          paperId={paperId}
          title={title}
          note={note?.(s.text) ?? null}
          select={select}
        />
      ))}
      <RecordedAs evidence={evidence} label={label} />
    </div>
  );
}
