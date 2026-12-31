import type { ReactNode } from "react";

/** A paper's title, a concept or a theme, as a text button that opens it in the Inspector. */
export function PickButton({
  children,
  pressed,
  onClick,
  title,
  label,
  className = "",
}: {
  children: ReactNode;
  pressed?: boolean;
  onClick: () => void;
  title?: string;
  /** Its accessible name, when the visible words alone would not say what it opens. */
  label?: string;
  className?: string;
}) {
  return (
    <button
      type="button"
      title={title}
      aria-label={label}
      aria-pressed={pressed}
      onClick={onClick}
      className={`cursor-pointer rounded-control text-left [overflow-wrap:anywhere] text-accent underline decoration-line underline-offset-2 hover:decoration-accent aria-pressed:bg-nova-soft aria-pressed:text-ink ${className}`}
    >
      {children}
    </button>
  );
}
