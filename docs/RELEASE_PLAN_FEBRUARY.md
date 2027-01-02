# NOVARA: plan for the February release

Date: 2026-12-30. Status: **direction set by the owner on 2026-12-30.** This plan replaces the order
of work in `docs/IMPLEMENTATION_PLAN.md` sections 28 and 29 until the release. It approves no
spending: every paid run needs its own yes.

Limits set by the owner: **$3.93 of API credits in total** (about ₹368 at ₹93.61 per USD) and
**finished before 1 February 2027.**

## 1. What NOVARA is

**NOVARA helps you get started in any ML topic, with evidence you can check.**

The problem: a beginner faces hundreds of papers and cannot tell which matter, how they connect or
what to read first. A chatbot explains fluently but can invent papers and claims.

For a topic, NOVARA shows:

1. the papers that matter;
2. the main ideas and how they connect;
3. a **short guide** of five lessons, in which every claim about a paper links to its real text.

| Who | What they get |
|---|---|
| Every visitor, free | Ready-made topics: map and short guide |
| Someone with their own API key | A map and guide for a topic they choose; a longer course if the time allows |
| The owner | Adds ready-made topics from the remaining credits |

## 2. The short guide

Five lessons, the same for every topic, so no planning request is needed:

| # | Lesson | Course part |
|---|---|---|
| 1 | What it is, and what to know first | p01 |
| 2 | Why it exists | p03 |
| 3 | How it works, step by step | p04 |
| 4 | The main approaches | p08 |
| 5 | What is still unsolved | p12 |

**It is built on course format 2, not format 3.** Format 2 already has a model writer, a checker, the
verifier, storage and an API (steps A4.3 to A4.6), tested on recorded replies only. Format 3 has no
model writer. The other nine parts are presented as "not in a short guide", never as failed gaps.

Every guide is labelled as written by a model and **not independently evaluated**.

**Changed on 30 December 2026:** after the lesson test the owner approved journeys instead of the
five-lesson guide (`docs/TEACHING_METHOD_V2.md`). RAG and Transformers get full journeys at launch. The
release date does not move: 31 January 2027. If the journeys are not ready by 20 January, Levels 1 and 2
launch first and Level 3 follows.

**Changed on 31 December 2026:** the owner does not like the look of the pages after the landing page. Their
redesign is the **last step**: it starts when the application and its courses work, and before the launch
(N7). Until then screens are built to work, in plain styling. The guide reader of N4 is done for the RAG and
Transformers journeys; Overview, Papers and the Map (drawing and list) were built the same day, on stored data, and
each link between a paper and a concept shows the paper's sentence it was read from.
Themes, Timeline, Open problems and Coverage followed the same evening. Tour and Matrix are not built and are in no step
of this plan.
**2 January 2027:** at the owner's request the Timeline got its new functions and the Map's look: every paper in date
order with what it says is new and the sentence behind it, the works the papers cite most, and following one group or
idea. Part two followed the same day: a reading list and walk through the years, made by rules that it states, and which
papers of the map cite each other, where enough of it is known. No model was asked and nothing was spent.

**Found while building them: the stored Transformers map has papers that do not belong.** `0908.2901` is about electrical
power transformers and `2408.04040` about abstract transformers in program analysis, and "Attention Is All You Need" is
missing. The course is not affected.
**Corrected on 1 January 2027** with the owner's yes: `data/topic_papers.yaml` lists papers ruled in or out of a topic by hand,
with the reason, and the ranking applies it. Map version 2 has neither paper and starts with "Attention Is All You Need"; a
survey on remote sensing (`2209.01206`) filled the free place. The model read the two new papers for $0.0015 (step N3);
labels are still the automatic ones. This is a correction by hand and says nothing about the ranker's quality.

## 3. Work by date

Dates include the owner's decisions and reading. The first date to protect is **6 January**.

