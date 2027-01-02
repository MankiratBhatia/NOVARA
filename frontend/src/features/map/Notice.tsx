import type { ReactNode } from "react";
import { Button } from "../../design/primitives";

/** What a filter keeps out of sight, and the one step that brings it back. */
export function Notice({
  children,
  action,
  onAction,
}: {
  children: ReactNode;
  action?: string;
  onAction?: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-card bg-nova-soft px-3.5 py-2.5 text-sm text-ink">
      <p className="min-w-0 flex-1 basis-40">{children}</p>
      {action !== undefined && (
        <Button size="sm" onClick={onAction}>
          {action}
        </Button>
      )}
    </div>
  );
}
