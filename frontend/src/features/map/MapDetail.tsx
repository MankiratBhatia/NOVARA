import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { graphEvidenceQuery } from "../../api/queries";
import { Failure } from "../../components/ui/Failure";
import { byRelation, kindName, relationWords, type GraphModel } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import { linkEvidence } from "../../data/linkEvidence";
import { compareConcepts, showPaper } from "../../data/mapModel";
import { Button, Eyebrow } from "../../design/primitives";
import { count } from "../../lib/count";
import { ConceptPapers } from "../lenses/ConceptPapers";
import { PaperList } from "../lenses/PaperList";
import { PickButton } from "../lenses/PickButton";
import { LinkSentences } from "../workspace/LinkSentences";
import { PaperEvidence } from "../workspace/PaperEvidence";
import type { Selection } from "../workspace/workspaceUrl";
import { ComparePicker } from "./ComparePicker";
import { capital } from "./hands";
import { Notice } from "./Notice";
import { OftenWith } from "./OftenWith";
import { Scope, WhyHidden } from "./Scope";
import { sourceNote } from "./sourceNote";
import type { DetailState, MapPatch, MapView } from "./useMapView";

interface Props {
  view: MapView;
  model: LandscapeModel;
  graph: GraphModel;
  /** Opens something else in the Inspector, with a way back to this. */
  open: (next: Selection, patch?: MapPatch, detail?: Partial<DetailState>) => void;
}

/** From this many papers on, a concept's relations can be read one at a time. */
const LONG = 6;

/** The Map's concept: its papers in view, the sentences behind them, and what it is beside. */
export function MapConceptDetail({
  id,
  slug,
  version,
  view,
  model,
  graph,
  open,
}: Props & { id: number; slug: string; version: number | null }) {
  const sentences = useQuery(graphEvidenceQuery(slug, version));
  const [picking, setPicking] = useState(false);
  const concept = view.map.conceptById.get(id);
  if (concept === undefined) {
    return (
      <p className="text-sm text-muted">
        This concept is not on the map. Most concepts that only one paper mentions are left out.
      </p>
    );
  }
  const { all } = view.detail;
  const links = all ? concept.allLinks : concept.links;
  const paperCount = all ? concept.allPaperIds.length : concept.paperIds.length;
  const relations = byRelation(links);
  const relation = relations.find((r) => r.relation === view.detail.relation)?.relation ?? null;
  const shown = relation === null ? links : links.filter((l) => l.relation === relation);

  return (
    <div className="grid gap-4">
      <div className="grid gap-1">
        <p className="text-sm text-muted">{kindName(concept.kind)}</p>
        <Scope inView={concept.paperIds.length} overall={concept.allPaperIds.length} view={view} />
      </div>
      <WhyHidden concepts={[concept]} view={view} />
      {picking ? (
        <ComparePicker
          without={[id]}
          view={view}
          model={model}
          onChoose={(other, patch) => {
            open({ kind: "concept", id }, { ...patch, compare: [id, other] }, { all });
          }}
          onCancel={() => {
            setPicking(false);
          }}
        />
      ) : (
        <div>
          <Button
            size="sm"
            onClick={() => {
              setPicking(true);
            }}
          >
            Compare with…
          </Button>
        </div>
      )}
      <OftenWith
        concept={concept}
        view={view}
        pressed={id}
        onPick={(other) => {
          open({ kind: "concept", id: other });
        }}
        onCompare={(other) => {
          const differs = compareConcepts(view.map, [id, other], all)?.sets.often != null;
          open(
            { kind: "concept", id },
            { compare: [id, other] },
            { all, set: differs ? "often" : "both" },
          );
        }}
      />
      {relations.length > 1 && paperCount >= LONG && (
        <div role="group" aria-label="Papers listed below" className="desk-pills">
          <button
            type="button"
            aria-pressed={relation === null}
            onClick={() => {
              view.setDetail({ relation: null });
            }}
          >
            All {paperCount}
          </button>
          {relations.map((r) => (
            <button
              key={r.relation}
              type="button"
              aria-pressed={relation === r.relation}
              onClick={() => {
                view.setDetail({ relation: r.relation });
              }}
            >
              {relationWords(r.relation, "concept")} {r.links.length}
            </button>
          ))}
        </div>
      )}
      {links.length > paperCount && relation === null && (
        <p className="text-[13px] text-muted">
          A paper linked in two ways is listed under each, and counted once.
        </p>
      )}
      {sentences.data === undefined &&
        links.length > 0 &&
        (sentences.error !== null && !sentences.isPending ? (
          <Failure error={sentences.error} onRetry={() => void sentences.refetch()} />
        ) : (
          <p role="status" className="text-sm text-muted">
            Loading the sentences…
          </p>
        ))}
      <ConceptPapers
        concept={{ papers: shown, related: [] }}
        model={model}
        graph={graph}
        selection={null}
        select={open}
        counted
        under={
          sentences.data &&
          (({ paperId, relation: by }) => (
            <LinkSentences
              evidence={linkEvidence(sentences.data, paperId, id, by)}
              label={concept.label}
              paperId={paperId}
              title={model.paperById.get(paperId)?.title ?? `arXiv:${paperId}`}
              note={sourceNote}
              select={open}
            />
          ))
        }
      />
    </div>
  );
}

