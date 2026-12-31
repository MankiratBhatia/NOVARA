# NOVARA learning, step V2-4a: the format 3 engine (build plan)

Date: 2026-12-16. Status: **approved by the owner on 2026-12-16 ("Approve, start E0"): E-1 to E-3, and the
code of E-4. Writing to `data/app.db` (E-4, E-5) and every commit, push and merge need a separate yes.**

Inputs: `contract_v2` (`docs/PHASE_8_LEARNING_A4_CONTRACT_V2.md`, fixed 2026-12-15), the Teaching
Standard v2 section 7.2, the sources policy (P-3, P-4) and the engine as merged at `023f9f2`.

Spend: **₹0.** No model request, no network request, no new dependency.

---

## 0. The short version

1. **What V2-4a builds:** the code that loads, verifies, computes, stores and reloads a format 3
   course, and prints its reading copy. No lesson, no fetch, no frontend, no evaluator.
2. **One database change**, migration `0009` (section 3): allow course format 3, allow two new
   labels, add one table for credit records.
3. **A bug found while planning comes first** (section 2). Earlier migrations silently cleared
   links in `data/app.db`, and **the API answered 410 for all four stored landscapes** (repaired
   2026-12-29). The same
   fault would make `0009` delete every stored support record. The lost links can be restored from
   backups.
4. **Six steps in one pull request** (section 5), starting with that fix.
5. **The frozen A5 course stays as it is:** format 2 code keeps its rules, versions and hashes.

## 1. Approvals this plan asks for

| # | Decision | Recommendation |
|---|---|---|
| E-1 | Build V2-4a as the six steps of section 5 | Approve |
| E-2 | **Schema:** migration `0009` exactly as section 3 | Approve |
| E-3 | **Fix migrations first** (section 2.3): foreign keys off while a migration runs, then checked | Approve |
| E-4 | **Repair `data/app.db`** (section 2.4): restore 5 landscape links and 66 request links from backups, after a new backup and a dry run shown to the owner | Approve the code now; the run is a separate yes. **Done 2026-12-29** (owner, "Yes, do all three") |
| E-5 | Apply `0009` to `data/app.db` after V2-4a is merged, with a new backup | A separate yes at that point. **Done 2026-12-29** (the same yes) |

Approving this plan does not approve a commit, push, merge, or any write to `data/app.db`.

---

## 2. The bug found while planning

### 2.1 What happens

SQLite cannot change a CHECK constraint in place, so Alembic rebuilds the table: copy, **drop**,
rename. The application's engine runs with foreign keys **on**, and SQLite then treats the drop as
deleting every row. Rows that point at the table follow their delete rule:

- `ON DELETE SET NULL`: the link is cleared;
- `ON DELETE CASCADE`: **the row is deleted.**

No error is raised. The tests missed it because they give Alembic an explicit database URL, and
that path in `backend/app/storage/migrations/env.py` builds an engine with foreign keys off.

### 2.2 What it has done

Measured read-only on `data/app.db` and its backups. The dates are those of the backups on either
side.

| Migration | Table rebuilt | Lost |
|---|---|---|
| `0005` (2026-11-20 to 11-23) | `jobs` | `llm_calls.job_id` on all 46 requests then stored |
| `0008` (2026-12-07 to 12-12) | `jobs` | `llm_calls.job_id` on the 20 later requests, and `landscapes.job_id` on all 5 landscapes |

- **Effect until the repair of 2026-12-29:** a landscape is reloaded through its job, so `GET /api/landscapes/<slug>` answered
  **410** for `rag`, `transformers`, `hyperspectral-image-fusion` and
  `text-to-motion-diffusion-model`. The ledger could not say which job a past request was for.
- **Not affected:** the landscapes' own data, the papers, insights and graph links, the courses and
  lessons, the v1 baseline. These two migrations deleted no row of the tables checked.
- **What `0009` would do without the fix:** run on a scratch copy, it deleted **all 330
  `claim_support` rows**. With foreign keys off it kept all of them, and
  `PRAGMA foreign_key_check` was clean.

### 2.3 The fix (step E0)

In `env.py`, for SQLite, on both paths:

1. `PRAGMA foreign_keys=OFF` on the migration's own connection, before the transaction (inside one
   it has no effect), then read it back and stop unless it is off;
2. open one transaction that takes the write lock first (`BEGIN IMMEDIATE`) and record the existing violations of `PRAGMA foreign_key_check`;
3. run the migrations;
4. check again before the commit: more violations than before between any two tables fail the
   command and name the tables;
5. close the connection. The application's connections always have foreign keys on.

- **What the check cannot see:** a link cleared to NULL or a deleted child row, which is what this
  bug causes. Only step 1 prevents that; the check is a second line, for links to missing rows.
- **All or nothing:** Python's SQLite driver does not open a transaction for schema statements by
  itself. Step E0 opens one explicitly, and tests that a migration failing halfway leaves the file
  unchanged. A command that runs several revisions is one unit: if the last one refuses, the
  earlier ones are undone too. Four existing downgrade tests expected the halfway version and now
  expect the starting one.
- **Tests** use the application's own engine, fill parent and child rows, and upgrade from `0004`
  to the newest revision. They compare row counts and links before and after, and must fail on
  today's `env.py`.
- `0001` to `0008` are not edited.

### 2.4 The repair

`scripts/repair_job_links.py`. The backups are opened read-only.

- It fills `job_id` **only where it is NULL**, and only when the backup's row has the same id and
  the same identifying fields (topic, version and time; or purpose, model, prompt version, attempt
  and time), and the job still exists with the same topic.
- It prints what it would change, job by job, and stops; `--yes` applies it in one transaction.
  The API and the worker are stopped first.
