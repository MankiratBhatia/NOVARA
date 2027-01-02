import { Command } from "cmdk";
import { useMemo, useState } from "react";
import type { LandscapeModel } from "../../data/landscapeModel";
import { conceptDetail, findOnMap, type Found } from "../../data/mapFinder";
import { showConcept, type FilterPatch } from "../../data/mapModel";
import { Button } from "../../design/primitives";
import { Result } from "./Results";
import type { MapView } from "./useMapView";

/** Chooses the second concept of a comparison: every other concept of the map, by name. */
export function ComparePicker({
  without,
  view,
  model,
  onChoose,
  onCancel,
}: {
  /** The concepts that cannot be chosen: the first one, and the present second. */
  without: readonly number[];
  view: MapView;
  model: LandscapeModel;
  onChoose: (id: number, patch: FilterPatch | undefined) => void;
  onCancel: () => void;
}) {
  const [query, setQuery] = useState("");
  const { map } = view;
  const choices = useMemo(() => {
    const left = new Set(without.map((c) => `concept:${String(c)}`));
    if (query.trim() !== "") {
      return findOnMap(query, map, model).concept.filter((f) => !left.has(f.key));
    }
    const hidden = [...map.conceptById.values()].filter((c) => showConcept(map, c) !== null);
    return [...map.concepts, ...hidden]
      .filter((c) => !without.includes(c.id))
      .flatMap((c): Found[] => {
        const patch = showConcept(map, c);
        return [
          {
            kind: "concept",
            key: `concept:${String(c.id)}`,
            title: c.label,
            detail: conceptDetail(c),
            why: null,
            hidden: patch && { by: "your filters", patch },
          },
        ];
      });
  }, [query, map, model, without]);

  return (
    <div
      className="grid gap-2 rounded-card border border-line bg-sunk p-3"
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        e.preventDefault();
        onCancel();
      }}
    >
      <Command label="Compare with which concept?" shouldFilter={false} loop className="grid gap-2">
        {/* The field is named by the command's own label; this is the same words, to see. */}
        <p aria-hidden="true" className="text-sm font-medium">
          Compare with which concept?
        </p>
        <Command.Input
          ref={(el) => {
            el?.focus({ preventScroll: true });
          }}
          value={query}
          maxLength={200}
          onValueChange={setQuery}
          placeholder="Type a name"
          className="min-h-11 w-full rounded-control border border-line-strong bg-surface px-3 text-base text-ink placeholder:text-muted"
        />
        <Command.List label="Concepts" className="max-h-64 overflow-y-auto text-sm">
          <Command.Empty className="px-3 py-2 text-muted">
            No other concept on this map has that name.
          </Command.Empty>
          {choices.map((f) => (
            <Result
              key={f.key}
              value={f.key}
              title={f.title}
              detail={f.detail}
              why={f.why}
              hiddenBy={f.hidden?.by ?? null}
              onSelect={() => {
                onChoose(Number(f.key.slice("concept:".length)), f.hidden?.patch);
              }}
            />
          ))}
        </Command.List>
      </Command>
      <div>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}
