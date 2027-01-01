# Development Mode and Generation Mode

Research Cartographer can run in two modes. They are the same build and the same code; only
three settings differ, and switching needs a restart, never a rebuild.

| | Development Mode (the default) | Generation Mode |
|---|---|---|
| Read stored landscapes, graphs, papers, evidence, jobs | yes | yes |
| `POST /api/landscapes` for a topic with a current landscape | 200, cached | 200, cached |
| `POST /api/landscapes` for a new topic, or `force_refresh` | 503 `NEW_JOBS_DISABLED` | 202, a queued job |
| Model provider requests from the API | none | up to 2 × `MAX_COST_INR_PER_JOB` per job |
| `GET /api/health` → `generation.available` | `false`, with `reason`, `title`, `detail` | `true` |

## The three settings

| Setting | Development Mode | Generation Mode |
|---|---|---|
| `LANDSCAPE_GLOBAL_LIMIT_PER_HOUR` | `0` (no new paid job) | new builds per hour from all clients together, for example `3` |
| `API_RUN_WORKER` | `false` | `true` (or keep `false` and run `make worker` as its own process) |
| `API_ACCEPT_NEW_JOBS` | `true` (the kill-switch is not needed while the limit is 0) | `true`; set `false` to stop new builds at once without touching the limit |

Generation Mode also needs `ANTHROPIC_API_KEY` and `USD_TO_INR`. The per-address limit
`LANDSCAPE_RATE_LIMIT_PER_HOUR` (default 10) applies on top. Both hourly windows are in memory
and per process: they bound the rate, not a cumulative budget.

**Worst case while Generation Mode is on:** `LANDSCAPE_GLOBAL_LIMIT_PER_HOUR` × 2 ×
`MAX_COST_INR_PER_JOB` per hour. With a limit of 3 and the default ₹25 that is ₹150 an hour, or
₹3,600 a day if left on, from anonymous clients. Per-job caps hold, but **there is no daily or
cumulative cap yet**, so turn generation off again when you are done, and add a cumulative cap
before generation is opened to the public (Phase 9/10).

`GET /api/health` reports the result of these settings with the same rule the POST applies
(`app/api/readiness.py`), so a client can show "generation is temporarily unavailable" before
anyone submits a topic. `worker: external` means this process runs no worker; one started with
`make worker` cannot be seen from the API.

## Courses with a visitor's own key

`OWN_KEY_BUILDS=true` (default `false`) lets a visitor build a course at `/make` with their own Anthropic key. It is
separate from both modes: `ANTHROPIC_API_KEY` is never used for it, so it spends nothing of the owner's. It needs
`USD_TO_INR`, a connection over HTTPS (or your own computer), and `API_RUN_WORKER=false`. The build writes its map to
the database and its course to `JOURNEYS_DIR`, both public. Rules and limits: `docs/RELEASE_PLAN_FEBRUARY.md`,
section 6.

## Switching to Generation Mode

1. Put `ANTHROPIC_API_KEY` and `USD_TO_INR` in `.env`, then set `LANDSCAPE_GLOBAL_LIMIT_PER_HOUR`
   above 0 and `API_RUN_WORKER=true`.
2. Restart the API (`make run`). Check `GET /api/health`: `generation.available` is `true`,
   `worker` is `running` and `llm_replies` is `live`.
3. Topics seeded in Development Mode stay current and are returned as cached. To replace one
   with a model-written landscape there are two ways, both paid:
   - `make landscape TOPIC=...` rebuilds only the landscape from the stored extraction and
     graph: at most 16 requests (labels and overview). `FORCE=1` is not needed: the seeded
     landscape's re-run key holds the offline provider's identity, so any real-provider run
     builds (and pays for) a new version.
   - `POST /api/landscapes` with `"force_refresh": true` runs a whole worker job: a new arXiv
     search, a new ranking at today's date, extraction of any newly selected paper (cached
     insights are reused for the rest), the graph, then the landscape.

   The seeded version stays stored as a non-current version.

To go back, set `LANDSCAPE_GLOBAL_LIMIT_PER_HOUR=0` (or `API_ACCEPT_NEW_JOBS=false`) and restart.

The CLI commands `make extract`, `make landscape` and `make worker` are not governed by these API
settings: without `USE_LLM_FIXTURES=true` they call the provider and spend money in either mode.

