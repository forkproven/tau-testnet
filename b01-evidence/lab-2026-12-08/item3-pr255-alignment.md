# Item 3 — PR #255 alignment against our follower reorg defect (2026-12-08)

Lab only. Two live nodes, loopback TCP, own genesis, composition
tree (`b01-f2f3-run/tree`, branch `b01-revision-2026-12-02` @
73d37e88, tau-lang 6ea436e8), `venv314-twonode`. Driver
`item3_driver.py`, raw facts `item3-facts.jsonl`, node logs
`item3-proposer.log` / `item3-follower.log`. Nothing posted,
pushed, or emailed. All numbers below are from this run; the
hashes reproduce the 2026-12-07 livepay run exactly (same
genesis, same steps), which is itself a determinism check.

## What PR #255 actually does (from the diff, one fetch)

`item3-pr255.diff` (147,472 bytes, fetched once from the GitHub
API) + `item3-pr255-meta.json`: PR #255 by tklip, open, base
`eb29225258bf` (current main), head `0570964067`. Title: "Keep
the prior head after a failed reorg, and swap a good replay in
atomically". Files: `chain_state.py`, `consensus/engine.py`,
`db.py`, `tau_authority.py`, `tau_manager.py`, new
`tau_staging.py` (+180 lines), `pyproject.toml`, an audit
script, and 14 test files including `test_staged_reorg.py`,
`test_staged_reorg_kill.py`, `test_replay_state_isolation.py`.

Mechanism, in the PR's own terms:

1. **Isolated replay state.** A replay builds a `_ReplayState`
   snapshot (balances, sequences, rules, lifecycle manager,
   canonical head hash, engine hash) exposed through a
   `contextvars.ContextVar`, so rule accessors in the replay's
   execution context read/write the staged copy while other
   threads keep seeing the committed memory. Memory changes
   only via `_publish_replay_state(state)`, called after the
   replay succeeds.
2. **Staged store.** Replay writes go to `tau_staging.StagedStore`
   (in-memory journal rows, block-commit records, shrink-id
   allocations over a base-epoch snapshot). It refuses to write
   canonical or block rows during the replay.
3. **Atomic swap.** `StagedStore.swap()` publishes everything in
   ONE SQLite transaction: publish shrink rows, delete
   `tau_journal_v1` / `block_commits_v1`, insert the staged rows,
   write the canonical rows. Before the swap, disk still holds
   the prior head in full; after it, disk holds the new head in
   full. There is no intermediate persisted state.
4. **Failure semantics.** A replay that fails before the swap
   leaves prior head + prior memory untouched. A failure *after*
   the swap takes the evaluator out of service until a restart
   (the swap is durable; the in-memory side is rebuilt at boot).
   The PR's checks are kill tests: SIGKILL during replay, during
   the swap, and after it, then a restart (1167 tests pass under
   `TAU_FORCE_TEST=1` per the PR body — the PR author's figure,
   not re-run here).

## Our tree today (the gap, in code)

