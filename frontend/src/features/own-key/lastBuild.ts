/**
 * The course build this browser started last, so that a visitor who closed the page finds it
 * again. Its address and topic only: the key and the cancel token are never stored.
 */
import { BROWSER, type Store } from "../../lib/storage";
import { isJobId } from "../build/jobStatus";

const KEY = "novara:own-build:v1";

export interface LastBuild {
  id: string;
  topic: string;
}

export function readLastBuild(store: Store = BROWSER): LastBuild | null {
  try {
    const value = JSON.parse(store.read(KEY) ?? "null") as { id?: unknown; topic?: unknown } | null;
    const { id, topic } = value ?? {};
    if (typeof id !== "string" || !isJobId(id)) return null;
    return typeof topic === "string" && topic.length <= 1000 ? { id, topic } : null;
  } catch {
    return null;
  }
}

export function rememberLastBuild(build: LastBuild, store: Store = BROWSER): void {
  store.write(KEY, JSON.stringify(build));
}
