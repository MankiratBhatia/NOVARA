# Register changes

Append-only log of the attribution and complexity registers of course format 3
(`docs/EVALUATION_PROTOCOL_COURSES_V2.md`, 6.5). One entry per change: date, entry, stage, reason,
whether the course's failure on that entry was known at the time, and the course status. Content is
stated only for the public index; sealed content appears as hashes. After the pilot is scored,
changes are additions only.

## 2026-12-30: initial freeze (V2-4c, step F2)

- **Entry:** all. 9 algorithms with 11 variants; 180 names, 81 of them marked `not_usable_yet`.
- **Stage:** before any v2 lesson existed.
- **Reason:** first version, written by the eval-engineer from the pinned papers database
  (`b2447f6db62fb490e97b0639be0d0616e466f7b45e534f794980774ac834ce17`), the contract's catalogue and
  recorded derivations.
- **Course failure known:** no, no course existed. **Course status:** none.
- **Public index:** `register_index.yaml`, sha256
  `41a049ddbb93e29b8d3dc773cf263f0f9c5364bd7d0ffa3aa8b0e33375d62591`
- **Sealed files (sha256, as in `sealed.sha256`):**
  - `attribution.yaml`
    `09a7cc9864b3e5d671cea47e969abaf0c398b265649917b53b156444a7ab8ed4`
  - `complexity.yaml`
    `fcf03c7397234e3a675456ac269f5d8be859e4ae183e4409523e185d5b5b4aa1`
  - `derivation_counts.py`
    `ac3d197d597b100694d62e7f65d9a66af825321ce62b29b300dbcf58e669a809`

## 2026-12-30: DR-26 applied (V2-4c, step F2)

- **Entries:** the signature and assumptions of all 11 variants; the component of every unit; the
  aliases of 9 names. No name, alias, algorithm, variant, step, unit, status, variable or range
  changed.
- **Stage:** before any v2 lesson existed.
- **Reason:** a writer could not see what a row or a credit must match, and code for three
  algorithms could not be recognised.
- **Source:** row DR-26 of `docs/EVALUATION_PROTOCOL_COURSES_V2.md`, section 25, approved by the
  owner on 2026-12-30.
- **Course failure known:** no, no course existed. **Course status:** none.
- **Public index:** `register_index.yaml`, new sha256
  `62c4cf7aae7104a4a1400d9ace98569f6479d91b8fd53541775ce531ab2fe709`, old sha256
  `41a049ddbb93e29b8d3dc773cf263f0f9c5364bd7d0ffa3aa8b0e33375d62591`
- **Sealed file changed** (own names and assumptions only, as in the index; no row changed):
  - `complexity.yaml`, new sha256
    `84ef508567f244fcee7e385a9affc97e049a263bfb45b307abb3c269ead83d30`, old sha256
    `fcf03c7397234e3a675456ac269f5d8be859e4ae183e4409523e185d5b5b4aa1`
- The other two sealed files are unchanged; `sealed.sha256` holds all three.

Old public content: none of the fields below existed in the index. New public content:

- **Own names** (`signature.own_names`; an empty list for every other variant):
  - `rrf`: `rrf`
  - `dot_product`: `dot`
  - `l2_distance`: `l2_distance`
- **Spellings marked `not_creditable`:**
  - RAG: "Retrieval Augmented Generation", "retrieval augmented generation"
  - Fusion-in-Decoder: "FiD"
  - Self-RAG: "SELF-RAG"
  - Ragas: "RAGAS", "RAGAs"
  - HotpotQA: "HotPotQA", "HotPotQa"
  - chain-of-thought prompting: "CoT"
  - layer normalization: "LayerNorm"
  - BPE: "byte-pair encoding"
  - Seven Failure Points: "seven failure points"
- **Component of each unit** (`steps[].units[].component`):
  - topk_brute/heap: work: query.score (multiply_adds), query.score (distance_evaluations);
    auxiliary_work: query.select (scalar_comparisons), query.order_result (scalar_comparisons);
    overhead: query.heap (entries id,score), query.order_copy (entries id,score),
    query.order_auxiliary (entries id,score), query.result (entries id,score), space.ids (entries
    id); payload: space.vectors (bytes)
  - topk_brute/full_sort: work: query.score (multiply_adds), query.score (distance_evaluations);
    auxiliary_work: query.select (scalar_comparisons); overhead: query.score_buffer (entries
    id,score), query.sorted_copy (entries id,score), query.sort_auxiliary (entries id,score),
    query.result (entries id,score), space.ids (entries id); payload: space.vectors (bytes)
  - dot_product/direct: work: query.score (multiply_adds)
  - l2_distance/direct: work: query.score (multiply_adds)
  - hnsw/simple_neighbours: work: build.search (distance_evaluations), build.search (node_visits),
    query.search (distance_evaluations), query.search (node_visits); auxiliary_work: build.shrink
    (distance_evaluations); overhead: query.visited (entries id), query.candidates (entries
    distance,id), query.results (entries distance,id), space.links (entries id), space.levels
    (entries level); payload: space.vectors (bytes)
  - ivf/flat: work: build.assign (distance_evaluations), build.assign (multiply_adds), query.probe
    (distance_evaluations), query.probe (multiply_adds), query.scan (distance_evaluations),
    query.scan (multiply_adds); auxiliary_work: build.assign (scalar_comparisons),
    query.select_lists (scalar_comparisons), query.select (scalar_comparisons); overhead:
    query.centroid_buffer (entries id,score), query.score_buffer (entries id,score), query.result
    (entries id,score), space.centroids (bytes), space.lists (entries id); payload: space.vectors
    (bytes)
  - pq/adc: work: build.encode (distance_evaluations), build.encode (multiply_adds), query.table
    (distance_evaluations), query.table (multiply_adds), query.scan (distance_evaluations);
    auxiliary_work: build.encode (scalar_comparisons), query.select (scalar_comparisons); overhead:
    query.table_memory (entries distance), query.score_buffer (entries id,score), query.result
    (entries id,score), space.codebooks (bytes); payload: space.codes (bytes)
  - full_attention/no_mask: work: query.score (multiply_adds), query.combine (multiply_adds);
    overhead: query.score_matrix (entries score), query.score_matrix (bytes)
  - bm25/inverted_index: work: query.score (multiply_adds), query.score (scalar_writes);
    auxiliary_work: query.select (scalar_comparisons); overhead: query.result (entries id,score),
    query.accumulators (entries score), space.dictionary (entries df,term), space.lengths (entries
    length); payload: space.postings (entries id,tf)
  - bm25/exhaustive: work: query.score (multiply_adds); auxiliary_work: query.select
    (scalar_comparisons); overhead: query.result (entries id,score), query.score_buffer (entries
    id,score); payload: space.documents (entries token)
  - rrf/dictionary: work: query.accumulate (scalar_writes); overhead: query.totals (entries
    id,score); auxiliary_work: query.order_totals (scalar_comparisons)
