import type { Claim } from "../../api/types";

/** The paper is the speaker: nothing here is NOVARA's verdict. */
export const CLAIM_NAMES: Record<Claim["field"], string> = {
  problem: "The problem it takes on",
  novelty_claim: "What it says is new",
  contribution: "What it says it contributes",
};

/** Where a paper or a cited work lies on the line, and in the story under it. */
export const lineSpot = (id: string) => `line:${id}`;
export const storySpot = (id: string) => `story:${id}`;

/** The id of a year's heading in the story, which the line of years leads to. */
export const yearId = (year: number) => `story-${String(year)}`;