- It writes the two columns itself, not through a repository: a one-off, so no repository gains a
  way to set a link the pipeline never sets. It writes no `jobs` row.
- **Tried on a scratch copy:** 5 of 5 landscape links and 66 of 66 request links restored, no
  foreign key violation, and all four landscapes answer 200.

**One consequence.** The re-run keys of the format 2 courses, all four topics, recorded the missing
graph job as empty. Once the links are back, running the **format 2** build again would store a new
course version, which would become the current one, instead of reusing the stored one (checked on a
scratch copy). The frozen course row, its lessons and its `version_hash` do not change. So
the format 2 build is not run again on `data/app.db` after the repair; nothing in V2 needs it.

---

## 3. The database change: migration `0009`

Tables go from 30 to 31. Existing rows keep every value.

### 3.1 `courses`

| Constraint | Today | After |
|---|---|---|
| `ck_courses_format_known` | `format IN (1, 2)` | `format IN (1, 2, 3)` |
| `ck_courses_primer_matches_format` | `(format = 1 AND primer_sha256 IS NOT NULL AND primer_reviewed IS NOT NULL) OR (format = 2 AND primer_sha256 IS NULL AND primer_reviewed IS NULL)` | the same, with `format IN (2, 3)` in the second half |

Versions and the current course are already counted per topic **and format**, so a format 3 course
sits beside the format 2 one.

### 3.2 `lesson_claims`

`ck_lesson_claims_claim_label` also allows `rule_of_thumb` and `practice`. The format 2 code still
refuses both: its own label set does not change.

### 3.3 New table `bibliographic_records`

| Column | Type | Null | Meaning |
|---|---|---|---|
| `record_id` | string, primary key | no | `openalex:W…` |
| `source` | string, CHECK `source IN ('openalex')` | no | |
| `work_id` | string | no | `W…` |
| `title` | text | no | |
| `authors` | JSON list, in order | no | |
| `year` | integer | no | |
| `venue` | text | yes | |
| `abstract` | text | yes | Used only to check a name; never shown |
| `fetched_on` | date | no | |
| `record_sha256` | string | no | Over the other fields but `fetched_on` |

Also CHECK `record_id = source || ':' || work_id`. No other table points at it: a course document
carries the records it credits. The digits of `work_id` are checked in code, because SQLite's CHECK
has no regular expressions. The table stays empty until a record fetch is approved. A stored record
is never overwritten: storing other content for the same id is refused.

**Open, before any record is fetched** (V2-4b fetches papers only): the sources policy (section 6) deletes a stored
abstract on request. That needs a method, and a rule for what `record_sha256` then covers; if the
rule changes contract 8.4, the owner gets a proposed dated row.

### 3.4 Downgrade

Built and tested in E1. It refuses, changing nothing, while any format 3 course, any claim with a new label, or any
bibliographic record exists. Otherwise it restores the old constraints and drops the empty table.

### 3.5 Considered and left out

- **A `format` column on `lessons`.** Not needed: the re-run key names the contract. Library
  lessons of both formats share a key (`library/embeddings`) and one version sequence, and a course
  names the exact version it uses, so neither format can pick up the other's lesson. A test covers
  it.
- **Tables for credits, findings or practice items.** They are in the lesson document, and the claim
  rows cover every shown sentence (contract 2.6).

### 3.6 How it was tried

A draft of the upgrade ran on scratch copies of the real database: 17 courses, 74 lessons, 3,422
claims and (with the fix) 330 support rows, before and after. The
downgrade was written and tried in E1.

---

## 4. Design

### 4.1 Where the code goes

A new package, `backend/app/learn/format3/`, beside the format 2 modules. It stays pure, as today:
no storage, session, network or clock, and the only model call site is the existing checker.

| Module | Contents | Contract |
|---|---|---|
| `lexicon.py`, `lexicons.json` | Matching, and a copy of the word lists pinned equal to `docs/contract_v2/lexicons.json` | 9 |
| `expressions.py`, `normal_form.py`, `mathml.py` | Tokeniser and three grammars; normal form and equality; display | 3 |
| `code.py` | The closed code dialect, name closure, standard list (read as a syntax tree, **never run**) | 4 |
| `compute.py` | `compute_v2`: v1's functions by import, the added functions, counters, traces | 6.1–6.3 |
| `models.py` | File and document models, closed sets | 2, 12 |
| `files.py` | Outline, lesson, glossary, notation, credit list, reference-paper list, lab checks | 1, 6.6, 8, 10 |
| `credits.py` | Occurrences, checks, credit lines | 8 |
| `practice.py` | Practice items, made-up numbers, distractors | 6.4 |
| `symbolic.py` | Formulas, derivations and the number rule of symbolic blocks (added in E4) | 3.4, 3.5, 3.7 |
| `records.py` | What a block's records give, what a caption may say, visual references (added in E4) | 5.5, 6.1, 6.3, 6.5 |
| `log.py` | The log entry and its closed set of rule ids (added in E4) | 5.12 |
| `complexity.py` | Row checks, instances, totals | 3.6 |
| `verify.py` | `verify_v5`: the fixed order of 5.11 and the log | 5, 7 |
| `assemble.py` | Addresses, header lists, completeness, canonical form, hashes | 1.5, 2, 5.8 |
| `reading.py` | The reading copy: one HTML file, no script, SVG and MathML | 11 |

File access stays in the stage, as for format 2: it hands `files.py` what it reads. The stage is a
new `backend/app/pipeline/course3_build.py`. `build_course(..., contract=...)` keeps its default,
`contract_v1`, and hands `contract_v2` to it.

### 4.2 What is shared with format 2, and what is not

- **Imported unchanged:** sentence splitting, quote location, the concept library, retrieval, the
  compute functions, paper and allow-list loading.