- **Assumptions** (`assumptions`):
  - topk_brute/heap:
    - A1: vectors are stored as 32-bit floats
    - A2: a distance evaluation is the stated distance or similarity of two whole vectors
    - A4: entries are (score, id), ordered by score descending, then by id ascending; two entries
      are compared as the contract compares tuples, so a tie costs more
    - A5: the query vector is an input and is not counted
    - A6: a heap keeps the best entries seen so far, with the worst of them at the root; scores are
      streamed, not buffered; a better entry replaces the root and is sifted down
  - topk_brute/full_sort:
    - A1: vectors are stored as 32-bit floats
    - A2: a distance evaluation is the stated distance or similarity of two whole vectors
    - A3: sort returns a new list, is a bottom-up merge sort, and always allocates an auxiliary
      buffer (DR-9)
    - A4: entries are (score, id), ordered by score descending, then by id ascending; two entries
      are compared as the contract compares tuples, so a tie costs more
    - A5: the query vector is an input and is not counted
  - dot_product/direct:
    - A1: a multiply-add is one multiplication and one addition into an accumulator that starts at
      zero
  - l2_distance/direct:
    - A1: squaring a difference and adding it counts as a multiply-add; the subtractions and the
      square root are not counted (contract 6.2.3, 6.2.6)
  - hnsw/simple_neighbours:
    - A1: vectors are stored as 32-bit floats
    - A2: a distance evaluation is the stated distance of two whole vectors; for l2 the subtractions
      are not counted
    - A3: the procedure of contract 6.2.3, with its simple choice of neighbours; it is not claimed
      to equal any library or the published heuristic
    - A4: comparisons inside the candidate and result lists are not counted, since no structure is
      declared for them
    - A5: the level draws are treated as independent uniform draws
  - ivf/flat:
    - A1: vectors are stored as 32-bit floats
    - A2: a distance evaluation is the stated distance or similarity of two whole vectors
    - A3: the centroids are given; training them is not counted
    - A4: both selections, of lists and of results, sort (score, id) entries with the sort of the
      standard list; its own copy and auxiliary buffer are not listed as steps of their own
    - A5: the lists hold ids; the vectors are kept once, unchanged
    - A6: the query is compared with every centroid, the lists of the nearest centroids are scanned
      in full, and every scanned vector is scored exactly
  - pq/adc:
    - A1: vectors are stored as 32-bit floats
    - A2: in encoding and in the distance table, a distance evaluation is between a sub-vector and a
      codeword; the subtractions are not counted
    - A3: the codebooks are given; training them is not counted
    - A4: the selection sorts (score, id) entries with the sort of the standard list; its own copy
      and auxiliary buffer are not listed as steps of their own
    - A5: every stored code is scored by adding entries of the distance table; scoring one code
      counts as one evaluation of the approximate distance, and the additions have no unit of their
      own
    - A6: a code is packed into whole bytes per vector; the position of a code is its id, so no ids
      are stored; the original vectors are not kept
  - full_attention/no_mask:
    - A1: scores are stored as 32-bit floats
    - A2: every token attends to every token; there is no mask
    - A3: the projections, the scaling, the softmax and the stored inputs and outputs are not
      counted (contract 6.2.1)
    - A4: the scores of all heads are held at once
  - bm25/inverted_index:
    - A1: one contribution of a term to a document counts as one multiply-add into the score of the
      document: the weight of the term times its frequency part, whose own arithmetic is not counted
    - A2: the selection sorts (score, id) entries with the sort of the standard list; its own copy
      and auxiliary buffer are not listed as steps of their own
    - A3: every document has an accumulator, whether or not it holds a query term; setting the
      accumulators to zero is not counted
    - A4: document frequencies and lengths are stored when the index is built
  - bm25/exhaustive:
    - A1: one contribution of a term to a document counts as one multiply-add into the score of the
      document: the weight of the term times its frequency part, whose own arithmetic is not counted
    - A2: the selection sorts (score, id) entries with the sort of the standard list; its own copy
      and auxiliary buffer are not listed as steps of their own
    - A3: every document is scored for every distinct query term, a term it does not hold included,
      as bm25_terms does; reading the tokens to find the frequencies is not counted, since no unit
      describes comparing texts
  - rrf/dictionary:
    - A1: all lists have the same length, no list holds an id twice, and every distinct id is in
      some list
    - A2: each ranked id adds a term to the total of its id; the additions are not multiply-adds,
      since the term is a quotient
    - A3: the totals are put in order with the sort of the standard list; its own copy and auxiliary
      buffer are not listed as steps of their own
