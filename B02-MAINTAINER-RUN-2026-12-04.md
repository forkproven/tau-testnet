# B02 — the maintainer's seven "before a decision" cases, run (4 Dec 2026)

Answers andrei-idni's review of 4 Dec 2026 (issue #42, comment 7408812323)
for the forkproven design (revision 7369218916 + Stage A addendum
7374411725). The seven points were put to jimb000o's text (#144 at
348be2f, against main 95ad719); this run answers them as they apply to
the forkproven design and its shipped view.

## The run

- Harness: `scripts/e2e_b02_maintainer.py` in the tree below; raw record:
  `b02-maintainer-e2e6/maintainer-facts.json` + `b02-maintainer-e2e6.log`.
- Tree: tau-testnet at a32a3ad (the tree that carries the shipped
  `getactiverules`, PR #151 line), tau-lang at 6ea436e8, Python 3.14
  (venv314). Live production servers started by the repo's own e2e
  harness; two funded wallets (alice, bob) signing through `sendtx`.
- Scenario: alice sends A (`o26={7} && o27={9}`), alice sends B
  (`o26={3}`), alice re-sends A verbatim, bob sends A verbatim; a
  governance update (restating genesis o6/o7 pointwise) is proposed,
  voted and activated at height 16; node A restarts; bob sends a fresh
  rule (o28={11} && o29={13}); a fresh node C replays from block 0; a
  stored snapshot on C is corrupted and re-asked; a bv[32] re-naming of
  o26 is submitted.
- **Result: 28 of 28 checks passed (63 s).** Repo suites after the
  fixes: tests/test_active_rules_view.py 24 passed;
  test_active_rules_journal_xcheck.py + test_active_rules_resend.py +
  test_chain_state_snapshot_fallback.py 10 passed.

## Answers, point by point

1. **Pre-activation units; A, B, A; one text, two accounts.**
   A at h1 (tx 9e5f69b1…, rev 7), B at h2 (tx 147bb3f5…, rev 8),
   A re-sent at h3 (tx 3b6f411e…, rev 9): the head text returns to A's
   sha256 (9f018370…) — A is in force again (o26=7, o27=9). Bob's
   verbatim send of A (tx 47e9024f…, h4, rev 10) is recorded as its own
   outcome row (4 distinct rows for the four sends) and does not move
   ownership: the A unit's owner resolves to alice, the first advancing
   sender, by the unit → transaction → block-sender join. The
   governance activation at h16 added 13 journal entries including a
   `reset`; after it, the view at every pre-activation height is
   unchanged, the head still answers A, B, A's state (B did not come
   back), and the owner join still resolves to alice. No height is
   dark: every height 1..tip answers available after the activation.
2. **Stored units vs journal.** Agreed, and the run shows it: the
   stored units hold A once; the journal holds the four sends as four
   entries and four outcome rows. The ledger is derived over the
   journal-pinned snapshot sequence, never from the stored-units list.
3. **holds for every unit not in force.** At h2, A's unit reads
   `partially_displaced`: its displaced conjunct `o26 = {7}` names
   displaced_at_revision 8, displaced_by_tx 147bb3f5… (B's
   transaction), displaced_by `o26 = {3}`; its surviving conjuncts are
   named (o27 = {9} among them). B's unit in turn reads `displaced`
   after the re-send, displaced at rev 9 by tx 3b6f411e…, displaced_by
   `o26 = {7}`. Every unit the view serves carries this accounting;
   a head question at this chain length answers in 13–24 ms
   (measured, point 7).
4. **Replay fails closed.** A fresh process replaying from block 0
   answers the same view at every height, byte for byte (19 heights),
   and its outcome rows equal node A's on every chain-determined field
   (the interpreter-local request_id/diagnostics excluded, as disclosed
   in the Stage A addendum). The journal prefix is link-verified before
   replay. Fail-closed, measured: a snapshot row on the replay node was
   overwritten with a corrupted text (`o26 = {99}` at rev 8); the view
   never served it — it answered the journal reconstruction, sha256
   8b4958ce…, the true hash. A capture the journal contradicts is never
   served; a step the journal cannot produce answers not-available.
5. **The second worker / stream width.** The view never reads a live
   worker: it serves stored snapshots cross-checked against the
   journal, so what a unit gives cannot depend on what a worker read
   before. A worker is replaced at every process start; measured, a
   restart and a fresh replay process answer byte-identically. Width,
   measured: after o26 was committed at bv[64], a rule naming o26 at
   bv[32] was refused at admission — `TX_REJECTED / REJECTED_RULE`,
   "Incompatible type information in o26, expected :bv[64], found
   :bv[32]" — so the unit reads nothing at the refused width; the
   width committed by the first accepted revision stands.
6. **Evidence.** Everything above ran on the pinned engine through
   admission (signed sendtx, mempool, block apply, commit) — no part
   of the counts rests on private code or a mock engine. The harness
   and the full recorded facts (every check, every view anchor, every
   outcome row) are the run record named at the top.
7. **Order of commits; read cost.** In this tree a block's commit
   record pins its journal head first; the rule outcomes and the spec
   snapshots are recorded from the block's snapshot metadata at the
   same commit seam (chain_state._record_rule_view_data); the view
   then serves stored rows, cross-checked at serve time against the
   journal segment the commit record pins. Measured read cost on the
   run's chain: a head view answers in 0.013–0.024 s (journal: 18
   entries); a full sweep of all 19 heights at tip 18 took 0.698 s.
   The read does not consult the live evaluator.

## Corrections the run forced (in the shipped view's tree)

The maintainer's cases exposed three defects in the shipped code; all
three are fixed in the tree this run used, and the run above is the
regression record:

- The stored-units accumulation kept each exact text at its first-sent
  position, so a re-initialization composed A, B, A as A, B — the
  displaced unit silently returned. The accumulation (and the journal
  replay in consensus/spec_verify.py, which mirrors it) now keeps each
  exact text once, ordered by last application.
- The journal cross-check crashed on a block that changes no composed
  text (a verbatim re-send of the unit already in last position), so
  that revision answered not-available. The step mapping for such
  blocks is fixed; bob's re-send height now answers, verified above.
- A spec_revision number repeats across a governance activation (the
  re-initialized evaluator's counter restarts — bob's post-activation
  rule landed on revision 9 again). The snapshot store was keyed by
  the bare number, so the post-activation row replaced the
  pre-activation one and the head view never advanced past the
  activation. Snapshots are now keyed by (height, spec_revision)
  (with an in-place migration for existing stores), resolution is in
  canonical (height, revision) order, and the ledger's units and
  transaction attribution are keyed by the same position — bob's
  post-activation unit is attributed to bob's transaction
  (0c51f547…, h18), not to the earlier step that held its number.

Harness corrections, for the record: the governance update in the run
restates the genesis validity/eligibility pointwise instead of the
demo's o6 = {0} kill switch (which halts the chain at activation by
design), and the corruption step writes through a writable connection
(the harness's read handle is read-only).
