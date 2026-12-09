# B01 — Reorg with a payment in flight (2026-12-07)

**Verdict: the payment book survives the reorg exactly right on
the winning branch — and the follower's persisted state again
does not follow the adopted head.** This is task 1 repeated
under the harder condition the rival reorg test never created:
a settlement is *live* on both sides of the partition, the two
sides settle *different* draws against the same held balance,
and the heal must leave exactly one of them standing.

Same two nodes, genesis and harness as B01-REORG.md. Driver:
`b01-reorg-livepay/livepay_driver.py`; facts:
`b01-reorg-livepay/livepay-facts.jsonl`; final databases read
back directly after the run (quoted below).

## The partition

Shared prefix S1–S4 as in K-01b (held 400, settlement
`arrival:sale-credit-2000` on both nodes). Then:

- **Chain X** (both nodes): CAROL executes draw `draw-x-100`
  against the held balance (4 Dec). Both nodes agree completely
  — blocks, accounts, rules, events all equal. Head block 5
  `0c51a4557db5…`, state hash `218e9ab377b7…`. Book: held **300**,
  settlements include `draw-x-100`.
- **Chain Y** (proposer alone, from the prefix): draw
  `draw-y-150` (5 Dec), then a credit BOB → CAROL 100. Head
  block 6 `e44c171ca43a…`, state hash `a149229ea296…`. Book:
  held **250**, settlements include `draw-y-150`.

## The heal

| Check | Result |
|---|---|
| Head adoption | **YES** — follower rebuilt from block 0; RPC converged in 3.0 s; both heads block 6 `e44c171ca43a…`, state hash `a149229ea296…` |
| Winning branch's book (proposer DB, read back) | held **250**, drawn total 150, settlements `[clock:…:0, arrival:sale-credit-2000, draw-y-150, clock:…:1]` — **`draw-x-100` absent**: the losing branch's settlement does not survive, and `draw-y-150` settled exactly once |
| Winning finals (proposer DB) | ALICE **11,530** · BOB **7,870** · CAROL **290** · miner **60** — the chain-Y figures to the unit |
| Follower's persisted state | **NO** — its database still holds chain X: ALICE 11,480 · BOB 7,980 · CAROL 190 · miner 50, held **300**, settlements include `draw-x-100`, not `draw-y-150` (same defect as the plain-divergence run) |
| Cold restart | Proposer boots and recomputes offline to the same head (rc 0). **Follower fails fail-closed (rc 1)**: `committed anchors disagree: committed tip 0c51a4557db5…` — its persisted tip is chain X's block 5; the node names `TAU_REBUILD_JOURNAL=discard` as the recovery |

## What this settles

The question behind the run — *can a reorg double-pay or
resurrect a settlement?* — is answered on the winning branch:
no. Exactly one of the two competing draws exists in the
canonical book, the held balance matches that branch's
arithmetic (400 − 150 = 250), and the credit on the winning
branch landed once. The defect the run shares with
B01-REORG.md is in the follower's persistence, not in the
payment logic: the follower serves the adopted head from its
rebuilt in-memory state while its on-disk state stays on the
losing branch, and a cold restart then refuses to boot rather
than serve a state its anchors contradict. Both halves are the
record.

Nothing was posted or pushed; lab only.
