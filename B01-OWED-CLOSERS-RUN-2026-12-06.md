# Bounty 01 — OWED-closers run (2026-12-06)

The six remaining closable OWED cells of the case→test map
(`B01-CASE-TEST-MAP-2026-12-04.md`), run on the pinned engine
(tau-lang `6ea436e8`) in the composition tree — the tree carrying
the §5 spec-composition prototype and its 5 Dec correction
(regression 262 passed / 0 failed). Local runs and local records
only; nothing was posted.

**Result in one line: five cells CLOSED with measured numbers
(D-15, K-09, U-05, U-07, U-08); one cell MEASURED BUT NOT CLOSED
(K-05 — the run measured the opposite of the design text: the
§3 step budget does not exist in the pinned engine's sweep);
K-01b not attempted (still blocked, below). New map standing:
51 PROVEN · 2 OWED · 3 ANSWERED (of 56).**

## Setup

- Harness runs (D-15, K-05, K-09, U-08):
  `b01-f2f3-run/tree/tests/test_b01_owed_closers.py`, run with
  `venv314/bin/python -m pytest` — **6 passed** (27.11 s on the
  clean re-run). Facts: `b01-f2f3-run/owed-facts.jsonl`. The
  native runs use the Stage B in-process Chain (production
  `Blockchain.apply_block`) with the real Tau evaluator; K-05
  and K-09 use the scripted-evaluator Chain of
  `tests/test_payout_triggers.py` (the same production apply
  path; the evaluator is the harness's scripted stand-in, as in
  the F2 facts-feed runs).
- Live runs (U-05, U-07): `b01-f2f3-run/livenode_owed_driver.py`
  — a real node (`server.py`, tauchain alpha) on a fresh copy of
  the composition tree (`livenode-owed-tree/`), genesis
  ALICE 10,000 · BOB 10,000 · CAROL 1,000 · EVE 0, base fee 10,
  network `tau-livenode-owed`, one boot per step under the
  faketime shim, 14 steps, blocks 2–15. Facts:
  `b01-f2f3-run/livenode-owed-facts.jsonl` (the first attempt's
  facts are preserved as `livenode-owed-facts-attempt1.jsonl`;
  see U-05).

## D-15 — a second clause reads the paid-for-period fact — CLOSED

Two clauses for one owner, registered one after the other
through the production offer lifecycle. Clause A carries the
composition's arrival + execution cases and a clock *skip* case
only (guard: drawn total i32 < 250, or held i31 = 0) — it has no
close case. Clause B, registered **after** the settlements that
set the facts, carries the clock cases: the same skip case plus
the close case (i32 ≥ 250 and i31 > 0 → verdict 2, one leg of
i31 to S). The two clauses co-reside in the resident spec —
proven inside the run itself: the final block's draw needed
A's execution case and its sweep refund needed B's close case,
and both fired in that one block.

Main chain (weekly periods, anchor 25 Nov 2026, due +
on_arrival, end_period_index 3):

| Step | Measured |
|---|---|
| Install 30 Nov; credit 2,000 on 1 Dec | arrival split settles: held **400** |
| Early draw 2 Dec | refused (gate); period-1 skip consumed |
| Draw-1 100 on 4 Dec | accepted: held **300**, drawn total **100** |
| Draw-2 100 | refused (pacing cap) |
| Direct probe, A resident alone, fed i32=250 / i31=150 | **o37 = 0, o20 = 0** — no close outputs exist in A |
| Clause B registered (second offer + decision) | registry now serves B's text for (ALICE, 24) alongside A |
| Same probe, A+B resident | **o37 = 2, o20 = 1, leg o21 = 150, o22 = 0** |
| Draw-3 150 on 9 Dec + block-end sweep | held **0**, held_drawn_total **400**, fires **1**, total_spent **150**, settlement `clock:<rule>:2`; ALICE ends at setup + 1,800; supply conserved (balances + held = 20,000) |

Control chain (draws stop at drawn total 100): the 9 Dec sweep
steps B, B **skips** — held stays **300**, fires **0**, the due
point `clock:<rule>:2` is consumed. The second clause fires and
refuses on the same fact, both directions measured.

## K-05 — wake deferral at the step budget — MEASURED, NOT CLOSED

The closing run ran, and it measured the opposite of the design
text. 130 owners each hold a due weekly clock rule (design §3
states a budget of 128 steps per block behind a persisted
cursor). First due block: **130 of 130 rules stepped**
(evaluator clock steps counted: 130), **deferred: 0**. Second
block: 0 further steps (every due point already consumed).

Root cause, read in the pinned engine before the run and
confirmed by it: the block-end clock sweep
(`consensus/engine.py`, the `_clock_book.owners()` loop) iterates
**all** owners with a due point. There is no 128-per-block
budget and no persisted cursor anywhere in `consensus/` — the
budget exists only in revision §3's text. The cell therefore
cannot be marked PROVEN: on this engine there is no deferral to
measure. It stays OWED, with the gap now measured instead of
assumed: either the engine gains the budget (a code change
beyond the design's current text), or §3's sentence is the
maintainer's to withdraw. Facts: `owed-facts.jsonl`, case K-05.

## K-09 — close termination when the policy refuses a leg — CLOSED

The composition money shape on the scripted harness (arrival
split 1,400 / 400 held / 200; two held draws take the drawn
total to 250 with held 150), against a clock policy that
refuses the close leg (verdict 0 where the close condition
i32 ≥ 250, i31 > 0 holds).

Chain 1 — refuse once, then close:

| Step | Measured |
|---|---|
| Period-1 step (after draw-2) | reads **(period 1, i32 = 250, i31 = 150)** and refuses: due point `clock:<rule>:1` consumed, held **150**, fires **0** |
| Period-2 step | reads the same facts and closes: refund **150** fires, held **0**, fires **1**, total_spent **150**, ALICE 11,650 → **11,800** |

A refused close does not fire late within the period and is not
retried until the next due point; the authorization survives
the refusal and closes one period later.

Chain 2 — refuse to the end: the policy refuses at periods 1,
2 and 3 (the step log shows periods 0–3; the period-0 step read
i32 = 0 / i31 = 400 at the credit block, and periods 1–3 each
read i32 = 250 / i31 = 150); every due point is consumed
as a skip; held stays **150**, fires **0**. A further block past
the hard end (period 4, beyond end_period_index 3) produces
**no further clock step at all** (evaluator call count
unchanged) and the rule remains in the book, held intact.

The stated refusal semantics, measured: the authorization steps
once per due period until its hard end; a refused leg consumes
its due point; at the hard end stepping stops; a remainder the
owner's policy refuses at every step is **not** auto-refunded —
it stays held. Termination is the hard end, not the close.

## U-05 — the covenant's live-node consent-transaction form — CLOSED

Live `sendtx` throughout, on the composition tree (the §5 fix
is what lets the clause seed on acceptance). ALICE accepts the
percentage-route clause and installs a **locked** arrival rule,
recipients [CAROL, ALICE], end_period_index 5 (rule
`7f1993e1…`, installed at block 8).

| Step | Measured |
|---|---|
| Credit 1,000 (block 9) | route fires: CAROL **+200** (4,180 → 4,380), ALICE +800 net |
| Remove, **no** `destination_signature` (block 10) | **refused** — node log: "Payout removal ignored: the rule is locked; removal needs the destination's signature" (`payout_not_removed`); no fee charged; rule resident in the readback |
| Re-point install to [EVE, ALICE] carrying CAROL's consent (action=replace, new_rule_id = `9c0dafda…`) (block 11) | **admitted**: new rule `9c0dafda…` installed, old rule gone, fee 10 charged |
| Credit 1,000 (block 12) | pays the new destination: EVE **+200** (0 → 200), CAROL +0 |
| Remove of the new rule carrying EVE's consent (action=remove) (block 13) | **admitted**: `payout_events` records `removed` at block 13; ALICE's rule gone |
| Final credit 1,000 (block 14) | lands whole: ALICE **+1,000** (12,370 → 13,370), EVE and CAROL unchanged |

One driver error was measured on the first attempt and is part
of the record (facts preserved in
`livenode-owed-facts-attempt1.jsonl`): a remove consent signed
with `new_rule_id=""` (empty string) **fails verification** —
the canonical consent message omits the key entirely when the
value is None, so the empty-string form signs different bytes.
With the field omitted, the same consent verifies and the
remove is admitted. The consent form is exact, and the live run
now pins both sides of it.

## U-07 — same-block payout sequences on a live node — CLOSED

Two pairs, each submitted to the mempool and mined in **one**
block, on the live node.

Pair 1 — CAROL's arrival-route install and BOB's 1,000 credit
to CAROL, one block (block 3): the install event and the
settlement `arrival:u07-credit-1` are **both in block 3**;
ALICE **+200** (10,000 → 10,200), CAROL +800 net of the credit.
The same-block credit **routed**.

This corrects the F5-era phrasing ("the install lock check
reads the book as the block opens — the pending-install
mechanism") as a description of the arrival trigger: on the
live node, transactions in a block apply **sequentially** — an
install earlier in the block is visible to a credit later in
the same block. There is no block-end deferral of the install
for the trigger that follows it in the same block. (The next
block's credit routes identically: `arrival:u07-credit-2` at
block 4, ALICE +200.)

Pair 2 — two BOB credits to CAROL in one block (sequences n
and n+1 built from one `getsequence` read), route live:
**both** settlements execute in block 5 (`arrival:u07-credit-3`
and `arrival:u07-credit-4`), ALICE **+400** (10,400 → 10,800),
CAROL +1,600. Same-block execution sequences settle in full,
in order.

## U-08 — held drawn to zero, then remove, chained — CLOSED

One run, the composition trace (V2 clause, due terms), with
the remove attempted at both ends of the chain:

| Step | Measured |
|---|---|
| Credit 2,000 on 1 Dec | held **400** |
| Remove at held 400 | **refused**, receipt reason `payout_not_removed` (the F5g context, re-measured inside this run); rule and held intact |
| Draws (early refused, draw-1 100 accepted, draw-2 refused) | held **300**, drawn total 100 |
| Draw-3 150 on 9 Dec + block-end sweep | sweep refunds the 150 remainder: held **0**, held_drawn_total **400**, settlement `clock:<rule>:2`, fires 1, total_spent 150 |
| Remove at held 0 (10 Dec) | **accepted**; the book empties (owner count 0) |
| Credit 1,000 after the remove (11 Dec) | lands whole: ALICE **+1,000**, CAROL +0, fee 10, **no payout events** |

The chain F4 and F5 left in two pieces — refusal at held 400,
clean remove at held 0 — is now measured end-to-end in a single
run, with the sweep as the link between them.

## K-01b — not attempted (still blocked)

Two-node follower parity needs a serving second node. The rig
is single-node; the NetworkService multihash failure is in every
boot log of both live runs, and the VM's networking does not
admit the follower. The cell stays OWED, unchanged, with the
same closing condition as the map states.

## Still unproven

- K-05's design sentence (§3's 128/block budget with a persisted
  cursor) against any engine that implements it — the pinned
  engine does not, and this run measured that absence rather
  than the deferral the cell names.
- K-01b (above).
- The U-07 ordering credit-*before*-install in one block was
  not separately run; the measured pair (install first) plus
  pair 2 characterize the live semantics as sequential in-block
  application, and the reverse ordering follows from the same
  mechanism but is not itself a measured fact in this record.
- Consent forms beyond the pair the covenant names (a replace
  consent replayed against a second replacement, a consent
  signed by a non-destination) were not run here; F5 measured
  the wrong-signer and wrong-action forms at the apply layer.

## Artefacts

- `b01-f2f3-run/tree/tests/test_b01_owed_closers.py` — the four
  harness runs (6 tests, all passed).
- `b01-f2f3-run/owed-facts.jsonl` — harness facts.
- `b01-f2f3-run/livenode_owed_driver.py` — the live driver.
- `b01-f2f3-run/livenode-owed-facts.jsonl` — live facts (clean
  run); `livenode-owed-facts-attempt1.jsonl` — the first
  attempt, preserved (CAROL unfunded at genesis; the
  empty-string consent measurement).
- Map updated: `B01-CASE-TEST-MAP-2026-12-04.md`, update note
  dated 2026-12-06 — **51 PROVEN · 2 OWED (K-01b, K-05) ·
  3 ANSWERED**.
