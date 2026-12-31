import type { OpenProblem } from "../../api/types";
import { ContentBlock } from "../../design/ContentBlock";
import { count } from "../../lib/count";
import type { LensProps } from "./lensProps";
import { PaperList } from "./PaperList";

type Member = OpenProblem["representative"];

/**
 * The Open problems: what the abstracts say does not work yet, in their own words. The exact
 * quote comes first and the model's wording second, because the wording can miss the point. A
 * paper opened from here has the quote highlighted in its abstract.
 */
export function ProblemsLens({ model, params, selection, select }: LensProps) {
  const { year } = params;
  const all = [...model.doc.open_problems].sort((a, b) => a.rank - b.rank);
  const problems =
    year === null
      ? all
      : all.filter((p) => p.members.some((m) => model.paperById.get(m.paper_id)?.year === year));

  const quote = (member: Member) => (
    <figure className="m-0 grid gap-1.5">
      <blockquote className="m-0 leading-relaxed text-ink">“{member.quote}”</blockquote>
      <figcaption>
        <PaperList ids={[member.paper_id]} model={model} selection={selection} select={select} />
      </figcaption>
    </figure>
  );

  if (all.length === 0) {
    return <p>NOVARA found no limitation stated in these papers&rsquo; abstracts.</p>;
  }
  return (
    <div className="grid max-w-4xl grid-cols-[minmax(0,1fr)] gap-6">
      <div className="grid max-w-[70ch] gap-2 text-sm text-muted">
        <p>
          A model looked for limitations in the papers&rsquo; abstracts, and these are the words it
          found. Read each one in its paper before you rely on it. Some describe a weakness of
          earlier methods that the paper itself then works on, and some only say what the paper
          discusses.
        </p>
        <p>
          {all.every((p) => p.frequency === 1)
            ? "Each comes from one paper. NOVARA found no two papers naming the same problem."
            : "Problems that more papers name come first."}{" "}
          At most five are listed.
        </p>
      </div>
      {problems.length === 0 ? (
        <p>None of these problems comes from a paper of {String(year)}.</p>
      ) : (
        <ol className="grid gap-4">
          {problems.map((problem) => {
            const others = problem.members.filter(
              (m) => m.evidence_span_id !== problem.representative.evidence_span_id,
            );
            return (
              <ContentBlock key={problem.rank} kind="research" as="li">
                <div className="grid gap-3">
                  {quote(problem.representative)}
                  <p className="text-sm text-muted">The model&rsquo;s wording: {problem.text}</p>
                  {others.length > 0 && (
                    <div className="grid gap-3">
                      <h3 className="font-medium">
                        Similar words, from {count(problem.frequency, "paper")} in all
                      </h3>
                      <ul className="grid gap-3">
                        {others.map((m) => (
                          <li key={m.evidence_span_id}>{quote(m)}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </ContentBlock>
            );
          })}
        </ol>
      )}
    </div>
  );
}
