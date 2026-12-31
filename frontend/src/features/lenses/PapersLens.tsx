import { Download } from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import type { LandscapePaper } from "../../api/types";
import { csvHref, toCsv } from "../../data/csv";
import type { GraphModel } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import { roleName } from "../../data/roles";
import { buttonClass, themeSwatch } from "../../design/classes";
import { Swatch } from "../../design/primitives";
import { Scroller } from "../learn/journey/Scroller";
import { arxivUrl } from "../workspace/workspaceUrl";
import type { LensProps } from "./lensProps";
import { PickButton } from "./PickButton";

type Sort = "rank" | "newest" | "oldest" | "title" | "theme";
const SORTS: Record<Sort, string> = {
  rank: "Best match first",
  newest: "Newest first",
  oldest: "Oldest first",
  title: "Title, A to Z",
  theme: "Theme",
};

const CONTROL =
  "h-[34px] w-full min-w-0 rounded-control border border-line bg-surface px-2 text-sm text-ink";

/** Columns a phone leaves out; what they hold is under the title there. */
const WIDE_ONLY = "max-[719px]:hidden";

function Field({ label, children }: { label: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="grid min-w-0 gap-1">
      <label htmlFor={id} className="text-[13px] text-muted">
        {label}
      </label>
      {children(id)}
    </div>
  );
}

function compare(sort: Sort, model: LandscapeModel) {
  const theme = (p: LandscapePaper) => model.themeById.get(p.theme_id)?.rank ?? Infinity;
  const date = (p: LandscapePaper) => p.published_at ?? "";
  return (a: LandscapePaper, b: LandscapePaper): number => {
    const byRank = a.rank - b.rank;
    switch (sort) {
      case "rank":
        return byRank;
      case "title":
        return a.title.localeCompare(b.title, "en") || byRank;
      case "theme":
        return theme(a) - theme(b) || a.theme_rank - b.theme_rank;
      case "newest":
      case "oldest": {
        // An undated paper goes last in both directions.
        if (date(a) === "" || date(b) === "") {
          return Number(date(a) === "") - Number(date(b) === "") || byRank;
        }
        const ascending = date(a) < date(b) ? -1 : date(a) > date(b) ? 1 : 0;
        return (sort === "oldest" ? ascending : -ascending) || byRank;
      }
    }
  };
}

/** The names of the concepts the map says this paper introduces. */
function introduced(paperId: string, graph: GraphModel): string[] {
  return (graph.conceptsByPaper.get(paperId) ?? [])
    .filter((l) => l.relation === "INTRODUCES")
    .map((l) => graph.conceptById.get(l.conceptId)?.label ?? "");
}

/** Every word typed must be in the title, the arXiv id or one of the paper's concepts. */
function matches(paper: LandscapePaper, words: readonly string[], graph: GraphModel): boolean {
  const labels = (graph.conceptsByPaper.get(paper.paper_id) ?? []).map(
    (l) => graph.conceptById.get(l.conceptId)?.label ?? "",
  );
  const text = [paper.title, paper.paper_id, ...labels].join("\n").toLowerCase();
  return words.every((w) => text.includes(w));
}

/**
 * The Papers table: every selected paper with its year, theme, kind and what it introduces.
 * The year is the workspace's own filter (in the address); search, theme and order are this
 * table's. The download holds exactly the rows shown.
 */
