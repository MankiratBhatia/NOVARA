# NOVARA learning, step V2-4c: the evaluator (build plan)

Date: 2026-12-29. Status: **DR-23 and DR-24 approved by the owner on 2026-12-29 ("Approve
both rows"); F0 done; F1 done, with its readings settled by
DR-25, approved by the owner on 2026-12-30 (section 4); F2 done, with its open readings settled
by DR-26, approved by the owner on 2026-12-30 (section 5).** Every push and merge needs a separate yes.

Inputs: the evaluation protocol (`docs/EVALUATION_PROTOCOL_COURSES_V2.md`, sections 5 to 7, 18, 23),
`contract_v2`, and "Open after DR-22" in `docs/PHASE_8_LEARNING_V2_4A_PLAN.md` 5.4.

Spend: **₹0.** No model request, no network request, no new dependency, no write to `data/app.db`.

## 1. What V2-4c builds

A separate program that checks a format 3 course against the written rules without sharing or reading
the engine's code. The eval-engineer writes all of `eval/**`; the main session never edits it and never
opens the sealed registers.

| Step | Work | Done when |
|---|---|---|
| **F0** | Rows DR-23 and DR-24 approved and entered; the document's shape exported; the reference quote's address | Rows in the log, tests pass |
| **F1** | The evaluator's own expression grammars, the comparison of growth rates (5.4.4) and its own `compute_v2` with counters | The reference cases of contract 3.3 hold, the growth relations under W1 to W10 and W18 to W20 are decided as registered, and the counters equal hand counts |
| **F2** | The public index and the sealed registers, from stored papers and the evaluator's own derivations; every variant within the grid limit | Frozen before any v2 lesson exists: the manifest's sha256 in its own commit |
| **F3** | The v1 structural gate re-read for format 3, and TS1 to TS21 | Each check has passing and failing tests |
| **F4** | TS22, against the registers | W1 to W20 give their verdicts on fixture registers; each sub-check has passing and failing tests |
| **F6** | The harness: sealing, reading-copy check, sheets, passes, draw, run log; command names in `docs/EVALUATION.md` | Every command prints its plan and does nothing without `--yes` |
| **F5**, last | The planted cases of section 7, which also test the harness, and acceptance (7.5) | Every case but TP11.1 to TP11.5 gives its registered outcome; the code's sha256 recorded, harness included |

One pull request at the end, with the owner's yes.

**Known at the start**

- TS11 (labs) stays not measurable until V2-4d.
- A name whose introducing work is not on arXiv (BM25) needs a bibliographic record, and none is stored.
  Such names enter the register as `fetch_pending`, which bars them from lessons (TS15 (f)) until the
  record is fetched under its own approval; the index shows which names are barred (DR-24).
- The nine reference papers are stored (2026-12-29), so the register can cite them. HNSW has its
  abstract only.
- The evaluator reads papers and passages only. `data/app.db` also holds the v1 lessons, whose text is a
  forbidden source (6.3). So the main session makes it a separate copy under `data/eval/courses/v2/` that
  holds only the paper, author, passage and bibliographic record tables; `data/app.db` is only read. Made 2026-12-29: `papers.db`, 1,994 papers and
  17,527 passages, sha256 `b2447f6db62fb490e97b0639be0d0616e466f7b45e534f794980774ac834ce17`.
- The sealed files are gitignored and sit in this worktree. A second copy is kept under the main folder's
  `data/eval/courses/v2/`, so removing the worktree cannot lose them; the committed sha256 shows that the
  copies agree.

## 2. Row DR-23 (approved): the contract

It settles the fourteen points left open after DR-22, and adds the document's shape. The eval-engineer
checked the first draft (2026-12-29); its corrections are in this text.

| # | Contract | Settled as | Code |
|---|---|---|---|
| 1 | 3.6 | The limit is counted over **all** the variables of a variant, the worst case for any row or total, so the public index alone shows that it holds. Up to six variables fit (at most 15,625 with no upper bounds), except when five share one upper bound (24,859). A set that does not fit is split into smaller algorithms, or one variable becomes a stated constant, which the index gives. A bound is added only when it is true of the algorithm | As today |
| 2 | 2.6 | Reading time counts shown sentences outside practice and the quotes of `research` and `finding`; not reference quotes. A change to 2.6, not a clarification | As today |
| 3 | 11 | A reference quote gets an address of its own, `data-reference`, so that the evaluator can compare it | **One attribute** |
| 4 | 8.2 | Reading order is defined: the header, then each block's sentences, then its other strings | As today |
| 5 | 8.2 | "Not repeated" is about occurrences of a name. A `follows` credit has none, so each has its line | As today |
| 6 | 6.6 | One sentence replaces the two on lab authors; both kinds of link are refused | As today |
| 7 | 1.5 | The full list of what the hash leaves out, as a third change to v1 5.9 | As today |
| 8 | 3.7, CS6 | The automatic check follows 3.7. A sentence that uses such a number like a result ("10 times faster") is **listed for the reader**, report-only; it does not fail | As today |
| 9 | 8.3 | A mechanism's `credit` that is not declared or fails refuses the file | As today |
| 10 | 6.3 | Values count, keys do not; the limit holds for a record's states in any block | As today |
| 11 | 2.6, CC6 | Which support rows each sentence has | As today |
| 12 | 2.5, 8.4 | The course document lists credited records only, a change to 8.4; the evaluator reads others from the snapshot | As today |
| 13 | 5.7 | An unwritten lesson's time follows the general rule: 1 minute of reading, 0 of practice | As today |
| 14 | 11 | A record's counters are shown only in a `trace` | As today |
| new | 2.4 to 2.6, 6 | The contract gives a document's content but not its field names, and the evaluator may not read the engine to find them. They are exported to `docs/contract_v2/document.schema.json`, without any description | **Export and a test** |

Grid points counted for whole variable sets, by a script independent of the engine:

| Variables | Points |
|---|---|
| Top-k: N, d, k ≤ N | 95 |
| HNSW, all: N, d, M ≥ 2, ef_construction, ef, k ≤ N | 11,875 |
| Six, no upper bounds | 15,625 |
| IVF-PQ, all: N, d, C, nprobe ≤ C, m ≤ d, K ≥ 2, k ≤ N | **34,295** (over) |
| The same with K a stated constant | 6,859 |
| Seven, no upper bounds | **78,125** (over) |

**Text in the log:**

- **DR-23. Settles the points left open after DR-22.** *Document shape:* the format 3 course and lesson
  documents, the verification log's entries and the stored claim and support rows have the field names and
  types of `docs/contract_v2/document.schema.json` (sha256 `9b45bf8e150104fb8f42a772e7cab9182cd1f980d2af3a2484d2f0a652f13fe8`),
  which is part of the contract. It fixes shape only; where it and the contract's rules differ, the contract
  holds until a dated row. *Grid limit, replacing DR-22's sentence:* before the public index is frozen, V2-4c
  counts the points of 6.2.4 over all the declared variables of each variant, which is the most any of its
  rows, totals included, can need; no variable's lower bound is above that of the variable that bounds it. A
  variant over 20,000 is split into algorithms with fewer variables, or a variable becomes a stated constant,
  whose value and meaning the public index gives; an upper bound is added only where it is true of the
  algorithm. *Reading time, a change to 2.6:* W counts every shown sentence outside practice items and the
  quotes of `research` and `finding` blocks; reference quotes are not counted. An unwritten lesson follows
  the same rule. *Reading copy, a change to 11, replacing "with no address" in DR-22's point 13:* the text of
  each shown reference quote is one element with `data-lesson`, `data-block`, `data-sentence` and
  `data-reference` (its position from 0 in the sentence's `support_records`). A sentence's own element is the
  one without `data-reference`. A `research` or `finding` quote's element has `data-lesson`, `data-block` and
  `data-quote` (its position from 0; 0 for `research`). A complexity row's has `data-lesson`, `data-block` and
  `data-row` (the row's id). The evaluator compares the text of sentences and quotes with the document; for a
  row it compares the id, and that the source of the row's expression is in the element's text or accessible
  label. The counters of a record are shown only in a `trace`. *Credits:* "reading order" in 8.2 is the
  header, then block by block, a block's sentences before its other strings. "Covered, not repeated" is about
  occurrences of a name; a `follows` credit has none, so each one shows its line, on its block's first
  sentence, or on the block when it has no sentence. A mechanism's `credit` that is not declared in `credits`,
  or fails under 8.3, is `InvalidLessonFile`. *Labs, replacing DR-21's and DR-22's sentences:* the names
  refused in a lab file are the authors of the lesson's course papers (5.1) and of the records it credits,
  matched as item 6 of 5.1; a file that holds `://`, and a file system link anywhere in the folder, are
  refused too. Each is `InvalidLessonFile`. *Hash, a third change to v1 5.9:* what format 3 leaves out is the
  course's `version_hash`, `review` of a lesson and of its summary, and `review_state` of a footer, each at
  its own place only. A format 3 document holds no build time, job id or timing, and no database id but
  `passage_id`, which is content. Everything else is hashed, whatever its name. The evaluator's hash for
  format 2 does not change. *Numbers in symbolic blocks:* CS6 (ii) is read as contract 3.7. Every sentence or
  string of a `formula`, `derivation` or `complexity` block that holds a number token and either matches items
  3 to 5 of 5.1 or holds a comparative word of v1 5.3 is listed for Reader 1, report-only, as DR-4 lists the
  givens; it needs no verdict, and outside the sampled lessons nobody judges it. *Trace limit:* the 1,000,000
  counts the numbers and texts in the values of a record's states, not their keys, and holds in every block
  that has a record. *Support rows:* each claim sentence of a `finding` has one `span` row per quote of its
  block, and of a `research` block one for its quote; a Teaching sentence that was checked has one
  `model_check` row per entry of its `support_records`; a synthesis sentence has none. *Records, replacing
  "the records a course uses are in its document" in 8.4:* the course document lists only the bibliographic
  records a shown credit names; the evaluator reads one used only by an `evolution` or a `metadata` line from
  the snapshot.

## 3. Row DR-24 (approved): the evaluation rules

Found by the eval-engineer while checking DR-23: places that would stop the evaluator, or where two sound
readings give different verdicts. **Three are changes**, marked below.

| Point | In plain words |
|---|---|
| **Acceptance, a change** | Five planted cases test labs, which nothing can run before V2-4d. The evaluator is accepted without them; until then a lesson with a lab cannot pass |
| **Optional steps, stricter** | A lesson must cover a step the index lists as optional, or say why not |
| **Title lines, looser** | A paper title the code generates cannot fail a lesson for using a term too early or naming something barred |
| Pending names | Writers see which names may not be used yet, never which work the register expects |
| Declaration | One complexity block covers a function and its helpers |
| Grid points | A point the algorithm cannot run on is skipped and counted |
| Bounds | A conversion keeps its O, Θ or Ω, and a total claims no more than its rows |
| Forms, exercises, names | Which table or list a check reads |

**Text in the log:**

- **DR-24. Rules the evaluator needs before it is written.** *Acceptance, a change to 7.5 and 23:* at V2-4c
  the evaluator is accepted on 100% of the planted cases other than TP11.1 to TP11.5, which the record names
  as not run. Until V2-4d, TS11 is not measured, so a lesson with a lab cannot pass the gate. When the runner
  exists, every planted case is run again, and all must pass before a lesson with a lab is gated. *Optional
  steps, stricter (TS22 (d)):* a step the index lists as optional needs a comparable row or a
  `not_applicable` with a reason; neither is incomplete accounting. DR-7 holds for optional steps too. An
  optional operation with no listed step needs nothing. *Title lines, looser:* in TS17 and TS15 (f), a
  generated `metadata` or `evolution` line counts as a quote. *Pending names (6.5, 18):* the public index
  marks a name that may not be used yet as `not_usable_yet`, and the eval-engineer may report those names,
  never the work the register accepts. Moving an entry from `fetch_pending` to `stored` or `metadata_only`
  once its source is stored is not a change under 6.5 (i); it is logged with its stage. *Declaration duty
  (TS22 (g) (i)):* one `complexity` block with the inferred algorithm and variant covers the function its
  `code_block` names, every function that one calls and every function that calls it, directly or through
  helpers. *Grid points with no valid input:* a point whose values the catalogue function refuses for every
  input is skipped in TS22 (b) and counted in the report. *Bound symbols (3.6, TS22 (a)):* a converted
  asymptotic row has its source's bound symbol. A total is Θ only when all its rows are Θ, O when they are Θ
  or O, Ω when they are Θ or Ω; O and Ω rows are never totalled together. *Forms:* TS4, TS5 and TS19 use the
  tables of contract 2.7 and 7.6. *Exercises:* TS7 also reads the expressions of an exercise, and TS8 its
  steps and `final`. *Names:* in TS15 (e) an occurrence is covered only when it lies inside an occurrence of a
  name in that sentence's own credits (a block's or the header's for a string). The short names of TS21 (b)
  are those of 5.1 item 9.

**To watch in the pilot:** TS21 (b), read as written, fails a claim that names a rival method by its
declared short name while quoting another paper, even when the quote names that rival. The rule stays; it is
looked at again after the pilot.

## 4. Row DR-25 (approved): what F1 showed

Approved by the owner on 2026-12-30. The evaluator's expressions, grids and `compute_v2` were written without sight of the
engine, then compared with it by the main session on random inputs (2026-12-29): about 32,000 expressions
and 212,000 records. Parsing, equality, exact values, grids, and the traces and counters of every algorithm
agree. What differed, or was read two ways, is settled here. The table shows what the row asked of each side.

| Point | In plain words | Engine | Evaluator |
|---|---|---|---|
| Comparing growth rates (5.4.4) | Steps 5 and 6, as written, reject one true bound and accept one false bound. The evaluator says yes or no only with a proof, else "undecided" | Not used | As built |
| Fusion scores | A tie in `rrf` could be decided by rounding noise (66 of 20,000 random cases put tied documents in the wrong order). The correctly rounded sum ends that | **Changes** | As built |
| Shape of `rrf` | A list of `{id, score}`, like the other rankings | As today | Changes |
| Ids | An id is a text; an integer is read as its text, so `1` and `"1"` are the same | As today | Changes |
| Repeated ids | A ranking that lists an id twice is refused | **Changes** | Changes |
| Empty or negative inputs | Refused, not computed as nothing | One change (`bm25` without documents) | Changes |
| Order of factors | Only vectors and matrices keep their order; sets and functions do not | As today | Changes |
| Size limits | What counts as a bracket and as 10,000 bits | One change (it refuses some allowed numbers) | As built |

**Done on 2026-12-30.** Both sides follow the row. Compared again on random inputs, malformed ones
included: about 418,000 records and expressions, no difference. Beyond the table, three things changed. The evaluator
counts brackets inside a subscript with those around it, and reads a logarithm of held variables only as a
positive constant where step 3 says so. The engine gave a kind to a name bound over an applied function;
DR-14 makes it scalar, and it now is.

**Text in the log:**

- **DR-25. What building the evaluator's first step showed.** *Growth rates, replacing steps 5 and 6 of
  protocol 5.4.4:* f ∈ O(g) holds when, for each monomial of f, one set of weights meets the polynomial
  inequalities on every extreme ray and the logarithmic ones wherever the polynomial ones are tight; it fails
  when a family of inputs in the domain along which f/g is unbounded is found; otherwise it is undecided. In step 3, a logarithm of an expression that
  holds only constants and held variables is 0 where that expression is 1 and a positive constant where it is
  above 1, `min` and `max` included, where that can be shown; otherwise it is undecided.
  *Sums (contract 6.1):* "every sum of floats is the correctly rounded sum" holds for the functions of
  `compute_v1` too in format 3, except a BM25 score, which stays the left-to-right sum of 6.2.1. *Shapes:*
  the output of `rrf` and its `totals` are lists of `{id, score}`; an item of `pair_counts` is
  `{pair, count}`. *Ids and tokens:* in `rrf` and the ranking metrics an id is a text, and an integer is read
  as its decimal text; a token is a text. A `ranking`, or a list of `lists`, that holds an id twice is
  refused; `relevant` is a set. *Refusals:* an empty `lists`, `documents` or `words`, an empty text in a merge
  pair, and a k below 0 in a ranking metric refuse the record. *Order of factors (3.3, rule 7):* only
  symbols of the kinds vector and matrix keep their order; a set and a function do not, and an application of a declared function
  keeps it only by its declared `result`. A declared set with a subscript keeps its `elements` kind for its
  members. *Limits (DR-16):* the brackets counted are `(` and `{` together; the 10,000 bits are those of the
  numerator and of the denominator, each on its own, of the value itself and not of an estimate.

## 5. Row DR-26 (approved): what F2 showed

Approved by the owner on 2026-12-30. Drafted by the eval-engineer after the registers were written and reviewed.
The index and the sealed files follow it by a second dated entry in `eval/courses_v2/register_changes.md`. Its
rules for TS15, TS21, TS22, the pre-draw review and the planted cases are built in F3 to F5.

| Point | In plain words | Strength |
|---|---|---|
| Component | The index shows each unit's component; a writer must match it and cannot see it today | **Change**, shows more |
| Assumptions | The index says, in words, which procedure is assumed and what is not counted | **Change**, shows more |
| Spellings | Each spelling needs its own credit; a spelling its paper does not contain may not be used (12 now); a capital at the start of a sentence still counts | Stricter |
| Generic names | A name absent from the index needs no credit | Neutral |
| `fetch_pending` | It means "not stored yet", with or without an approved fetch | Stricter |
| One name, two works | Either paper is accepted, one per course; a reader checks which is meant | Looser where two rules contradicted each other |
| No accepted bound | A provable weaker bound is a note for the reader, not a row | Neutral |
| Tight claims | A claim tighter than the register can confirm passes only with a justification that Reader 1 accepts; today it fails even when true | **Change**, looser |
| Grid inputs | The seed text and the random values, stated exactly | Neutral |
| Own names | `rrf`, `dot` and `l2_distance` are recognised by the function's own name; today no lesson with that code can pass | **Change**, looser |
| Selection | `ivf`, `pq` and `bm25` select by sorting; heaps need a new variant | Neutral |

**Text in the log:**

- **DR-26. What writing the registers showed.** *Component, a change to 6.5:* the public index gives the
  component of each unit of a step. *Assumptions, a change to 6.5:* the public index gives, for each
  variant, the procedure assumed and what is not counted, in words, with no expression, case, bound or
  source. *Spellings (TS15, 6.1, 6.5):* each spelling of a name is credited on its own (contract 8.1). The
  index marks an alias that no accepted source contains as not creditable; it occurs in no shown sentence
  outside a quote. In TS15 (e) and (f), a listed form that begins with a lower-case letter also matches with
  a capital at the start of a sentence or string. A plural of a listed form is listed for HR4, report-only.
  *Generic names (6.1, 6.5):* a name the evaluator judged generic is kept in the sealed register with its
  reason and is not in the public index; a name absent from the index needs no credit under TS15 (e).
  *`fetch_pending` (6.1):* the introducing work is not stored, whether or not its fetch is approved. *One
  name, two works (TS15 (d), TS21):* when two stored papers each introduced a different thing under one
  name, both are accepted. Within a course the name is credited to one of them (TS21 (c)), a credit to that
  one satisfies TS21 (b), and the HR4 list marks the name so that the reader judges which is meant. A
  Research claim cites a quote of either paper. *No accepted bound (6.2.5, DR-7):* where a step has no
  accepted bound but a weaker one can be proved, the weaker one is a sealed note shown with the row for HR6,
  not a register row. *Tight claims (5.4.5 (d), 5.4.6), a change:* a lesson row that is not comparable only
  because the register's bound is not known to be tight satisfies (d) when it carries a `justification` and
  Reader 1 records accept in the pre-draw review (5.7); a reject, an unsure or no verdict fails TS22. With
  no justification, (d) is unchanged. *Grid inputs (6.2.4):* `point` in the seed string is `symbol=value`
  for each of the variant's variables, joined by commas with no space, in the index's order. One generator,
  Python's `random.Random` seeded with that string, gives the three random inputs in turn; their values are
  uniform in [-1, 1]. *Own names (6.2.2, 5.4.5 (e) and (g), DR-6, contract 4.1), a change:* a signature may
  also list `own_names`. A function defined with one of them meets that signature, whatever its `requires`,
  if it meets `excludes`. This counts for (e), and when an `implements` entry names that algorithm in place
  of another one its calls infer; the duty of (g) then applies to the named algorithm. It never triggers (g)
  (i) by itself, and a call of such a function does not count. The own names are `rrf` for `rrf`, `dot` for
  `dot_product` and `l2_distance` for `l2_distance`. In contract 4.1, "the function's calls also meet that
  variant's signature" is read with this. *Selection:* the variants of `ivf`, `pq` and `bm25` select by
  sorting; a lesson that selects with a heap there needs a new variant, added under 6.5. *Planted cases
  added:* a function named `rrf` that calls `sort`, with a correct `rrf` block, PASS; the same function
  under another name, FAIL (TS22 (e)); a tight claim with a justification, LISTED, then PASS on accept and
  FAIL otherwise; the same with no justification, FAIL (TS22 (d)); a lower-case register name capitalised at
  the start of a sentence with no credit, FAIL (TS15 (e)).
