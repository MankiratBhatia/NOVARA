import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { courseQuery, graphEvidenceQuery, paperQuery } from "../../api/queries";
import type { LinkEvidence, PaperDetail } from "../../api/types";
import { Failure } from "../../components/ui/Failure";
import {
  byRelation,
  relationWords,
  type ConceptLink,
  type GraphModel,
} from "../../data/graphModel";
import { abstractSpan, conceptsReadFrom, linkEvidence } from "../../data/linkEvidence";
import { Eyebrow } from "../../design/primitives";
import { slicePoints } from "../../lib/points";
import { PickButton } from "../lenses/PickButton";
import { markQuotes, quotedInCourse } from "./quotes";
import { arxivUrl, type Selection, type Span } from "./workspaceUrl";

const AUTHORS_SHOWN = 3;
const NO_QUOTES: readonly string[] = [];
const NO_SENTENCES: LinkEvidence["sentences"] = [];
const MARK =
  "rounded-[2px] bg-nova-soft px-0.5 text-ink underline decoration-nova decoration-2 underline-offset-2";

function authors(list: readonly string[]): string {
  if (list.length === 0) return "Authors not stated";
  const shown = list.slice(0, AUTHORS_SHOWN).join(", ");
  const more = list.length - AUTHORS_SHOWN;
  return more > 0 ? `${shown} and ${String(more)} more` : shown;
}

/**
 * The Inspector's paper evidence (R5.2's part of R5.4's paper tabs): year and authors, the
 * abstract exactly as stored, and the concepts the map links it to. A sentence the address names
 * is marked in place only when the course quotes it or a link was read from it. Everything is
 * React text; the arXiv link is built from the validated id.
 */
