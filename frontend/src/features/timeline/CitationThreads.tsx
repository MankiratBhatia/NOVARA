import { useLayoutEffect, useRef, useState } from "react";
import type { MapCitation } from "../../api/types";
import { measure, type Spots } from "../map/spots";
import { arc } from "./arc";
import { lineSpot } from "./names";

/**
 * A thread from each paper to each one it cites, over the line of years. The story below says the
 * same in words, so they are hidden from assistive technology. The threads of the paper pointed
 * at or opened are pulled tight: solid to what it cites, dashed from what cites it.
 */
export function CitationThreads({
  links,
  active,
}: {
  links: readonly MapCitation[];
  active: string | null;
}) {
  const svg = useRef<SVGSVGElement>(null);
  const [spots, setSpots] = useState<Spots>(() => new Map());
  useLayoutEffect(() => {
    // Its own parent: a ref held by the parent is not set yet when both appear at once.
    const el = svg.current?.parentElement;
    if (el == null) return;
    const update = () => {
      setSpots(measure(el));
    };
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => {
      observer.disconnect();
    };
  }, [links]);

  const drawn = links.flatMap(({ citing, cited }) => {
    const from = spots.get(lineSpot(citing));
    const to = spots.get(lineSpot(cited));
    if (from === undefined || to === undefined) return [];
    const kind = citing === active ? "cites" : cited === active ? "cited" : "slack";
    return [{ id: `${citing} ${cited}`, kind, d: arc(from, to) }];
  });
  return (
    <svg
      ref={svg}
      className="line-threads"
      aria-hidden="true"
      focusable="false"
      data-busy={drawn.some((t) => t.kind !== "slack") || undefined}
    >
      {drawn.map((t) => (
        <path key={t.id} className={`line-${t.kind}`} d={t.d} />
      ))}
    </svg>
  );
}
