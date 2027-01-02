import type { MapConcept } from "../../data/mapModel";
import { Button } from "../../design/primitives";
import { TourCard } from "./TourCard";
import type { TourStep } from "./tourSteps";

/** The Map's tour. Nothing is selected until the last step is taken up. */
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
  const step = steps[at];
  if (step === undefined) return null;
  const { open } = step;
  return (
    <TourCard
      label="Tour of this map"
      at={at}
      of={steps.length}
      spot={step.spot}
      narrowSpot={step.narrowSpot}
      wideOnly=".desk-threads"
      title={step.title}
      onGo={onGo}
      onEnd={onEnd}
      endLabel="End tour"
      action={
        at === steps.length - 1 &&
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
      }
    >
      <p className="[overflow-wrap:anywhere]">{step.text}</p>
    </TourCard>
  );
}