export function PaperEvidence({
  slug,
  version = null,
  arxivId,
  span,
  problems = NO_QUOTES,
  graph,
  links: shownLinks,
  note,
  quotes = NO_SENTENCES,
  lead,
  more,
  select,
}: {
  slug: string;
  version?: number | null;
  arxivId: string;
  span: Span | null;
  /** Words of this paper listed under Open problems; marked when no sentence is asked for. */
  problems?: readonly string[];
  graph: GraphModel | undefined;
  /** The links to list, when a filter leaves some out; every one by default. */
  links?: readonly ConceptLink[];
  /** What to say about the source's own formatting, if anything. */
  note?: (text: string) => string | null;
  /** Other sentences of it that the screen shows, so the address may name one; null: loading. */
  quotes?: LinkEvidence["sentences"] | null;
  /** About the paper, before its abstract. */
  lead?: ReactNode;
  /** More about the paper, after its links. */
  more?: ReactNode;
  select: (selection: Selection) => void;
}) {
  const detail = useQuery(paperQuery(arxivId));
  const course = useQuery({ ...courseQuery(slug), enabled: span !== null });
  const concepts = shownLinks ?? graph?.conceptsByPaper.get(arxivId) ?? [];
  const links = useQuery({
    ...graphEvidenceQuery(slug, version),
    enabled: span !== null || concepts.length > 0,
  });
  const mark = useRef<HTMLElement>(null);
  const data: PaperDetail | undefined = detail.data;
  const abstract = data?.paper.abstract ?? "";
  const quoted =
    span !== null &&
    course.data !== undefined &&
    quotedInCourse(course.data, arxivId, span, abstract);
  const readFrom =
    span === null || links.data === undefined
      ? []
      : conceptsReadFrom(links.data, arxivId, span, abstract).flatMap(
          (id) => graph?.conceptById.get(id)?.label ?? [],
        );
  const shownQuote =
    span !== null &&
    quotes?.some(
      (s) =>
        s.source === "abstract" &&
        s.char_start === span.start &&
        s.char_end === span.end &&
        slicePoints(abstract, span.start, span.end) === s.text,
    ) === true;
  const confirmed = quoted || shownQuote || readFrom.length > 0;
  const parts = markQuotes(abstract, span === null ? problems : NO_QUOTES);
  const firstMark = parts.findIndex((p) => p.marked);
  const checked = quotes !== null && !course.isPending && !links.isPending && graph !== undefined;
  const checkFailed = course.data === undefined || links.data === undefined;

  useEffect(() => {
    // jsdom has no scrollIntoView; browsers bring the quoted sentence into view.
    mark.current?.scrollIntoView?.({ block: "nearest" });
  }, [confirmed, firstMark, arxivId, span?.start, span?.end]);

  if (data === undefined) {
    return detail.error !== null && !detail.isPending ? (
      <Failure error={detail.error} onRetry={() => void detail.refetch()} />
    ) : (
      <p role="status" className="text-sm text-muted">
        Loading the paper…
      </p>
    );
  }

  const url = arxivUrl(data.paper.id);
  return (
    <div className="grid gap-3 text-sm">
      <p className="text-muted">
        {data.paper.year ?? "Year not stated"} · {authors(data.paper.authors)}
      </p>
      {lead}
      <section aria-labelledby="paper-evidence" className="grid gap-2">
        <Eyebrow id="paper-evidence">Evidence: the abstract</Eyebrow>
        {span !== null && checked && !confirmed && (
          <p className="text-muted">
            {checkFailed
              ? "The sentence the address names could not be checked, so nothing is highlighted."
              : "The address names a sentence that neither the course nor the map uses, so nothing is highlighted."}
          </p>
        )}
        {firstMark >= 0 && (
          <p className="text-muted">
            The highlighted words are the ones listed under Open problems.
          </p>
        )}
        {quoted && (
          <p className="text-muted">The highlighted sentence is the one the course quotes.</p>
        )}
        {shownQuote && (
          <p className="text-muted">The highlighted sentence is the one shown above.</p>
        )}
        {readFrom.length > 0 && (
          <p className="[overflow-wrap:anywhere] text-muted">
            The highlighted sentence links this paper to: {readFrom.join(", ")}.
          </p>
        )}
        <p className="leading-relaxed [overflow-wrap:anywhere] text-ink">
          {span !== null && confirmed ? (
            <>
              {slicePoints(abstract, 0, span.start)}
              <mark ref={mark} className={MARK}>
                {slicePoints(abstract, span.start, span.end)}
              </mark>
              {slicePoints(abstract, span.end)}
            </>
          ) : (
            parts.map((part, i) =>
              part.marked ? (
                <mark key={i} ref={i === firstMark ? mark : undefined} className={MARK}>
                  {part.text}
                </mark>
              ) : (
                part.text
              ),
            )
          )}
        </p>
        {note?.(abstract) != null && <p className="text-[13px] text-muted">{note(abstract)}</p>}
      </section>
      {concepts.length > 0 && (
        <section aria-labelledby="paper-links" className="grid gap-2">
          <Eyebrow id="paper-links">On the map</Eyebrow>
          <dl className="grid gap-2">
            {byRelation(concepts).map(({ relation, links: group }) => (
              <div key={relation} className="grid gap-1">
                <dt className="text-muted">{relationWords(relation, "paper")}</dt>
                <dd className="m-0">
                  <ul className="grid gap-1">
                    {group.map(({ conceptId }) => {
                      const label = graph?.conceptById.get(conceptId)?.label ?? "";
                      const at =
                        links.data &&
                        abstractSpan(linkEvidence(links.data, arxivId, conceptId, relation));
                      return (
                        <li key={conceptId} className="flex flex-wrap items-baseline gap-x-3">
                          <PickButton
                            onClick={() => {
                              select({ kind: "concept", id: conceptId });
                            }}
                          >
                            {label}
                          </PickButton>
                          {at != null && (
                            <PickButton
                              className="text-[13px]"
                              label={`Show the sentence for ${label}`}
                              pressed={span?.start === at.start && span.end === at.end}
                              onClick={() => {
                                select({ kind: "paper", arxivId, span: at });
                              }}
                            >
                              Show the sentence
                            </PickButton>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </dd>
              </div>
            ))}
          </dl>
        </section>
      )}
      {more}
      {url !== null && (
        <p>
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-accent"
          >
            arXiv page (opens in a new tab)
            <ExternalLink size={12} aria-hidden="true" />
          </a>
        </p>
      )}
    </div>
  );
}
