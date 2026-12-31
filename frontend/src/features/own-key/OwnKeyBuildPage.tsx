import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import {
  cancelOwnKeyBuild,
  isBuildOver,
  ownKeyBuildQuery,
  ownKeyLessonQuery,
  queryKeys,
  topicsQuery,
} from "../../api/queries";
import { isApiError, shouldRetry, userMessage } from "../../api/errors";
import type { OwnKeyBuild, OwnKeyLesson } from "../../api/types";
import { Failure } from "../../components/ui/Failure";
import { PageContainer } from "../../components/ui/PageContainer";
import { useDocumentTitle } from "../../components/ui/useDocumentTitle";
import { buttonClass } from "../../design/classes";
import { Button } from "../../design/primitives";
import { count } from "../../lib/count";
import { cancelTokenFor, forgetBuild, holdsCancelToken } from "../build/buildSessions";
import { isJobId } from "../build/jobStatus";
import { LessonBody } from "../learn/journey/LessonBody";
import { EMPTY_PARAMS, isValidSlug, workspaceHref } from "../workspace/workspaceUrl";
import { dollars } from "./money";

const POLL_MS = 3000;
const POLL_AFTER_FAILURE_MS = 15_000;

const STEPS: { id: NonNullable<OwnKeyBuild["step"]>; label: string }[] = [
  { id: "map", label: "Find the papers and build the map" },
  { id: "founding", label: "Find the papers that started the topic" },
  { id: "full_text", label: "Read the papers" },
  { id: "plan", label: "Plan the lessons" },
  { id: "lessons", label: "Write and check the lessons" },
];

const LESSON_STATE: Record<OwnKeyLesson["state"], string> = {
  waiting: "Waiting",
  writing: "Being written",
  written: "Written; it opens when the lesson before it is ready",
  ready: "Ready to read",
  left_out: "Left out: it did not pass our checks, or builds on a lesson that did not",
};

/** `/make/:buildId`: follows one build, and shows its lessons as they become ready. */
export function OwnKeyBuildPage() {
  const { buildId } = useParams();
  return (
    <PageContainer>
      {isJobId(buildId) ? <Following key={buildId} buildId={buildId} /> : <Unknown />}
    </PageContainer>
  );
}

function Unknown() {
  useDocumentTitle("Course build");
  return (
    <section className="grid max-w-xl gap-3" aria-labelledby="build-missing">
      <h1 id="build-missing" className="font-display text-2xl font-semibold">
        No build is running at this address
      </h1>
      <p>
        If you started one here, the server has restarted since then. Your key was forgotten with
        it, so the build cannot go on by itself.
      </p>
      <p className="text-muted">
        Start again with the same topic and your key: what was already written is kept, and you do
        not pay for it twice. If the course was finished, you will find it in the Atlas.
      </p>
      <p className="flex flex-wrap gap-2">
        <Link to="/make" className={buttonClass("primary", "sm")}>
          Start again
        </Link>
        <Link to="/atlas" className={buttonClass("secondary", "sm")}>
          Go to the Atlas
        </Link>
      </p>
    </section>
  );
}

function Following({ buildId }: { buildId: string }) {
  const client = useQueryClient();
  const build = useQuery({
    ...ownKeyBuildQuery(buildId),
    refetchInterval: ({ state }) => {
      if (state.data !== undefined && isBuildOver(state.data.state)) return false;
      if (state.error === null) return POLL_MS;
      return shouldRetry(0, state.error) ? POLL_AFTER_FAILURE_MS : false;
    },
  });
  const status = build.data;
  const over = status !== undefined && isBuildOver(status.state);
  useDocumentTitle(status === undefined ? "Course build" : `Course: ${status.topic}`);

  useEffect(() => {
    if (!over) return;
    forgetBuild(buildId); // the cancel token is of no use any more
    // The map, and at the end the course, are new since this page was opened.
    void client.invalidateQueries({ queryKey: queryKeys.topics });
    void client.invalidateQueries({ queryKey: queryKeys.journeys });
  }, [over, buildId, client]);

  if (build.error !== null && isApiError(build.error) && build.error.status === 404) {
    return <Unknown />;
  }
  if (status === undefined) {
    return build.error !== null && !build.isPending ? (
      <Failure error={build.error} onRetry={() => void build.refetch()} />
    ) : (
      <p role="status" className="text-muted">
        Checking the build…
      </p>
    );
  }
  return <Build status={status} trouble={build.error} />;
}

