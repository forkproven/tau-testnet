# B01 — K-05 tests T1–T10, run locally (2026-12-07)

**Verdict: T1–T4, T6–T9 pass as written in the draft; T10 shows
zero regressions (136 baseline → 144 with the 8 new tests, same
suites); T5 is covered at the apply level by T7 and is the one
cell not run on live nodes — stated plainly below.**

The amendment was implemented in a copy of the composition tree
(`gap-widen-2026-12-07/b01-k05/tree`): `MAX_CLOCK_STEPS_PER_BLOCK
= 128` and the persisted `sweep_cursor` in `consensus/payouts.py`
(root + snapshot sentinel), the bounded rotating sweep in
`consensus/engine.py`, and the cursor's storage in `db.py`
(one-row `payout_book_meta` beside `payout_rules_v1`). One design
point was tightened against the draft's letter, in the draft's
own favour: with no cursor outstanding the book root is
**byte-identical to the pre-amendment root** (the draft's §4
point 4), because the cursor enters the hashed payload only when
set. Tests: `tests/test_k05_sweep_budget.py` (new, 8 tests).

| Test | Result | Measured |
|---|---|---|
| T1 saturation 130 due, budget 128 | **PASS** | Exactly 128 settle in block 1 (sink +1,280); the 2 unstepped are the last two owners in sorted order; cursor = owner #128; both deferred owners still read due for period 0 afterwards (deferred, not consumed) |
| T2 exactly 128 due | **PASS** | All 128 settle in one block; cursor stays None |
| T3 resumption | **PASS** | Block 2 steps only the deferred owner (129th); no refires (every owner at exactly 1 firing); cursor cleared; sink 1,290 |
| T4 deferred fires in its own period | **PASS** | The deferred rule's settlements are `[clock:<id>:0]`, then `[…, clock:<id>:1]` after the period-1 blocks — it fires once per period, in its own period; period 1 saturates identically (128 + 1 in a follow-up block) |
| T5 two-node parity | **COVERED AT APPLY LEVEL (T7); live-node variant NOT RUN** | See below |
| T6 restart mid-backlog | **PASS** | Snapshot/restore round trip at the cursor: restored cursor and root identical; the restarted book settles the 2 deferred rules and clears the cursor. (The full cold restart through the node's own DB writer/loader is E2 in B01-K05-ENFORCEMENT.md — also PASS) |
| T7 replay determinism | **PASS** | Two independent chains fed identical blocks agree on book root, balances and cursor after every block; a book restored from snapshot rows alone reproduces the head root |
| T8 skip verdicts count as steps | **PASS** | With every clause returning verdict 0 (o37), block 1 consumes exactly 128 due points (skip settlements recorded, nothing paid, sink 0); block 2 consumes the last 2; cursor clears. A skip is a step and consumes budget like a firing |
| T9 cursor owner removed mid-backlog | **PASS** | The cursor's rule is removed between blocks; the next pass falls back to the full owner order, the 2 deferred rules step, the removed rule is gone, cursor clears |
| T10 no regression | **PASS** | Same 19 suites (payout, grants, composition, owed-closers, persistence, native): **pristine tree 136 passed; amended tree 144 passed** = 136 + the 8 new K-05 tests, zero failures either side. Amended run 263 s, pristine 78 s (the difference is the saturation tests' 130-owner setups) |

## T5, honestly

The draft's T5 asks for proposer/follower parity of the bounded
sweep on two live nodes. That needs 130 distinct rule owners
installed on live nodes — each install is the full
offer → accept → install lifecycle (3 blocks per owner, ~390
blocks) — which did not fit this package's window alongside the
two live reorg runs. What stands instead: T7's two independent
engine instances derive identical roots, balances and cursors
from identical blocks at every block of the saturation scenario,
and E2 proves the cursor crosses a real database restart. The
live-node variant remains runnable later from
`tests/test_k05_sweep_budget.py`'s scenario; it is not claimed
here.

## Notes from the bench

- The first run of this suite failed 6 of 8 — a test-side bug
  (owner order: the sweep visits owners in the book's sorted
  order, the tests asserted install order). The engine's
  behaviour was the design's; the tests were corrected, and the
  correction is recorded because the distinction matters.
- T8's first version also failed for a harness fact worth
  keeping: the fire verdict lives on o37
  (`FIRE_VERDICT_STREAM`), not on the leg streams; a skip is
  expressed there.

Nothing was posted or pushed; lab only.
