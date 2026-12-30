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
