/** One paper of the landing page: its arXiv id, title, date and the group it is drawn in. */
export interface PaperFact {
  id: string;
  title: string;
  date: string;
  group: number;
}

/**
 * The papers of the stored Transformers map, newest first, as they were when the page was
 * designed (December 2026). The map's 40th paper, from 2009, is about electrical transformers
 * and is left out. `papers.test.ts` checks these against the recorded map.
 */
export const PAPERS: readonly PaperFact[] = [
  { id: "2610.36795", title: "An Algebra of Transformers", date: "2026-10-27", group: 5 },
  {
    id: "2605.30523",
    title:
      "Revisiting Padded Transformer Expressivity: Which Architectural Choices Matter and Which Don't",
    date: "2026-05-28",
    group: 5,
  },
  {
    id: "2603.22801",
    title: "Transformers Trained via Gradient Descent Can Provably Learn a Class of Teacher Models",
    date: "2026-03-24",
    group: 1,
  },
  {
    id: "2603.19954",
    title: "On the Ability of Transformers to Verify Plans",
    date: "2026-03-20",
    group: 7,
  },
  {
    id: "2603.19272",
    title: "Transformers are Stateless Differentiable Neural Computers",
    date: "2026-02-27",
    group: 4,
  },
  {
    id: "2602.08857",
    title: "Discovering Interpretable Algorithms by Decompiling Transformers to RASP",
    date: "2026-02-09",
    group: 7,
  },
  {
    id: "2601.03117",
    title: "Transformers self-organize like newborn visual systems when trained in prenatal worlds",
    date: "2026-01-06",
    group: 6,
  },
  {
    id: "2601.01754",
    title: "Context-Free Recognition with Transformers",
    date: "2026-01-05",
    group: 4,
  },
  {
    id: "2509.24024",
    title: "The Role of Logic and Automata in Understanding Transformers",
    date: "2025-09-28",
    group: 5,
  },
  {
    id: "2507.17501",
    title: "DNT: a Deeply Normalized Transformer that can be trained by Momentum SGD",
    date: "2025-07-23",
    group: 3,
  },
  {
    id: "2506.22084",
    title: "Transformers are Graph Neural Networks",
    date: "2025-06-27",
    group: 4,
  },
  {
    id: "2506.16055",
    title: "Knee-Deep in C-RASP: A Transformer Depth Hierarchy",
    date: "2025-06-19",
    group: 7,
  },
  {
    id: "2506.12220",
    title: "Two Heads Are Better than One: Simulating Large Transformers with Small Ones",
    date: "2025-06-13",
    group: 3,
  },
  {
    id: "2505.15270",
    title: "Scaling Diffusion Transformers Efficiently via $μ$P",
    date: "2025-05-21",
    group: 3,
  },
  {
    id: "2502.11467",
    title:
      "Approximation of Permutation Invariant Polynomials by Transformers: Efficient Construction in Column-Size",
    date: "2025-02-17",
    group: 4,
  },
  {
    id: "2411.03855",
    title: "MambaPEFT: Exploring Parameter-Efficient Fine-Tuning for Mamba",
    date: "2024-11-06",
    group: 3,
  },
  {
    id: "2408.04040",
    title: "Synthesizing Abstract Transformers for Reduced-Product Domains",
    date: "2024-08-07",
    group: 5,
  },
  {
    id: "2404.00672",
    title: "A General and Efficient Training for Transformer via Token Expansion",
    date: "2024-03-31",
    group: 3,
  },
  {
    id: "2403.06925",
    title: "Transformers Learn Low Sensitivity Functions: Investigations and Implications",
    date: "2024-03-11",
    group: 1,
  },
  {
    id: "2402.15478",
    title: "Transformers are Expressive, But Are They Expressive Enough for Regression?",
    date: "2024-02-23",
    group: 4,
  },
  {
    id: "2312.04231",
    title: "Adventures of Trustworthy Vision-Language Models: A Survey",
    date: "2023-12-07",
    group: 2,
  },
  {
    id: "2311.17633",
    title: "Introduction to Transformers: an NLP Perspective",
    date: "2023-11-29",
    group: 1,
  },
  {
    id: "2311.07184",
    title: "Cross-Axis Transformer with 3D Rotary Positional Embeddings",
    date: "2023-11-13",
    group: 2,
  },
  {
    id: "2307.05979",
    title: "Transformers in Reinforcement Learning: A Survey",
    date: "2023-07-12",
    group: 1,
  },
  { id: "2307.00067", title: "Transformers in Healthcare: A Survey", date: "2023-06-30", group: 6 },
  {
    id: "2305.18699",
    title:
      "Approximation and Estimation Ability of Transformers for Sequence-to-Sequence Functions with Infinite Dimensional Input",
    date: "2023-05-30",
    group: 4,
  },
  { id: "2211.13184", title: "TorchScale: Transformers at Scale", date: "2022-11-23", group: 3 },
  {
    id: "2210.05675",
    title: "Transformers generalize differently from information stored in context vs in weights",
    date: "2022-10-11",
    group: 1,
  },
  {
    id: "2209.07474",
    title: "On the Surprising Effectiveness of Transformers in Low-Labeled Video Recognition",
    date: "2022-09-15",
    group: 1,
  },
  {
    id: "2207.03041",
    title: "Vision Transformers: State of the Art and Research Challenges",
    date: "2022-07-07",
    group: 2,
  },
  {
    id: "2205.07417",
    title: "Transformers in 3D Point Clouds: A Survey",
    date: "2022-05-16",
    group: 2,
  },
  {
    id: "2202.07125",
    title: "Transformers in Time Series: A Survey",
    date: "2022-02-15",
    group: 8,
  },
  {
    id: "2201.09873",
    title: "Transformers in Medical Imaging: A Survey",
    date: "2022-01-24",
    group: 6,
  },
  {
    id: "2111.05464",
    title: "Are Transformers More Robust Than CNNs?",
    date: "2021-11-10",
    group: 1,
  },
  {
    id: "2110.08037",
    title: "Tensor-to-Image: Image-to-Image Translation with Vision Transformers",
    date: "2021-10-06",
    group: 2,
  },
  { id: "2105.14424", title: "Gaze Estimation using Transformer", date: "2021-05-30", group: 2 },
  { id: "2101.01169", title: "Transformers in Vision: A Survey", date: "2021-01-04", group: 2 },
  {
    id: "2011.04006",
    title: "Long Range Arena: A Benchmark for Efficient Transformers",
    date: "2020-11-08",
    group: 3,
  },
  {
    id: "1910.03771",
    title: "HuggingFace's Transformers: State-of-the-art Natural Language Processing",
    date: "2019-10-09",
    group: 1,
  },
];

