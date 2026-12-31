/** The fixed words around a beginner's course's own text. */
import type { JourneyBlock, JourneyLessonRef } from "../../../api/types";

type Of<K extends JourneyBlock["kind"]> = Extract<JourneyBlock, { kind: K }>;

export const LEVEL_TITLES: Record<JourneyLessonRef["level"], string> = {
  1: "Level 1 · The idea",
  2: "Level 2 · How it works",
  3: "Level 3 · Reading research",
};

export const ROLE_NAMES: Record<Exclude<Of<"prose">["role"], "explanation">, string> = {
  analogy: "Analogy",
  example: "Made-up example",
  assumption: "Simplified here",
};

export const EXERCISE_NAMES: Record<Of<"exercise">["type"], string> = {
  explain: "Explain it",
  apply: "Try a new case",
  scenario: "Find the cause",
  calculate: "Work it out",
  spot_the_error: "Spot the mistake",
  read_the_paper: "Read the paper",
};

export const PHASE_NAMES: Record<Of<"part">["phase"], string> = {
  preparation: "Works before the first question",
  training: "Works during training",
  use: "Works each time it is used",
  both: "Works in training and in use",
};
