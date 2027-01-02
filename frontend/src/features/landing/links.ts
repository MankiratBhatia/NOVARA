import { arxivUrl, DEFAULT_LENS, EMPTY_PARAMS, workspaceHref } from "../workspace/workspaceUrl";
import { ATTENTION_PAPER } from "./data/lesson";

/** Every destination of the page, built by the app's own helpers. */
export const ATLAS = "/atlas";
export const TRANSFORMERS = workspaceHref("transformers", DEFAULT_LENS, EMPTY_PARAMS);
export const RAG = workspaceHref("rag", DEFAULT_LENS, EMPTY_PARAMS);
export const learnHref = (slug: string) => workspaceHref(slug, DEFAULT_LENS, EMPTY_PARAMS);
export const mapHref = (slug: string) => workspaceHref(slug, "map", EMPTY_PARAMS);
export const ATTENTION_URL = arxivUrl(ATTENTION_PAPER.id) ?? "https://arxiv.org/";
