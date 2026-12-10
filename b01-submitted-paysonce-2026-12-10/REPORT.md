# Submitted pays-once — squat + prune replay closed

Lab only, 2026-12-10. Nothing posted, nothing pushed, prior evidence
untouched. Tree copy `tree/` (copy of
`b01-a5-isolation-2026-12-10/tree-a5`; its `consensus/payouts.py`
is byte-identical to the published `p2-569-publish` copy). Patch:
`fix.patch` (2 files, `consensus/payouts.py` + `consensus/engine.py`,
63 added lines incl. comments). The patch also applies cleanly
(dry-run, offsets only) to the A4/insufficient-balance tree copy
(`b01-insufficient-balance-fix-2026-12-10/tree-fixed`).

Probe: `probe.py`, run before (`probe-before.out`) and after
(`probe-after.out`) on the same tree. Book level, simulating the
engine's submitted path (raw presenter id as key before; node-derived
scoped key after). Caps set wide (per-period 10^9), leg 1 unit,
one period, so only the pays-once mechanism binds.

## Defects measured before the fix

1. **Cross-presenter squat.** Mallory settles submitted id
   `invoice-1` (1 unit). Alice, the legitimate presenter, then
   presents `invoice-1`: refused, "settlement id already settled".
   The external event id is burned for its owner until pruned.
2. **Prune replay.** Alice settles `invoice-1`, then 600 further
   distinct submitted ids all settle (keys kept 512, spent 601).
   Replaying `invoice-1` settles **again** (spent 603 with one more
   new id). Pays-once for a presenter-chosen id expires silently
   after 512 later settlements.
3. **Namespace squat.** A submitted execution whose raw id equals
   this period's canonical clock key `clock:<rule>:0` settles and
   burns that key (`already_settled(clock_key) = true`), which
   suppresses the period's clock firing (`clock_due_period` reads
   the same key). Same shape available against `arrival:<tx>`.
4. **Arrival flood prunes the clock key in-period.** After the
   clock key and one arrival key settle, 600 arrival settlements
   prune the clock key (`already_settled = false`, keys kept 512):
   the sweep could refire the same period. Pre-existing, same root
   cause (one shared prune-everything list).
5. Code-read: the raw settlement id had no length cap, so one
   execution could write an arbitrarily long permanent key.

All payments stayed inside clause + caps + declared recipients;
this was never theft. It was pays-once expiring and event ids
being burnable by third parties.

## Fix (smallest consistent change, no new state field)

- The node derives the book key for a submitted execution:
  `submitted:<executor>:<raw id>` (`submitted_settlement_id`,
  payouts.py; applied in engine.py at the `TX_TYPE_PAYOUT_EXECUTE`
  site, executor = signing sender; empty raw id refused as
  before). The presenter-chosen id alone is never a key.
- Submitted keys are **never pruned**. The bound is fail-closed:
  at most 512 submitted settlements per rule
  (`MAX_SUBMITTED_SETTLEMENTS`); the 513th new submitted execution
  is refused with the cap named, instead of an old key being
  forgotten.
- Pruning now removes **arrival keys only**, oldest first, keeping
  512 (`MAX_SETTLEMENTS_KEPT` unchanged). A crediting tx cannot
  enter twice, so arrival keys are safe to forget; clock-family
  keys (`clock:`/`missed:`/`insufficient:`) are bounded by the
  rule horizon and are never pruned, closing defect 4 as well.
- Raw settlement id capped at 128 characters at parse time
  (`MAX_SETTLEMENT_ID_LEN`), since it becomes a permanent key.
- Receipt log / `payout_event` now carry the scoped key, so the
  executor is visible in the record.

State bound per rule, stated plainly: ≤512 submitted keys
(≤ ~235 chars each), ≤512 arrival keys, clock-family keys bounded
by horizon (≤4 per period × 209 periods). No unbounded growth;
the price is a hard lifetime cap of 512 submitted settlements per
rule installation, refused loudly rather than expiring silently.

## Measured after the fix (same probe)

1. Squat: Mallory settles `invoice-1`; Alice presents `invoice-1`
   and **settles**; Alice replaying her own presentation is
   refused. Spent 2 — see trade-off below.
2. Prune replay: `invoice-1` + 511 fills settle (512 keys, spent
   512); fills 512–600 refused at the cap with the cap named;
   replaying `invoice-1` refused "already settled"; a new id
   refused at the cap. Pays-once no longer expires.
3. Namespace: submitted raw id equal to the clock key settles in
   the submitted namespace; clock key not burned; clock settles
   normally.
4. Clock/arrival normality: duplicate clock and arrival keys still
   refused; after 600 arrival settlements the clock key is still
   present (513 keys kept = 512 arrival + 1 clock); a submitted
   execution still settles after the flood.
5. Id length: 128 chars accepted, 129 refused at parse
   (`idlen-check.out`). Snapshot/restore round trip with a scoped
   key: root identical, key kept (`snapshot-check.out`).

Regression: `test_payouts.py`, `test_payouts_apply.py`,
`test_payout_triggers.py`, `test_payout_held_legs.py`,
`test_payout_fire_verdict.py`, `test_payout_calendar_vectors.py`,
`test_b01_owed_closers.py` — **43 passed, 3 skipped**, identical
count on the pristine tree and the patched tree. After the
id-length cap, `test_payouts.py` + `test_payouts_apply.py`
re-run: 11 passed.

## Trade-offs and honest limits

- **Pays-once is now per (executor, id), not per id.** If a clause
  admits several executors, the same external event presented by
  two of them pays twice (probe S1 spent 2, still inside caps and
  declared recipients). An owner who needs one named presenter
  checks the executor input (i3) in the clause — the node already
  feeds it. This is the deliberate exchange: no third party can
  burn your event id, and the owner, not the first squatter,
  decides who may present.
- **512 lifetime cap per rule installation.** A rule that must
  settle more than 512 submitted events needs reinstall (new
  sequence) or the clock/arrival paths; reinstall resets the key
  set, as removal already did. Stated, fail-closed, never silent.
- Probe is book-level with the engine transform simulated; the
  engine site itself is code-read + covered by the apply-path
  regression suite, not by a live two-node run. Cross-node parity
  of the scoped key follows from it being derived from the signed
  sender + payload, both already consensus inputs — stated as
  construction, not measured.
- Existing rules with unscoped submitted keys on the books would
  keep those keys (never pruned now) but new presentations derive
  scoped keys, so a pre-fix id could settle once more post-fix.
  No such live rule exists in this design-stage tree; flagged for
  the maintainer if the design is adopted over existing state.
