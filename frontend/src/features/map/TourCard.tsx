import { useEffect, useRef, type ReactNode } from "react";
import { Button } from "../../design/primitives";

/**
 * One step of a guided route: a card at the foot of the window and a ring around the thing it is
 * about, found by `data-spot` beside the card. The page behind it stays usable.
 */
export function TourCard({
  label,
  word = "Step",
  at,
  of,
  spot,
  narrowSpot,
  wideOnly,
  title,
  children,
  onGo,
  onEnd,
  endLabel,
  action,
}: {
  /** The card's accessible name. */
  label: string;
  word?: string;
  at: number;
  of: number;
  spot: string;
  /** What it points at where `wideOnly` is not shown. */
  narrowSpot?: string;
  /** Selects the part of the page that only a wide one has. */
  wideOnly: string;
  title: string;
  children: ReactNode;
  onGo: (at: number) => void;
  onEnd: () => void;
  endLabel: string;
  /** Instead of Next on the last step, or beside it. */
  action?: ReactNode;
}) {
  const card = useRef<HTMLElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const page = card.current?.parentElement;
    if (page == null) return;
    const wide = page.querySelector(wideOnly);
    const narrow = wide !== null && getComputedStyle(wide).display === "none";
    const name = narrow ? (narrowSpot ?? spot) : spot;
    const el = page.querySelector<HTMLElement>(`[data-spot="${CSS.escape(name)}"]`);
    if (el === null) return;
    el.dataset.tour = "";
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ block: narrow ? "start" : "center", behavior: still ? "auto" : "smooth" });
    return () => {
      delete el.dataset.tour;
    };
  }, [spot, narrowSpot, wideOnly, at]);

  // Into the card at the start, and back to it when the button that was pressed is gone.
  useEffect(() => {
    if (!card.current?.contains(document.activeElement)) {
      heading.current?.focus({ preventScroll: true });
    }
  }, [at]);

  return (
    <section
      ref={card}
      aria-label={label}
      className="desk-tour"
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        e.preventDefault();
        onEnd();
      }}
    >
      <div aria-live="polite" className="grid gap-1">
        <p className="text-[13px] text-muted">
          {word} {at + 1} of {of}
        </p>
        <h3 ref={heading} tabIndex={-1}>
          {title}
        </h3>
        {children}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {at > 0 && (
          <Button
            size="sm"
            onClick={() => {
              onGo(at - 1);
            }}
          >
            Back
          </Button>
        )}
        {at < of - 1 && (
          <Button
            key="next"
            size="sm"
            variant="primary"
            onClick={() => {
              onGo(at + 1);
            }}
          >
            Next
          </Button>
        )}
        {action}
        <Button size="sm" variant="ghost" onClick={onEnd}>
          {endLabel}
        </Button>
      </div>
    </section>
  );
}
