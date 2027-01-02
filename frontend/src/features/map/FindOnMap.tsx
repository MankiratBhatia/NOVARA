import { useQuery } from "@tanstack/react-query";
import { Command } from "cmdk";
import { Search } from "lucide-react";
import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { graphEvidenceQuery } from "../../api/queries";
import type { LandscapeModel } from "../../data/landscapeModel";
import { findOnMap, recordedNames, type Found, type FoundKind } from "../../data/mapFinder";
import type { Selection } from "../workspace/workspaceUrl";
import { capital } from "./hands";
import { Result, ResultGroup } from "./Results";
import type { MapView } from "./useMapView";

const GROUPS: [FoundKind, string][] = [
  ["concept", "Concepts"],
  ["group", "Groups"],
  ["paper", "Papers"],
];
const MOST = 8;

/** What a result selects, and where it lies on the page. */
function aim({ kind, key }: Found, model: LandscapeModel): { selection: Selection; spot: string } {
  const id = key.slice(kind.length + 1);
  if (kind === "paper") return { selection: { kind, arxivId: id }, spot: key };
  if (kind === "concept") return { selection: { kind, id: Number(id) }, spot: key };
  const theme = model.themeByRank.get(Number(id));
  return { selection: { kind: "theme", rank: Number(id) }, spot: `hand:${String(theme?.id)}` };
}

/**
 * Find on map: names typed here locate a concept, a group or a paper. Typing changes nothing
 * on the map; choosing a result opens it there.
 */
export function FindOnMap({
  slug,
  version,
  view,
  model,
  selected,
}: {
  slug: string;
  version: number | null;
  view: MapView;
  model: LandscapeModel;
  /** The Inspector is open already. */
  selected: boolean;
}) {
  const box = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const asked = useDeferredValue(query.trim());
  // The papers' own words for the concepts: one request for the whole map, on the first search.
  const evidence = useQuery({ ...graphEvidenceQuery(slug, version), enabled: asked !== "" });
  const names = useMemo(() => recordedNames(evidence.data), [evidence.data]);
  const found = useMemo(
    () => findOnMap(asked, view.map, model, names),
    [asked, view.map, model, names],
  );
  const total = GROUPS.reduce((n, [kind]) => n + found[kind].length, 0);
  const shown = open && asked !== "";
  // The library says its list is always open; this one is not.
  useEffect(() => {
    input.current?.setAttribute("aria-expanded", String(shown));
  }, [shown]);

  const choose = (result: Found) => {
    const { selection, spot } = aim(result, model);
    setOpen(false);
    // With the Inspector open already, focus goes on into it; else closing it comes back here.
    if (selected) input.current?.blur();
    view.pick(selection, result.hidden?.patch);
    view.show(spot);
  };

  return (
    <div
      ref={box}
      className="desk-find"
      data-spot="find"
      onBlur={(e) => {
        if (!box.current?.contains(e.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape" && shown) {
          e.preventDefault();
          setOpen(false);
        }
      }}
    >
      <Command label="Find on map" shouldFilter={false} loop>
        <Search size={16} aria-hidden="true" />
        <Command.Input
          ref={input}
          value={query}
          maxLength={200}
          placeholder="Find on map"
          onFocus={() => {
            setOpen(true);
          }}
          onValueChange={(text) => {
            setQuery(text);
            setOpen(true);
          }}
        />
        <Command.List
          label="Found on the map"
          className="desk-results"
          hidden={!shown}
          // A press on the list keeps the focus in the field, so the list stays until it ends.
          onMouseDown={(e) => {
            e.preventDefault();
          }}
        >
          {shown && total === 0 && (
            <Command.Empty className="px-3 py-3 text-muted">
              Nothing on this map has that name. Try part of a title, a method or an arXiv number.
            </Command.Empty>
          )}
          {shown &&
            GROUPS.map(
              ([kind, heading]) =>
                found[kind].length > 0 && (
                  <ResultGroup key={kind} heading={heading}>
                    {found[kind].slice(0, MOST).map((f) => (
                      <Result
                        key={f.key}
                        value={f.key}
                        title={kind === "group" ? capital(f.title) : f.title}
                        detail={f.detail}
                        why={f.why}
                        hiddenBy={f.hidden?.by ?? null}
                        onSelect={() => {
                          choose(f);
                        }}
                      />
                    ))}
                    {found[kind].length > MOST && (
                      <p className="px-3 py-1.5 text-[13px] text-muted">
                        {found[kind].length - MOST} more. Type more of the name to narrow this.
                      </p>
                    )}
                  </ResultGroup>
                ),
            )}
        </Command.List>
      </Command>
      <p role="status" className="sr-only">
        {shown && `${String(total)} found on the map`}
      </p>
    </div>
  );
}