- **Shared by moving a helper out** where both formats need the same one (the v1 rules behind
  contract 5.1 and 5.2, atomic file writing). Behaviour must not change.
- **The checker** gets a small interface so it can read a format 3 lesson; its prompt `check_v1` is
  not touched.
- **Not shared:** models, verification order and assembly. One verifier with format switches would
  put the frozen format at risk with every change.

### 4.3 Protecting format 2

- The contract, verifier, compute and assembly versions of format 2 do not change.
- The existing A4 tests pass **unedited**, apart from the tests that state the table count and that
  the storage label set equals format 2's, the `0008` downgrade refusal, which now expects the
  newest revision (step E0, section 2.3), and the two tests that an unknown course format is
  refused, which now use 4 because 3 is known (step E1).
- On a scratch copy of `data/app.db`, before the first step and after every step, each stored
  format 2 course reloads with the same `version_hash`.

### 4.4 Not served yet

The API reads format 2 only, so a format 3 course appears nowhere in the product until A6. The API
contract (`docs/api/openapi.json`) does not change.

### 4.5 Command

`make course-build TOPIC="rag" CONTRACT=v2` builds format 3 at zero spend and writes
`data/out/<slug>.course3.json`; `READING=1` also writes the reading copy from the reloaded course.
Without `CONTRACT` the command does what it does today.

---

## 5. The steps

Each step is committed when it is done. One pull request, opened when V2-4a is complete and merged by
the owner, holds all six (owner, 2026-12-29: pull requests at major milestones, not after each small
step. This replaces one pull request per step).

| Step | Work | Done when |
|---|---|---|
| **E0** Migration safety | `env.py` fix and its tests; the repair script and its tests | The tests fail on the old `env.py` and pass on the new. Then, with a separate yes: backup, dry run shown, repair, and all four landscapes answer 200 |
| **E1** Storage | Migration `0009`, models, a `BibliographicRecordRepository`, format 3 in `CourseRepository` | Upgrade, downgrade and refusal tested on filled databases through the application's engine; no drift between models and migrations. Then, with a separate yes: backup and migrate `data/app.db` |
| **E2** Expressions, code, compute | `lexicon`, `expressions`, `code`, `compute` | Every reference case of contract 3.3 holds; both top-k variants agree with a full sort; HNSW degree limits hold and repeated builds are identical; counters equal hand counts on small inputs |
| **E3** Files and models | `models`, `files` | Every error of contract 1.4 has a test, and nothing is written when one is raised |
| **E4** Verifier | `credits`, `practice`, `complexity`, `verify` | Every rule id of contract 5.12 has at least one test that triggers it and one near miss that does not; the order of 5.11 is tested, with step 7's repeats |
| **E5** Stage and reading copy | `assemble`, `course3_build`, `reading`, the command | A small made-up course builds, reloads byte for byte, is reused on a re-run, and prints a reading copy whose sentences equal the document; a failure halfway stores nothing |

**Why this order.** Most `make` targets run `migrate` first, so they apply any merged migration to
`data/app.db`. So **E1 must never be merged without E0**, and the new backup is taken before the first
`make` command after the merge.

**Each step ends with** `make check-all` and the invariant reviewer, plus the security reviewer for
E3 (reading files and lab folders) and E5 (HTML built from paper text). Results are reported before
a commit is proposed.

**Test content** is made up: a small world of invented lessons and papers. No real lesson is
written, and no expected value is copied from the evaluator's register or planted cases.

### 5.1 Points of the contract found while building E2 (accepted by the owner, 2026-12-29)

The contract leaves these open. The owner accepted all fifteen readings as recorded ("Accept all",
2026-12-29). The evaluator implements the same text separately, so they also go into the protocol's
deviation log (section 25), as the rows below the table. None came from a result.

| # | Contract | The question | Reading in the code |
|---|---|---|---|
| E2-1 | 3.2 | A subscript may be any name, but a reserved name can never be a symbol. Is `x_max` allowed? | Yes, bare and declared whole. `x_{max}` is refused |
| E2-2 | 3.3 rule 5 | A number to a fractional power is a symbolic factor. Is `sqrt(1)` one? | No: 1 to any power is 1, and 0 to a positive power is 0. `sqrt(4)` stays symbolic and is not `2` |
| E2-3 | 3.3 rule 5 | `sqrt(x^2)*sqrt(x^2)`: the opaque factor's exponents add up to 1 | It is `x^2` again |
| E2-4 | 3.3 rules 4, 5 | Is `A*A` equal to `A^2` for a matrix? The rules combine scalar factors only | No. Two factors are not one |
| E2-5 | 3.3 | Is an expression with no relation ever equal to an equation? | No |
| E2-6 | 4.1 | `{**d}` uses allowed nodes only; `**` is refused for arguments | Refused |
| E2-7 | 3.1, 3.3, 6.1 | No limit is given on size | Refused: brackets deeper than 40, a number over 1,000 characters, a value over 10,000 bits, `chunk_spans` with over 10,000 steps. No real lesson comes near |
| E2-8 | 6.2.3 | `layers` is `{node: linked ids}`, and JSON keys are text | Node ids as text keys, as numbers inside the lists |
| **E2-9** | 3.3 rule 5 | **A defect of the rule, not a reading.** The section says the comparison is sound wherever both sides are defined. It is not when a negative number stands under a root: `sqrt(-x)*sqrt(-y)` equals `-sqrt(x*y)` by the rule, but at x = y = -1 they are 1 and -1 | The rule as written, pinned by a test. **Proposed row:** state that the comparison is sound where everything under a root is non-negative, and change no rule |
| E2-10 | 3.3 | The kind of `argmin(c in C, ...)` over a set of vectors: "every other function is scalar" | Scalar, as written, though the result is a vector |
| E2-11 | 3.3 | The kind of a name bound over anything but a declared set; of a vector with two subscripts or a matrix with three | Scalar; unchanged by the subscripts |
| E2-12 | 6.3 | In `hnsw_build_trace`: the order of `kept`, whether `entry_point` is before or after the insertion, and a node's new layers | Ascending; after; not listed in `links`, having none |
| E2-13 | 6.2.1, 6.2.5 | `bm25_terms` with no documents, and an empty word | Refused |
| E2-14 | 6.2.5 | The keys of the `words` output | `symbols`, `count` |
| E2-15 | 6.1 | Negative zero | Shown as 0.0 |

