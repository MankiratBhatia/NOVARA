/**
 * Query definitions: one key and one fetcher per resource, shared by hooks and prefetching.
 */
import { queryOptions } from "@tanstack/react-query";
import { api, unwrap, unwrapAnswer, type ApiClient } from "./client";
import type {
  JobAccepted,
  JobStatus,
  LandscapeCached,
  OwnKeyAccepted,
  OwnKeyBuild,
  OwnKeyOrder,
} from "./types";

export const queryKeys = {
  health: ["health"] as const,
  topics: ["topics"] as const,
  job: (jobId: string) => ["job", jobId] as const,
  landscape: (slug: string, version: number | null) => ["landscape", slug, version] as const,
  graph: (slug: string, version: number | null) => ["graph", slug, version] as const,
  graphEvidence: (slug: string, version: number | null) =>
    ["graph-evidence", slug, version] as const,
  history: (slug: string, version: number | null) => ["history", slug, version] as const,
  course: (slug: string) => ["course", slug] as const,
  journeys: ["journeys"] as const,
  journey: (slug: string) => ["journey", slug] as const,
  journeyLesson: (slug: string, lessonId: string) => ["journey", slug, lessonId] as const,
  ownKeyOptions: ["own-key", "options"] as const,
  ownKeyBuild: (buildId: string) => ["own-key", "build", buildId] as const,
  ownKeyLesson: (buildId: string, lessonId: string) =>
    ["own-key", "build", buildId, lessonId] as const,
  paper: (arxivId: string, insightId: number | null = null) =>
    ["paper", arxivId, insightId] as const,
};

/**
 * Stored documents never change for a given address (a new build is a new version), so reading
 * queries never go stale while the page is open. `version: null` asks for the current version.
 */
const STORED = { staleTime: Infinity, gcTime: 30 * 60_000 } as const;

export function landscapeQuery(slug: string, version: number | null, client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.landscape(slug, version),
    queryFn: ({ signal }) =>
      unwrap(() =>
        client.GET("/api/landscapes/{slug}", {
          params: { path: { slug }, query: version === null ? {} : { version } },
          signal,
        }),
      ),
    ...STORED,
  });
}

export function graphQuery(slug: string, version: number | null, client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.graph(slug, version),
    queryFn: ({ signal }) =>
      unwrap(() =>
        client.GET("/api/landscapes/{slug}/graph", {
          params: { path: { slug }, query: version === null ? {} : { version } },
          signal,
        }),
      ),
    ...STORED,
  });
}

/** The sentence of the paper behind each link of the landscape's graph. */
export function graphEvidenceQuery(slug: string, version: number | null, client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.graphEvidence(slug, version),
    queryFn: ({ signal }) =>
      unwrap(() =>
        client.GET("/api/landscapes/{slug}/graph/evidence", {
          params: { path: { slug }, query: version === null ? {} : { version } },
          signal,
        }),
      ),
    ...STORED,
  });
}

/** The works the landscape's papers cite most, and what each paper says is new. */
export function historyQuery(slug: string, version: number | null, client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.history(slug, version),
    queryFn: ({ signal }) =>
      unwrap(() =>
        client.GET("/api/landscapes/{slug}/history", {
          params: { path: { slug }, query: version === null ? {} : { version } },
          signal,
        }),
      ),
    ...STORED,
  });
}

/** The topic's current concept course (B0). There is one per topic; it has no version query. */
export function courseQuery(slug: string, client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.course(slug),
    queryFn: ({ signal }) =>
      unwrap(() =>
        client.GET("/api/landscapes/{slug}/course", { params: { path: { slug } }, signal }),
      ),
    ...STORED,
  });
}

/** The topics that have a beginner's course (a "journey"). */
export function journeysQuery(client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.journeys,
    queryFn: ({ signal }) => unwrap(() => client.GET("/api/journeys", { signal })),
    ...STORED,
  });
}

/** A beginner's course: its contents page. */
export function journeyQuery(slug: string, client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.journey(slug),
    queryFn: ({ signal }) =>
      unwrap(() => client.GET("/api/journeys/{slug}", { params: { path: { slug } }, signal })),
    ...STORED,
  });
}

/** One lesson of a beginner's course. */
export function journeyLessonQuery(slug: string, lessonId: string, client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.journeyLesson(slug, lessonId),
    queryFn: ({ signal }) =>
      unwrap(() =>
        client.GET("/api/journeys/{slug}/lessons/{lesson_id}", {
          params: { path: { slug, lesson_id: lessonId } },
          signal,
        }),
      ),
    ...STORED,
  });
}

/**
 * One paper's detail, keyed by arXiv id and insight id (R4 5.3). Without an insight id the API
 * answers with the paper's newest usable insight; a quote that names its insight (a graph edge's
 * `evidence_insight_id`, an open problem's `insight_id`) asks for that one and gets its own
 * cache entry. `limit` (see data/paperDetails) bounds how many are in flight at once.
 */
