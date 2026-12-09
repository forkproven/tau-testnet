# Item 4 — Combined two-node lifecycle test (2026-12-08)

Lab only. Two live nodes (proposer + follower, separate
`server.py` processes, own databases), loopback TCP, own genesis
(`tau-livenode-k01b`, genesis block `f5d994cc5471…`), composition
tree `b01-f2f3-run/tree` @ 73d37e88, `venv314-twonode`. Drivers
`item4_driver.py` + `item4_resume_driver.py`; raw facts
`item4-facts.jsonl`; logs `item4-proposer.log` /
`item4-follower.log`. Nothing posted, pushed, or emailed.

Disclosure: the first driver process was killed by a service
restart after step L1 (facts through L1 are complete). The run
was **resumed, not restarted**: `item4_resume_driver.py`
continued L2→CR plus the extra phases and the reorg on the same
trees, databases and genesis (the resume is recorded in the
facts file as `resume/resume_setup`, and L1's offer id was
re-injected from the L1 fact). The lifecycle below is one
continuous chain, head 0→18, on one pair of databases.

Accounts: ALICE 10,000 · BOB 10,000 · CAROL 0 at genesis, fee 10.
"Parity" = the two databases compared directly after the step
(blocks / accounts / payout rules / payout events).

## Stage-by-stage verdicts

