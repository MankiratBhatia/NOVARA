import type { ReactNode } from "react";

/** A paper's title, a concept or a theme, as a text button that opens it in the Inspector. */
export function PickButton({
  children,
  pressed,
  onClick,
  title,
  className = "",
}: {
  children: ReactNode;
  pressed?: boolean;
  onClick: () => void;
  title?: string;
  className?: string;
}) {
  return (
    <button
      type="button"
      title={title}
      aria-pressed={pressed}
      onClick={onClick}
      className={`cursor-pointer rounded-control text-left [overflow-wrap:anywhere] text-accent underline decoration-line underline-offset-2 hover:decoration-accent aria-pressed:bg-nova-soft aria-pressed:text-ink ${className}`}
    >
      {children}
    </button>
  );
}