/** The Map's group: its papers in view and what they are linked to there. */
export function MapGroupDetail({ rank, view, model, open }: Props & { rank: number }) {
  const theme = model.themeByRank.get(rank);
  if (theme === undefined) {
    return <p className="text-sm text-muted">This landscape has no theme with this number.</p>;
  }
  const { map, detail } = view;
  const everyone = (model.papersByTheme.get(theme.id) ?? []).map((p) => p.paper_id);
  const inView = everyone.filter((id) => map.paperIds.includes(id));
  const ids = detail.all ? everyone : inView;
  const members = new Set(ids);
  const concepts = [...map.conceptById.values()]
    .filter((c) => !c.hiddenByKind)
    .map((c) => ({
      concept: c,
      n: (detail.all ? c.allPaperIds : c.paperIds).filter((id) => members.has(id)).length,
    }))
    .filter((c) => c.n > 0)
    .sort((a, b) => b.n - a.n || a.concept.label.localeCompare(b.concept.label, "en"));
  return (
    <div className="grid gap-4 text-sm">
      <Scope inView={inView.length} overall={everyone.length} view={view} />
      {inView.length === 0 && map.year !== null && (
        <Notice
          action="Show all years"
          onAction={() => {
            view.filter({ year: null });
          }}
        >
          This group has no paper from {map.year}, the year shown.
        </Notice>
      )}
      {theme.label_source === "fallback" ? (
        <p className="text-muted">
          This group&rsquo;s name is made by rule from its concepts. No model wrote it.
        </p>
      ) : (
        <p className="[overflow-wrap:anywhere]">{theme.description}</p>
      )}
      {theme.distinguishes_from != null && (
        <p className="[overflow-wrap:anywhere]">{theme.distinguishes_from}</p>
      )}
      <section aria-labelledby="group-papers" className="grid gap-2">
        <h3 id="group-papers" className="font-medium">
          Papers
        </h3>
        {ids.length === 0 ? <p>None.</p> : <PaperList ids={ids} model={model} select={open} />}
      </section>
      <section aria-labelledby="group-concepts" className="grid gap-2">
        <h3 id="group-concepts" className="font-medium">
          Concepts these papers are linked to
        </h3>
        {concepts.length === 0 ? (
          <p className="text-muted">None shown on this map.</p>
        ) : (
          <ul className="grid gap-1">
            {concepts.map(({ concept, n }) => (
              <li key={concept.id}>
                <PickButton
                  onClick={() => {
                    open({ kind: "concept", id: concept.id });
                  }}
                >
                  {concept.label}
                </PickButton>{" "}
                <span className="text-[13px] text-muted">
                  {kindName(concept.kind)} · {n} of these papers
                </span>
              </li>
            ))}
          </ul>
        )}
        {map.hiddenKinds.length > 0 && (
          <p className="text-[13px] text-muted">Concept types you switched off are left out.</p>
        )}
      </section>
      {theme.concept_labels.length > 0 && (
        <section aria-labelledby="group-words" className="grid gap-1">
          <h3 id="group-words" className="font-medium">
            Words that describe the group
          </h3>
          <p className="[overflow-wrap:anywhere] text-muted">{theme.concept_labels.join(", ")}</p>
          <p className="text-[13px] text-muted">
            From all its papers, whatever year or type is shown. Some are not on the map.
          </p>
        </section>
      )}
    </div>
  );
}