**Rows DR-14 to DR-16**, approved by the owner ("Approve the rows", 2026-12-29) and entered in the
protocol's log word for word. Nothing has been scored under `contract_v2`.

- **DR-14. Expressions and code (contract 3.1 to 3.3, 4.1).** *Soundness:* 3.3's "sound under ordinary
  algebra on the domain where both sides are defined" holds only where everything under a root (a
  fractional power) is non-negative and the kind rule calls nothing scalar that is really a vector or
  matrix. It does so for an `argmin` over vectors, and for a name bound over an undeclared set of
  vectors. Outside that, rule 5 and the kind rule can find unequal things equal; both rules stay as written,
  and a reader judges such a formula. *Readings:* 1 to any power is 1, and 0 to a positive power
  is 0; other numbers to a fractional power stay symbolic. An opaque factor whose exponents add up to
  an integer is read again as that power. A product of equal vector or matrix factors is not
  their power. An expression with no relation never equals a statement with one. A binder other than
  `sum` and `prod` is scalar. A name bound with `in` over anything but a declared set is scalar. More
  subscripts than a kind has leave the kind unchanged. A bare subscript may be a reserved name when
  the symbol is declared whole (`x_max`); inside braces it may not. `**` in a dict is refused.
- **DR-15. Computed records (contract 6.1 to 6.3).** The keys of the HNSW `layers` are node ids as
  text. In a build state, `kept` is ascending, `entry_point` is the one after the insertion, and a
  layer the node creates has no entry in `links`. `bm25_terms` with no documents, and an empty word in
  either BPE function, refuse the record. Each item of the BPE `words` output is
  `{symbols, count}`. A negative zero is shown as 0.0.
- **DR-16. Size limits (contract 3.1, 3.3, 6.1).** Refused: brackets nested deeper than 40, a number of
  more than 1,000 characters, a computed value of more than 10,000 bits, and a `chunk_spans` record
  of more than 10,000 steps (n divided by size minus overlap, rounded down).

**Row DR-17**, approved by the owner ("Approve DR-17", 2026-12-29) and entered word for word.
Entering the first three rows showed that they left some things unclear. It describes what the code
does already and changes no behaviour. The evaluator applies the same limits (V2-4c), and an
acceptance report lists DR-17's known limit beside those of protocol section 20.

- **DR-17. Clarifies DR-14 and DR-16.** *Known limit:* DR-14's "a reader judges such a formula" holds
  only in the sampled lessons; elsewhere a formula wrongly found equal for the reasons in DR-14 is not
  caught. `argmin` and undeclared sets are examples there, not a complete list: `argmax`, and any
  function the contract calls scalar when its argument is a vector, are the same. *Powers:*
  "any power" in DR-14 means any rational power; `1^n` and `0^n` stay opaque factors. *Limits:* the
  bracket and number limits make an expression fail to parse; the 10,000-bit limit is on values in the
  exact arithmetic of 3.3 and 3.6, and an expression over it has no normal form or value, so it fails
  its check; the `chunk_spans` limit refuses the record (`record_invalid`) and is an addition to
  `compute_v1`'s behaviour, for format 3 only. *Strength:* DR-15's and DR-16's refusals are stricter
  than the contract's text, never looser.

### 5.2 Points of the contract found while building E3 (accepted by the owner, 2026-12-29)

The owner accepted all ten readings as recorded ("Accept all", 2026-12-29). None came from a result.
The evaluator implements the same text separately, so they also go into the protocol's log, as the row
below the table.

| # | Contract | The question | Reading in the code |
|---|---|---|---|
| **E3-1** | 2.4, 7.4 | Are the header, row labels and cells of a part R6 comparison sentences? 2.4 says every block stores its texts as sentences and makes no exception; 5.3, 5.4 and 7.4 treat "an R6 text" as a thing of its own | No. They are strings: no address and no stored claim row. A cell is `{text, source}` |
| E3-2 | 2.4, 7.4 | Does a comparison's header have a cell above its row labels? | Yes, in both forms: the header has one cell per column, the labels' included |
| E3-3 | 8.1 | "An entry with a `line` key is removed": the entry, or its line? | The entry. It credits nothing, so a header string or a mechanism that needs it refuses the file |
| E3-4 | 2.4, 8.2 | May a Gap's `missing` name a credited thing? 8.2 never scans a Gap, so its credit could not show | No: `InvalidLessonFile` |
| E3-5 | 1.4 | Breaches with no stated outcome | `InvalidLessonFile`: a `defines` outside a definition, or whose sentence lacks the term; an element of another level; a practice item with no objective or one of another level; a second recap of a level; a lab that does not parse, or imports beyond the standard library; four quotes in a finding; fewer than two derivation steps or evolution entries; a compute function not in the catalogue |
| E3-6 | 1.4, 5.12 | "An unknown link target": what of a target that exists but is of the wrong kind? | The file loads and the verifier drops the block or link. The same for a malformed `paper_id` and an offset out of range, as v1 |
| E3-7 | 1.4, 8.4, 8.5 | Which error has a bad `credit_records.yaml` or `reference_papers.yaml`? | v1's `InvalidReferenceList` |
| E3-8 | 2.4, 10.2 | Notation strings pass items 6 to 9 of 5.1, but against whose names? | The course's papers (since DR-19: the library's table, the reviewed lists' papers). No credit can cover one |
| E3-9 | 1.2, 6.6 | What strict loading refuses beyond an unknown key | YAML aliases, tags, repeated or non-text keys, dates, non-finite numbers and integers over 1,024 bits; a credited name that is not plain text; a concept id that is not a slug; in a lab, an encoding other than UTF-8 and invisible or direction-changing characters |
| E3-10 | 1.4 | A listed library lesson needed only **through** an unlisted one, and placed later | Not refused: the text covers a lesson and its own prerequisites |

