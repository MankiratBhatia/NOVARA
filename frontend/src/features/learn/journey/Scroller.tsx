import type { ReactNode } from "react";

/** A wide drawing, table or formula: it scrolls inside its own box, by keyboard too. */
export function Scroller({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={label} tabIndex={0} className="min-w-0 overflow-x-auto">
      {children}
    </div>
  );
}
