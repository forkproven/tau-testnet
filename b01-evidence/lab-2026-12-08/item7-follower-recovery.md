# Item 7 — Follower recovery after a reorg: the measured verdict (Tau B01, lab 2026-12-08/09)

Lab only, local. Nothing posted, pushed, or emailed.
Closes open item 1 of the B01 design (§8) — the follower
defect of §6 — with the verdict §6 owed: does any path
recover the parked follower, with numbers, or does every
path fail, with the mechanism named?

Driver `item7_driver.py` — item3's proven rig and reorg
construction reused verbatim (shared prefix S1–S4; chain X
both nodes; chain Y proposer alone, one block longer), on a
fresh instance, with three phases item3 did not run (E, F,
F2 below). Facts `item7-facts.jsonl` (second run; the first
was killed by a service restart at Phase X and restarted
from genesis — the facts file appends, and the runs are
separated by their genesis records). One host, loopback,
own genesis `tau-livenode-k01b`.

## The defect, re-verified on this instance (phases C, D)

- **Phase C (reorg attempt).** The chain-X follower boots
  against the chain-Y proposer. Its RPC converges to the
  winning head (6, `e44c171ca43a…`, state hash
  `a149229ea296…`) — and its database keeps the losing
  branch: the rule row holds **held 300** with settlement
  `draw-x-100` where the proposer holds **held 250** with
  `draw-y-150`. Post-stop parity is false at all four
  layers (blocks / accounts / rules / events); genesis
  equal. The split-brain is reproduced exactly.
- **Phase D (plain cold restart).** The follower refuses
  to boot (`wait_ready` false). The engine's own message,
  verbatim from `item7-follower.log`: *"The authoritative
  evaluator could not be initialized: committed anchors
  disagree: committed tip `0c51a4557db5…` is not the one
  the last commit record names (`f5d994cc5471…`).
  Contradictory committed metadata is never repaired
  implicitly; to discard the journal and derive it again
  from the stored blocks, start once with
  TAU_REBUILD_JOURNAL=discard."* Fail-closed, as designed —
  and the message itself names the discard remedy, which
  Phase E tests.

## Phase E (new) — the discard-booted follower, one more block

The follower is restored to chain X and booted with
`TAU_REBUILD_JOURNAL=discard` against the chain-Y proposer;
the proposer then mines **one more block** (head 7; a
50-unit credit). Question: does the discard-booted node
adopt the new block and heal, or stay forked?

**It stays forked.** RPC converges before and after the
block (the view heals), but post-stop parity is false at
all four layers again: the follower's rule row still holds
held 300 / `draw-x-100` against the proposer's held 250 /
`draw-y-150`. The discard path revives the node on the
losing branch, and the branch does not yield as the
winning chain grows. Measured, not inferred.

## Phase F (new) — the operator resync

The follower's data directory is parked
(`item7-follower-parked-data`); a **fresh** directory
(genesis only) boots against the proposer (head 7).

- RPC sync: the follower serves the proposer's head
  (7, `962035ef9fde…`) after **3.3 s** of sync polling
  (23.3 s wall including both boots).
- But sync alone does **not** restore persistent state.
  The follower's RPC balances are the genesis balances
  (ALICE 10,000 / BOB 9,990 / CAROL 0 / miner 10) against
  the proposer's (11,530 / 7,810 / 340 / 70); its database
  holds **no payout rules and no payout events**, genesis
  accounts, and post-stop parity is false at blocks /
  accounts / rules / events. The offline state-hash
  recompute reads its canonical head as **block 1**
  (`df0bbb936e36…`) — self-consistent (recompute matches
  that header) but six blocks behind the head the node
  serves. This is the §6 mechanism — sync-driven head
  adoption never reaches the persistent rows — measured
  now on a fresh node as well as on a reorged one. (It is
  also the behaviour marox-cyber reported publicly for
  fresh-node catch-up, #34 comment 7464745391; our record
  now shows its persistent-layer shape.)

## Phase F2 (new) — the next block completes the recovery

Both nodes boot again on the resynced state, and the
proposer seals a fresh 555 transfer (confirmed on the
follower; head 8, `66f63d673319…`). Post-stop comparison:

- **Accounts: equal.** **Rules: equal** (the follower's
  rule row now holds held 250 with `draw-y-150` — the
  winning branch's state). **Events: equal.** Both
  canonical heads are (8, `66f63d673319…`) with state hash
  `780e03718b8b…` on both nodes.
- The follower's block table is exactly the canonical
  chain, rows 0–8, every row identical to the proposer's
  canonical rows.
- The single residual difference in the entire comparison
  sits on the **proposer's** side: its block table retains
  one extra orphaned row — the losing branch's block 5
  (`0c51a4557db5…`) — which the resynced follower never
  had. `blocks_equal` is false for that reason alone.

The mechanism the numbers support: the resynced node's
persistent state is rebuilt when it next **applies a block
through the normal path**; header sync by itself stores
the head but applies nothing. Recovery therefore takes
two stages — resync, then one block — and both stages are
now measured.

## Verdict — Item 7

**TERBUKTI, as a two-stage measured recovery with the
in-protocol defect confirmed, not hidden:**

1. No in-protocol path heals the parked follower: plain
   restart fails closed (anchors disagree, verbatim
   above); the discard restart boots onto the losing
   branch and stays there even as the winning chain grows
   (Phase E).
2. The operator path does recover it, with numbers: park
   the data directory, boot fresh against the winning
   branch (head served in 3.3 s of sync), and let the node
   apply **one** further block — after which its accounts,
   rules, events, canonical head, and state hash are
   byte-equal to the proposer's, and its block table is
   exactly the canonical chain.
3. The design consequence is unchanged and now fully
   evidenced: the in-protocol fix remains the staged
   replay/swap port of §6 (PR #255's direction); until it
   lands, the recovery procedure for a reorged follower is
   the measured operator path above — never the discard
   restart, which produces a bootable split-brain.
