/**
 * The topics the page offers: only ones NOVARA has stored. The two with lessons are checked
 * against the recordings; the Diffusion Models map is in the site's own database and has no
 * recording.
 */
export interface Topic {
  slug: string;
  name: string;
  about: string;
  lessons: number;
  papers: number;
}

export const TOPICS: readonly Topic[] = [
  {
    slug: "transformers",
    name: "Transformers",
    about: "How a model reads a sentence by letting every word look at every other word.",
    lessons: 10,
    papers: 40,
  },
  {
    slug: "rag",
    name: "Retrieval-Augmented Generation",
    about: "How a model finds helpful passages first, then writes its answer from them.",
    lessons: 10,
    papers: 40,
  },
  {
    slug: "diffusion-models",
    name: "Diffusion Models",
    about:
      "How a model turns noise, step by step, into a picture. A map to explore, no lessons yet.",
    lessons: 0,
    papers: 40,
  },
];
