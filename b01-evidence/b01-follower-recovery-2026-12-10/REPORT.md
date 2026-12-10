# Follower silent-adoption failure — experiment series

Date: 2026-12-10. Lab only; nothing posted or pushed.
Prior record: `b01-revision-runs-2026-12-10/FOLLOWER-TABLE-INVESTIGATION.md`
(verdict DERIVED; residual unknown = why the commit step never
completed live). Protocol: `CHATGPT-CONSULT-2026-12-10-3.md` follower
section (F1–F6), adjudicated.

## 1. Resolving experiment — ADOPTED (live stall was timing)

In-process `maybe_update_canonical_head()` once, against a copy of
the preserved R3 follower DB (md5-verified copy; original untouched),
initialised exactly as `server.py` (db.init_db,
`initialize_persistent_state(authority=True)`, tau_authority owner
initialize; frozen clock 2026-12-24 13:00, the block-9 timestamp).

Before (copy = preserved original, verified by snapshot):
canonical head block 6 `3ac8f658…`, state hash `4658c29e…`;
stored tip block 9 `825a74f1…`, header state hash `605f790d…`;
journal 19 entries, commit records 7, payout events 4 (max block 6).
Boot reproduced the filed behaviour verbatim: "Persistent state is
consistent and up-to-date with the blockchain." at canonical 6 —
boot does not scan stored blocks. Authority reconstructed from the
19 committed journal entries, ACTIVE.