/** The groups by number. Each name is a term stored for that group on the Transformers map. */
export const GROUPS: Readonly<Record<number, string>> = {
  1: "Natural language processing",
  2: "Object detection",
  3: "Efficient Transformers",
  4: "Context-free recognition",
  5: "Average hard attention",
  6: "Clinical diagnosis",
  7: "Formal language tasks",
  8: "Forecasting",
};

/** A title as it is shown: arXiv keeps some letters as LaTeX. */
export const displayTitle = (title: string) => title.replace("$μ$P", "μP");

export interface PaperGroup {
  k: number;
  name: string;
  /** Oldest first. */
  papers: readonly PaperFact[];
}

/** The groups with their papers, the largest group first. */
export const PAPER_GROUPS: readonly PaperGroup[] = Object.entries(GROUPS)
  .map(([k, name]) => ({
    k: Number(k),
    name,
    papers: PAPERS.filter((p) => p.group === Number(k)).sort((a, b) =>
      a.date.localeCompare(b.date),
    ),
  }))
  .sort((a, b) => b.papers.length - a.papers.length || a.k - b.k);

const YEARS = PAPERS.map((p) => p.date.slice(0, 4)).sort();
/** First and last year of the papers, for example `2019–2026`. */
export const SPAN = `${YEARS[0] ?? ""}–${YEARS.at(-1) ?? ""}`;

export interface Term {
  term: string;
  meaning: string;
}

/** The words of the first screen, with the meanings the Transformers course gives them. */
export const TERMS: readonly Term[] = [
  {
    term: "language model",
    meaning:
      "A program that has learned from a great deal of text which words tend to follow which.",
  },
  {
    term: "token",
    meaning:
      "A small piece of text, often a word or part of a word, that a language model handles as one unit.",
  },
  { term: "vector", meaning: "An ordered list of numbers." },
  {
    term: "embedding",
    meaning:
      "The vector a model has learned for a word, so that words with similar meanings have similar vectors.",
  },
  {
    term: "context",
    meaning: "The surrounding words, which a reader uses to decide what a word means here.",
  },
  {
    term: "recurrent network",
    meaning: "An older kind of model that reads one word after another and keeps a running memory.",
  },
  {
    term: "attention weight",
    meaning: "The share of attention one word gives another; the shares of one word add up to 1.",
  },
  { term: "softmax", meaning: "The formula that turns any scores into shares that add up to 1." },
  { term: "benchmark", meaning: "A fixed test that lets different models be compared." },
  { term: "ablation", meaning: "Changing or removing one part to see what it was contributing." },
];
