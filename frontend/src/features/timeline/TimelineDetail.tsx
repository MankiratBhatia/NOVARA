import { useQuery } from "@tanstack/react-query";
import { historyQuery } from "../../api/queries";
import type { GraphModel } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import {
  claimsByPaper,
  mapCitations,
  sameFollow,
  showsCitations,
  type Follow,
} from "../../data/timelineModel";
import { Button, Eyebrow } from "../../design/primitives";
import { PaperList } from "../lenses/PaperList";
import { sourceNote } from "../map/sourceNote";
import { PaperEvidence } from "../workspace/PaperEvidence";
import type { Selection } from "../workspace/workspaceUrl";
import { ClaimSentences } from "./ClaimText";
import { CLAIM_NAMES } from "./names";

/** What the Timeline gives the Inspector: what it follows, and how to change that. */
export interface TimelineView {
  follow: Follow | null;
  setFollow: (follow: Follow | null) => void;
}

/** Above a group's or an idea's detail: its papers alone, across the years. */
export function FollowButton({ view, what }: { view: TimelineView; what: Follow }) {
  const on = sameFollow(view.follow, what);
  return (
    <div>
      <Button
        size="sm"
        onClick={() => {
          view.setFollow(on ? null : what);
        }}
      >
        {on ? "Show every paper again" : "Follow it through the years"}
      </Button>
    </div>
  );
}

/**
 * The Timeline's paper: what it says it takes on and adds, each with the sentence it was read
 * from, before the abstract. A cited work has the papers of this map that cite it instead.
 */
export function TimelinePaperDetail({
  selection,
  slug,
  version,
  model,
  graph,
  select,
}: {
  selection: Extract<Selection, { kind: "paper" }>;
  slug: string;
  version: number | null;
  model: LandscapeModel | undefined;
  graph: GraphModel | undefined;
  select: (selection: Selection) => void;
}) {
  const history = useQuery(historyQuery(slug, version));
  const { arxivId } = selection;
  const said = claimsByPaper(history.data).get(arxivId);
  const claims = [said?.problem, said?.new].filter((c) => c != null);
  const work = history.data?.cited_works.find((w) => w.arxiv_id === arxivId);
  const links = showsCitations(history.data) ? mapCitations(history.data) : [];
  const cites = links.filter((l) => l.citing === arxivId).map((l) => l.cited);
  const citedBy = links.filter((l) => l.cited === arxivId).map((l) => l.citing);
  const onMap = model?.paperById.has(arxivId) === true;
  const listKnown = history.data?.papers_with_references.includes(arxivId) === true;
  const title = model?.paperById.get(arxivId)?.title ?? `arXiv:${arxivId}`;
  return (
    <PaperEvidence
      slug={slug}
      version={version}
      arxivId={arxivId}
      span={selection.span ?? null}
      graph={graph}
      note={sourceNote}
      quotes={history.isPending ? null : claims.flatMap((c) => c.sentences)}
      select={select}
      more={
        showsCitations(history.data) &&
        onMap && (
          <section aria-labelledby="map-citations" className="grid gap-2">
            <Eyebrow id="map-citations">Citations on this map</Eyebrow>
            {cites.length > 0 && (
              <>
                <p className="text-muted">It cites:</p>
                <PaperList ids={cites} model={model} select={select} />
              </>
            )}
            {!listKnown && (
              <p className="text-muted">
                NOVARA does not have this paper’s reference list, so what it cites is not known.
              </p>
            )}
            {citedBy.length > 0 && (
              <>
                <p className="text-muted">Cited by at least {citedBy.length} here:</p>
                <PaperList ids={citedBy} model={model} select={select} />
              </>
            )}
            {listKnown && cites.length + citedBy.length === 0 && (
              <p className="text-muted">
                No citation to or from another paper here is in the lists NOVARA has. They have
                gaps.
              </p>
            )}
          </section>
        )
      }
      lead={
        <>
          {claims.map((claim) => (
            <section key={claim.field} aria-labelledby={`claim-${claim.field}`}>
              <div className="grid gap-2">
                <Eyebrow id={`claim-${claim.field}`}>{CLAIM_NAMES[claim.field]}</Eyebrow>
                <p className="[overflow-wrap:anywhere]">{claim.text}</p>
                <ClaimSentences claim={claim} paperId={arxivId} title={title} select={select} />
              </div>
            </section>
          ))}
          {work !== undefined && model !== undefined && (
            <section aria-labelledby="cited-by" className="grid gap-2">
              <Eyebrow id="cited-by">Cited by</Eyebrow>
              <p className="text-muted">
                At least {work.cited_by.length} of the {history.data?.papers_with_references.length}{" "}
                papers on this map whose reference lists NOVARA has:
              </p>
              <PaperList ids={work.cited_by} model={model} select={select} />
            </section>
          )}
        </>
      }
    />
  );
}
