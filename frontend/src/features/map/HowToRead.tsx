import { Link } from "react-router";
import { Button } from "../../design/primitives";

const PAPER = "M9.500 7h5M9.500 11h7M9.500 15h7";

/** The short guide for a first visit: what the map is for, what each thing on it is, and a tour. */
export function HowToRead({
  coverageHref,
  onTour,
}: {
  coverageHref: string;
  /** Starts the tour; null when this map has nothing to show. */
  onTour: (() => void) | null;
}) {
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <p className="max-w-[60ch] min-w-0 flex-1 basis-64">
          This map shows which papers are linked to the same ideas. Use it to see the main groups of
          work, find the papers about one idea, and compare what two ideas share.
        </p>
        {onTour !== null && (
          <Button size="sm" variant="primary" onClick={onTour}>
            Take the tour
          </Button>
        )}
      </div>
      <dl className="desk-key">
        <div>
          <svg viewBox="0 0 26 24" aria-hidden="true">
            <rect x="6" y="2" width="14" height="19" rx="1.5" />
            <path d={PAPER} />
          </svg>
          <dt>Sheet</dt>
          <dd>One paper, with its year.</dd>
        </div>
        <div>
          <svg viewBox="0 0 26 24" aria-hidden="true">
            <rect x="2" y="4" width="10" height="15" rx="1.5" />
            <rect x="8" y="3" width="10" height="15" rx="1.5" className="desk-key-fill" />
            <rect x="14" y="4" width="10" height="15" rx="1.5" className="desk-key-fill" />
          </svg>
          <dt>Group</dt>
          <dd>
            Papers that read alike, the oldest on the left. Being in a group does not link a paper
            to a concept of the same name.
          </dd>
        </div>
        <div>
          <svg viewBox="0 0 26 24" aria-hidden="true">
            <path d="M8 7h14v10H8a5 5 0 0 1 0-10z" />
          </svg>
          <dt>Tag in the middle</dt>
          <dd>
            A concept that two papers or more are linked to. It is larger when more of these papers
            are, which does not make it more important.
          </dd>
        </div>
        <div>
          <svg viewBox="0 0 26 24" aria-hidden="true">
            <path d="M9 3h8v18l-4-4.500-4 4.500z" />
          </svg>
          <dt>Flag on a sheet</dt>
          <dd>The paper has a concept that no other paper here is linked to.</dd>
        </div>
        <div>
          <svg viewBox="0 0 26 24" aria-hidden="true">
            <path d="M2 19C12 19 13 5 24 5" />
          </svg>
          <dt>Thread</dt>
          <dd>Joins a concept to its papers, thicker for more of them.</dd>
        </div>
        <div>
          <svg viewBox="0 0 26 24" aria-hidden="true">
            <path d="M2 17C8 23 18 23 24 17" strokeDasharray="2 4" />
          </svg>
          <dt>Dotted line</dt>
          <dd>
            Two concepts that appear together in three papers or more, and more often than chance
            would bring them together.
          </dd>
        </div>
      </dl>
      <p className="desk-small">
        Choose anything to pull out what it is linked to and read the sentence behind each link.
        Where things lie, and how far apart, means nothing. Every count is of the papers chosen for
        this map. <Link to={coverageHref}>How these papers were chosen</Link>
      </p>
    </div>
  );
}
