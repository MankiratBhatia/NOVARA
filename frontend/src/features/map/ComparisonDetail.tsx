import { useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { graphEvidenceQuery } from "../../api/queries";
import type { GraphEvidence, LinkEvidence } from "../../api/types";
import { Failure } from "../../components/ui/Failure";
import { relationWords } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import { linkEvidence, quotedRange } from "../../data/linkEvidence";
import type { Comparison, MapConcept } from "../../data/mapModel";
import { Button } from "../../design/primitives";
import { count } from "../../lib/count";
import { PickButton } from "../lenses/PickButton";
import { RecordedAs, StoredSentence } from "../workspace/LinkSentences";
import type { Selection } from "../workspace/workspaceUrl";
import { openSet } from "./compareWords";
import { ComparePicker } from "./ComparePicker";
import { capital } from "./hands";
import { Scope, WhyHidden } from "./Scope";
import { SetButtons } from "./SetButtons";
import { sourceNote } from "./sourceNote";
import type { MapPatch, MapView } from "./useMapView";

/** One link of a paper to one of the two concepts. */
interface Role {
  concept: MapConcept;
  relation: string;
}
const roleName = ({ concept, relation }: Role) =>
  `${relationWords(relation, "paper")} ${concept.label}`;

/**
 * Two concepts side by side: the papers linked to both, and to only the one or the other. It
 * counts papers; that two concepts share some says nothing about how they depend on each other.
 */
export function ComparisonDetail({
  comparison,
  slug,
  version,
  view,
  model,
  select,
}: {
  comparison: Comparison;
  slug: string;
  version: number | null;
  view: MapView;
  model: LandscapeModel;
  select: (next: Selection, patch?: MapPatch) => void;
}) {
  const { a, b, association } = comparison;
  const [picking, setPicking] = useState(false);
  const sentences = useQuery(graphEvidenceQuery(slug, version));
  const open = openSet(comparison, view.detail.set);
  const { year } = view.map;
  const { all } = view.detail;
  const hidden = a.hiddenByKind || b.hiddenByKind;
  const overall = new Set([...a.allPaperIds, ...b.allPaperIds]).size;
  const inYear = new Set([...a.paperIds, ...b.paperIds]).size;
  if (open === undefined) return null;

  return (
    <div className="grid gap-4 text-sm">
      <WhyHidden concepts={[a, b]} view={view} />
      <Scope inView={inYear} overall={overall} what=" linked to either" view={view} />
      <SetButtons comparison={comparison} view={view} />
      <div className="grid gap-2">
        <h3 className="font-medium">
          {open.id === "both"
            ? "Papers linked to both"
            : open.id === "often"
              ? "Papers behind “often appears with”"
              : `Papers linked only to ${open.id === "onlyA" ? a.label : b.label}`}
        </h3>
        {open.id === "both" && (
          <p className="text-[13px] text-muted">
            {association === null
              ? "The map records no “often appears with” for these two. These are simply the papers linked to both."
              : `The map also records that these two often appear together: ${count(association.overall.length, "paper")} overall${
                  year !== null && !all && !hidden
                    ? `, ${association.visible.length === 0 ? "none" : String(association.visible.length)} in ${String(year)}`
                    : ""
                }.`}
          </p>
        )}
        {open.id === "often" && (
          <p className="text-[13px] text-muted">
            The papers the map recorded for this pair. They are not the same as the ones linked to
            both.
          </p>
        )}
        {open.ids.length === 0 ? (
          <p>
            {open.id === "both"
              ? `No paper ${all || year === null ? "on this map" : `from ${String(year)}`} is linked to both. The other two lists show what each is linked to.`
              : "None."}
          </p>
        ) : (
          <>
            {sentences.data === undefined &&
              (sentences.error !== null && !sentences.isPending ? (
                <Failure error={sentences.error} onRetry={() => void sentences.refetch()} />
              ) : (
                <p role="status" className="text-muted">
                  Loading the sentences…
                </p>
              ))}
            <ul className="grid gap-4">
              {open.ids.map((id) => (
                <ComparedPaper
                  key={id}
                  id={id}
                  concepts={open.id === "onlyA" ? [a] : open.id === "onlyB" ? [b] : [a, b]}
                  evidence={sentences.data}
                  model={model}
                  view={view}
                  select={select}
                />
              ))}
            </ul>
          </>
        )}
      </div>
      {picking ? (
        <ComparePicker
          without={[a.id, b.id]}
          view={view}
          model={model}
          onChoose={(id, patch) => {
            setPicking(false);
            view.replace([a.id, id], patch);
          }}
          onCancel={() => {
            setPicking(false);
          }}
        />
      ) : (
        <div className="flex flex-wrap gap-2 border-t border-line pt-3">
          <Button
            size="sm"
            onClick={() => {
              setPicking(true);
            }}
          >
            Change {b.label}
          </Button>
          {[a, b].map((c) => (
            <Button
              key={c.id}
              size="sm"
              variant="ghost"
              onClick={() => {
                select({ kind: "concept", id: c.id }, { compare: null });
              }}
            >
              Open {c.label} alone
            </Button>
          ))}
        </div>
      )}
    </div>
  );
}

/** A paper of a comparison: what links it to the two concepts, and the sentences on request. */
function ComparedPaper({
  id,
  concepts,
  evidence,
  model,
  view,
  select,
}: {
  id: string;
  concepts: readonly MapConcept[];
  evidence: GraphEvidence | undefined;
  model: LandscapeModel;
  view: MapView;
  select: (next: Selection) => void;
}) {
  const paper = model.paperById.get(id);
  const title = paper?.title ?? `arXiv:${id}`;
  const theme = model.themeById.get(paper?.theme_id ?? -1);
  const group = theme && capital(model.shortTitle.get(theme.id) ?? theme.title);
  const roles = concepts.flatMap((concept): Role[] =>
    concept.allLinks.filter((l) => l.paperId === id).map(({ relation }) => ({ concept, relation })),
  );
  const open = view.detail.open.includes(id);
  return (
    <li className="grid gap-1.5 border-t border-line pt-3">
      <PickButton
        onClick={() => {
          select({ kind: "paper", arxivId: id });
        }}
      >
        {title}
      </PickButton>
      <p className="text-[13px] text-muted">
        {paper?.year ?? "Year not stated"}
        {group !== undefined && ` · ${group}`}
      </p>
      <ul className="grid gap-0.5">
        {roles.map((r) => (
          <li key={roleName(r)}>{roleName(r)}</li>
        ))}
      </ul>
      {evidence !== undefined && (
        <div>
          <button
            type="button"
            aria-expanded={open}
            aria-label={`${open ? "Hide" : "Show"} the sentences: ${title}`}
            className="inline-flex cursor-pointer items-center gap-1 rounded-control py-1 text-[13px] text-accent"
            onClick={() => {
              view.setDetail({
                open: open ? view.detail.open.filter((x) => x !== id) : [...view.detail.open, id],
              });
            }}
          >
            <ChevronRight size={14} aria-hidden="true" className={open ? "rotate-90" : ""} />
            {open ? "Hide the sentences" : "Show the sentences"}
          </button>
          {open && (
            <ComparedSentences
              id={id}
              title={title}
              roles={roles}
              evidence={evidence}
              select={select}
            />
          )}
        </div>
      )}
    </li>
  );
}

type Sentence = LinkEvidence["sentences"][number];

/** Each stored sentence once, under every link that was read from it. */
function ComparedSentences({
  id,
  title,
  roles,
  evidence,
  select,
}: {
  id: string;
  title: string;
  roles: readonly Role[];
  evidence: GraphEvidence;
  select: (next: Selection) => void;
}) {
  const found = new Map<string, { sentence: Sentence; quotes: Sentence[]; roles: Role[] }>();
  const without: Role[] = [];
  const read: { role: Role; link: LinkEvidence }[] = [];
  for (const role of roles) {
    const link = linkEvidence(evidence, id, role.concept.id, role.relation);
    if (link === undefined || link.sentences.length === 0) {
      without.push(role);
      continue;
    }
    read.push({ role, link });
    for (const s of link.sentences) {
      const key = `${s.source} ${String(s.char_start)} ${String(s.char_end)} ${s.text}`;
      const at = found.get(key) ?? { sentence: s, quotes: [], roles: [] };
      at.quotes.push(s);
      at.roles.push(role);
      found.set(key, at);
    }
  }
  return (
    <div className="mt-1 grid gap-3">
      {[...found.entries()].map(([key, { sentence, quotes, roles: from }]) => (
        <div key={key} className="grid gap-1">
          <p className="text-[13px] font-medium [overflow-wrap:anywhere]">
            {[...new Set(from.map(roleName))].join(" · ")}
          </p>
          <StoredSentence
            sentence={sentence}
            ranges={quotes.map(quotedRange)}
            paperId={id}
            title={title}
            note={sourceNote(sentence.text)}
            select={select}
          />
        </div>
      ))}
      {read.map(({ role, link }) => (
        <RecordedAs key={roleName(role)} evidence={link} label={role.concept.label} />
      ))}
      {without.map((role) => (
        <p key={roleName(role)} className="text-[13px] text-muted">
          {roleName(role)}: no sentence is stored for this link.
        </p>
      ))}
    </div>
  );
}