export function PapersLens({ model, graph, params, selection, select, setParams }: LensProps) {
  const [query, setQuery] = useState("");
  const [theme, setTheme] = useState<number | null>(null);
  const [sort, setSort] = useState<Sort>("rank");

  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const themeId = theme === null ? null : model.themeByRank.get(theme)?.id;
  const rows = model.doc.papers
    .filter((p) => params.year === null || p.year === params.year)
    .filter((p) => theme === null || p.theme_id === themeId)
    .filter((p) => matches(p, words, graph))
    .sort(compare(sort, model));
  const total = model.doc.papers.length;
  // A year from the address may have no paper here; it is still listed, so the control is true.
  const years = [
    ...new Set([...model.years.map((y) => y.year), ...(params.year === null ? [] : [params.year])]),
  ];
  years.sort((a, b) => b - a);

  const csv = toCsv([
    ["Rank", "Title", "Year", "Theme", "Kind", "Introduces", "arXiv id", "Address"],
    ...rows.map((p) => [
      p.rank,
      p.title,
      p.year,
      model.themeById.get(p.theme_id)?.title ?? null,
      roleName(p.role),
      introduced(p.paper_id, graph).join("; "),
      `arXiv:${p.paper_id}`,
      arxivUrl(p.paper_id),
    ]),
  ]);

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <form
        role="search"
        aria-label="Papers"
        onSubmit={(e) => {
          e.preventDefault();
        }}
        className="grid grid-cols-2 gap-3 min-[720px]:grid-cols-4"
      >
        <Field label="Search titles and concepts">
          {(id) => (
            <input
              id={id}
              type="search"
              value={query}
              maxLength={200}
              autoComplete="off"
              onChange={(e) => {
                setQuery(e.target.value);
              }}
              className={CONTROL}
            />
          )}
        </Field>
        <Field label="Theme">
          {(id) => (
            <select
              id={id}
              value={theme ?? ""}
              onChange={(e) => {
                setTheme(e.target.value === "" ? null : Number(e.target.value));
              }}
              className={CONTROL}
            >
              <option value="">All themes</option>
              {model.themes.map((t) => (
                <option key={t.id} value={t.rank}>
                  {model.shortTitle.get(t.id) ?? t.title}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Year">
          {(id) => (
            <select
              id={id}
              value={params.year ?? ""}
              onChange={(e) => {
                setParams({ year: e.target.value === "" ? null : Number(e.target.value) });
              }}
              className={CONTROL}
            >
              <option value="">All years</option>
              {years.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Order">
          {(id) => (
            <select
              id={id}
              value={sort}
              onChange={(e) => {
                setSort(e.target.value as Sort);
              }}
              className={CONTROL}
            >
              {Object.entries(SORTS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
      </form>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p role="status" className="text-sm text-muted">
          {rows.length === total
            ? `${String(total)} papers`
            : `${String(rows.length)} of ${String(total)} papers`}
        </p>
        {rows.length > 0 && (
          <a
            href={csvHref(csv)}
            download="novara-papers.csv"
            className={buttonClass("secondary", "sm")}
          >
            <Download size={14} aria-hidden="true" />
            Download these as CSV
          </a>
        )}
      </div>

      {rows.length === 0 ? (
        <p>No paper matches. Clear the search or a filter to see more.</p>
      ) : (
        <Scroller label="Papers table">
          <table className="w-full border-collapse text-sm">
            <caption className="sr-only">Papers in this landscape</caption>
            <thead>
              <tr className="border-b border-line text-left text-muted">
                <th scope="col" className="py-2 pr-3 font-medium">
                  Paper
                </th>
                {["Year", "Theme", "Kind", "Introduces"].map((name) => (
                  <th key={name} scope="col" className={`py-2 pr-3 font-medium ${WIDE_ONLY}`}>
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => {
                const t = model.themeById.get(p.theme_id);
                const names = introduced(p.paper_id, graph);
                const active = selection?.kind === "paper" && selection.arxivId === p.paper_id;
                const themeName = t === undefined ? null : (model.shortTitle.get(t.id) ?? t.title);
                const cell = `py-2.5 pr-3 align-top ${WIDE_ONLY}`;
                return (
                  <tr
                    key={p.paper_id}
                    className={`border-b border-line ${active ? "bg-nova-soft" : ""}`}
                  >
                    <th scope="row" className="py-2.5 pr-3 text-left align-top font-normal">
                      <PickButton
                        pressed={active}
                        onClick={() => {
                          select({ kind: "paper", arxivId: p.paper_id });
                        }}
                      >
                        {p.title}
                      </PickButton>
                      {/* A phone has room for one column: the other cells follow the title. */}
                      <span className="block text-[13px] text-muted min-[720px]:hidden">
                        {[
                          p.year ?? "Year not stated",
                          themeName,
                          roleName(p.role),
                          names.length === 0 ? null : `Introduces ${names.join(", ")}`,
                        ]
                          .filter((part) => part !== null)
                          .join(" · ")}
                      </span>
                      {!p.usable && (
                        <span className="block text-[13px] text-muted">
                          NOVARA has no extracted facts for this paper.
                        </span>
                      )}
                    </th>
                    <td className={`${cell} tabular-nums`}>{p.year ?? "Not stated"}</td>
                    <td className={cell}>
                      {t !== undefined && (
                        <span className="flex items-baseline gap-1.5" title={t.title}>
                          <Swatch className={themeSwatch(t.rank)} />
                          <span className="break-words">{themeName}</span>
                        </span>
                      )}
                    </td>
                    <td className={cell}>{roleName(p.role)}</td>
                    <td className={`${cell} break-words`}>
                      {names.length === 0 ? (
                        <span className="text-muted">None on the map</span>
                      ) : (
                        names.join(", ")
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Scroller>
      )}
    </div>
  );
}