The single call returned **`True`** and committed blocks 7, 8, 9 in
order ("proposal block-7/8/9 runs on the authoritative worker
(lent)", each superseded by its committed block). After: canonical
head block 9 `825a74f1…`; recomputed consensus state hash
`605f790d91c5b071a2472822a2f0afc9202d6eb30394478959e8a85f69366e43`,
equal to the block-9 header state hash and to the preserved
proposer's tip state hash. Full DB parity vs preserved proposer:
canonical hash/number, blocks (10 rows), accounts (7, exact),
journal (25), commit records (10), payout events (5, max block 8),
payout rules (DAVE rule period 4, held 100) — all equal.
Process wall time ≈19 s total including init (in-process timers
read 0.0 under the frozen clock and are not cited).

Verdict: the adoption machinery is sound when called. The live
stall was step-boundary timing — ingest stored the blocks, the
commit step had not completed when each rig step stopped the node —
compounded by the boot gap: nothing at boot re-drives adoption
from stored blocks, so a node stopped in that window restarts
serving its old committed head indefinitely until a later gossip
announce re-triggers sync. Records: `resolve.py`, `resolve.out`,
`resolve-before.json`, `resolve-after.json`,
`proposer-preserved.json`, tree copy `resolve-tree/`.

## 2. Classification — ordinary-only (main 569) vs payout (K-05)

Protocol per attempt (fresh trees + genesis, 3 attempts per arm):
proposer advances 6 blocks while follower is offline (ordinary:
6 BOB→ALICE transfers on unchanged main-569 tree, no payout code;
payout: offer/accept/install + 3 arrival credits on K-05 tree,
same genesis accounts, same frozen clock). Follower then boots,
bootstraps to proposer; stored tip vs canonical head polled from
its DB over a 240 s window. Adoption = canonical reaches tip 6.

Results — **no reproduction in either arm under a generous window;
3/3 adopted in both** (poll granularity 3 s; times from follower
boot start, so they include boot):

| Arm | Attempt | Stored tip 6 at | Canonical 6 at | Final |
|---|---|---|---|---|
| ordinary (main 569) | 1 | 21.1 s | 21.1 s | 6/6, parity all true |
| ordinary | 2 | 18.0 s | 21.0 s | 6/6, parity all true |
| ordinary | 3 | 24.4 s | 24.4 s | 6/6, parity all true |
| payout (K-05) | 1 | 15.2 s | 27.7 s | 6/6, parity all true |
| payout | 2 | 15.1 s | 21.1 s | 6/6, parity all true |
| payout | 3 | 18.0 s | 27.2 s | 6/6, parity all true |

Heads deterministic within arm across attempts: ordinary tip 6
`ff10e6f7…`, state hash `44e000cb…` (genesis `aace824f…`); payout
tip 6 `e1bca268…`, state hash `fcedcc52…` (genesis `6ba12d0a…` —
the K-05 genesis, same as R3). Payout canonical lag after stored
tip: 12.5 / 6.0 / 9.2 s vs ordinary 0 / 3.0 / 0 s — payout
adoption is slower (journal/clause work per block) but completes
well inside the window. One payout-3 launch was killed by SIGTERM
at genesis (infrastructure, no node state); the attempt was rerun
from clean trees and is the record above.

Classification verdict: **node-level liveness defect, not a payout
design-integration defect.** Evidence: (a) adoption completes in
both arms when given time — payout transactions do not break it;
(b) the stuck shape reproduces on unchanged main with ordinary
transactions only (§3, ordinary arm: stored 6, canonical 2→3,
restart and reconnect both leave it stuck) — no payout code is
involved; (c) the resolving experiment shows the commit machinery
itself is sound when invoked. The defect is the conjunction of
slow per-block commit, no boot-time re-drive from stored blocks,
and no reconnect re-drive (§3) — all in base node sync/boot code
paths shared by main. Payout load widens the timing window in
which a stop lands mid-adoption; it does not create the defect.

## 3. Recovery paths on a stuck follower

Stuck state manufactured the R3 way (early stop): proposer advances
6 blocks offline; follower boots and is stopped at the first poll
where stored tip = 6 while canonical < 6. Each recovery arm starts
from an identical copy of that stuck follower data. Both trees run
(payout K-05 and ordinary main-569, same protocol).

Stuck reproduced in both arms:
- Payout: stored 6 `28768c74…` at 19.1 s, canonical 1 `bf85c993…`;
  parity blocks/genesis true, accounts/rules/events false.
- Ordinary (main): stored 6 `ff10e6f7…` at 7.0 s, canonical 2 at
  poll break, 3 `1434bf5a…` by parity read (one in-flight commit
  landed during shutdown); accounts false, rest true.

Recovery arms (windows: restart-no-peer 90 s, reconnect 240 s,
fresh replay 240 s; canonical target 6):

| Arm | Payout follower | Ordinary follower |
|---|---|---|
| R2 restart, no peer (boot only) | stays canonical 1 / stored 6, full 90 s | stays canonical 3 / stored 6, full 90 s |
| R1 restart, proposer present (reconnect) | stays canonical 1 / stored 6, full 240 s | stays canonical 3 / stored 6, full 240 s |
| R3 fresh replay (wipe to genesis, sync) | canonical 6 at 6.0 s, parity all true, head `28768c74…` state `a18bb391…` exact | canonical 6 at 3.1 s, parity all true, head `ff10e6f7…` state `44e000cb…` exact |

Reconnect does **not** re-drive adoption: with the proposer's head
unchanged and the blocks already stored, no announce fires and the
follower serves its stale committed head indefinitely (≥240 s
measured, both arms). This is worse than the filed text implied
("the only re-drive is a later gossip announce") — reconnection
alone is not a re-drive.

New-block re-drive (payout stuck copy, `newblock_driver.py`):
reconnected follower confirmed stuck canonical 1 / stored 6 for
60 s; proposer sealed one ordinary credit as block 7 `e7071cdc…`
(state `581dbfda…`); follower canonical reached 7 within 6.0 s of
poll start after sealing, adopting the whole stored backlog;
final parity all true, heads/state hashes exact on both nodes.
So a later announce does re-drive adoption through stored blocks.

Three claims, kept separate:
- **Restart recovery: NOT supported.** Plain restart, with or
  without the proposer present, does not close the gap (both arms,
  90 s / 240 s windows). Boot never scans stored blocks.
- **Replay determinism / fresh-node convergence: SUPPORTED.**
  Fresh genesis-only follower syncs to exact head + state hash +
  full DB parity in both arms (6.0 s payout, 3.1 s ordinary poll
  times). This is the R6 operator remedy, re-proven here.
- **Head-sync (reconnect) recovery: NOT supported as reconnect;
  supported only via new-block announce or wipe-and-resync.**
  In-process `maybe_update_canonical_head()` also recovers exactly
  (§1) but is an operator/code path, not node behaviour.

## 4. Supportable claims / remaining unknowns

Supportable in a supplement:
1. The resolving experiment closed the residual unknown: adoption
   machinery is sound when invoked (`True`, 6→9, exact root/parity
   vs proposer); the live stall was commit timing at step
   boundaries plus a boot gap — boot verifies committed state
   against its own head and never re-drives adoption from stored
   blocks.
2. Classification: node-level liveness defect on unchanged main,
   reproduced with ordinary transactions only (stuck shape +
   restart/reconnect non-recovery identical in both arms); payout
   transactions slow adoption (canonical lag 6.0–12.5 s after
   stored tip vs 0–3.0 s ordinary) but do not break it (3/3
   adopted ≤27.7 s, full parity).
3. Recovery, exactly: restart does not recover; reconnect does
   not recover while the network head is unchanged (≥240 s);
   the next new block's announce re-drives adoption through the
   stored backlog to exact parity; wipe-to-genesis resync
   converges exactly (both arms). A follower stopped mid-adoption
   on a quiet chain stays silently behind until the chain moves
   or an operator resyncs it.
4. State correctness was never violated in any arm: committed
   state always internally consistent at its own head; stored-but-
   unapplied blocks never leaked into served state (parity false
   only on accounts/rules/events vs proposer, blocks equal).

Not supportable / remaining unknowns:
- No claim that adoption always completes within ~28 s: measured
  at 6-block backlog, one host, shared-cell load; deeper backlogs
  and cross-host timing unmeasured. The 240 s non-recovery windows
  bound reconnect behaviour, not eternity.
- Why no periodic re-drive exists (design choice vs oversight in
  base sync) is a maintainer question; the fix shape (boot/reconnect
  call to `maybe_update_canonical_head`, or a periodic adoption
  tick) is obvious from §1 but is base-node code, not implemented
  or measured here.
- Reorg-branch adoption (R6 shape) was not re-run in this series;
  R6 records stand. Cross-host determinism still unmeasured
  (all runs one host, as conceded in the posted text).

Records: `facts.json` (aggregate), `class-*-facts.jsonl` (6
attempts), `recovery-facts.jsonl`, `recovery-ordinary-facts.jsonl`,
`newblock-facts.jsonl`, drivers `class_driver.py`,
`recovery_driver.py`, `newblock_driver.py`, `resolve.py`,
snapshots `resolve-before/after.json`, `proposer-preserved.json`.
Ports 20711/20721/4931/4932 verified free at end; preserved R3
original DB md5 unchanged (`504cdc8d…` / WAL `80fc9ee3…`).
