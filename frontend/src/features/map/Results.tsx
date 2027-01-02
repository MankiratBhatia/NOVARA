import { Command } from "cmdk";
import type { ReactNode } from "react";

const GROUP =
  "[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pt-2.5 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:text-[13px] [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-muted";

/** A titled run of results in a search box's list. */
export function ResultGroup({ heading, children }: { heading: string; children: ReactNode }) {
  return (
    <Command.Group heading={heading} className={GROUP}>
      {children}
    </Command.Group>
  );
}

/** One result: its name, what it is, why it matched and what hides it now. */
export function Result({
  value,
  title,
  detail,
  why,
  hiddenBy,
  onSelect,
}: {
  value: string;
  title: string;
  detail: string;
  why: string | null;
  hiddenBy: string | null;
  onSelect: () => void;
}) {
  return (
    <Command.Item
      value={value}
      onSelect={onSelect}
      className="grid cursor-pointer gap-0.5 rounded-control px-3 py-2 text-ink aria-selected:bg-surface-2"
    >
      <span className="leading-snug [overflow-wrap:anywhere]">{title}</span>
      <span className="text-[13px] [overflow-wrap:anywhere] text-muted">
        {detail}
        {why !== null && ` · ${why}`}
      </span>
      {hiddenBy !== null && (
        <span className="text-[13px] text-nova-ink">
          Hidden by {hiddenBy}. Choosing it shows it again.
        </span>
      )}
    </Command.Item>
  );
}