export function paperQuery(
  arxivId: string,
  options: {
    insightId?: number | null;
    client?: ApiClient;
    limit?: <T>(task: () => Promise<T>) => Promise<T>;
  } = {},
) {
  const { insightId = null, client = api, limit = (task) => task() } = options;
  return queryOptions({
    queryKey: queryKeys.paper(arxivId, insightId),
    queryFn: ({ signal }) =>
      limit(() =>
        unwrap(() =>
          client.GET("/api/papers/{arxiv_id}", {
            params: {
              path: { arxiv_id: arxivId },
              ...(insightId === null ? {} : { query: { insight_id: insightId } }),
            },
            signal,
          }),
        ),
      ),
    ...STORED,
  });
}

export function healthQuery(client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => unwrap(() => client.GET("/api/health", { signal })),
    // Health can change when the operator flips Generation Mode; keep it fairly fresh.
    staleTime: 15_000,
  });
}

export function topicsQuery(client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.topics,
    queryFn: ({ signal }) => unwrap(() => client.GET("/api/topics", { signal })),
  });
}

/** A polled job: the status and the `Retry-After` seconds that came with it. */
export interface PolledJob {
  job: JobStatus;
  retryAfter: number | null;
}

/** One poll of `GET /api/jobs/{id}`. The caller owns the interval (see features/build). */
export function jobQuery(jobId: string, client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.job(jobId),
    queryFn: async ({ signal }): Promise<PolledJob> => {
      const answer = await unwrapAnswer(() =>
        client.GET("/api/jobs/{job_id}", { params: { path: { job_id: jobId } }, signal }),
      );
      return { job: answer.data, retryAfter: answer.retryAfter };
    },
    staleTime: 0,
  });
}

/** What `POST /api/landscapes` answered: 200 (a current landscape) or 202 (a job). */
export type CreateOutcome =
  { kind: "cached"; landscape: LandscapeCached } | { kind: "accepted"; job: JobAccepted };

/**
 * Asks for a topic's landscape. The server decides: it answers 200 for a topic (or an alias of
 * one) that already has a current landscape, even while new builds are paused. Never retried.
 * `force_refresh` is always false: the client never asks for a paid rebuild of a stored landscape.
 */
export async function createLandscape(
  topic: string,
  client: ApiClient = api,
): Promise<CreateOutcome> {
  const answer = await unwrapAnswer(() =>
    client.POST("/api/landscapes", { body: { topic, force_refresh: false } }),
  );
  const data = answer.data;
  return answer.status === 200 && "cached" in data
    ? { kind: "cached", landscape: data }
    : { kind: "accepted", job: data as JobAccepted };
}

/** `DELETE /api/jobs/{id}` with the cancel token this tab holds (204 on success). */
export async function cancelJob(
  jobId: string,
  cancelToken: string,
  client: ApiClient = api,
): Promise<void> {
  await unwrap(() =>
    client.DELETE("/api/jobs/{job_id}", {
      params: { path: { job_id: jobId }, header: { "X-Cancel-Token": cancelToken } },
    }),
  );
}

/** Whether a visitor may build a course here with their own key, and what they can choose. */
export function ownKeyOptionsQuery(client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.ownKeyOptions,
    queryFn: ({ signal }) => unwrap(() => client.GET("/api/course-builds/options", { signal })),
    staleTime: 15_000,
  });
}

/**
 * Starts a course build with the visitor's key. A plain call, not a query or a mutation: those
 * keep what they were given in a cache, and the key must stay nowhere. Never retried.
 */
export async function createOwnKeyBuild(
  order: OwnKeyOrder,
  client: ApiClient = api,
): Promise<OwnKeyAccepted> {
  return unwrap(() => client.POST("/api/course-builds", { body: order }));
}

export const isBuildOver = (state: OwnKeyBuild["state"]): boolean =>
  state === "complete" || state === "failed" || state === "cancelled";

/** How a build is going, asked again every few seconds until it is over. */
export function ownKeyBuildQuery(buildId: string, client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.ownKeyBuild(buildId),
    queryFn: ({ signal }) =>
      unwrap(() =>
        client.GET("/api/course-builds/{build_id}", {
          params: { path: { build_id: buildId } },
          signal,
        }),
      ),
    staleTime: 0,
  });
}

/** A lesson that is ready before its course is published. */
export function ownKeyLessonQuery(buildId: string, lessonId: string, client: ApiClient = api) {
  return queryOptions({
    queryKey: queryKeys.ownKeyLesson(buildId, lessonId),
    queryFn: ({ signal }) =>
      unwrap(() =>
        client.GET("/api/course-builds/{build_id}/lessons/{lesson_id}", {
          params: { path: { build_id: buildId, lesson_id: lessonId } },
          signal,
        }),
      ),
    ...STORED,
  });
}

/** Stops a build, with the cancel token this tab holds (204 on success). */
export async function cancelOwnKeyBuild(
  buildId: string,
  cancelToken: string,
  client: ApiClient = api,
): Promise<void> {
  await unwrap(() =>
    client.DELETE("/api/course-builds/{build_id}", {
      params: { path: { build_id: buildId }, header: { "X-Cancel-Token": cancelToken } },
    }),
  );
}
