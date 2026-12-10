# A4 fix — insufficient balance preserves the occurrence marker

Lab only. Nothing posted, nothing pushed. Fixes the violation
measured in `../b01-insufficient-balance-2026-12-10/REPORT.md`:
A4 as implemented routed `balance < total` through the same
`_refuse_clock_step` path as rule-condition refusal, consuming
the due point and losing the occurrence even if funded later in
the period. The issue's requirement is marker preservation on
failure; that is now the behavior, with the two failure classes
separated in code.

Tree: `tree-fixed/` — a copy of `r4/tree-amended` (the tree the
measurement used) with only `consensus/engine.py` and
`consensus/payouts.py` changed (`fix.diff`, 114 lines; verified
by recursive diff — no other file differs). Measurement records
untouched. Records here: `facts-fixed.json` (same driver, same
cases), `r4-later-fire-v2-fixed.json`, `r4-retry-fixed.json`,
`r4-horizon-fixed.json`, `r4-amended128-fixed.json`.
Interpreter: `/home/hatch/workspace/audit-tau/venv314-twonode/bin/python`.
In-process `Chain` harness, real native evaluation, no live nodes.

## Mechanism (exact diff)

1. `consensus/engine.py:1853` — `_step_triggered_payout`'s
   `elif balance < total: return None` becomes
   `return [], total, "insufficient_balance"`. Every other
   settles-nothing cause (no rule/clause, malformed legs
   `PayoutShapeError`, verdict-2 refund exceeding held) still
   returns `None` and keeps the A4 refusal path. The arrival
   caller reads empty legs as settles-nothing, exactly as it
   read `None` — arrival behavior unchanged, no record written
   on that path.
2. `consensus/engine.py:4293–4308` — the clock sweep checks the
   distinct verdict before the skip branch and calls
   `record_clock_insufficient`, then `continue`s. It does not
   call `_refuse_clock_step`: no due-point consumption, no
   `missed:` record, no declared retry spent
   (`clock_attempts` untouched in every case below).
3. `consensus/payouts.py:367` + `:632` — new
   `insufficient_settlement_id` (`insufficient:<rule>:<period>`)
   and `PayoutBook.record_clock_insufficient`: writes that id
   into the existing `settlements` list at most once per rule
   per period, total 0. **Design addition, flagged:** a new
   record id in existing state — no new state field. The list
   is already root-covered and serialized with the book
   (payouts.py root + to/from-dict), so the signal is
   payee-verifiable and survives restart by construction
   (restart itself not exercised here). Due-ness keys only on
   the `clock:` id (`clock_due_period`), so the record cannot
   consume the marker.

Re-stepping bound, stated honestly: marker preservation means
one native evaluation per block per unfunded due rule until
funded or the period rolls. Each such step counts against the
existing meter (`MAX_CLOCK_STEPS_PER_BLOCK = 128`, incremented
before evaluation; the sweep cursor defers beyond 128), so
per-block unpaid work stays meter-bounded; per-period cost is
1 eval × blocks in the period, and rule life stays capped by
the A4 horizon (208 periods). If never funded within the
period, that period's occurrence is lost by period roll (only
the current period can fire — baseline behavior too), with the
`insufficient:` record as the signal and no `missed:` record.

## Matrix on the fixed tree (same driver/cases as measurement)

Setup unchanged: payer 3,000, leg 5,000, caps 10,000/10,000,
funding +10,000 ordinary transfer (fee 10, the only fee).

Case A, retries default 0:

| Block | Step | Evals | Payer | Sink | Fires | Settlements |
|---|---|---|---|---|---|---|
| 21 | p0 unfunded | 1 | 3,000 | 0 | 0 | `insufficient:…:0` |
| 22 | p0 unfunded again | 1 | 3,000 | 0 | 0 | unchanged (record once) |
| 23 | p0 fund +10,000 | 2 | 8,000 | 5,000 | 1 | + `clock:…:0` |
| 24 | p1 | 1 | 3,000 | 10,000 | 2 | + `clock:…:1` |
| 25 | p1 repeat | 0 | 3,000 | 10,000 | 2 | unchanged |

Marker preserved: re-stepped in block 22, **fires late in the
funding block** (sink 5,000, payer 13,000−5,000=8,000), no
`missed:` record, `clock_attempts` 0/−1 throughout, held 0,
proposer 0 until the funding fee (+10), funder 89,990. Settled
on unfunded steps exactly 0 — no partial, no debt, no fee.

Case B, `clock_retries: 2`, fund after the old budget: three
unfunded steps (blocks 21–23, 1 eval each, attempts never
spent, one `insufficient:…:0`), funding in block 24 now
**fires late** (sink 5,000, payer 8,000, `clock:…:0`, no
missed) where A4-as-measured lost the occurrence. Period 1
fires normally (sink 10,000).

Case B2, `clock_retries: 2`, fund between retries: fires late
in block 22 as before (sink 5,000, payer 8,000), now with the
`insufficient:…:0` signal on the books; period 1 sink 10,000.
Retries no longer act as a funding window — funding timing
within the period no longer matters.

## Regression — rule-condition refusal identical

Same R4 drivers against `tree-fixed`, records compared
field-by-field (tree path and timing fields excluded) against
the originals in `r4/tree-amended/`:

- later-fire v2: **5/5 checks true, record identical**
  (PD missed p0 only, fires p1 5,000; conforming 5,000+5,000;
  refusing missed p0 and p1; sink 5,000 → 15,000).
- retry (`clock_retries: 2`): **identical** — exactly 3 evals
  in period 0, 0 in block 24, missed record, period 1 steps
  again.
- horizon: **identical** — end 209 refused, 208 accepted.
- amended128: **identical except `install_block_s`**
  (0.7302 → 2.6299, timing under contention) — 129 installed,
  all 128 refusing rules consume + missed in one pass.

## Verdict

Both failure classes now behave as posted decision 4 requires:
rule-condition refusal consumes the due point with missed
record and bounded retries (unchanged, regression-identical);
insufficient balance preserves the marker, settles exactly 0,
creates no debt, counts no firing, writes one verifiable
signal per period, and fires late on funding. The cost is the
baseline's re-stepping, now meter-bounded per block and
signalled instead of silent.

## What remains unproven

- Two-node / live-node behavior (in-process harness only, as
  with the measurement).
- Persistence across restart of the `insufficient:` record
  (root-covered and serialized by construction; not exercised).
- Interaction when a step is both insufficient and would
  overrun `max_total`: insufficient is returned first, so the
  marker is preserved and the max-total refusal is only
  reached once funded — by code read, not separately measured.
- Verdict-2 refund leg exceeding held still takes the refusal
  path (malformed-clause class) — unchanged, not re-measured.
- Arrival-trigger insufficient balance: settles nothing, no
  record — unchanged from filed code, not separately measured.