| Step | Dates | Work | Done when | Owner |
|---|---|---|---|---|
| **N0** Reset | 30 Dec – 1 Jan | Park the evaluator (V2-4c): commit it on its branch, unfinished. Merge this plan. Measure the server's memory when it only serves stored topics | One clean base branch; memory figure recorded | Stop the evaluator session; approve |
| **N1** Prepare the lesson test | 31 Dec – 3 Jan | The five-lesson outline; a **draft cache**, so no lesson is paid for twice; current model prices; a USD ledger that refuses to pass a cap; the reading sheet; the protocol's deviation row | A full rehearsal on recorded replies costs $0 | Approve the paid run |
| **N2** Lesson test | 4 – 6 Jan | Three lessons, each written by Haiku and by Sonnet: one on RAG, two on transformers | **Decision on 6 Jan** (section 5) | Read six lessons, about 2 hours |
| **N3** Generator | 7 – 13 Jan | Add sources and guide to the build, after the map. Full text for at most 15 papers per topic. The model client is chosen per build, ready for a user's key | One new topic goes from its name to a stored guide | Approve one live build |
| **N4** Screens | 7 – 17 Jan | Guide reader, Overview, Papers, Evidence, Map with a list view | A visitor can go from a topic to a lesson to the paper's exact sentence | Look at each screen |
| **N5** Ready-made topics | 18 – 20 Jan | Guides for the four stored topics, and up to two new ones | Every published guide has been read once | Read the guides, about 3 hours |
| **N6** Own key | 18 – 23 Jan | Section 6 | Security review has no open serious finding | Approve one live build |
| **N7** Launch | 21 – 26 Jan | Failure handling, phone and accessibility checks, container, deployment, README | The public address works on a phone | Choose the host by 12 Jan; approve the deployment |
| **N8** Buffer | 27 – 31 Jan | Fixes only | Release tagged by 31 Jan | Final check |

**N3, 31 December:** the free part is built and rehearsed on recorded data at no cost
(`make topic-course`, `docs/TEACHING_METHOD_V2.md` section 11). It writes a course in the new teaching method,
not the five-lesson guide. The live build was started the same day and
stopped after the map and the plan ($0.0485): the API refused the lesson format, which has been made smaller.
Two further runs wrote one lesson each, and both were held back ($0.1358 counted in all;
`docs/TEACHING_METHOD_V2.md` section 11). N3 is not done: no generated course exists.
The owner judged Haiku's lesson too weak, so users will choose a stronger model. Sonnet wrote two lessons in a test
($0.4304); both were held back, one of them because two of our own rules contradict each other. The owner judged
them good enough: Sonnet is the course writer to offer. The contradiction is fixed in the planning step.
The reviewer then rejected an approved lesson three times out of three ($0.0173), so by the owner's decision its
review only suggests corrections, and the program's checks alone hold a lesson back.
**A generated course costs about $0.25, more than the $0.15 to $0.20 per topic assumed in the budget.** Starting a build from the website
comes with N6.

N3 and N4 run side by side: one is `backend/`, the other `frontend/`, once the API contract is fixed
on 8 January. **No new feature starts after 23 January.**

## 4. Budget

