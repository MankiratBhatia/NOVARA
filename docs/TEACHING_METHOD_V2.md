# How NOVARA should teach: audit and proposal

30 December 2026. **Approved and built on 30 December 2026 as `app/learn/journey/`; see section 11 for what
exists and what does not. Nothing was spent.** It answers the owner's
review of the five test lessons. The four new prompts are in `docs/teaching_v2/`.

## 1. The short version

- About half of the weaknesses come from the **prompt**. The other half come from the **system around
  it**, and no prompt could fix those.
- The system asks a model to write each lesson **alone, in one go**, without knowing what other lessons
  teach. Afterwards it checks quotes and wording. **Nothing checks whether a beginner could understand.**
- The proposal: **plan the journey → write → check by program → review as a beginner → correct → check
  again.** A lesson that fails twice is held back, never published.
- One topic becomes about **8 to 10 focused lessons in three levels**, not 5 crowded ones.
- This costs more per topic, so it affects the budget. Section 8 has the numbers.

## 2. What the audit found

"Prompt" means the instructions. "System" means the code around them.

| Your finding | Cause | Where |
|---|---|---|
| Terms used before they are explained | The brief never says what was already taught or comes later. Nothing checks the order | System |
| Definitions without intuition | The prompt asked for a definition "in the same sentence" as the term. I wrote that rule, and it causes this | Prompt |
| Transformer lessons teach too much at once | The outline is five fixed lessons for every topic, so tokens, embeddings, position, attention and layers all fall in one. I also asked for 700–1000 words | System and prompt |
| Components explained vaguely | Nothing asked for each part's input, output, purpose, or what fails without it | Prompt |
| Training and use mixed up | Never mentioned | Prompt |
| Quotes repeat the lesson | The prompt lets a research sentence only restate its quote, and gives no place to explain why it matters | Both |
| Ambiguous or wrong examples | The model invents an example while writing. Nobody checks it | System |
| Few worked examples | The system has a calculator (similarity, softmax, attention weights and more), but **the writer is not allowed to use it** | System |
| Few visuals | The writer has only box-and-arrow diagrams | System |
| Memory questions | The prompt asked for two questions and did not say what kind | Prompt |
| Internal messages shown | "No stored source supports this point…" is a fixed text in the code, shown on purpose | System |
| One lesson never finished | The 12,000 limit covers the model's private thinking as well as the lesson | System |

**Two more problems you could not have seen:**

1. **Teaching sentences were not really checked against sources.** The system is meant to compare them
   with reference articles, but **no reference article was ever downloaded**. In the five lessons, 0 of
   304 teaching sentences are backed by a source. The database still records these lessons as
   "checked", which means only that the checker ran. That is misleading, and I should have caught it before the paid test.
2. **The founding papers were not used.** "Attention Is All You Need" and the original RAG paper are
   stored in full, but the search did not favour them. No test lesson quotes either one.

One example mistake I promised to show you: a transformer lesson translated "the cat sat" as
"le chat assis", which means "the seated cat". The review step below looks for exactly this.

## 3. The learning journey

The levels are one path. A later level uses an earlier one and does not explain it again.

| Level | The learner can then | Mathematics |
|---|---|---|
| **1. The idea** | Say what it is, why it exists, what came before and why that was not enough | None |
| **2. How it works** | Follow one example through every part, and predict what breaks without a part | Small calculations |
| **3. Reading research** | Read the main formula, weigh design choices, and read the founding paper | Formulas, each symbol explained first |

**Example: transformers.** The planner would produce something like this:

| # | Level | Lesson | New ideas |
|---|---|---|---|
| – | Basics | Language models · Tokens · Vectors and similarity · Embeddings | Already written, and shared between topics |
| 1 | 1 | Why understanding a sentence is hard for a computer | Context, sequence |
| 2 | 1 | What came before, and the idea that changed it | Reading word by word, attention |
| 3 | 2 | How one word finds the words it needs | Relevance score, attention weight |
| 4 | 2 | Keeping track of word order | Position information |
| 5 | 2 | From attention to a full layer | Feed-forward step, layer |
| 6 | 2 | Predicting a word, and how the model learned to | Next-word scores, training, use |
| 7 | 3 | The attention formula, piece by piece | Query, key, value, scaling |
| 8 | 3 | Design choices and what they cost | Heads, encoder and decoder, cost of length |
| 9 | 3 | Reading "Attention Is All You Need" | How to read the paper |
| 10 | 3 | What is still unsolved | Limits, open problems |