**Row DR-18**, approved by the owner ("Approve DR-18", 2026-12-29) and entered in the protocol's log word
for word. Nothing has been scored under `contract_v2`.

- **DR-18. Course files (contract 1.2 to 1.4, 2.4, 5.12, 6.6, 7.4, 8.1, 8.2, 8.4, 8.5, 10.2).** *Comparisons:*
  the header, row labels and cells of a part R6 comparison are strings, not sentences: they have no
  address and no stored claim row, and the block's `sentences` is empty. In both forms of comparison
  with row labels, the header has one cell per column, the labels' column included. *Credits:* an entry
  with a `line` key, null included, is removed whole and credits nothing. A Gap's `missing` may not hold
  a credited name, since a Gap shows no credits. Notation strings are held to items 6 to 9 of 5.1
  against the names of the course's papers, and no credit covers one. *Also `InvalidLessonFile`:* a
  `defines` outside a definition, or in a sentence without the term; an element of another level; a
  practice item with no objective, or one of another level; a second recap of a level; a lab that does
  not parse, imports beyond the standard library (its tests may import `lab`), declares an encoding
  other than UTF-8 or holds an invisible or direction-changing character; more than three quotes in a
  finding; fewer than two derivation steps or evolution entries; a compute function not in the
  catalogue; a credited name that is not plain text; a concept id that is not a slug. *Drops, not
  errors:* a target that exists but is of the wrong kind, a malformed `paper_id` and an offset out of
  range are the verifier's. *Lists:* `credit_records.yaml` or `reference_papers.yaml` that fails to load
  or validate is `InvalidReferenceList`. *YAML:* strict loading also refuses aliases, tags, repeated or
  non-text keys, dates, non-finite numbers and integers over 1,024 bits. *Order:* "placed later" covers a
  lesson and its own prerequisites; a listed library lesson needed only through an unlisted one is not
  refused.

**Row DR-19**, approved by the owner ("Approve DR-19", 2026-12-29) and entered word for word. Entering
DR-18 showed two conflicts with the contract and six unclear points. `check_notation` was changed to
follow it; the verifier (E4) follows the rest.

- **DR-19. Clarifies DR-18.** *Comparisons:* contract 7.4, not the general rule for strings in 2.4,
  says what the texts of a part R6 comparison are held to; so a quote cell may hold a number its quote
  holds. *Notation:* the library's table is held to the names of the papers and records on the reviewed
  lists of 8.4 and 8.5, so no course can change whether it is valid; a course's own table is held to
  the names of the topic's map and foundation papers, with the topic's own name and aliases exempt as in
  5.1. *Terms:* "the term" in a `defines` sentence means the term or a declared variant. *Written credit
  lines:* an entry removed for its `line` is as if never declared: it is not a failed credit under 8.3
  and does not count toward two sources for one name; a name it would have covered is judged by 5.1
  alone. *Gaps:* "a credited name" means one credited in the same lesson, matched as in 8.2; one in
  `missing` is `InvalidLessonFile`. *Rule ids of the drops:* a malformed `paper_id` is `unknown_paper`;
  an offset out of range is `span`; a link to a block of the wrong kind or label is removed as
  `unlinked_research`; a synthesis or disagreement resting on one is `synthesis_links`; a `final` that is
  not a formula is `final_form`; an R6 cell from one, and a `code_block` that is not code, are
  `block_incomplete`. *Labs:* "parses" and "standard library" are Python 3.11's. The refused characters
  are Unicode categories Cc, except tab, line feed and a carriage return before a line feed, and Cf.
  *Practice:* a missing objective, or one undeclared or of another level, refuses the file; every other
  breach of 6.4 is `practice_invalid`.

**Still open after DR-19** (found by the eval-engineer). The owner decided points 2, 7 and 8 on 2026-12-29,
before the verifier was written; the others keep what the code does. All go into one row with what E4
found (section 5.3).

| # | Contract | The question | What the code does today |
|---|---|---|---|
| 1 | 6.4, v1 C18 | A practice item with a required field missing or empty: file error or drop? | File error |
| 2 | 6.4, 5.12 | Do a practice item's `uncomputed_number`, `research_in_teaching`, `expression_invalid` and `final_form` keep their own ids, or become `practice_invalid`? | **Decided:** they keep their own; `practice_invalid` is for the item's own form |
| 3 | 5.1, 8.4 | Do a record's names for the notation check include the `names` of its list entry? | Whatever the stage passes in (E5) |
| 4 | 8.3 | Is a declared credit that fails still a credited name in a Gap's `missing`? | Yes: refused |
| 5 | 6.6 | A link or an author's name in a lab file: file error or drop? | File error |
| 6 | 7.4 | An R6 cell whose `quote` or `record` index does not exist | Dropped: `block_incomplete` for the quote, `record_invalid` for the record |
| 7 | 7.5, 5.10 | An `evolution` left with one entry: kept or dropped? | **Decided:** dropped whole (`block_incomplete`), so R9 is `part_missing` |
| 8 | 7.1 | A `supports` link from a block that may not say it: removed, or kept without effect? | **Decided:** removed and logged; a block left with no link is `unlinked_research` |

