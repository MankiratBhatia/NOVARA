import type { LinkEvidence } from "../../api/types";
import { slicePoints } from "../../lib/points";
import { PickButton } from "../lenses/PickButton";
import type { Selection } from "./workspaceUrl";

/** Letter case, hyphens and spacing are not a different name. */
const plain = (name: string) => name.toLowerCase().replace(/[-\s]+/g, " ");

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
  select,
}: {
  evidence: LinkEvidence | undefined;
  /** The concept's name. */
  label: string;
  paperId: string;
  title: string;
  select: (selection: Selection) => void;
}) {
  if (evidence === undefined || evidence.sentences.length === 0) {
    return <p className="mt-1 text-[13px] text-muted">No sentence is stored for this link.</p>;
  }
  const same = evidence.read_as.some((r) => plain(r) === plain(label));
  return (
    <div className="mt-1 mb-2 grid gap-1.5">
      {evidence.sentences.map((s) => {
        const from = s.quote_start - s.char_start;
        const to = s.quote_end - s.char_start;
        return (
          <figure key={`${s.source}-${String(s.char_start)}`} className="m-0 grid gap-1">
            <blockquote className="m-0 border-l-2 border-line pl-2.5 leading-relaxed [overflow-wrap:anywhere] text-ink">
              {slicePoints(s.text, 0, from)}
              <span className="underline decoration-nova decoration-2 underline-offset-2">
                {slicePoints(s.text, from, to)}
              </span>
              {slicePoints(s.text, to)}
            </blockquote>
            <figcaption className="pl-3 text-[13px] text-muted">
              {s.source === "title" ? (
                "From the paper’s title"
              ) : (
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
              )}
            </figcaption>
          </figure>
        );
      })}
      {!same && (
        <p className="pl-3 text-[13px] [overflow-wrap:anywhere] text-muted">
          Recorded as {evidence.read_as.map((r) => `“${r}”`).join(", ")}
        </p>
      )}
    </div>
  );
}