| # | Stage | Verdict | Measured |
|---|---|---|---|
| 1 | Send funds (BOB→ALICE credit 2,000, S4) | PASS | Head 4 `6250e8a43dfa…`, state hash `870255b67dc1…`; BOB 9,980→7,980; parity all true |
| 2 | Automatic split on arrival (S4) | PASS | The 2,000 split by rule: ALICE +1,400 free (9,980→11,380), **400 held**, CAROL +200 (0→200); settlement `arrival:sale-credit-2000` on both nodes |
| 3 | Portion to allowance (the held pot) | PASS (as the design's held/allowance pot) | Held = 400 after S4, readable identically on both nodes; this tree has no separate "allowance" object — the held pot is the allowance the draws spend from |
| 4 | Partial spend (S6 draw-1, 100 of 400) | PASS | Head 6 `fc0ae6005b…`; ALICE 11,380→11,480, held 400→300, CAROL 200→190 (10 executor fee); settlement `draw-1` exactly once, both nodes |
| 5 | Time lock (S5: draw 100 before the 3 Dec gate) | PASS | Draw **refused** (tx never confirmed); balances and held unchanged (400); the block-end sweep consumed the period-1 skip (`clock:…:1`); parity all true |
| 6 | Pacing cap (S7: second draw in same period) | PASS | **Refused** (150/period cap, 100 already drawn); held stays 300, no balance moves; parity all true |
| 7 | Expiry + refund (S8: new period, draw 150 + sweep) | PASS | Head 8 `0bdf3037b7…`; draw-3 approved and the sweep refunded the remainder to the owner: ALICE 11,480→11,780 (+150 draw, +150 refund), held 300→**0**, CAROL 190→180 (fee); settlements add `draw-3` + `clock:…:2` |
| 8 | Refund draw against empty pot (S9) | PASS | **Refused**; held 0, balances unchanged; period-3 skip consumed (`clock:…:3`) |
| 9 | Refund to sender with recipient OFFLINE | **NOT RUN — harness/design does not support it** | In this tree a refund is the block-end sweep back to the rule *owner*, executed by the chain itself; there is no "recipient offline" condition or path in the payout design, and every lifecycle step ran with both nodes online. No offline-recipient refund was fabricated. |
| 10 | Locked rule (L3/L4: CAROL installs a LOCKED arrival rule; BOB→CAROL 1,000) | PASS | Head 13 `c3dc3c51c9…`; locked route fired: ALICE +200 (11,780→11,980, the 20% route), CAROL +800 (150→950), BOB 7,970→6,960; settlement `arrival:locked-credit-1000`; the locked rule restored identically after a restart (L5), parity all true |
| 11 | Both nodes same state (hash/balance parity) | PASS for every non-reorg stage | Parity all-true (blocks/accounts/rules/events) after **every** step S1–CR, IB, UR and chain X; per-step head hashes + state hashes are in `item4-facts.jsonl` (e.g. S8 state hash `bb7c194df5…`, CR head 14 `f37cc8c701…` state hash `43e07f0d9f…`) |
| 12 | Restart one/both nodes mid-lifecycle | PASS | Restart probes after install (S3b), after the arrival settlement (S4b), at the final composition state (S9b), of the locked rule (L5), and a cold restart of **both** nodes followed by a fresh 555 transfer (CR): every restart came back ready and parity stayed all-true; the CR transfer routed again (CAROL +444 = 80% of 555, ALICE +111 = 20%, BOB −565 incl. fee) |
| 13 | Insufficient balance (IB: BOB→CAROL 999,999) | PASS | Rejected cleanly at admission, verbatim: `INSUFFICIENT_FUNDS — "Sender balance 6395 cannot cover transfers 999999 plus estimated fee 10"` (balance 6,395, required 1,000,009); no tx created, accounts byte-unchanged, parity held |
| 14 | Rule update (UR: re-offer + accept of the percentage clause for ALICE) | PASS | Both txs confirmed on both nodes, head 14→16 `a12ae9f184…`; balances moved by fees only (ALICE 12,091→12,081, BOB 6,395→6,385, miner 120→140); parity all true. This is the registry update path the tree offers: a new clause version is offered and accepted; the old rule's book is untouched |
| 15 | Cancellation | **NOT RUN — not supported by this tree** | The composition tree has no payout-rule cancel/revoke transaction (searched: the only cancel type is `rule_change_cancel` in the B03 approvals module, which cancels a pending rule-*change request*, not an installed payout rule). Declared, not skipped silently. |
| 16 | Month-end calendar boundary | PARTIAL — crossed, not isolated | The trace crosses the Nov→Dec boundary inside the run (install 30 Nov, settlement 1 Dec, draws 2/4/9/16 Dec) with the period anchor at 2026-11-25 (weekly periods); the 1 Dec settlement and all December draws behaved as recorded above. A dedicated month-end edge case (a period ending exactly on a month boundary) was not isolated as its own test. |
| 17 | Reorg in the middle of settlement (RX/RY/RC) | MIXED — canonical chain correct, follower persistence fails (the known defect) | See below |
| 18 | Recovery without double payment (RD + statehash) | PARTIAL — no double pay on the canonical chain; the reorged follower does not recover | See below |

## The reorg leg in numbers

Base for the leg: head 16 (after UR). Chain X (both nodes
together): BOB→CAROL 300 → head 17 `9d2c0d536386…`, CAROL
1,394→1,694, BOB 6,385→6,075, miner 150, parity all true.
Chain Y (proposer alone, from head 16): BOB→CAROL 700 (head 17′
`904071c51b…`), then BOB→CAROL 100 → head 18 `07d5d7706108…`,
CAROL 2,194, BOB 5,565, miner 160.

- **Heal (RC):** follower booted against the Y proposer;
  served head converged to block 18 `07d5d7706108…` on both
  nodes. Payout rules and events parity: **true** (no payout
  settlement sat in the divergent blocks). Blocks and accounts
  parity: **false** — the follower's persisted accounts still
  read chain X (CAROL 1,694 · BOB 6,075 · miner 150).
- **No double payment on the canonical chain:** CAROL's
  canonical 2,194 = 1,394 + 700 + 100, each credit exactly
  once; chain X's 300 is not in the canonical book; BOB's
  canonical 5,565 matches the Y arithmetic to the unit.
- **Cold restart (RD):** proposer ready; **follower not
  ready** (fail-closed, `AuthorityMismatch` — the defect
  already on record in item 3). Offline recompute: proposer
  rc 0, recomputed state hash `a69b27fd7faa…` equals its head
  header's state hash; follower rc 1 (cannot start).
- So the lifecycle's money logic survives the reorg exactly
  right on the chain that wins, and the one stage that fails
  is the same follower-persistence stage item 3 isolates:
  recovery of the reorged node, not the payments.

## What was not run, stated plainly

- Offline-recipient refund (stage 9): no such path in this
  design/harness — not run.
- Cancellation of an installed payout rule (stage 15): no such
  transaction in this tree — not run.
- A dedicated month-end period-boundary case (stage 16): the
  run crosses Nov→Dec but does not isolate the edge — partial.
- Everything else in the brief's chain ran, on two live nodes,
  with the numbers above taken from the databases after each
  step — not from RPC alone.

## Files

- `item4_driver.py`, `item4_resume_driver.py` (resume after the
  service-restart kill, recorded in the facts), `item4-facts.jsonl`,
  `item4-driver.out`, `item4-proposer.log`, `item4-follower.log`,
  `item4-statehash.py`, snapshots `item4-snap-*`, final DBs
  `item4-*-data-final/`.