## 4. How a lesson is made

1. **Plan the journey** (once per topic). A model lists the ideas, what each depends on, the working
   parts and **one running example**. *Code* refuses a plan that uses an idea before it is taught, puts
   more than four new ideas in a lesson, or leaves out a part.
2. **Write.** The writer gets the outcome, everything already taught with its meaning, the new terms,
   the terms **not to use yet**, the fixed example, and passages with the founding papers first.
3. **Check by program** (free): section 5.
4. **Review as a beginner.** A separate request reads the lesson knowing only what was taught, does the
   exercises using only the lesson, and scores the rubric.
5. **Correct** only the faulty blocks. This is cheaper than rewriting, and good parts stay unchanged.
6. **Check and review again.** Pass: ready for your reading. Fail: held back. *Changed on 31 December 2026: only the
   program checks again, and only its checks hold a lesson back. The review suggests (section 11).*

**Length.** Lessons get no word target. The technical limit rises from 12,000 to 32,000. If a lesson
is still cut off, the system splits it into two lessons instead of failing.

## 5. Quality control

**By program, on every lesson:** each new term is explained before it is used; no term from a later
lesson; every part has its purpose, input, output and "without it"; training or use is stated; every
number is calculated by code; at least two thirds of exercises need the idea to be used; every quote is
exact; no internal message can appear.

Two false alarms were removed on 31 December with the owner's yes, after they held back lessons of a live build:
"imagine that it gets the score 2" is no longer taken for a paper's finding (only the word "score", and only in a
sentence that says it is imagined), and the symbol list of a formula may explain `exp`, `ln` or `log`.

**By review, scored 1 to 4:** accessibility, intuition, progression, accuracy, examples, mathematics,
grounding, visuals, practice, economy. **A lesson passes only if every score is at least 3 and there is
no serious fault** (until 31 December 2026; since then the review only suggests, section 11). Mathematics and visuals are skipped only when the plan says the lesson needs none.

**What this cannot promise.** The reviewer is also an AI, so it can miss mistakes, especially ones the
writer would make too. It is a filter, not proof. Your reading stays the real test, and lessons keep the
label "written by AI, not independently evaluated". NOVARA's evaluation rules forbid using an AI judge
as *evidence* of quality; the review score would be used only to hold lessons back, never published.

## 6. Research, visuals and exercises

**Each research excerpt** has: the exact quote · what the authors say · in plain words · why it matters ·
how it connects · its limits. The first two are checked against the quote. The rest is labelled as
NOVARA's explanation. If the paper states no limit, that line is left out, not invented.

**Labels the learner sees:** From the paper · Explanation · Analogy · Made-up example · Assumption.

**If a point has no support,** it is left out and logged for us. The learner sees no notice.

**Visuals are drawn by NOVARA from calculated numbers,** so a picture cannot disagree with its lesson:
points on a plane, bars, a heat map of attention, a labelled formula, and the existing flow diagrams.

## 7. What the difference looks like

**Embeddings, before (test lesson):** "Each token is then swapped for a list of numbers called an
embedding. … Tokens used in similar ways often end up with similar embeddings."

**Embeddings, after:**

> A computer cannot tell that "dog" and "puppy" are related. To it they are just different spellings.
> We need a way to place words so that related ones sit close together.
>
> Imagine a map with two directions: the first number says how animal-like a word is, the second how
> machine-like. *(Made-up numbers.)*
>
> | Word | Animal-like | Machine-like | Distance from "dog" |
> |---|---|---|---|
> | dog | 4 | 1 | 0 |
> | puppy | 4 | 2 | 1.0 |
> | car | 1 | 4 | 4.2 |
>
> Now "related" is something we can measure: "puppy" is 1.0 away from "dog", and "car" is 4.2 away.
> A list of numbers that places a word like this is called an **embedding**.
>
> *Where the picture stops being true:* real embeddings have hundreds of directions or more. The model
> learns them during training, and usually no single direction has a neat name like "animal-like".
>
> **Try it:** you add the word "robot dog". Roughly where would you put it, and which words would it sit
> between? What does that tell you about what this map can and cannot express?

