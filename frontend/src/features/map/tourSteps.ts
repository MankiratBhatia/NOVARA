import { kindName } from "../../data/graphModel";
import type { LandscapeModel } from "../../data/landscapeModel";
import type { MapConcept, MapModel } from "../../data/mapModel";
import { count } from "../../lib/count";
import { capital } from "./hands";

export interface TourStep {
  title: string;
  text: string;
  /** What it points at, by `data-spot`. */
  spot: string;
  /** What it points at on a narrow desk, where the sheets lie far from the tags. */
  narrowSpot?: string;
  /** The concept whose papers are pulled out for the step. Nothing is selected. */
  pull?: number;
  /** The concept the last step offers to open. */
  open?: MapConcept;
}

/** A concept with a few papers shows a link best: the smallest with three, else the largest. */
function example(map: MapModel): MapConcept | undefined {
  const few = map.shared.filter((c) => c.paperIds.length >= 3);
  return few.at(-1) ?? map.shared[0] ?? map.single[0];
}

/**
 * The tour of this map, made from what is on it now: its largest group, one of its concepts and
 * one of its flags. A step whose thing is not there is left out; an empty map has no tour.
 */
export function tourSteps(map: MapModel, model: LandscapeModel): TourStep[] {
  const inView = new Set(map.paperIds);
  const [group] = model.themes
    .map((theme) => ({
      theme,
      size: (model.papersByTheme.get(theme.id) ?? []).filter((p) => inView.has(p.paper_id)).length,
    }))
    .sort((a, b) => b.size - a.size);
  if (group === undefined || group.size === 0) return [];

  const steps: TourStep[] = [
    {
      title: "Sheets and groups",
      text: `Each sheet is one paper, with its year. This group, ${capital(
        model.shortTitle.get(group.theme.id) ?? group.theme.title,
      )}, holds ${count(group.size, "paper")}. Papers in a group read alike; the oldest is on the left.`,
      spot: `hand:${String(group.theme.id)}`,
    },
  ];
  const concept = example(map);
  const shared = concept !== undefined && concept.paperIds.length > 1;
  if (concept !== undefined && shared) {
    const spot = `concept:${String(concept.id)}`;
    const papers = count(concept.paperIds.length, "paper");
    steps.push(
      {
        title: "Ideas that papers share",
        text: `A tag is an idea that two papers or more are linked to. ${concept.label} is a ${kindName(
          concept.kind,
        ).toLowerCase()}, and ${papers} here are linked to it.`,
        spot,
      },
      {
        title: "Which papers are linked",
        text: `Choosing ${concept.label} lifts its ${papers} out of their groups. On a wide screen an orange thread ties each one to it.`,
        spot,
        narrowSpot: `paper:${concept.paperIds[0] ?? ""}`,
        pull: concept.id,
      },
    );
  }
  const flag = map.single[0];
  const flagged = flag?.paperIds[0];
  if (flag !== undefined && flagged !== undefined) {
    steps.push({
      title: "A flag on a sheet",
      text: `This paper has an idea that no other paper here is linked to, such as ${flag.label}. Choose the sheet to see what the paper is linked to.`,
      spot: `paper:${flagged}`,
    });
  }
  steps.push({
    title: "Find one thing",
    text: "Type a paper, an idea, a group or an arXiv number. The buttons beside the field leave out a type of idea or keep one year.",
    spot: "find",
  });
  if (concept !== undefined) {
    steps.push({
      title: "Read where a link comes from",
      text: `Open ${concept.label} to see its papers and the stored sentence behind each link. From there you can read the abstract or compare ${concept.label} with another idea.`,
      // A concept of one paper has no tag until it is chosen.
      spot: shared ? `concept:${String(concept.id)}` : `paper:${concept.paperIds[0] ?? ""}`,
      open: concept,
    });
  }
  return steps;
}
