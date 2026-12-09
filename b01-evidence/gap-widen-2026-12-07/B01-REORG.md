# B01 — Two-node reorg over live payout state (2026-12-07)

**Verdict: PARTIAL — the reorg converges at the head, and the
payout book is safe; the reorged follower's persisted state does
not converge and it cannot cold-restart afterwards.** Measured on
the pinned composition build, two live nodes, divergent branches
carrying real money. The failure is the node's own fail-closed
refusal, quoted verbatim below — it is a finding about the pinned
build, recorded as found, not rounded into a pass.

## Setup

- Tree: the composition prototype tree (`b01-f2f3-run/tree`,
  branch `b01-revision-2026-12-02` @ 73d37e88), tau-lang pinned
  6ea436e8, `venv314-twonode`. Driver + facts:
  `gap-widen-2026-12-07/b01-reorg/{reorg_driver.py, reorg-facts.jsonl,
  driver.out, proposer.log, follower.log}`.
- Network `tau-livenode-k01b` (the K-01b network id), genesis file
  sha256 `8e7bb4c3…` (genesis block hash
  `f5d994cc54717145830da75b3d8d296dbfc442889b84aad91f4f268e62c134af`,
  identical to K-01b's). Accounts: ALICE 10,000 · BOB 10,000 ·
  CAROL 0, base fee 10. Transport: libp2p TCP loopback, real sync
  (the follower is a separate `server.py` process throughout).
- Shared prefix (the K-01b composition, first four steps): BOB
  offers the composition clause, ALICE accepts, ALICE installs
  (due + on_arrival, end_period_index 3), BOB credits ALICE 2,000
  — the arrival settlement splits it 1,400 free / 400 held / 200
  to CAROL. **Parity was total (blocks, accounts, rules, events)
  after every prefix step on both nodes.**
  Finals at head 4 (`6250e8a43dfa…`): ALICE 11,380 · BOB 7,980 ·
  CAROL 200 · miner 40, rule held 400, settlements
  `[arrival:sale-credit-2000]`.
- Divergence: chain X — both nodes together, BOB → CAROL 300
  (block 5). Chain Y — the proposer alone, restored to the shared
  base, BOB → CAROL 700 (block 5′), then BOB → CAROL 100
  (block 6). The follower, restored to its chain-X state, is then
  booted against the chain-Y proposer.

## Measured

| | Chain X (both nodes) | Chain Y (proposer) |
|---|---|---|
| Head | block 5, `c0003c1e07010402ffb50a8c63d2b1d8e588bdadb43ef204ba501fa204c27ce8` | block 6, `b7338e34121d98b5557c3fc31bd33d82a0b2edb5eb199795c9402f19da7e2dd5` |
| Head state hash | `b69fde3ede8f88b3d857e62d0b333fbed33d3707c08d0579759282c0324bfd7d` | `0398b79b780a6e830e3ebc7b62198dc7d264871e815683660453461883fe7134` |
| ALICE | 11,380 | 11,380 |
| BOB | 7,670 | 7,160 |
| CAROL | 500 | 1,000 |
| Miner | 50 | 60 |

Chain X parity before the split: blocks/accounts/rules/events all
equal. The divergent credits were plain transfers; the payout book
(held 400, the one arrival settlement) sits in the shared prefix.

## The heal, layer by layer

1. **Head adoption — YES.** Booted against the chain-Y proposer,
   the follower rebuilt (`[chain_state] Starting blockchain state
   reconstruction from block 0...` in its log) and its RPC head
   converged to block 6 `b7338e34…` in 3.0 s; the stored head
   block and its state hash `0398b79b…` equal the proposer's.
2. **Payout book parity — YES.** Rules and payout events are
   byte-equal on both nodes after the heal (the book lived in the
   shared prefix; no settlement exists on either divergent branch,
   so there is no double settlement and no lost settlement).
3. **Persisted account state — NO.** The follower's stored
   accounts still read chain X (BOB 7,670 · CAROL 500 · miner 50)
   against the proposer's chain Y (7,160 · 1,000 · 60), and its
   stored block list differs from the proposer's
   (`blocks_equal: false`) although the head row matches. The
   reconstruction rebuilt the in-memory state; the persisted
   account rows were not rewritten to match.
4. **Cold restart after the reorg — FAILS, fail-closed.** With
   both nodes stopped and rebooted on their final databases, the
   proposer becomes ready; the follower does not. Its log:
   `CRITICAL [tau.server] Tau process error: The authoritative
   evaluator could not be initialized: committed anchors disagree:
   committed tip c0003c1e07010402… is not the one the last commit
   record names (df0bbb936e36464ad…). Contradictory committed
   metadata is never repaired implicitly; to discard the journal
   and derive it again from the stored blocks, start once with
   TAU_REBUILD_JOURNAL=discard`. The offline state-hash recompute
   tells the same story: proposer — recomputed
   `0398b79b780a6e830e3ebc7b62198dc7d264871e815683660453461883fe7134`
   equals the head block's state hash; follower — the recompute
   cannot start (AuthorityMismatch, rc 1).

## Reading

What this proves: branch adoption over live payout state works at
the layer the criteria ask about first — the heavier chain wins,
the head and its state hash agree, and the payout book (the money
that settles by rule) is identical on both sides, with no
settlement duplicated or dropped. What it also proves, against
our own interest: on this build a node that has taken a reorg
carries a journal/account-store inconsistency afterwards and
**cannot restart** until an operator discards its journal
(`TAU_REBUILD_JOURNAL=discard`, the node's own instruction). A
reorg test that carried payout settlements *inside* the divergent
blocks, and a restart-recovery run with the journal discard, are
the two follow-ups this run names (the first is run separately as
B01-REORG-LIVEPAY in this package).

Against the field: jimb000o's reorg exists only in private code;
marox's public reorg (7464559424) carried no payments and one
validator key and did not test a restart of the reorged node.
This run is two nodes, two divergent money-carrying branches, a
measured heal — and the restart defect stated in the open.

Nothing was posted or pushed; lab loopback only.