function headline(status: OwnKeyBuild): string {
  switch (status.state) {
    case "checking_key":
      return "Checking your key with Anthropic. This costs nothing.";
    case "waiting":
      return `Waiting: ${count(status.ahead, "course comes", "courses come")} before yours.`;
    case "running":
      return "Your course is being made.";
    case "complete":
      return "Your course is ready.";
    case "failed":
      return "The build stopped.";
    case "cancelled":
      return "You stopped this build.";
  }
}

function Build({ status, trouble }: { status: OwnKeyBuild; trouble: unknown }) {
  const [params] = useSearchParams();
  const lesson = status.lessons.find((l) => l.id === params.get("lesson") && l.state === "ready");
  const over = isBuildOver(status.state);
  if (lesson !== undefined) {
    return <EarlyLesson build={status} lesson={lesson} />;
  }
  return (
    <div className="grid max-w-2xl gap-7">
      <header className="grid gap-2">
        <h1 className="font-display text-[32px] leading-tight font-semibold">
          {status.title ?? status.topic}
        </h1>
        <p role="status">{headline(status)}</p>
        <p className="text-sm text-muted">
          Spent so far: {dollars(status.spent_usd)} of your {dollars(status.max_usd)} maximum
          {!over && ", not counting requests that are still running"}.
        </p>
      </header>

      {trouble !== null && !over && (
        <p role="alert" className="text-sm text-muted">
          The last check failed. {userMessage(trouble)} The build itself goes on.
        </p>
      )}
      <Ending status={status} />
      {status.started_at !== null && status.state !== "complete" && <Steps status={status} />}
      {status.lessons.length > 0 && status.state !== "complete" && <Lessons status={status} />}
      {!over && (
        <section aria-label="Leaving this page" className="grid gap-3 border-t border-line pt-5">
          <p className="text-sm text-muted">
            You can close this page: the course is made on the server. Come back to this address, or
            open &ldquo;Make a course&rdquo; in this browser, to see how far it is.
          </p>
          <Cancel buildId={status.build_id} />
        </section>
      )}
    </div>
  );
}

function Ending({ status }: { status: OwnKeyBuild }) {
  const again = `/make?topic=${encodeURIComponent(status.topic)}`;
  if (status.state === "complete" && isValidSlug(status.slug)) {
    const ready = status.lessons.filter((l) => l.state === "ready").length;
    return (
      <section aria-label="The course" className="grid gap-3">
        <p>
          {status.lessons.length > 0
            ? `${String(ready)} of ${count(status.lessons.length, "lesson")} passed our checks and are public now.`
            : "This topic already had a course made from the same papers, so nothing was written."}
        </p>
        <p>
          <Link
            to={workspaceHref(status.slug, "learn", EMPTY_PARAMS)}
            className={buttonClass("primary")}
          >
            Open the course
          </Link>
        </p>
        {status.unfinished && (
          <p className="text-sm">
            Some lessons are missing because the build had to stop early.{" "}
            <Link to={again} className="underline">
              Write the missing lessons
            </Link>
            . You pay only for those.
          </p>
        )}
        <p className="text-sm text-muted">
          You can delete the API key in the Claude Console now if you made it just for this.
        </p>
      </section>
    );
  }
  if (status.state === "failed") {
    const startOver = status.error?.code === "NOT_GOOD_ENOUGH";
    return (
      <section
        role="alert"
        aria-labelledby="build-failed"
        className="grid gap-2 rounded-card border border-bad/30 bg-bad-soft px-4 py-3"
      >
        <h2 id="build-failed" className="text-lg font-semibold">
          {status.error?.title ?? "The build failed"}
        </h2>
        <p>{status.error?.detail ?? "The course could not be made."}</p>
        <p>
          <Link
            to={startOver ? `${again}&again=1` : again}
            className={buttonClass("primary", "sm")}
          >
            {startOver ? "Write it again" : "Start again"}
          </Link>
        </p>
      </section>
    );
  }
  if (status.state === "cancelled") {
    return (
      <p>
        Nothing was published. What was already written is kept: you can{" "}
        <Link to={again} className="underline">
          start again
        </Link>{" "}
        without paying for it twice.
      </p>
    );
  }
  return null;
}