**Attention, a small calculation:** in "The dog dropped the ball because it was slippery", suppose "it"
gives these made-up relevance scores: dog 2, dropped 1, ball 4. The calculator turns them into shares
of about 0.11, 0.04 and 0.84. So "it" takes most of its information from "ball".

## 8. Cost, and the choice it creates

You have about **$3.67**. Test costs were measured; the figures below are estimates from them.

| Written by | One lesson, with review and correction | One topic (9 new lessons) |
|---|---|---|
| Sonnet, reviewed by Haiku | about $0.18 | **about $1.70** |
| Haiku, reviewed by Haiku | about $0.02 | **about $0.15 to $0.20** |

Which model wrote what: Sonnet wrote RAG B (your benchmark), the transformers introduction, and
transformers step by step A. Haiku wrote RAG A and transformers step by step B, and failed the
introduction. This does not choose a model: both were working under the weaker method.

With Sonnet, the whole budget covers about two topics and nothing else. So I recommend:

1. **I write the ready-made topics here,** in our development sessions, as your 37 RAG lessons were.
   They use **no API credits** and go through the same plan, program checks and rubric.
2. **Credits are kept** for one test of the new method, live topics, and the own-key route.
3. **For February: the full journey for RAG and transformers.** The other two topics launch with the
   research map, and get lessons after the release.

## 9. What would change in the code

| # | Change | Why |
|---|---|---|
| 1 | Remove internal messages from lessons; record "checked" only when a source was really compared | Trust. Small and needed anyway |
| 2 | Put founding papers first in each brief | Better evidence, already stored |
| 3 | Journey planner with dependency checks; replaces the five fixed lessons | Order, prerequisites, crowding |
| 4 | New brief: taught, teach now, not yet, running example | Stops unexplained terms |
| 5 | New blocks: calculated example, formula, paper note, exercise with hint; labels for analogy and example | Visuals, mathematics, research, practice |
| 6 | Program checks of section 5 | Free and repeatable |
| 7 | Review and correction steps, with the pass rule | Quality gate |
| 8 | Limit of 32,000, and splitting when cut off | No failed lessons |
| 9 | Reading page, then the website, shows the new blocks | So you can see it |

**Reused:** the calculator, quote checks, saved drafts, the spending cap, storage and the site's
learning pages. The formula reader and the drawings can come from the parked advanced format, so that
work is used after all. The research map is not touched, and the old course format keeps working. I
expect no database change; if one turns out to be needed I will ask first.

**Needs a separate yes:** downloading the 25 listed reference articles. It is free, but it uses the
network and Wikipedia asks for a contact address. Without them, teaching text stays labelled as
unchecked explanation.

## 10. Order of work