Our composition tree has **no `tau_staging.py`** and no
`_ReplayState`. Its `chain_state._rebuild_state_from_blockchain_internal`
replays **directly into the live globals**, and `reorg_to`
(chain_state.py:2955) calls it, then tries to commit; on failure
it replays the old path back (`_restore_prior_head`, :2862) to
repair memory. That repairs memory only: the 2026-12-07 defect —
and this run, below — is that the follower's *persisted* account
rows and journal anchors are never rewritten to the adopted
head, so the next cold boot's authority check
(`tau_authority.py`, `AuthorityMismatch`: "committed anchors
disagree … Contradictory committed metadata is never repaired
implicitly") refuses to start. #255's staged swap is aimed
exactly at this class: journal + commits + canonical rows move
in one transaction, so the anchors a cold boot checks can never
be left half on the losing branch by a replay.

## The four sub-tests, as run today

Shared prefix S1–S4 (offer/accept/install/credit 2,000): total
parity at head 4 `6250e8a43dfa…`, state hash `870255b67dc1…`
(ALICE 11,380 · BOB 7,980 · CAROL 200 · miner 40 · held 400).
Chain X (both nodes): draw `draw-x-100`, head 5 `0c51a4557db5…`,
held 300. Chain Y (proposer alone): draw `draw-y-150` (head 5′
`b7c87f5f80f0…`), credit BOB→CAROL 100, head 6 `e44c171ca43a…`,
state hash `a149229ea296…`, held 250, finals ALICE 11,530 ·
BOB 7,870 · CAROL 290 · miner 60.

### (i) Restart after a successful reorg — FAIL

- The heal itself works at RPC level: the follower booted
  against the chain-Y proposer and its served head reached
  block 6 `e44c171ca43a…` in the RC phase (`converged: true`).
- Its persisted state did **not** follow: DB parity after the
  heal is false on all four layers (blocks/accounts/rules/
  events). Follower DB still reads chain X: ALICE 11,480 ·
  BOB 7,980 · CAROL 190 · miner 50, held 300, settlement
  `draw-x-100` present, `draw-y-150` absent.
- Plain cold restart (RD): proposer ready, **follower not
  ready** — fail-closed, log verbatim: `committed anchors
  disagree: committed tip 0c51a4557db5… is not the one the last
  commit record names (f5d994cc5471…) … start once with
  TAU_REBUILD_JOURNAL=discard`.
- Restart **with** `TAU_REBUILD_JOURNAL=discard` (RE): the
  follower boots and stays bootable (a second plain restart,
  RF, also succeeds) — **but it does not converge**. After RE
  its RPC balances are still the chain-X figures (ALICE 11,480
  · BOB 7,980 · CAROL 190 · miner 50), DB parity is still false
  on all layers, and the offline recompute (below) shows its
  canonical head is still block 5 `0c51a4557db5…` — the losing
  branch. The discard restores bootability by re-deriving the
  journal from the *stored* blocks; the stored canonical path
  was never swapped to Y, so the recovered node is a live node
  on the losing branch. Bootable ≠ consistent.

### (ii) Restart after a failed reorg / failed replay — prior head retained (PASS, narrow sense)

- **SIGKILL mid-rebuild (RK):** follower restored to chain X,
  booted against the chain-Y proposer, SIGKILLed 4 s into the
  boot/rebuild. Its database afterwards is byte-identical in
  the measured layers: blocks unchanged, accounts unchanged,
  head still block 5 `0c51a4557db5…` (state hash `218e9ab377b7…`
  before and after). A subsequent normal boot (RK2) again
  reached the proposer's head at RPC level — and again left
  the persisted state on chain X (parity false).
- **Refused boot (RB):** booting the follower with an unknown
  `TAU_REBUILD_JOURNAL=bogus-value` → follower not ready;
  blocks, accounts and payout rules in its DB all unchanged.
- So the current build never *corrupts* the prior head on a
  failed/interrupted replay: it keeps the prior head and
  refuses, or it serves the new head from memory while the
  disk stays behind. What it never does is the #255 move:
  complete the swap so the retained-or-adopted head is the
  same object in memory, in the journal, and in the account
  rows.

### (iii) Replay from genesis — identical book + state hash: PASS on the canonical chain, and it exposes the follower split

Offline recompute (`item3-statehash.py`, full replay from the
stored blocks, node stopped):

- Proposer: rc 0, head 6 `e44c171ca43a…`, recomputed state hash
  `a149229ea2968a4ff0b0394415c2b0d75a0fcf9f8cc2dca9d0f18f646df09a1f`
  **equals the head block's header state hash**. Its payout
  book after replay: held 250, settlements `[clock:…:0,
  arrival:sale-credit-2000, draw-y-150, clock:…:1]`.
- Follower: rc 0, recomputed `218e9ab377b7…` equals **its own**
  stored head's header hash — but that head is block 5
  `0c51a4557db5…` (chain X), and its book is the chain-X book
  (held 300, `draw-x-100`). Replay is deterministic on both
  nodes; the follower is deterministically replaying the wrong
  (losing) branch, because its persisted canonical path was
  never swapped. This is the cleanest statement of the defect:
  not replay nondeterminism — a missing atomic publish of the
  adopted branch.

### (iv) Zero double settlement after reorg + restart — PASS on the canonical chain, with the follower caveat stated

On the proposer's (canonical) database after the heal and
after every restart phase: `draw-y-150` appears **exactly
once**, `draw-x-100` **zero** times, held **250** = 400 − 150,
finals to the unit (ALICE 11,530 · BOB 7,870 · CAROL 290 ·
miner 60). No settlement is duplicated and none is resurrected
on the chain that won. Caveat, measured not hypothetical: the
follower's stale book still contains `draw-x-100` and held 300;
no second payment was executed from it in this run, but a
reader trusting that follower's DB would see a settlement the
canonical chain rejects. #255's swap removes exactly this
stale-book window on the reorged node.

## Adoption verdict

**The #255 approach closes our defect in design, but it is not
adoptable as-is (not a drop-in patch) for our B01 tree.** Three
precise differences:

1. **Different base.** #255 is built on main `eb29225258bf`;
   our composition tree is a divergent branch (`73d37e88`) whose
   `chain_state.py` still has the pre-staging rebuild (live-
   globals replay + `_restore_prior_head` memory repair) and no
   `tau_staging` module at all. Adopting means porting the
   staged-replay + swap into the composition tree's `reorg_to`
   and rebuild paths — including its payout-rule state, which
   main's replay state snapshot must be checked against (our
   `_ReplayState` equivalent would need the payout book /
   clause-registry state the composition engine carries; the
   diff's snapshot list covers balances, sequences, rules text,
   lifecycle manager and hashes — whether it carries the
   composition tree's `payout_rules_v1` derivation unchanged is
   a port-time question, not answered by the diff alone).
2. **Different failure surface.** #255's guarantee is about the
   node's *own* replay/swap atomicity (kill-tested). Our defect
   appears one layer earlier: the follower *adopts* the heavier
   head over sync and rebuilds in memory, but the branch swap
   never reaches its persisted journal/account rows at all —
   there is no swap in our tree to make atomic. The port must
   therefore route the sync-driven reorg through the staged
   path, not only the local `reorg_to` call sites #255 touches
   (reorg, start rebuild, audit replay).
3. **Recovery semantics differ.** Our tree's only recovery is
   operator-driven (`TAU_REBUILD_JOURNAL=discard`), and this run
   shows it restores bootability on the *losing* branch — it
   does not re-converge the node. #255 has no equivalent trap:
   a good replay swaps in atomically or the prior head stands,
   and a post-swap failure is "out of service until restart",
   after which the boot replays the swapped (winning) branch.
   Adopting #255 removes the discard-recovery path's silent
   split-brain outcome measured in (i).

What would prove the port: re-run this exact driver against a
composition tree with the staged swap ported — the pass
condition is RD (plain cold restart after the heal) coming up
ready **with DB parity true on all four layers** and the
follower statehash recompute naming head 6 `e44c171ca43a…`.
Today every one of those checks fails, as recorded above.

## Files

- `item3-pr255.diff`, `item3-pr255-meta.json` — the PR as fetched (one API fetch for the diff, one for the metadata).
- `item3_driver.py`, `item3-facts.jsonl`, `item3-driver.out`, `item3-proposer.log`, `item3-follower.log`, `item3-statehash.py`, snapshots `item3-snap-*`, final DBs `item3-*-data-final/`.
