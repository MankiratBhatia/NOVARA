/**
 * What the landing page quotes and explains. Every quote, definition and lesson title is copied
 * from the stored Transformers course and checked against its recordings (`lesson.test.ts`), so
 * the page shows the product's own material and asks the API for nothing.
 */

export const ATTENTION_PAPER = {
  id: "1706.03762",
  title: "Attention Is All You Need",
  year: 2017,
  short: "Vaswani et al., 2017",
  authors: [
    "Ashish Vaswani",
    "Noam Shazeer",
    "Niki Parmar",
    "Jakob Uszkoreit",
    "Llion Jones",
    "Aidan N. Gomez",
    "Lukasz Kaiser",
    "Illia Polosukhin",
  ],
} as const;

export interface LessonRef {
  number: number;
  level: 1 | 2 | 3;
  title: string;
}

/** The lessons shown in the hero's path: the first six of the course. */
export const LESSONS: readonly LessonRef[] = [
  { number: 1, level: 1, title: "Why is a simple sentence hard for a computer?" },
  { number: 2, level: 1, title: "What people tried before, and the new idea" },
  { number: 3, level: 2, title: "How one word finds the words it needs" },
  { number: 4, level: 2, title: "How the model knows the order of the words" },
  { number: 5, level: 2, title: "From one step of attention to a full layer" },
  { number: 6, level: 2, title: "How it predicts a word, and how it learned to" },
];
export const LESSON_COUNT = 10;
export const LEVELS = { 1: "The idea", 2: "How it works", 3: "Reading research" } as const;

/** Lesson 3's passage from the paper. `mark` is the part the page highlights. */
export const DISTANCE_QUOTE = {
  before:
    "Attention mechanisms have become an integral part of compelling sequence modeling and transduction models in various tasks, allowing modeling of dependencies ",
  mark: "without regard to their distance",
  after: " in the input or output sequences [2, 19].",
  plain:
    "Put simply: attention can link two words just as well when they are far apart as when they are neighbours.",
} as const;

/** Lesson 9's passage: the finding of "From a research paper to a lesson". */
export const HEADS_QUOTE = {
  before: "While single-head attention is 0.9 BLEU worse than the best setting, ",
  mark: "quality also drops off with too many heads.",
} as const;

/** Lesson 2's passage, in parts; the numbered ones have a counterpart in plain words. */
export const TRANSFORMER_QUOTE: readonly { text: string; link?: number }[] = [
  { text: "In this work we propose the Transformer, a model architecture " },
  { text: "eschewing recurrence", link: 0 },
  { text: " and instead " },
  { text: "relying entirely on an attention mechanism", link: 1 },
  { text: " to draw " },
  { text: "global dependencies", link: 2 },
  { text: " between input and output." },
];

/** Lesson 3's numbers for the word "it". The scores are made up; the shares follow from them. */
export const SHARES = { most: 0.67, some: 0.24, least: 0.09 } as const;

/** Definitions the course gives, by the lesson that teaches them. */
export const IDEAS = {
  attention: {
    label: "Attention",
    lesson: 2,
    meaning:
      "Letting every word look directly at every other word and take more from the useful ones.",
  },
  self: {
    label: "Self-attention",
    lesson: 8,
    meaning:
      "Attention among the words of one and the same text: queries, keys and values all come from it.",
  },
  multi: {
    label: "Multi-head attention",
    lesson: 8,
    meaning:
      "Several attention calculations side by side, each with its own queries, keys and values, so each can look for something else.",
  },
  transformer: {
    label: "Transformer",
    lesson: 2,
    meaning: "A model built around attention, with no word-by-word running memory.",
  },
  ablation: {
    label: "Ablation",
    lesson: 9,
    meaning:
      "Changing or removing one part of a model and measuring again, to see what that part contributed.",
  },
} as const;
export type Idea = keyof typeof IDEAS;
