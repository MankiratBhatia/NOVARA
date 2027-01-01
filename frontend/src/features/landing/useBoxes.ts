import { useEffect, useState, type RefObject } from "react";

/** Where an element lies inside its container. A phrase that wraps has a first and a last line. */
export interface Box {
  first: Edges;
  last: Edges;
}
interface Edges {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

/**
 * The boxes of every `[data-box]` element inside `root`, by name, for the lines drawn between
 * them. Measured when the container changes size, when the fonts arrive and when `key` changes.
 * Empty until then, and where nothing can be measured: the lines only repeat what the text says.
 */
export function useBoxes(root: RefObject<HTMLElement | null>, key: string) {
  const [boxes, setBoxes] = useState<Readonly<Record<string, Box>>>({});
  useEffect(() => {
    const container = root.current;
    if (container === null || typeof ResizeObserver === "undefined") return;
    let live = true;
    const measure = () => {
      if (!live) return;
      const origin = container.getBoundingClientRect();
      const edges = (r: DOMRect): Edges => ({
        left: r.left - origin.left,
        right: r.right - origin.left,
        top: r.top - origin.top,
        bottom: r.bottom - origin.top,
      });
      const next: Record<string, Box> = {};
      for (const el of container.querySelectorAll<HTMLElement>("[data-box]")) {
        const lines = [...el.getClientRects()];
        const first = lines[0];
        const last = lines.at(-1);
        if (first !== undefined && last !== undefined && el.dataset.box !== undefined) {
          next[el.dataset.box] = { first: edges(first), last: edges(last) };
        }
      }
      setBoxes(next);
    };
    const observer = new ResizeObserver(measure);
    observer.observe(container);
    if ("fonts" in document) void document.fonts.ready.then(measure);
    return () => {
      live = false;
      observer.disconnect();
    };
  }, [root, key]);
  return boxes;
}
