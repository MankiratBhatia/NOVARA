/**
 * Records API responses from a locally running backend into fixtures/api/ for tests.
 *
 *   node scripts/record-fixtures.ts [--base http://127.0.0.1:8000] [--landscapes | --history | --journeys | --name <n>…]
 *
 * With no flag it records the named recordings below and then every stored landscape's reading
 * set and beginner's course; `--landscapes` records only the reading set, `--history` only the
 * Timeline's part of it (and the cited works' papers that have no recording yet), `--journeys` only
 * the courses (and the papers they quote that have no recording yet) and `--name` only the named
 * recordings, so the others stay as they are.
 *
 * GET requests only, to a loopback address only, so a recording can never create a job or
 * spend anything. The fixtures are real responses: tests replay them (MSW in Vitest,
 * page.route in Playwright) instead of hand-writing API bodies.
 */
import { existsSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";

export interface RecordedResponse {
  name: string;
  recorded_at: string;
  request: { method: "GET"; path: string };
  status: number;
  content_type: string;
  headers: Record<string, string>;
  body: unknown;
}

/** name → path. Each one is a plain GET; expected statuses are noted for the reader. */
export const RECORDINGS: Record<string, string> = {
  health: "/api/health", // 200, Development Mode: generation unavailable
  topics: "/api/topics", // 200, the stored landscapes
  journeys: "/api/journeys", // 200, the topics with a beginner's course
  "landscape-not-found": "/api/landscapes/no-such-topic-recorded", // 404 LANDSCAPE_NOT_FOUND
  "invalid-version": "/api/landscapes/rag?version=0", // 422 INVALID_REQUEST
  "paper-invalid-id": "/api/papers/not-an-arxiv-id", // 404 or 422, whatever the API says
  "course-not-found": "/api/landscapes/no-such-topic-recorded/course", // 404 COURSE_NOT_FOUND
};

/**
 * Recorded only when named: `journeys-none` is `/api/journeys` of an API over an empty, migrated
 * database (`--base` its address), so tests can open a topic that has no beginner's course.
 */
export const ON_REQUEST: Record<string, string> = { "journeys-none": "/api/journeys" };

const KEPT_HEADERS = ["retry-after"];
const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]"]);

export function assertLoopback(base: string): URL {
  const url = new URL(base);
  if (!LOOPBACK.has(url.hostname)) {
    throw new Error(`refusing to record from ${url.origin}: only a local API may be recorded`);
  }
  return url;
}

async function record(base: URL, name: string, path: string): Promise<RecordedResponse> {
  const response = await fetch(new URL(path, base), {
    method: "GET",
    // A redirect could lead off the loopback host; refuse instead of following it.
    redirect: "error",
    headers: { Accept: "application/json, application/problem+json" },
  });
  const headers: Record<string, string> = {};
  for (const key of KEPT_HEADERS) {
    const value = response.headers.get(key);
    if (value !== null) headers[key] = value;
  }
  return {
    name,
    recorded_at: new Date().toISOString(),
    request: { method: "GET", path },
    status: response.status,
    content_type: (response.headers.get("content-type") ?? "").split(";")[0] ?? "",
    headers,
    body: (await response.json()) as unknown,
  };
}

/** A recording's file name: the name, with the `/` of an old-style arXiv id made safe. */
export function fileName(name: string): string {
  return `${name.replace(/[^A-Za-z0-9._-]/g, "_")}.json`;
}

/** The arXiv ids of a landscape document's papers, in document order, each once. */
export function paperIds(landscape: unknown): string[] {
  const papers = (landscape as { papers?: { paper_id?: unknown }[] }).papers ?? [];
  const ids = papers.map((p) => p.paper_id).filter((id): id is string => typeof id === "string");
  return [...new Set(ids)];
}

/**
 * The arXiv ids a course quotes (every lesson level's evidence and every concept's), each once.
 * Most are stored papers that are not on the map, which a quote card still opens.
 */
export function coursePaperIds(course: unknown): string[] {
  type Evidence = { paper_id?: unknown }[] | undefined;
  const c = course as {
    lessons?: { levels?: { evidence?: Evidence }[] }[];
    concepts?: { evidence?: Evidence }[];
  };
  const evidence = [
    ...(c.lessons ?? []).flatMap((l) => (l.levels ?? []).flatMap((v) => v.evidence ?? [])),
    ...(c.concepts ?? []).flatMap((k) => k.evidence ?? []),
  ];
  const ids = evidence.map((e) => e.paper_id).filter((id): id is string => typeof id === "string");
  return [...new Set(ids)];
}

/**
 * The reading set of every stored landscape: `/api/topics` names them; for each, the document,
 * its graph, the sentences behind the graph's links, its history and its course
 * (fixtures/api/landscapes/), then every paper on the map, cited by it or quoted by the course
 * (fixtures/api/papers/). GET only, like everything else here.
 */
export function landscapeRecordings(slug: string): Record<string, string> {
  const at = `/api/landscapes/${encodeURIComponent(slug)}`;
  return {
    [`landscape-${slug}`]: at,
    [`graph-${slug}`]: `${at}/graph`,
    [`evidence-${slug}`]: `${at}/graph/evidence`,
    [`history-${slug}`]: `${at}/history`,
    [`course-${slug}`]: `${at}/course`,
  };
}