/** The Map's paper: its evidence, with the links the filters leave, and why any are missing. */
export function MapPaperDetail({
  selection,
  slug,
  version,
  view,
  model,
  graph,
  open,
}: Props & {
  selection: Extract<Selection, { kind: "paper" }>;
  slug: string;
  version: number | null;
}) {
  const { arxivId } = selection;
  const { map } = view;
  const paper = model.paperById.get(arxivId);
  const every = graph.conceptsByPaper.get(arxivId) ?? [];
  const shown = every.filter((l) => map.conceptById.get(l.conceptId)?.hiddenByKind === false);
  const hidden = every.length - shown.length;
  const patch = paper && showPaper(map, arxivId);
  const theme = model.themeById.get(paper?.theme_id ?? -1);
  const title = (id: string) => model.paperById.get(id)?.title ?? `arXiv:${id}`;
  const beside = graph.paperLinks.filter((l) => l.source === arxivId || l.target === arxivId);

  const more = paper !== undefined && (
    <>
      {hidden > 0 && (
        <Notice
          action="Show all types"
          onAction={() => {
            view.filter({ hide: [] });
          }}
        >
          {shown.length === 0
            ? "Links are hidden by your filters."
            : `${count(hidden, "more link")} hidden by your filters.`}
        </Notice>
      )}
      {every.length === 0 && (
        <p>
          {paper.usable
            ? "No concept link is shown for this paper in this map. That says nothing about how important it is."
            : "No concepts could be read from this paper’s abstract when the map was made, so it has no links."}{" "}
          <Link to={view.coverageHref} className="text-accent underline">
            How coverage works
          </Link>
        </p>
      )}
      {beside.length > 0 && (
        <section aria-labelledby="paper-papers" className="grid gap-2">
          <Eyebrow id="paper-papers">Links to other papers</Eyebrow>
          <ul className="grid gap-1">
            {beside.map((l) => {
              const other = l.source === arxivId ? l.target : l.source;
              return (
                <li key={`${l.source}>${l.target}>${l.relation}`}>
                  <span className="text-muted">
                    {relationWords(l.relation, l.source === arxivId ? "paper" : "concept")}
                  </span>{" "}
                  <PickButton
                    onClick={() => {
                      open({ kind: "paper", arxivId: other });
                    }}
                  >
                    {title(other)}
                  </PickButton>
                </li>
              );
            })}
          </ul>
        </section>
      )}
      {theme !== undefined && (
        <p>
          <span className="text-muted">
            In the group {capital(model.shortTitle.get(theme.id) ?? theme.title)}.
          </span>{" "}
          <PickButton
            onClick={() => {
              open({ kind: "theme", rank: theme.rank });
            }}
          >
            View group
          </PickButton>
        </p>
      )}
    </>
  );
  return (
    <>
      {patch != null && (
        <Notice
          action="Show all years"
          onAction={() => {
            view.filter(patch);
          }}
        >
          {paper?.year == null
            ? `This paper has no stated year, and the map shows ${String(map.year)} only.`
            : `This paper is from ${String(paper.year)}, and the map shows ${String(map.year)} only.`}
        </Notice>
      )}
      <PaperEvidence
        slug={slug}
        version={version}
        arxivId={arxivId}
        span={selection.span ?? null}
        graph={graph}
        links={shown}
        note={sourceNote}
        more={more}
        select={open}
      />
    </>
  );
}