**Left for E5** (the stage): `NoLandscape`, `NoCoursePapers`, `ReservedTopicSlug`, `LibraryQuoteCap` and the
reading of `reference_sources.yaml`; that no job, row or file is written when an error is raised (here
the reader cannot write at all); using only `reviewed: true` entries; and the real `Reader`. It must
resolve `data_dir` once, refuse a link at **every** part of a path, open regular files only, read at most
a few hundred KB (the only bound on some quadratic checks), return `None` only for a missing file or
folder, and raise nothing but `Unreadable` with a fixed reason that holds no absolute path.

**Left for E4**, done there: the shown fields that are neither sentences nor `strings()` and need a grammar
or the plain-text rule (diagram node ids, `implements`, and a complexity block's algorithm, variant, steps,
shapes, factors, sequence and variable symbols).

### 5.3 Points of the contract found while building E4 (accepted by the owner with DR-20, 2026-12-29)

| # | Contract | The question | Reading in the code |
|---|---|---|---|
| E4-1 | 6.4, 5.12, DR-19 | Point 2 above. DR-19 says "every other breach of 6.4 is `practice_invalid`" | Decided: the rule the contract names; `practice_invalid` only for the item's own form |
| E4-2 | 7.5, 5.10 | Point 7 above | Decided: dropped whole. Two entries for one work are one line |
| E4-3 | 7.1 | Point 8 above | Decided: the link is removed and logged |
| **E4-4** | 3.7, 5.11 | A number of a complexity block can outlive the only row that held it, when the row falls in step 7. 5.11 names no second look | The number rule is applied again in step 7b; the sentence is `uncomputed_number` |
| **E4-5** | 2.4, 5.1 | The texts inside a compute record's inputs (BM25 documents, say) are shown, but 2.4 lists only a widget's inputs and a `computed` query | As the text says: plain text only. **So a method's name in such a document is shown without a credit** |
| E4-6 | 3.6 | "The equality of asymptotic totals and conversions" is the evaluator's: does "asymptotic" cover the conversions? | Yes. An **exact** conversion must equal its row times the factor on the grid |
| E4-7 | 3.6 | Must a total's rows be of its own operation? | Yes: `query.total` adds `query.*` rows |
| E4-8 | 3.6, protocol 6.2.4 | How large a grid is checked? A result below zero? | A row that needs more than 20,000 points is refused, and so is an instance below zero |
| E4-9 | 8.2, 8.3 | A credit to a stored paper with no date, whose line could state no year | `credit_unresolved` |
| E4-10 | 8.3, 5.12 | Is a failed credit itself logged? | Yes, once, with an empty block id |
| E4-11 | 7.5 | Which plain-text rule holds a paper's title and authors? | Since DR-21, the sentence rule: a title with `{` drops its line. (DR-20 had v1 5.6's rule for titles) |
| E4-12 | 2.3, 3.5, 5.12 | A step or justification of two sentences: which rule? | `plain_text` |
| E4-13 | 6.4 | Is the 1 of `x_1` a number to be computed in an exercise's expression? | No; it names a symbol. In a symbolic block it is a literal the text may repeat |
| E4-14 | 7.4 | An R6 cell whose `quote` or `record` does not exist (point 6) | `block_incomplete`; `record_invalid` |

**Known and left as in v1:** a `metadata` field with nothing stored gives no line and no log entry (a block
left with no line is logged); a `short_name` the paper does not have becomes null; a reference quote over
the cap goes and its sentence stays. A `follows` credit whose block is gone is removed with no entry, since
5.12 names no rule for it. A complexity block that loses its last sentence falls with its rows, which are
not logged one by one, so E5 counts `many_dropped` from the lesson, not from the log.

**Row DR-20**, approved by the owner ("Approve DR-20", 2026-12-29) and entered in the protocol's log word
for word. It carries points 1, 3, 4 and 5 too.

- **DR-20. The verifier (contract 2.3, 2.4, 3.5 to 3.7, 5.1, 5.11, 5.12, 6.4, 6.6, 7.1, 7.4, 7.5, 8.2 to
  8.4).** *Practice, replacing DR-19's last sentence:* a breach of 6.4 has the rule id the contract names
  for it (`uncomputed_number`, `research_in_teaching`, `expression_invalid`, `undeclared_symbol`,
  `final_form`, `plain_text`, `record_invalid`); `practice_invalid` is for the item's own form. A missing
  objective, or one undeclared or of another level, and a required field missing or empty, refuse the
  file. A number in a subscript of an exercise's expression names a symbol and is not held to the number
  rule. *Complexity:* 3.7 is applied again in step 7b to a block that has lost a row. An exact conversion
  equals its row times the factor on the grid. A total's rows are of its operation. A row that needs more
  than 20,000 grid points, and an instance below zero, are `complexity_invalid`. *One sentence:* a step or
  a justification of more than one is `plain_text`. *Research:* an `evolution` with fewer than two shown
  entries is dropped (`block_incomplete`), and two entries for one work are one. A `supports` link from a
  block that may not say it is removed and logged. A cell of a part R6 comparison whose quote does not
  exist is `block_incomplete`; one whose record does not is `record_invalid`. A title line is held to the
  plain-text rule for paper titles. *Credits:* a credit to a paper with no stored date is
  `credit_unresolved`. A failed credit is logged once with an empty block id. In a Gap's `missing`, a
  declared credit that fails is still a credited name. The names of a reviewed record for the notation
  check include those of its list entry. *Labs:* a link or an author's name in a lab file is
  `InvalidLessonFile`. *Known limit:* texts inside a compute record's inputs, other than a widget's, are
  held to the plain-text rule only, so a name there is not checked; the reader sees them.