function Steps({ status }: { status: OwnKeyBuild }) {
  const at = STEPS.findIndex((s) => s.id === status.step);
  const over = isBuildOver(status.state);
  return (
    <section aria-labelledby="steps-title" className="grid gap-2">
      <h2 id="steps-title" className="font-display text-xl font-semibold">
        Steps
      </h2>
      <ol className="grid gap-1.5">
        {STEPS.map((step, i) => (
          <li
            key={step.id}
            aria-current={i === at && !over ? "step" : undefined}
            className={i > at ? "text-muted" : undefined}
          >
            {step.label}
            <span className="text-sm text-muted">
              {i < at ? " · Done" : i > at ? "" : over ? " · Stopped here" : " · Now"}
            </span>
          </li>
        ))}
      </ol>
      {!over && (
        <progress
          className="h-2 w-full max-w-80 accent-accent"
          max={1}
          value={status.progress}
          aria-label="The whole course"
        />
      )}
    </section>
  );
}

function Lessons({ status }: { status: OwnKeyBuild }) {
  return (
    <section aria-labelledby="lessons-title" className="grid gap-2">
      <h2 id="lessons-title" className="font-display text-xl font-semibold">
        Lessons
      </h2>
      <ol className="grid gap-3">
        {status.lessons.map((l, i) => (
          <li key={l.id} className="grid grid-cols-[1.75rem_minmax(0,1fr)] gap-2">
            <span aria-hidden="true" className="text-muted tabular-nums">
              {i + 1}
            </span>
            <span className="grid min-w-0">
              {l.state === "ready" ? (
                <Link to={`?lesson=${l.id}`}>{l.title}</Link>
              ) : (
                <span>{l.title}</span>
              )}
              <span className="text-sm text-muted">{LESSON_STATE[l.state]}</span>
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** One lesson before the course is published. */
function EarlyLesson({ build, lesson }: { build: OwnKeyBuild; lesson: OwnKeyLesson }) {
  const page = useQuery(ownKeyLessonQuery(build.build_id, lesson.id));
  const client = useQueryClient();
  const navigate = useNavigate();
  const openPaper = async (arxivId: string) => {
    // The map is stored by now, but this page may have loaded the topics before it was.
    await client.fetchQuery({ ...topicsQuery(), staleTime: 0 }).catch(() => undefined);
    void navigate(workspaceHref(build.slug, "papers", { ...EMPTY_PARAMS, paper: arxivId }));
  };
  return (
    <article
      className="grid max-w-[46rem] min-w-0 gap-7 text-[17px]"
      aria-labelledby="lesson-title"
    >
      <header className="grid gap-2">
        <p className="text-sm">
          <Link to={`/make/${build.build_id}`}>Back to the build</Link>
        </p>
        <h1 id="lesson-title" className="font-display text-[30px] leading-tight font-semibold">
          {lesson.title}
        </h1>
        <p role="note" className="text-sm text-muted">
          {isBuildOver(build.state)
            ? ""
            : "An early look: the other lessons are still being made. "}
          This lesson was written by an AI and not checked by a person, so an explanation can be
          wrong.
        </p>
      </header>
      {page.data !== undefined ? (
        <LessonBody lesson={page.data} onOpenPaper={(arxivId) => void openPaper(arxivId)} />
      ) : page.error !== null && !page.isPending ? (
        <Failure error={page.error} onRetry={() => void page.refetch()} />
      ) : (
        <p role="status" className="text-muted">
          Loading the lesson…
        </p>
      )}
    </article>
  );
}

function Cancel({ buildId }: { buildId: string }) {
  const client = useQueryClient();
  const [asked, setAsked] = useState(false);
  const [problem, setProblem] = useState<unknown>(null);
  if (!holdsCancelToken(buildId)) {
    return (
      <p className="text-sm text-muted">
        Only the tab that started this build can stop it. It never goes over its maximum; to stop
        all spending at once, delete the key in the Claude Console.
      </p>
    );
  }
  const stop = async () => {
    const token = cancelTokenFor(buildId);
    if (token === null) return;
    setAsked(true);
    setProblem(null);
    try {
      await cancelOwnKeyBuild(buildId, token);
    } catch (error) {
      setAsked(false);
      setProblem(error);
    }
    await client.invalidateQueries({ queryKey: queryKeys.ownKeyBuild(buildId), exact: true });
  };
  return (
    <div className="grid gap-2">
      <p>
        <Button disabled={asked} onClick={() => void stop()}>
          {asked ? "Stopping…" : "Stop this build"}
        </Button>
      </p>
      <p className="text-sm text-muted">
        Anthropic still charges for requests that were already sent.
      </p>
      {problem !== null && (
        <p role="alert" className="text-sm text-bad">
          {userMessage(problem)}
        </p>
      )}
    </div>
  );
}
