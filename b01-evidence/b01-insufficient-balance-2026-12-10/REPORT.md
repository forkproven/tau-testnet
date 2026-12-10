# Insufficient payer balance at a clock step — measured

Lab only. Nothing posted, nothing pushed. This closes the one open
failure class in the B01 revision response (issue #34 comment
7582763120, cluster 4 point 4, decision 4): what the filed code
actually does when a clock rule's leg exceeds the payer's free
balance at the due period.

Records: `facts-amended.json`, `facts-baseline.json`; driver
`insufficient_balance.py`. Harness: R4 later-fire v2 pattern —
`Chain` from `tests/test_payout_triggers.py`, real native
evaluation, owner-scoped (i12) clause seeded into the resident
spec. Trees: `r4/tree-amended` (A4 implemented) and
`r4/tree-baseline`. Interpreter:
`/home/hatch/workspace/audit-tau/venv314-twonode/bin/python`.
No live nodes.

## Setup (every case)

Payer balance 3,000; fixed clock leg 5,000 to sink; caps
`max_per_execution` 10,000 / `max_per_period` 10,000 (the leg
conforms — only the balance refuses); `max_fires` 10; weekly,
anchor JAN1, due. Install at JAN1−3600 (period −1). Funding is an
ordinary +10,000 transfer in the funding block; transactions apply
before the block-end sweep, so a preserved due point fires in that
same block. Chain fee 0; the funding transfer's own fee is 10
(funder 100,000 → 89,990, proposer +10) and is the only fee
anywhere below.

Code path, both trees: `_step_triggered_payout` returns `None` on
`balance < total` (verdict ≠ 2 branch, engine.py ~1837). The sweep
then differs: baseline `continue` (due point kept); amended
`_refuse_clock_step` (spend one declared retry, else
`settle_clock_missed`).

## Amended tree (A4), retries default 0 — case A

| Block | Step | Native evals | Payer | Sink | Fires | Settlements |
|---|---|---|---|---|---|---|
| 21 | period 0, unfunded (3,000 < 5,000) | 1 | 3,000 | 0 | 0 | `clock:…:0`, `missed:…:0` |
| 22 | period 0 again, unfunded | 0 | 3,000 | 0 | 0 | unchanged |
| 23 | period 0, fund +10,000 | 1* | 13,000 | 0 | 0 | unchanged |
| 24 | period 1 | 1 | 8,000 | 5,000 | 1 | + `clock:…:1` |
| 25 | period 1 repeat | 0 | 8,000 | 5,000 | 1 | unchanged |

*the funding transfer's own evaluation; the sweep did not step
the rule.

Settled on the unfunded step: **exactly 0 — no partial payment**.
Payer balance untouched (3,000), held 0 throughout, no fee charged
to anyone for the clock step (proposer 0 until the funding
transfer). The due point was **consumed on the first unfunded
step**: `clock:…:0` + `missed:…:0` written, rule not re-stepped
in the same period (0 evals, block 22). Funding later in the same
period does **not** fire the occurrence late (block 23: sink
still 0) — **the occurrence is lost**, recorded as missed, never
caught up. Period 1 fires normally (5,000). No debt is created
and no firing is falsely counted (`fires` stays 0,
`total_spent` 0 until period 1).

## Amended tree, `clock_retries: 2` — cases B and B2

Case B (fund after the retry budget): three unfunded steps across
blocks 21–23, one native evaluation each, `clock_attempts`
1 → 2 → consumed with `clock:…:0` + `missed:…:0` on the third.
Funding in block 24 (same period) does not fire late (sink 0,
payer 13,000). Period 1 (block 25) fires 5,000 normally.

Case B2 (fund between retries): one unfunded step (attempts 1, no
settlement record), funding in block 22 → **the occurrence fires
late in the same period** (sink 5,000, payer 8,000, `clock:…:0`,
no missed record). Period 1 fires again (sink 10,000 total).

So under A4 the retries are a funding window: fund before the
budget (1 + declared retries evaluations) is exhausted and the
occurrence fires late; fund after and it is missed for good.

## Baseline tree (filed code, no A4) — case A

| Block | Step | Native evals | Payer | Sink | Fires | Settlements |
|---|---|---|---|---|---|---|
| 21 | period 0, unfunded | 1 | 3,000 | 0 | 0 | [] |
| 22 | period 0 again, unfunded | 1 | 3,000 | 0 | 0 | [] |
| 23 | period 0, fund +10,000 | 2 | 8,000 | 5,000 | 1 | `clock:…:0` |
| 24 | period 1 | 1 | 3,000 | 10,000 | 2 | + `clock:…:1` |
| 25 | period 1 repeat | 0 | 3,000 | 10,000 | 2 | unchanged |

Settled on unfunded steps: exactly 0, no partial, held 0, no fee.
**No record is written** and the due point is **preserved**: the
rule is re-stepped every block (1 evaluation each) until funded,
then fires late in the funding block itself. Period 1 fires
normally. There is no retry concept in the baseline tree
(`clock_attempts` absent).

## Verdict against the issue requirement

Requirement (decision 4 as posted): a failure must not advance
the occurrence marker; no debt, no partial payment, no falsely
completed occurrence.

- **Baseline (filed code): satisfies all four.** Marker preserved
  (re-stepped, fires late on funding), settled 0, no debt, no
  firing counted. The cost is the cluster-4 concession itself:
  unbounded re-stepping every block while unfunded, and no
  missed record or any signal that the period is failing.
- **Amended (A4 as implemented): violates the marker rule.**
  Insufficient balance is routed through the same
  `_refuse_clock_step` path as a rule-condition refusal, so the
  marker advances — immediately at retries 0, after
  1 + retries evaluations otherwise — and the occurrence is lost
  even if the payer funds later in the same period. It satisfies
  the other three: settled exactly 0 (no partial), no debt, no
  falsely completed occurrence (the `missed:` record is explicit
  and `fires` is not counted).

The two failure classes are therefore **not** separated in the
amended code as measured: balance refusal and condition refusal
consume the due point identically. If the maintainer's answer to
decision 4 requires the marker preserved on insufficient balance,
A4 needs a distinct path for the `balance < total` return (e.g.
preserve-and-record without consuming, or a separate bounded
funding window), because as implemented it does the opposite.
That is a design change, not a wording change; it is not made
here.