**Row DR-21**, approved by the owner ("Approve DR-21", 2026-12-29) and entered word for word. Entering
DR-20 showed the eval-engineer four conflicts and thirteen unclear points. Two entries change something:
*Title lines* reverses a sentence of DR-20, and the code was changed to follow it (E4-11); *Known limit*
corrects a claim. The rest says what the code already did.

- **DR-21. Clarifies DR-20.** *Known limit:* "the reader sees them" holds only in the sampled lessons;
  elsewhere an uncredited name in a compute record's inputs is not caught. *Title lines, replacing DR-20's
  sentence:* a generated `metadata` or `evolution` line, with its title, authors and venue, is held to the
  plain-text rule for sentences, so that no shown sentence can fail CS8; a line that breaks it is dropped
  (`plain_text`). *Contract text replaced:* 6.4's "A breach is `practice_invalid`", and 5.10's list, to which
  an `evolution` with fewer than two shown entries is added. TP6.2 joins DR-10's E-level only list, since an
  option with no `why` refuses the file. *Grid limit:* the 20,000 points are counted over the variables of the
  expressions compared and those that bound them; every row of the public index stays under it. "An
  instance below zero" means its result. *One sentence:* "a step" is one of a `steps` block and "a
  justification" one of a `derivation`; a quiz `why` of more than one sentence is `practice_invalid`.
  *Practice:* an empty list where the contract needs an item refuses the file; one too short or too long is
  `practice_invalid`. A subscript's number written in the item's text is held to the number rule; in a
  symbolic block it is a literal of the expression. *Research:* one work is one id; a paper and a record
  are never matched. A removed `supports` link is `unlinked_research`. A cell naming a block the lesson
  does not have refuses the file. An `evolution` entry for a paper with no stored date is `unknown_paper`;
  a title line for one is not made. *Log:* a failed credit's entry has the name as `original` and a null
  `position`, and does not count toward `many_dropped`. No entry is written for a `follows` credit whose
  block is gone, a `short_name` made null, a metadata field with nothing stored, a reference quote
  over the cap, or the rows of a complexity block that falls with its last sentence. *Notation:* a list
  entry's names apply to the library's table only and are matched as items 7 and 8 of 5.1. *Labs:* a link is
  `://`; the authors are those of the lesson's course papers (5.1).

**Open after DR-21** (found by the eval-engineer; settled by the owner with DR-22, section 5.4).

| # | Contract | The question | What the code does today |
|---|---|---|---|
| 1 | 3.6 | "Every row of the public index stays under" the grid limit is a rule for an index that does not exist yet: seven variables with no upper bound already pass 20,000 points | Refuses such a row; V2-4c must check the index against the limit, totals included |
| 2 | 3.7 | In a formula with `x_10`, may the text say "10 times faster"? | Yes: the 10 is a literal. Reading a subscript as a name, as in exercises, would close it |
| 3 | 6.6 | Do the authors of a credited **record** count in a lab file? DR-21 names course papers only | They are refused if the stage passes them in (E5) |
| 4 | 2.4, 10.2 | A name from a reviewed record in a **course's** notation table | Not checked |
| 5 | 5.7, 7.5 | A stored work whose title line is dropped can leave R9 with too few entries, and the Gap's fixed sentence would then be untrue | The `evolution` falls; the writer needs another work |
| 6 | 7.5 | A paper and a record of the same work are two entries | Accepted; the owner's review of the record list guards it |

**Left for E5** (done there): step 8 of 5.11 (addresses, the credits shown and their first occurrence, header lists,
footer, completeness); the order across lessons, with `Scope.functions` and the course's quote counts
handed from lesson to lesson; and making the checker read a format 3 lesson (`VerifiedLesson.teaching_items`
and `research_items` have the shape it reads; its prompt is not touched).

### 5.4 Points of the contract found while building E5 (settled by the owner with DR-22, 2026-12-29)

Settled with points 2 to 6 of "Open after DR-21" in one row, before the evaluator is written (V2-4c).

| # | Contract | The question | What the code does today |
|---|---|---|---|
| 1 | 8.2 | The order in which a name's first occurrence is found | The header first, then block by block; in a block, its sentences before its other strings |
| 2 | 8.2 | Is a mechanism's `credit` an occurrence? | Yes, in the header, after the header strings |
| 3 | 8.2 | Where a `follows` credit stands on a block with no sentence, and with two blocks | On the block itself; each has its line |
| 4 | 2.4 | Values of `synthesis` and `links` on an ordinary sentence | Teaching: false and an empty list. Any other label: null |
| 5 | 2.6 | What `taught_by` lists | Every shown block outside practice that has the objective's tag, whatever its label or level; `objective_untaught` is stricter (5.8) |
| 6 | 5.8 | The `id` of each missing item | An objective, level, part or term: itself. `m1:D3`, `m1:failure`, `core:predict`, `deeper:quiz`, `deeper:problem`, `deeper:application`, `m1:core:example`, `quiz` (recall share), `deeper` (evidence) |
| 7 | 5.8 | Does a waiver of D4 also waive the element `visual`? And the other way? | Yes; no |
| 8 | 6.5 | The links and visits of a `graph` | Links as stored, from and to; visits numbered from 1 within the layer; a one-dimensional vector has y = 0 |
| 9 | 2.5 | Which records the course document lists | Only those a shown credit names |
| 10 | 5.7 | Fields of an unwritten lesson | The outline's header, one Gap block with the id `unwritten` in Core, nothing listed as missing |
| 11 | 6.6 | A link in a lab folder that is not one of its three files | Refused too, at any depth |
| 12 | 2.6, CC6 | The support rows of the new kinds | One `span` per quote of a `finding`; `computed` for an example or computed sentence, except a widget's; `metadata`; none for a rule of thumb, practice, Gap, disagreement or R6 comparison |
| 13 | 11 | Reference quotes and the numbers a practice item was made from | Shown: the first beside its sentence, with no address; the second marked as hidden |
| 14 | 2.6 | Do reference quotes count toward the reading time? | No: shown sentences and the quotes of `research` and `finding` only |
| 15 | 6.3 | How long may a trace be? | At most 1,000,000 numbers and texts in the states of one record; past that the block is dropped (`record_invalid`). The same holds for a number no float can hold |
| 16 | 1.5 | v1 leaves names such as `review` and `seconds` out of the hash **wherever they occur**. A code function or a complexity variable with such a name is then outside the hash, and a change to its declaration goes unnoticed | Since DR-22, left out only at their own places (it did as v1 says) |

