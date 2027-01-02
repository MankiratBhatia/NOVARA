import { useEffect, useRef } from "react";
import type { MapConcept } from "../../data/mapModel";
import { Button } from "../../design/primitives";
import type { TourStep } from "./tourSteps";

/**
 * One step of the tour: a card at the foot of the window and a ring around the thing it is
 * about. The map behind it stays usable, and nothing is selected until the last step is taken up.
 */
export function MapTour({
  steps,
  at,
  onGo,
  onEnd,
  onOpen,
}: {
  steps: readonly TourStep[];
  at: number;
  onGo: (at: number) => void;
  onEnd: () => void;
  onOpen: (concept: MapConcept) => void;
}) {
  const card = useRef<HTMLElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const step = steps[at];
  const { spot, narrowSpot } = step ?? {};

  useEffect(() => {
    const page = card.current?.parentElement;
    if (page == null || spot === undefined) return;
    const threads = page.querySelector(".desk-threads");
    const narrow = threads !== null && getComputedStyle(threads).display === "none";
    const name = narrow ? (narrowSpot ?? spot) : spot;
    const el = page.querySelector<HTMLElement>(`[data-spot="${CSS.escape(name)}"]`);
    if (el === null) return;
    el.dataset.tour = "";
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ block: narrow ? "start" : "center", behavior: still ? "auto" : "smooth" });
    return () => {
      delete el.dataset.tour;
    };
  }, [spot, narrowSpot, at]);

  // Into the card at the start, and back to it when the button that was pressed is gone.
  useEffect(() => {
    if (!card.current?.contains(document.activeElement)) {
      heading.current?.focus({ preventScroll: true });
    }
  }, [at]);

  if (step === undefined) return null;
  const { open } = step;
  return (
    <section
      ref={card}
      aria-label="Tour of this map"
      className="desk-tour"
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        e.preventDefault();
        onEnd();
      }}
    >
      <div aria-live="polite" className="grid gap-1">
        <p className="text-[13px] text-muted">
          Step {at + 1} of {steps.length}
        </p>
        <h3 ref={heading} tabIndex={-1}>
          {step.title}
        </h3>
        <p className="[overflow-wrap:anywhere]">{step.text}</p>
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
        {at < steps.length - 1 ? (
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
        ) : (
          open !== undefined && (
            <Button
              key="open"
              size="sm"
              variant="primary"
              className="max-w-full"
              onClick={() => {
                onOpen(open);
              }}
            >
              <span className="truncate">Open {open.label}</span>
            </Button>
          )
        )}
        <Button size="sm" variant="ghost" onClick={onEnd}>
          End tour
        </Button>
      </div>
    </section>
  );
}
