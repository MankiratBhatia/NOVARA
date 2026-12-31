import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Check } from "lucide-react";
import { useEffect, useRef, type ComponentProps, type RefObject } from "react";
import { Link } from "react-router";
import { journeyLessonQuery, journeyQuery } from "../../../api/queries";
import type { Journey, JourneyLessonRef } from "../../../api/types";
import { Failure } from "../../../components/ui/Failure";
import { buttonClass } from "../../../design/classes";
import { Button } from "../../../design/primitives";
import { BROWSER } from "../../../lib/storage";
import type { ConceptCourse } from "../ConceptCourse";
import { useLessonProgress } from "../progress";
import { BlockView, Definitions } from "./BlockView";
import { LEVEL_TITLES } from "./labels";

const LEVELS = [1, 2, 3] as const;

/** The lessons by level, each a real link; a done one says so. */
function Contents({
  journey,
  done,
  hrefFor,
}: {
  journey: Journey;
  done: ReadonlySet<string>;
  hrefFor: (lessonId: string) => string;
}) {
  return (
    <nav aria-label="Lessons" className="grid gap-6">
      {LEVELS.map((level) => {
        const lessons = journey.lessons.filter((l) => l.level === level);
        return lessons.length === 0 ? null : (
          <section key={level} className="grid gap-2">
            <h4 className="text-lg">{LEVEL_TITLES[level]}</h4>
            <ul className="grid gap-2">
              {lessons.map((l) => (
                <li key={l.id} className="grid grid-cols-[1.75rem_minmax(0,1fr)] gap-2">
                  <span aria-hidden="true" className="text-muted tabular-nums">
                    {done.has(l.id) ? <Check size={16} className="mt-1 text-ok" /> : l.number}
                  </span>
                  <span className="grid min-w-0">
                    <Link to={hrefFor(l.id)}>
                      <span className="sr-only">Lesson {l.number}: </span>
                      {l.title}
                      {done.has(l.id) && <span className="sr-only">, done</span>}
                    </Link>
                    <span className="text-sm text-muted">{l.outcome}</span>
                  </span>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </nav>
  );
}

function LessonPage({
  journey,
  lesson,
  heading,
  isDone,
  onToggleDone,
  hrefFor,
  contentsHref,
  onOpenPaper,
}: {
  journey: Journey;
  lesson: JourneyLessonRef;
  heading: RefObject<HTMLHeadingElement | null>;
  isDone: boolean;
  onToggleDone: () => void;
  hrefFor: (lessonId: string) => string;
  contentsHref: string;
  onOpenPaper: (arxivId: string) => void;
}) {
  const page = useQuery(journeyLessonQuery(journey.slug, lesson.id));
  const at = journey.lessons.indexOf(lesson);
  const previous = journey.lessons[at - 1];
  const next = journey.lessons[at + 1];
  return (
    <article
      aria-labelledby="lesson-title"
      className="grid max-w-[46rem] min-w-0 gap-7 text-[17px]"
    >
      <header className="grid gap-2">
        <p className="text-sm">
          <Link to={contentsHref}>All lessons</Link>
        </p>
        <p className="text-sm text-muted">
          {LEVEL_TITLES[lesson.level]} · Lesson {lesson.number} of {journey.lessons.length}
        </p>
        <h3
          id="lesson-title"
          ref={heading}
          tabIndex={-1}
          className="text-[30px] leading-tight outline-none"
        >
          {lesson.title}
        </h3>
        <p className="text-muted">After this lesson you can: {lesson.outcome}</p>
      </header>

      {page.data === undefined ? (
        page.error !== null && !page.isPending ? (
          <Failure error={page.error} onRetry={() => void page.refetch()} />
        ) : (
          <p role="status" className="text-muted">
            Loading the lesson…
          </p>
        )
      ) : (
        <>
          {page.data.blocks.map((block) => (
            <BlockView key={block.id} block={block} onOpenPaper={onOpenPaper} />
          ))}
          <section aria-labelledby="terms-title" className="grid gap-3">
            <h4 id="terms-title" className="text-[22px]">
              New words in this lesson
            </h4>
            <Definitions rows={page.data.terms.map((t) => ({ name: t.label, text: t.meaning }))} />
          </section>
        </>
      )}

      <footer className="grid gap-4 border-t border-line pt-5">
        <p>
          <Button aria-pressed={isDone} onClick={onToggleDone}>
            {isDone && <Check size={15} aria-hidden="true" />}
            Lesson done
          </Button>
        </p>
        <nav aria-label="Lesson by lesson" className="flex flex-wrap justify-between gap-3">
          {previous !== undefined && (
            <Link to={hrefFor(previous.id)} className="inline-flex items-center gap-1.5">
              <ArrowLeft size={15} aria-hidden="true" />
              <span className="sr-only">Previous lesson: </span>
              {previous.title}
            </Link>
          )}
          {next !== undefined && (
            <Link to={hrefFor(next.id)} className="ml-auto inline-flex items-center gap-1.5">
              <span className="sr-only">Next lesson: </span>
              {next.title}
              <ArrowRight size={15} aria-hidden="true" />
            </Link>
          )}
        </nav>
        <p className="text-sm text-muted">{journey.notice}</p>
      </footer>
    </article>
  );
}

/**
 * A beginner's course (docs/TEACHING_METHOD_V2.md): the contents page, or the lesson the address
 * names (`?lesson=…`; an id the course does not have shows the contents). Plain on purpose: the
 * look of the pages inside the app is redesigned as the last step (owner, 2026-12-31).
 */
export function JourneyCourse({
  slug,
  params,
  href,
  select,
}: ComponentProps<typeof ConceptCourse>) {
  const course = useQuery(journeyQuery(slug));
  const { done, toggle, persisted } = useLessonProgress(slug, BROWSER, "journey");
  const journey = course.data;
  const lesson = journey?.lessons.find((l) => l.id === params.lesson);

  // Moving between pages puts focus on the new page's title; the first page shown does not.
  const heading = useRef<HTMLHeadingElement>(null);
  const shown = journey === undefined ? undefined : (lesson?.id ?? null);
  const previous = useRef(shown);
  useEffect(() => {
    if (previous.current !== undefined && previous.current !== shown) heading.current?.focus();
    previous.current = shown;
  }, [shown]);

  if (journey === undefined) {
    return course.error !== null && !course.isPending ? (
      <Failure error={course.error} onRetry={() => void course.refetch()} />
    ) : (
      <p role="status" className="text-muted">
        Loading the course…
      </p>
    );
  }

  // The reading level belongs to the concept course; it never travels with these links.
  const hrefFor = (lessonId: string) => href({ lesson: lessonId, level: null });
  if (lesson !== undefined) {
    return (
      <LessonPage
        journey={journey}
        lesson={lesson}
        heading={heading}
        isDone={done.has(lesson.id)}
        onToggleDone={() => {
          toggle(lesson.id);
        }}
        hrefFor={hrefFor}
        contentsHref={href({ lesson: null, level: null })}
        onOpenPaper={(arxivId) => {
          select({ kind: "paper", arxivId });
        }}
      />
    );
  }

  const count = journey.lessons.filter((l) => done.has(l.id)).length;
  const next = journey.lessons.find((l) => !done.has(l.id));
  return (
    <div className="grid max-w-[46rem] min-w-0 gap-7">
      <header className="grid gap-3">
        <h3 ref={heading} tabIndex={-1} className="text-[30px] leading-tight outline-none">
          {journey.title}: from the idea to the paper
        </h3>
        <p role="note" aria-label="About this course" className="text-sm text-muted">
          {journey.notice}
        </p>
        <p className="text-sm text-muted">
          {count} of {journey.lessons.length} lessons marked done ·{" "}
          {persisted
            ? "saved in this browser only"
            : "this browser would not save it, so it lasts for this visit only"}
        </p>
        {next !== undefined && (
          <p>
            <Link to={hrefFor(next.id)} className={buttonClass("primary")}>
              {count === 0 ? "Start" : "Continue"} with lesson {next.number}
            </Link>
          </p>
        )}
      </header>
      <Contents journey={journey} done={done} hrefFor={hrefFor} />
      <section aria-labelledby="basics-title" className="grid gap-3">
        <h4 id="basics-title" className="text-lg">
          Before you start, you should know these
        </h4>
        <Definitions rows={journey.basics.map((b) => ({ name: b.label, text: b.meaning }))} />
      </section>
      <section aria-labelledby="example-title" className="grid gap-3">
        <h4 id="example-title" className="text-lg">
          The example used throughout
        </h4>
        <Definitions
          rows={[
            { name: "Situation", text: journey.running_example.situation },
            { name: "Goes in", text: journey.running_example.input },
            { name: "Comes out", text: journey.running_example.result },
          ]}
        />
      </section>
      <p className="border-t border-line pt-5 text-sm text-muted">
        This topic also has an earlier course, built from sentences of the papers&rsquo; abstracts:{" "}
        <Link to={href({ course: "papers", lesson: null })} className="underline">
          open the earlier course
        </Link>
        .
      </p>
    </div>
  );
}