/** The arXiv ids of the works a map's papers cite most, where NOVARA holds the abstract. */
export function citedPaperIds(history: unknown): string[] {
  const works = (history as { cited_works?: { arxiv_id?: unknown }[] }).cited_works ?? [];
  return works.map((w) => w.arxiv_id).filter((id): id is string => typeof id === "string");
}

async function save(dir: URL, recorded: RecordedResponse, label: string): Promise<void> {
  await mkdir(dir, { recursive: true });
  const file = fileName(recorded.name);
  await writeFile(new URL(file, dir), JSON.stringify(recorded, null, 2) + "\n");
  console.log(`${String(recorded.status)}  ${recorded.request.path}  →  ${label}${file}`);
}

async function recordLandscapes(base: URL, root: URL, historyOnly = false): Promise<void> {
  const topics = await record(base, "topics", "/api/topics");
  if (topics.status !== 200 || !Array.isArray(topics.body)) {
    throw new Error(`/api/topics answered ${String(topics.status)}; nothing recorded`);
  }
  const papers = new Set<string>();
  for (const topic of topics.body as { slug: string }[]) {
    for (const [name, path] of Object.entries(landscapeRecordings(topic.slug))) {
      if (historyOnly && !name.startsWith("history-")) continue;
      const recorded = await record(base, name, path);
      await save(new URL("landscapes/", root), recorded, "fixtures/api/landscapes/");
      if (name.startsWith("landscape-")) for (const id of paperIds(recorded.body)) papers.add(id);
      if (name.startsWith("history-"))
        for (const id of citedPaperIds(recorded.body)) papers.add(id);
      if (name.startsWith("course-") && recorded.status === 200)
        for (const id of coursePaperIds(recorded.body)) papers.add(id);
    }
  }
  const dir = new URL("papers/", root);
  for (const id of [...papers].sort()) {
    if (historyOnly && existsSync(new URL(fileName(`paper-${id}`), dir))) continue;
    const recorded = await record(base, `paper-${id}`, `/api/papers/${encodeURIComponent(id)}`);
    await save(dir, recorded, "fixtures/api/papers/");
  }
}

/** The paths of a beginner's course: its contents, then each lesson the contents name. */
export function journeyRecordings(slug: string, outline: unknown): Record<string, string> {
  const at = `/api/journeys/${encodeURIComponent(slug)}`;
  const lessons = (outline as { lessons?: { id?: unknown }[] }).lessons ?? [];
  const ids = lessons.map((l) => l.id).filter((id): id is string => typeof id === "string");
  return {
    [`journey-${slug}`]: at,
    ...Object.fromEntries(
      ids.map((id) => [`journey-${slug}-${id}`, `${at}/lessons/${encodeURIComponent(id)}`]),
    ),
  };
}

/** The arXiv ids a course's lesson quotes. */
export function journeyPaperIds(lesson: unknown): string[] {
  const blocks = (lesson as { blocks?: { paper_id?: unknown }[] }).blocks ?? [];
  const ids = blocks.map((b) => b.paper_id).filter((id): id is string => typeof id === "string");
  return [...new Set(ids)];
}

/** Every beginner's course (fixtures/api/journeys/) and the papers it quotes. GET only. */
async function recordJourneys(base: URL, root: URL): Promise<void> {
  const list = await record(base, "journeys", "/api/journeys");
  if (list.status !== 200 || !Array.isArray(list.body)) {
    throw new Error(`/api/journeys answered ${String(list.status)}; nothing recorded`);
  }
  const papers = new Set<string>();
  for (const { slug } of list.body as { slug: string }[]) {
    const outline = await record(base, "outline", `/api/journeys/${encodeURIComponent(slug)}`);
    for (const [name, path] of Object.entries(journeyRecordings(slug, outline.body))) {
      const recorded = await record(base, name, path);
      await save(new URL("journeys/", root), recorded, "fixtures/api/journeys/");
      for (const id of journeyPaperIds(recorded.body)) papers.add(id);
    }
  }
  const dir = new URL("papers/", root);
  for (const id of [...papers].sort()) {
    if (existsSync(new URL(fileName(`paper-${id}`), dir))) continue;
    const recorded = await record(base, `paper-${id}`, `/api/papers/${encodeURIComponent(id)}`);
    await save(dir, recorded, "fixtures/api/papers/");
  }
}

async function main(): Promise<void> {
  const flag = process.argv.indexOf("--base");
  const base = assertLoopback(flag >= 0 ? (process.argv[flag + 1] ?? "") : "http://127.0.0.1:8000");
  // `--name <name>` (repeatable) records only those named recordings.
  const names = process.argv.flatMap((arg, i) => (process.argv[i - 1] === "--name" ? [arg] : []));
  const outDir = new URL("../fixtures/api/", import.meta.url);
  await mkdir(outDir, { recursive: true });
  const only = (flag: string) => process.argv.includes(flag);
  if (!only("--landscapes") && !only("--history") && !only("--journeys")) {
    const wanted = names.length > 0 ? { ...RECORDINGS, ...ON_REQUEST } : RECORDINGS;
    for (const [name, path] of Object.entries(wanted)) {
      if (names.length > 0 && !names.includes(name)) continue;
      await save(outDir, await record(base, name, path), "fixtures/api/");
    }
  }
  if (names.length === 0 && !only("--journeys")) {
    await recordLandscapes(base, outDir, only("--history"));
  }
  if (names.length === 0 && !only("--landscapes") && !only("--history")) {
    await recordJourneys(base, outDir);
  }
}

if (import.meta.url === `file://${process.argv[1] ?? ""}`) {
  await main();
}