## Zero-spend tools

| Command | What it does | Model requests |
|---|---|---|
| `make seed-offline TOPIC=... [FORCE=1]` | Builds a stored landscape for a topic that is already extracted. An old rank checkpoint is first rebuilt from cached insights at the recorded ranking clock (`CachedOnlyProvider`: a cache miss fails the job instead of being sent; a changed selection stops before the graph). The landscape is built with `OfflineProvider`, which refuses every request, so the labels are deterministic fallbacks and the overview is the template | none (refused requests are recorded as `offline/<model>` at $0) |
| `make import-recorded SOURCE=data/eval/runs/<run>` | Copies extracted topics from a recorded development run: topic, pooled papers with authors and embeddings, the checkpoint's insights and evidence spans, and two completed jobs with the recorded times. Read-only on the source; refuses `test-1`, `data/eval/phase6/` and the target; refuses the whole import if a topic or paper already exists; copies no ledger rows | none |
| `make e2e-fixtures` | Starts a real server and worker in `data/e2e/<run>/` and builds one topic cold through every stage from recorded arXiv responses and recorded model replies, with the internet blocked by a refusing proxy that counts attempts. Writes a FIXTURE-ONLY report | none (fixture rows at $0) |
| `make own-key-rehearsal [RECORD=1]` | Builds a course through the own-key route in a scratch folder: recorded papers, a made-up key, a stand-in for the model, the internet blocked. Checks that the key is in no file, row or log. `RECORD=1` renews `frontend/fixtures/api/own-key/`. FIXTURE-ONLY | none |
| `make openapi` | Writes `docs/api/openapi.json`, the API contract the frontend's types are generated from; a test fails when it is stale | none |

## The demo data in `data/app.db`

| Topic | Source of the insights | Landscape |
|---|---|---|
| `rag` | The application's own extraction of 2026-11-14 (46 paid requests, $0.0378, the only real model calls in this database) | version 2 current (seeded 2026-11-23); version 1 (2026-11-20, older coverage wording) kept |
| `hyperspectral-image-fusion`, `text-to-motion-diffusion-model`, `transformers` | The Phase 4 development run `pilot-3` (prompt `extract_v3`, recorded 2026-11-11, paid from the evaluation budget), imported on 2026-11-23 | version 1 each |

