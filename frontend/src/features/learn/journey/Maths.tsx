import { createElement, type ReactNode } from "react";
import type { JourneyMath, MathNode } from "../../../api/types";

/**
 * One MathML element, built as a React element: the API sends a tree of known tags (its schema
 * allows no other), so no markup is ever injected.
 */
function element(node: MathNode, key?: number): ReactNode {
  // The only spaces the API sends are thin ones, between two factors.
  const attributes = node.tag === "mspace" ? { key, width: "0.1667em" } : { key };
  return createElement(node.tag, attributes, node.text, ...node.children.map(element));
}

/** A formula or a symbol; a screen reader hears its source text. */
export function Maths({ math }: { math: JourneyMath }) {
  return createElement(
    "math",
    { role: "math", "aria-label": math.source },
    ...math.tree.children.map(element),
  );
}