1. Changes 1 to 9, tested on recorded replies. **Free.**
2. I write **one** lesson with the new method (transformers lesson 3, "How one word finds the words it
   needs"). **You read it.** If the method is wrong, we find out before writing twenty. **Free.**
3. After your yes, the RAG and transformers journeys. **Free.**
4. A small paid test of whether Haiku or Sonnet can follow the method. **Only with your approval.**

**Risk to the date.** This is more than the plan's N3 allowed for. If the two journeys are not ready by
20 January, we publish Levels 1 and 2 first and add Level 3 after the release. Lessons are never rushed
through the quality gate to meet the date.

## 11. What was built (30 December 2026)

| Built | Where |
|---|---|
| Journey plan and lesson blocks (no block can carry an internal message) | `app/learn/journey/models.py` |
| Calculations, always computed by the program | `calc.py` |
| Plan and lesson checks | `checks.py` |
| Briefs, founding papers first | `brief.py` |
| Plan, write, review, one correction, second review; a cut-off lesson is split | `author.py`, prompts `journey_plan_v3`, `journey_lesson_v3`, `journey_review_v1`, `journey_revise_v3` |
| Reading stored papers (read-only) and running a journey | `app/pipeline/journey.py` |
| The checks and a reading page: `python scripts/journey.py transformers` | `scripts/journey.py` |
| Both journeys on the website (2026-12-31): the API `/api/journeys` and the Learn pages, in plain styling | `app/api/routers/journeys.py`, `view.py`, `frontend/src/features/learn/journey/` |
| The Transformers journey: the plan and all ten lessons, written in development sessions at no cost | `data/curriculum/journeys/transformers/` |

Different from the proposal:

- Journeys are a **new format beside the old one**, not new blocks in it: stored courses and their
  hashes stay exactly as they are. They live in files, so no database change was needed.
- The hidden-message and "checked" faults are fixed by the new format. **The 37 older RAG lessons
  still have them** and are to be replaced by the RAG journey, not repaired.

The owner read lesson 3 and approved writing the rest. The other nine have passed the program checks and
the author's own reading only; the owner has not read them yet.

The RAG journey (ten lessons, `data/curriculum/journeys/rag/`) was written the same way on 2026-12-30.
It needed one addition to the format: a part can work in the `preparation` phase, before the first
question. The owner has not read it yet.

**A new topic, from its name to a course (step N3, 2026-12-31).** `make topic-course TOPIC="..."` joins every
step: map, founding papers, full text of at most 15 papers, the planner's sheet, the plan, the lessons, their
review and one correction, and the website's own checks before the course is shown. `REHEARSE=1` runs all of it
on recorded data for free; `YES=1` spends money and needs the owner's approval.

- **Founding papers** are the works the topic's papers cite most whose title or abstract names the
  topic (up to two words may stand in between: "diffusion probabilistic models"), oldest first, at most five. If fewer than two name it, the closest half by meaning is used instead.
- A lesson that fails the program's checks is left out, and so are the lessons that build on it. If too
  little is left, no course is shown and an earlier one stays.
- Every accepted reply is kept on disk, so a stopped build pays only for the rest.

**First paid build (2026-12-31, "diffusion models", $0.0485 of the $0.40 cap).** The map and an 18-lesson plan
were written. The API then refused the first lesson: the format, ten kinds of block spelled out in full, was too
large for it to compile. No rehearsal could show this. Models now write a compact form that the program turns
back into the same blocks and checks as before. A first lesson that fails now ends the build at once, and a
lesson that relies on a held-back one is not paid for.

**Resumed the same day ($0.0987 counted in all).** The API accepts the compact form. The model planned 23 lessons,
because the planning prompt had lost this method's "8 to 10"; `journey_plan_v2` says it again and the program
refuses more than 12. The first lesson was written, reviewed and corrected, and then held back. Part of that was
the program's own mistake, now fixed: it refused the running example's own numbers and the word "use". The rest
was right: the correction removed a quote and kept an exercise about it (`journey_revise_v3` asks for both), and
the review still scored it below the pass mark. **Measured: about $0.024 a lesson with one correction,** so
about $0.25 for ten.

**Third run, the same day ($0.1358 counted in all).** The plan had 9 lessons. Its first lesson was held back too,
so the build stopped and no more was spent. What is known from two lessons by Haiku:

- Both failed the review twice, with scores of 2 out of 4 for several criteria. The reviewer has never been
  tried on a lesson known to be good, so **it is not known whether the lessons are weak or the review too strict.**
- The second lesson did its arithmetic in sentences (right, but recalculated by hand only), although the plan gave
  that lesson no mathematics. The program refuses this on purpose: it cannot check such a number.
- Both first drafts named a paper's title where the passage's reference belongs.

The rules were not loosened to get a pass. The owner reads the lesson first.

The owner read that lesson on 31 December and judged it **too weak**. Users will choose a stronger model.

**Sonnet 5.6, two lessons, the same day** (`scripts/writer_test.py`, step `N3-sonnet`, $0.4304 of $1.20). It had
the plan and passages Haiku had, and a newer lesson prompt (`journey_lesson_v3`), so the two writers were not
compared under identical instructions. Haiku reviewed. Both lessons were held back after one correction:

- *What a generative model does and what noise is*: no program fault. One score of 2 of 4 (examples): the noisy
  values 1.4 and -0.6 are not shown. **The rules contradict each other here:** the program refuses those numbers in a
  lesson without a calculation, `journey_lesson_v3` therefore tells the writer to leave them out, and the review
  asks for them. No writer can satisfy both. Settled below.
- *Generating an image from noise*: one program fault (the word sampling, one block before it is explained) and
  four scores of 2. Some points are fair: an exercise leans on a seed the lesson never taught, and two sentences
  disagree on whether the removal follows a fixed rule.
- Measured: $0.21 and $0.22 a lesson, 167 and 174 seconds, each with two reviews and one correction; about 154
  output tokens a second. Ten lessons one after another: about 29 minutes and $2.15, plus the plan and the map.

Two lessons on one topic do not show that other topics work, and the scores are not evidence of quality.

**The owner read them and judged Sonnet's writing good enough for beginners (31 December).** Sonnet is the course
writer to offer; the setting still names Haiku until the own-key step (N6) brings the choice and its cost limit.

**The contradiction is settled in the plan, not in the review.** Its cause was a running example made of numbers,
which Level 1 must follow without calculating. The two hand-written courses tell theirs in words. `journey_plan_v3`
asks for that, and a plan with decimals in its running example is refused (`numeric_example`). The reviewer's
prompt and pass mark are unchanged. No plan has been written by a model with the new prompt yet.

**The reviewer rejects a lesson the owner approved (31 December).** `scripts/reviewer_check.py --yes` had Haiku
read transformers lesson 3 three times ($0.0173 of a $0.05 limit). It was held back 3 of 3 times, with scores of 2
in four, two and four criteria; the program's own checks find no fault in it.

- One reading called a right answer wrong. In `try-shares` it claimed the share of "dropped" rises to about 0.16.
  Recalculated, it falls from 0.09 to 0.06, as the lesson says. Following that complaint would have put a false
  statement into a correct lesson.
- All three marked mathematics down. Part of the cause may be ours: `render_lesson` gives the reviewer a calculation's
  inputs, not the results a learner sees.
- Some points are fair but small: `slippery` calls the example a later round, which sits badly with a word that
  "starts nearly empty", and `not-an-answer` mentions side-by-side mixtures before they are taught.
- Its scores do not separate good from weak. Criteria scored 2, per reading: approved lesson 4, 2, 4; Haiku's two
  lessons (the owner read one: too weak) 4, 5, 5, 4; Sonnet's two, judged good enough, 4, 1, 3, 4.

So as a gate this review is too strict and not reliable. This is one approved lesson and one reviewer model; it does
not show which reviewer or rule would work.

**The review now suggests and never blocks (the owner's decision, 31 December).**

- The reviewer still reads every lesson, with the same prompt, and now also sees each calculation's results.
- The writer corrects once (`journey_revise_v4`). It must correct the program's faults, and judges each suggestion: it
  may leave a mistaken one. A suggestion is worth a correction when it is a serious fault, a score below 3 or a
  failed exercise.
- If the corrected lesson still breaks a check, the writer corrects it once more, with the program's faults only (the
  owner's decision, 31 December, after a first correction removed five faults and made four new ones). No check is
  looser for it. It adds about $0.01 on Haiku, or by the Sonnet test about $0.09, to each lesson that needs it.
- The program checks the corrected lesson. Its checks alone decide. There is no second review. A correction that
  breaks a sound draft is not used, and a review that never arrives stops nothing.
- Applied to the saved result of the Sonnet test: *What a generative model does* would be shown, *Generating an
  image from noise* would still be held back (sampling is used before it is explained).

**The price of this:** nothing automatic now stops an explanation in words that is false. The review did not do that
reliably either. A course written on request therefore says "Written by an AI and not checked by a person, so an
explanation can be wrong" on its page and in every lesson. The two hand-written courses keep their own notice.
No real model has used `journey_revise_v4` yet, so whether the writer judges suggestions well is **not known**.

Not done yet: a course written by a real model. The rehearsal's lessons come from a stand-in that teaches nothing, so how
well a model follows the prompts is **not known**.

The program checks see order, completeness, numbers and quotes. They do not show that a lesson is clear or
true. The review's scores decide nothing and are never reported as evidence.
