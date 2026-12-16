# Queue capacity at the proposed resident-text cap of 2 — model report

Deterministic model of the clock sweep: at most 128 due rules stepped
per block, persisted cursor, deferral never skipping and never
consuming the due point. Every case uses exactly 2 resident texts,
matching the proposed aggregate cap of 2; a third distinct text is
refused at install, fail-closed, until a slot frees, and identical
texts share one slot. Horizon 43,200 blocks per case; checkpoints at
6, 21,600, and 43,200 blocks. Reproduce with `python3 model.py`;
`results.json` holds the full output.

## Cases and measured results

| Case | Load | Pending at 6 / 21,600 / 43,200 | Served total | Deferred | Lost / duplicated |
|---|---|---|---|---|---|
| A | 20 due/block (10 per text) | 0 / 0 / 0 | 864,000 | 0 | 0 / 0 |
| B | 128 due/block, at the floor (64 per text) | 0 / 0 / 0 | 5,529,600 | 0 | 0 / 0 |
| C | 129 due/block, one past the floor (65 + 64) | 6 / 21,600 / 43,200 | 5,529,600 | 5,521,344 | 0 / 0 |
| D | Burst: alternating 256 due (128 per text) and 0 due, average 128/block | 0 / 0 / 0 | 5,529,600 | 2,764,800 | 0 / 0 |

- Case A: pending 0 at every checkpoint, maximum age at service
  0 blocks.
- Case B: at exactly the 128/block floor the queue never forms;
  pending 0 at every checkpoint, maximum age at service 0 blocks.
- Case C: one due per block past the floor grows pending by exactly
  +1 per block (6, then 21,600, then 43,200), as expected past the
  floor itself. Arrivals 5,572,800 = served 5,529,600 + pending
  43,200; maximum age at service 335 blocks, oldest pending age
  334 blocks at the horizon. Nothing is lost or duplicated; the
  backlog is deferred, never dropped.
- Case D: a 256-due burst block leaves 128 pending after that
  block's sweep; the following 0-due block drains it to 0, so
  pending is 0 at every (even) checkpoint. Half of all wakes
  (2,764,800 of 5,529,600) are served one block after arrival;
  maximum age at service is exactly 1 block. Deferral through the
  persisted cursor loses nothing and duplicates nothing.

## Verification

21/21 checks pass, including the boundary checks (case C growth
exactly +1/block, case D pending returning to 0, admission of a
third distinct text refused, identical text sharing a slot) and
arrivals = served + pending in every case. A rerun produces
identical results (same results SHA-256,
`b00c033138ed3cde696d1ca762303cb198211d9419356fdd71f53416ab382640`).

## Honest limits

- This is a count bound, not a wall-time bound. Evaluation measures
  0.09 s/step at 2 resident texts, so a full 128-step sweep is
  about 11.5 s of evaluation — an estimate from the per-step
  figure, not a measured maximum.
- Stated scale is small: at most 4,096 accounts sharing at most
  2 resident texts.
- The cap of 2 is a proposal, not in force. Every case above is
  conditional on it (or on owners sharing texts); under the
  proposal a third distinct text is refused at install.
- Each due wake is modelled as one funded, ordinary rule instance
  due that block, costing 1 step and succeeding when stepped.
  Refused/insufficient/malformed rules stepped by the sweep consume
  one attempt each in the design; they are not part of this load
  model.