Every landscape's labels are deterministic fallbacks and every overview is the template; the
coverage statement says so ("theme labels and overview are deterministic fallbacks; no
model-written text is shown"), and so do `label_source`, `overview_source` and `coverage.llm`.
`text-to-motion-diffusion-model` has 6 usable papers and 2 themes, below the plan's 4 to 8.

Backups taken before the database was changed (gitignored, this machine only):

| File | sha256 |
|---|---|
| `data/app.db.backup-2026-11-20-pre-0005` (before migration 0005 and the first seed) | `f8e295cb42ee9f5df04fa30929cb709317a2845c08ec8a721df184d7b2946f4e` |
| `data/app.db.backup-2026-11-23-pre-cp3` (before the import and the reseed) | `323e3c7bc39f010fada37b8c904a46e482c612374b03af990158fe720e8b5f20` |
| `data/app.db.backup-2026-12-04-pre-0006` (before migration 0006 and the first `make course` for the four topics) | `33984d8881aac53164b1d8a446723599438342d780997a80c4d03f3e0ef531b2` |
| `data/app.db.backup-2026-12-05-pre-l1` (before the L1 course rebuild: try-it and the lesson page fields) | `6952744256d8ca2059f7cf8610a15a464717cc94dc21b4b5177648b631b81a28` |
| `data/app.db.backup-2026-12-06-pre-a3` (before migration 0007 and the A3 live runs: foundations and full text for the four topics) | `736eaff44cdd10f35b71bc6a0d01d7faf07456c0e63846c4fad6bf5170f63d89` |
| `data/app.db.backup-2026-12-06-pre-foundations-v2` (before the foundations re-run under rule `foundations_v2`) | `65a59d393bf8c93d2abd632540e319e015bdfadb78b08c13b010a1fc9ea3dab2` |
| `data/app.db.backup-2026-12-07-pre-0008` (before migration `0008`, learning step A4.2) | `6c3c5533686c444c9078af1cc555567a60652d1c52d91bcdc2a1aa627918fd01` |
| `data/app.db.backup-2026-12-12-pre-a5` (before learning step A5: `make curriculum-sync` and the A4 course builds of the four topics) | `1a2cb48a228516cb65931365fbc73c6e26a9a07e4803a5f11d68bf23d83e39bd` |
| `data/app.db.backup-2026-12-13-pre-a5-v4` (before the A5 courses were rebuilt under `verify_v4`) | `de4a89b46a47998e318aff123aa252f019d60a17493890627f80b57e3c18e0f4` |
| `data/app.db.backup-2026-12-29-pre-0009` (before the job-link repair and migration `0009`, learning step V2-4a) | `7c56991a61f11b5e75f6da0ab5b2d2c4464d31f0377f9b13fdd9855cc8b5d9f9` |
| `data/app.db.backup-2026-12-29-pre-v2-4b` (before the nine library reference papers were stored, learning step V2-4b) | `23a45aadab6722c9e3ddd253c0a51ac09449db67cce99e1919195a234df46dbe` |
| `data/app.db.backup-2027-01-01-112839-pre-map-transformers` (before the Transformers map was corrected, version 2) | `9cff2b86c1117d54d226f566583897f01005161fbd20104c81cfb15b6d40e6bb` |

Courses (2026-12-04, migration `0006`, zero spend): `make course` built version 1 for `rag`
(with `dense-retrieval`), `transformers`, `hyperspectral-image-fusion` and
`text-to-motion-diffusion-model`, from primers drafted with an AI assistant and not yet
reviewed; the course notice says so. `GET /api/landscapes/{slug}/course` serves them.

Courses again (2026-12-05, L1, zero spend, no migration): the course document gained the lesson
page fields (`idea`, `explain`, `diagram`, `models`, `try_it`), so all four were rebuilt as
version 2; `rag` was rebuilt once more as version 3 after its primer's explanation was corrected
in review. Only `rag` has try-it lists, computed by `make course` with the local
`BAAI/bge-small-en-v1.5` embedder (cached vectors from `paper_embeddings`, hub offline).

Job links and format 3 storage (2026-12-29, zero spend): `scripts/repair_job_links.py` restored the
5 landscape links and 66 request links that migrations `0005` and `0008` had cleared, from the
backups of 2026-11-20 and 2026-12-07, and migration `0009` was applied. All four landscapes answer
200 again (they answered 410). Nothing else changed: every row and column of the tables that existed
before equals the backup, except those links and the migration version. **Do not run
`make course-build` without `CONTRACT=v2` on this database:** the format 2 re-run keys recorded the
missing links, so it would store a new current version instead of reusing the frozen course.

Library reference papers (2026-12-29, V2-4b, zero spend): after a dry run of 19 free arXiv requests
and the owner's review, `make reference-papers ARGS=--yes` stored the nine papers of
`data/curriculum/reference_papers.yaml`. Eight have full text (700 passages); 1603.09320 (HNSW) has no
arXiv HTML and is stored abstract-only. Rows were only added; no topic, map or course changed.

## Things a client must know about seeded landscapes

- `provenance.landscape_model` names the configured landscape model even when every label is a
  fallback and the overview is the template. It records the configuration, not authorship: show
  authorship from `label_source`, `overview_source` and the coverage statement.
- A `CachedOnlyProvider` cache miss leaves one ledger row under the real model name (status
  `client_error`, no usage, no cost, error text "cached-only replay ... was not sent") for a
  request that was never sent. The four seeded topics had no miss, so `data/app.db` holds none.

## What has been validated, and what has not

Validated offline, at zero spend: every endpoint against a real database (tests and the four
seeded topics); the worker running jobs through every stage inside the API process, on
recorded data with the internet blocked (`make e2e-fixtures`, 12 to 16 s for one topic);
resume, cancellation, rate limits and typed errors (tests).

Not validated: live arXiv search through the worker, any live model request from the worker,
model-written theme labels and overviews in a stored landscape, and the plan's "cold topic in
at most 5 minutes" on live services. These need Generation Mode and a budget.

Known gap of the recorded data: commit `a2fe4e8` (2026-11-11) dropped stop words from the broad
keyword query after `pilot-3` was recorded, so a topic with a stop word (for example
`text-to-motion diffusion model`) sends one query that has no recorded response;
`make e2e-fixtures` therefore defaults to `hyperspectral image fusion`.
