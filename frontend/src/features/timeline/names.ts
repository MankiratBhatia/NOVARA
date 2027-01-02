import type { Claim } from "../../api/types";

/** The paper is the speaker: nothing here is NOVARA's verdict. */
export const CLAIM_NAMES: Record<Claim["field"], string> = {
  problem: "The problem it takes on",
  novelty_claim: "What it says is new",
  contribution: "What it says it contributes",
};

/** The id of a year's heading in the story, which the line of years leads to. */
export const yearId = (year: number) => `story-${String(year)}`;