| Step | Expected | Cap |
|---|---|---|
| N2 Lesson test: three lessons from each of two models | about $0.45 | $0.90 |
| N3 One live build of a new topic, with one retry | about $0.20 | $0.40 |
| N3-sonnet Two lessons by Sonnet (approved 31 December; takes N5's share) | $0.43 spent | $1.20 |
| N5 Ready-made courses, written in development sessions | $0 | $0 |
| N6 One live build through the own-key route (raised by $0.20 on 31 December) | $0.41 spent | $0.60 |
| Reserve, used only with a new yes | | $0.83 |
| **Total** | **about $1.75** | **$3.93** |

- **Measured:** reading a topic's papers for the map has cost $0.03 to $0.05 (`llm_calls`, November).
- **Estimates:** everything else, from the per-lesson assumptions in
  `docs/PHASE_8_LEARNING_COURSE_ARCHITECTURE.md` section 11. N2 replaces them with measured figures.
- **Prices** were checked on the official page on 2026-12-30: Haiku 5.5 $0.10 / $0.50 and Sonnet 5.6
  $2 / $10 per million input / output tokens. The test uses Sonnet 5.6, released on 21 December at
  the price of 5.5.
- **N2 was run on 2026-12-30.** Five of six lessons were written; one reply was cut off at the output
  limit twice, so that lesson counts as not written. The answered requests cost **$0.257**. The
  spending file counts $0.444, because two requests that failed to connect (a fault in the test
  script, since fixed) stay at their worst case. The Anthropic console shows the true figure. The
  owner's reading decides the result (section 5).
- **The cap is enforced in code** (`app/llm/spend_cap.py`): each request's worst case is reserved in
  `data/release/spend.json` before it is sent, and a request that might not fit is not sent.
- **N2's worst case:** $0.56 if all 12 requests are answered at full length the first time; retries
  can add to it, up to the cap of $0.90.
- Each step stops at its cap. A step that needs more waits for the owner.
- Development, tests and rehearsals use recorded replies and cost nothing.
- **Hosting is not in this budget** (section 7).

## 5. The decision on 6 January

The rule is fixed before anything is read. A lesson **passes** if the owner finds no central error in
it and could explain its main point afterwards.

| Result | What follows |
|---|---|
| All three Haiku lessons pass | Haiku writes the guides |
| Haiku fails, all three Sonnet lessons pass | Sonnet writes; publish only as many topics as N5's cap allows, perhaps one or two |
| Both fail | One revised prompt, tested by 8 January inside N2's cap |
| Still failing | **Release the research map without generated guides.** N3 becomes live map builds only. The date does not move |

Six lessons read by one person is a small check. It decides what to build; it does not show that
lessons on other topics are correct, and must not be reported that way.

## 6. A user's own API key

- The user sees the estimated cost, sets a maximum and confirms. The build stops at that maximum.
- The key is held in memory for that one build. It is never stored in the database, a file, a log, an
  error message or the browser's storage.
- If the server restarts, the build fails with a clear message and the key must be entered again.
- The key is accepted over HTTPS only (or on the user's own machine) and sent only to the model
  provider.
- One build at a time, with a limit per address: builds also use the server and arXiv.
- Topics are shared by everyone in the database, so the user is told **before** building that the
  result will be public.
- Without a key, a new topic is refused. **The owner's key is never used for a visitor.**

If this is not finished and reviewed by 23 January, it is left out and follows after the release.

**Built on 31 December**, off by default (`OWN_KEY_BUILDS`), and rehearsed for free on recorded data
(`make own-key-rehearsal`). The visitor chooses Sonnet (about $2 to $3, recommended) or Haiku, sees each lesson as soon
as it is ready, and can close the page and come back. Up to three lessons are written at a time.
The security check was made by the developer of the feature, not by anyone else.

**One live build, 31 December** (`scripts/own_key_live.py`; "knowledge distillation", Haiku, the owner's key, a copy of
the database). **The route works; no course was published until the fourth run (below).**

- A made-up key was refused by Anthropic within a second. The real one was accepted, stayed under its maximum, and was
  afterwards in no file of the build's folder, not in its database and not in the log.
- It took 14 minutes and cost **$0.19** (the build's own count and the spending file agree): the map in 1.5 minutes, the
  papers' full text by 4.5, the plan by 5.5, the first lesson by 8.
- It ended with "The lessons were not good enough". Of nine lessons two were ready and two were held back; one more
  passed the checks but relied on those, and four that relied on them were never written.
- **Each of the two was held back by one last fault, and both look like the checks being too strict:** a sentence that
  invents the scores 2, 0 and minus 1 for a hotel review was taken for a finding of a paper, and a formula was refused
  because the list of its symbols also explained `exp`. Sonnet's lessons meet the same checks (one of two test lessons
  was held back), so a visitor could pay for a Sonnet course and get none.
- **Both false alarms were corrected the same day** (owner's yes; `docs/TEACHING_METHOD_V2.md`, section 5). Checked again
  for free, the first of the two lessons passes. The second is still held back by a fault that `exp` had hidden: its
  formula uses `z_k`, and the list explains only `z_i`. That rule is unchanged; the writer is now told of it when it
  corrects the lesson.
- **The same build continued, 31 December** (at most $0.30, with the owner's yes; the map, the plan and the first two
  lessons were reused): 6 minutes, **$0.09**, and again **no course**. Of eight planned lessons, five now pass every check of
  the program, the temperature lesson among them. The third lesson was held back and the last two, which rely on it,
  were not written. The writer gets one correction for each lesson: here it removed the five old faults and made four
  new ones. The correction it wrote in the first run would pass today.
- **Since then the writer may correct a lesson a second time** when it still breaks a check (the owner's decision, 31
  December).
- **The third run, 31 December** (at most $0.25): 5 minutes, **$0.07**, and **still no course**. Six of the eight lessons now
  pass. The second correction left one of the third lesson's four faults, so the eighth lesson was not written. Two
  defects of ours were found and **both were fixed the same day**, tested without a model:
  - *The message, not the lesson plan:* the plan gives "raw score" as another name of "logit". The writer had removed
    "logit" and kept "raw score", and was told only "uses logit before it is explained". With those two words
    replaced, the lesson passes every check. The message now quotes the words found. No check changed.
  - *Paid twice:* a lesson whose first reply could not be read, and was repaired, is asked for again when a build is
    continued ($0.04 of this run). The page tells visitors that what was written is not paid for twice.
    A repaired reply is now kept for both requests, and a lesson that was cut off is split again without asking.
- **The fourth run, 31 December** (at most $0.25): 6 minutes, **$0.06**, and **the course was published** on the copy, with
  seven of its eight lessons (two of Level 1, four of Level 2, one of Level 3). The website serves each of them. The
  third lesson passed at its second correction, with the clearer message. The eighth was cut off at the length limit; it
  teaches a single idea, so it cannot be split, and it is left out.
- **All four runs together cost $0.41**, for one Haiku course of seven lessons, part of it lessons paid for twice. A clean
  build with today's code has not been measured. **Not known:** whether a new build succeeds in one go, how a whole
  Sonnet course goes, and whether these lessons teach well: nobody has read them.
- This is one build on one topic. It says nothing about how good the lessons are.

Known limits:

- If the server crashes instead of stopping cleanly, the same topic cannot be built again for up to 20 minutes.
- Anyone with a build's address can follow it and read its early lessons. Only the tab that started it can stop it.
- Behind a proxy all visitors share one address in the hourly limit until the proxy is trusted (N7).
- Nobody reads a visitor's topic or course before it is public; the owner removes an unwanted one by hand.

## 7. Hosting: a decision by 12 January

Building a topic loads the embedding model, and the plan's figure for that is 600–800 MB of memory
(`docs/IMPLEMENTATION_PLAN.md` section 23.4). A typical free host gives 512 MB.

**Measured on 2026-12-30** (local, a copy of `data/app.db` with four topics, worker off): 111 MB at
start and at most 185 MB under parallel requests. Serving stored topics fits 512 MB. Building was not
measured.

| Option | Cost | Own key |
|---|---|---|
| **A. Free host, stored topics only** (default) | ₹0, if N0's measurement shows it fits | In the copy a user runs on their own computer |
| B. Paid 1 GB host | about ₹550 a month (the plan's figure; check it) | On the public site too |

If A does not fit, the ready-made topics can be published as static files.

## 8. Set aside until after the release

- Course format 3: the rest of V2-4c, V2-4d and V2-5 to V2-8, including the 30 lessons. The code and
  records stay.
- The Tour, Matrix, Compare, Dossier and Library screens (R5.5, parts of R5.6 to R5.9).
- Longer courses for users with their own key, unless N6 finishes early.
- The RAG course of 37 lessons did not pass its review (central errors in 5 of 6 sampled lessons). It
  is not shown as a finished course.

## 9. Risks

| Risk | Answer |
|---|---|
| Model lessons are not good enough | Found out on 6 January, with a release that does not need them |
| The owner's time | About 2 hours by 6 January and 3 hours by 20 January; each approval answered within a day |
| A few days are lost | Cut in this order: own key, new topics beyond the four, the Map's canvas (keep its list) |
| A topic has few readable papers | The guide says what it could not support; the topic is not published if a lesson is mostly gaps |
| Credits run out | Caps per step, the draft cache, and a reserve |

## 10. What does not change

Claims about papers stay tied to their exact text or are dropped. Code computes every number shown.
The default settings spend nothing. Tests never use the network. Pushes, merges, changes to
`data/app.db`, new dependencies and paid runs each need the owner's yes.