**Row DR-22**, approved by the owner ("Approve DR-22", 2026-12-29) and entered in the protocol's log word
for word. It settles the six points of 5.3 and the sixteen above. The code follows its hash clause
(`assemble3_v2`). The clause's brackets do not list the course's own `version_hash`; that field of v1 5.9 is
also left out, at its own place, because a hash cannot be part of what it hashes:

- **DR-22. Clarifies the contract where building E5 found it open.** *As the code does today:* points 1 to
  15 of plan 5.4, and points 2 to 6 of "Open after DR-21" in plan 5.3; in a lab file the authors of a
  credited record count as those of a course paper do. *Grid limit:* V2-4c checks every row of the public
  index, totals included, against the 20,000 points before the index is frozen; a row over it gets an
  upper bound for a variable. *Hash, a change:* for format 3 the fields of v1 5.9 are left out only at their
  own places (`review` of a lesson and of its summary, `review_state` of a footer), so that a name a writer
  chose is always in the hash.

Points 1 to 15 above and 2 to 6 of "Open after DR-21" are part of the protocol through this row: a change to
them needs a new dated row.

**Open after DR-22** (found by the eval-engineer while entering it; **not decided by the owner**). To be
settled in one row at the start of V2-4c, before the evaluator is written.

| # | Contract | The question |
|---|---|---|
| 1 | 3.6 | One upper bound does not bring a seven-variable row under 20,000 points: 78,125 become 59,375. Four in a chain do (about 12,900); four under one shared variable make it worse (94,875). A bound must also be true of the algorithm. And the points are counted over the variables of expressions, which the public index does not hold: V2-4c needs a worst case over all of a variant's variables, or the register's rows |
| 2 | 2.6 | Leaving reference quotes out of the reading time changes "every shown sentence and quote"; DR-22 calls it a clarification |
| 3 | 11 | Reference quotes have no address in the reading copy, so the evaluator cannot compare them through `data-quote` |
| 4 | 8.2, CR14 | "Reading order", while the code takes a block's sentences before its other strings: a credit line may stand after the place a reader first sees the name |
| 5 | 8.2 | A `follows` credit on two blocks has a line on each; 8.2 says a later one "is covered, not repeated" |
| 6 | 6.6 | DR-22 widens DR-21's sentence on lab authors without saying that it replaces it. In DR-21 a "link" is `://`; in point 11 above it is a file system link |
| 7 | 1.5, CR1 | The hash clause is a third change to v1 5.9, which neither text names; its brackets omit the course's `version_hash`. The evaluator's present `strip_volatile` works by name: right for format 2, not for format 3 |
| 8 | 3.7, CS6 | "10 times faster" beside `x_10` passes 3.7, and CS6 (ii) may fail it |
| 9 | 8.3 | What happens when a mechanism's `credit` fails |
| 10 | 6.3 | Trace limit: do object keys count, and does it hold for `graph` and practice records? |
| 11 | 2.6, CC6 | Which sentence a `finding`'s `span` rows belong to; the rows of synthesis and referenced Teaching |
| 12 | 2.5 | A record used only in an `evolution`, a `metadata` line or an R6 cell is not in the course document; the evaluator must read it from the snapshot |
| 13 | 5.7 | The time estimate of an unwritten lesson |
| 14 | 11 | That a record's counters are still never shown outside a `trace` |

---

## 6. Keeping the evaluation independent

- The evaluator never reads `backend/app/learn/**`. It works from the protocol and the contract.
- If building shows that the contract is ambiguous or cannot be implemented as written, work on
  that point stops and the owner gets a proposed dated row. The engine does not settle it silently.
- If a storage change breaks an evaluation test, the eval-engineer fixes it, not this work.

## 7. Risks

| Risk | What limits it |
|---|---|
| The engine and the evaluator read a rule differently | That is what the separate evaluator is for; a difference is settled by a dated contract row |
| The expression normal form accepts or refuses wrongly | The contract's reference cases, and cases of my own around each rule |
| The verifier is too strict to write lessons for | Every drop is logged with its rule and position; the pilot (V2-5) tries it on three lessons before thirty are written |
| A shared helper changes format 2 | The hash check of section 4.3 at every step |
| Untrusted paper text in the reading copy | Everything is escaped; no script, no outside resource |

## 8. What V2-4a does not do

- No lesson, outline or glossary content (V2-5), and no change to the frozen course, the sample or
  the score sheet.
- No paper or record fetch (V2-4b), no evaluator or registers (V2-4c), no running of lab code
  (V2-4d).
- No API or frontend change (A6) and no model-written lessons (A8).
- No new dependency, and no CSP change.
