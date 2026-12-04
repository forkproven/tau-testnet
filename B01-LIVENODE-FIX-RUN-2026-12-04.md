# B01 Live-Node Fix Run — 2026-12-04

Scope: fix the two live-layer defects the live-node run
(B01-LIVENODE-RUN-2026-12-04.md) found, re-verify everything,
and complete the live-node trace. Lab work only; nothing was
posted to GitHub, no email was sent, no posted text was edited.

Environment: tree `b01-f2f3-run/tree/` (pinned tau-lang
6ea436e8, the §6A covenant amendment from the F5 run already in
it), python `~/workspace/audit-tau/venv314/bin/python` only,
production block-apply path, the live-node rig of the v1 record
(plain `server.py`, TCP command protocol, libfaketime frozen
clock, one database, a real node restart per step).

Facts: `b01-f2f3-run/livenode-fix-facts.jsonl`.
Drivers: `b01-f2f3-run/livenode_fix_driver.py`,
`b01-f2f3-run/livenode_probe_driver.py`.
Trees: `b01-f2f3-run/livenode-fix-tree/` (main run),
`b01-f2f3-run/livenode-probe-tree/` (probe epilogue).

## Fix A — payout rule persistence

Before: `payout_rules_v1` persisted only an 11-column
projection of each rule. The trigger/lock terms (`due`,
`on_arrival`, `end_period_index`, `max_fires`, `max_total`,
`locked`) and the book state (`held`, `held_drawn_total`,
`fires`, `total_spent`) were dropped on write, so
`PayoutBook.restore` recomputed a different rule id and the
node refused to boot with DatabaseError "corrupt payout rule
state: payout row id does not recompute" (consensus/
payouts.py, via chain_state.py); the state fields that were
read back at all came back silently zeroed.

Change (a schema extension, stated plainly):

- `db.py`: the `payout_rules_v1` CREATE carries the full
  column set, and an additive ALTER migration in the
  codebase's existing style adds the 10 missing columns to
  databases created by the old projection (`due`,
  `on_arrival`, `locked`, `end_period_index`, `max_fires`,
  `max_total`, `held`, `held_drawn_total`, `fires`,
  `total_spent`). `_write_payout_rows` writes the full
  snapshot payload (the snapshot rows already carried every
  field; the loss was only in db.py's projection), and
  `load_payout_state` returns all fields in the shapes
  `PayoutBook.restore` expects. `period_index`,
  `spent_in_period` and `settlements_json` were already
  persisted and are unchanged.
- `consensus/facade.py` (`get_payout_rule`) and
  `commands/getpayouts.py`: extended additively so the node's
  own queries surface the new fields (this is how the live
  readbacks below were taken).
- New harness `tests/test_b01_livenode_fix_persistence.py`
  (4 tests, called out here as a harness change): a triggered
  rule with live state round-trips through the DB (held 300,
  held_drawn_total 100 after a clock settle and a held draw
  settle), a locked rule round-trips, restore through the
  chain_state boot path works, and an old 11-column database
  migrates. Together with the 5 pre-existing persistence
  tests: 9/9 passed.

Live proof: every restart in the re-run below booted READY
and read the installed rule back byte-identically through
`getpayouts` — including the locked rule of the probe
epilogue (P3R). Rule ids are stable across restarts; the
composition rule's live id is
d5ad0df9b8084bdfa694a5a616922f0ab4b5877c733d070174027e9afc3b5d6d,
identical to the v1 live run (ids commit to terms, not to
clause text).

## Fix B — clause comparisons

Before: the shipped composition clause
(`COMPOSITION_CLAUSE_V2`, tests/test_stage_b_composition.py)
carried 33 comparisons; the node's admission screen
(`MAX_CLAUSE_COMPARISONS = 32`, consensus/rule_offers.py:46,
enforced by consensus/admission.py) refused it at sendtx.
The v1 live run had to serve the clause with one disjunct
dropped. The harness lifecycle path never runs the screen,
so the family never saw this.

Change (test file only; no production code): the draw-refuse
case (trigger 2) and the clock-skip case (trigger 3) shared
the identical consequent (o20 = 0, o37 = 0), so the two
implications were merged into one whose guard is the
disjunction of the two guards: (A -> C) && (B -> C) is
(A || B) -> C, logically exact for every input. A
documenting comment above the clause in the test file
records the merge (harness change, called out here).

Result: 33 -> 31 comparisons; the screen returns null for
the fixed text (measured in the live run's setup fact:
served_clause_comparisons 31, served_clause_screen null).
Equivalence proof: the merge is a logical identity, and the
§7 composition trace plus the F3 cases inside the regression
family assert the exact amounts of the F2/F3 record against
this text — all stayed green (below). Live, the FULL fixed
clause was admitted at sendtx in step S1, where v1 needed
the trimmed clause. No semantic difference exists to state.

## Regression

Baseline before the edits, identical 19-file evidence family
(the F2 harness, the 16 supporting files of the F2/F3 record,
the F4 harness, test_apply_signatures.py): **249 passed,
0 failed, 412.65 s**.

After the fixes, same family plus the F5 covenant file and
the new persistence file: **262 passed, 0 failed, 403.36 s**
= family 249 (identical) + covenant 9 + persistence 4.
The §7 composition numbers and the F3 cases match the F2/F3
record exactly, including both clause variants' balance and
settlement assertions, the clock-refund trace and the
verdict readbacks.

Harness changes in this run, all called out: (1) the clause
merge and its comment in tests/test_stage_b_composition.py;
(2) the new tests/test_b01_livenode_fix_persistence.py;
(3) the two live drivers (new files, not tests).

## Live re-run

Rig as the v1 record intended: a copy of the FIXED tree, a
fresh genesis (network binding pinned from the database's
genesis hash
f5d994cc54717145830da75b3d8d296dbfc442889b84aad91f4f268e62c134af
— payout txs are network-bound, as v1 found), one database,
a real restart at every step, balances
and rules read back through the node's own queries
(getbalance / getpayouts / getruleoffers), rows also read
directly from `payout_rules_v1`. 17 steps: S1–S9, restart
probes S3b/S4b/S9b, locked epilogue L1–L5.

Parity against the F2/F3 record:

| Step | Harness | Live (fixed tree) | Verdict |
|---|---|---|---|
| S1 offer | clause registered through the offer lifecycle | full 31-comparison clause ADMITTED at sendtx, block 1 mined, BOB 9990, miner 10 | MATCH (stronger than v1: no trimmed clause) |
| S2 accept | clause accepted | accepted, block 2 | MATCH |
| S3 install | rule installed; the period-0 clock skip settles at the install block (settlement clock:<id>:0) | rule installed, id identical, ALICE 9980, miner 30, DB row carries every term; settlements [] and period_index -1 — the install-block skip did NOT settle | PARTIAL: install/state/balances match, settlement differs (§5) |
| S3b restart after install | — (v1 crashed here) | boot READY, rule read back byte-identical | FIX A PROVEN |
| S4 credit 2000 | ALICE +1400 free, CAROL +200, held 400, settlement arrival:sale-credit-2000 | credit landed whole: ALICE 11980, BOB 7980, CAROL 0, held 0, settlements [] — the arrival did not fire | DIFFERS (§5) |
| S4b restart | — | boot READY, state as S4 left it | pass |
| S5–S7 draws (CAROL, source held) | gate/pacing refusals, then two settling draws | all refused at ADMISSION, INSUFFICIENT_FUNDS (sender balance 0) — CAROL held 0 because S4 never paid her 200; the clause refusals were never reached | NOT REACHED live (knock-on of S4); harness behaviour unchanged and green in regression |
| S8 draw 3, S9 refund draw | third draw; clock refund of the held remainder | same admission refusal; the clock settlements also absent (settlements [] at every readback) | NOT REACHED / DIFFERS by the same root cause |
| S9b restart final | — | boot READY | pass |
| L1–L5 locked epilogue | — | L1 offer mined; L2 accept and L3 locked install refused INSUFFICIENT_FUNDS (CAROL 0, same knock-on); L4 credit landed (CAROL 1000); L5 restart READY but no locked rule existed yet | completed by the probe below |

Probe epilogue (on a copy of the main run's final database;
steps P1R–P4R in the facts):

- P1R: CAROL accepts BOB's still-open offer — block 7 mined,
  CAROL 1000 -> 990, miner 70.
- P2R: CAROL installs the locked arrival rule (caps 10000,
  end_period_index 5) — block 8 mined, CAROL 980, miner 80.
  Rule id
  017391957207a1187a47e84f5c080e950201ba4a3540d2e82a978c2d9947c8c7,
  locked = true, on_arrival = true,
  persisted with locked = 1, end_period_index = 5.
- P3R: restart — boot READY; the locked rule reads back
  through getpayouts with the identical rule id and its full
  terms (locked, end condition) intact. **Fix A proven live
  for a locked rule.**
- P4R: execution probe — CAROL submits payout_execute
  against ALICE's composition rule (gross 100, gate passed,
  pacing 0 + 100 <= 150 satisfied). The tx was queued at
  admission but NOT included in block 9 (empty block: no
  fee, no settlement, no balance change) — the
  submitted-execution form of the §5 gap, measured.

Probe attempt 1 (facts P1–P4) is void and is labelled as
such in the facts (probe-void-note): the vendored libfaketime
under /tmp/ft-env was wiped by a VM replacement between the
main run and the probe, so those boots ran on the real clock
and every block was refused for timestamp monotonicity. The
re-run used the system libfaketimeMT (0.9.10) and a fresh
copy of the final database.

Parity summary: S1, S2 full MATCH; S3 partial; S4 DIFFERS;
S5–S9 not reached live. Every divergence traces to the
single root cause in §5 — not to either fix. Restart probes
3/3 READY, locked restart 1/1 READY.

## §5 — New live-layer finding (third defect; reported, not fixed)

Registered payout clauses never enter the node's Tau spec,
so on a live node no payout evaluation can settle anything.

Measured evidence:

- The persisted full Tau spec in the node's database is
  627 chars / 4 units and contains no clause unit (no i30,
  no o37); `application_rules` is identical. The registry
  does hold the clause — getruleoffers reads back ALICE's
  accepted clause (target_stream 24) — and installs,
  restarts and queries all work.
- Every payout evaluation path steps the bare session spec:
  the trigger stepper (consensus/engine.py,
  `_step_triggered_payout`) and the submitted-execution path
  both call `_session.evaluate(values, multi=True,
  apply_rules_update=False)`. With no clause unit in the
  spec the evaluation produces no legs and fails closed:
  arrival credits land whole, clock sweeps settle nothing,
  submitted executions are dropped from the block.
- The harness suites work because they seed the canonical
  clause unit into the interpreter manually
  (communicate_with_tau with apply_rules_update=True) — the
  suites' documented stand-in for the production seeding
  step. No production code path performs that seeding for
  payout clauses. (Contrast: o5 policy clauses work live
  because sender-policy evaluation builds a per-evaluation
  spec from the clause; the payout path does not.)

Consequence: as shipped, a production node can register
clauses and install rules, but no settlement — arrival,
clock, or submitted — can ever occur. Composing registered
clause units into the evaluation spec is a consensus-visible
design change; it was outside this run's two named fixes and
is left to the coordinator. Fixes A and B are both proven
independently of it (A by the restart readbacks, B by the
admission and the harness amounts).

## Still unproven

- Any live payout settlement (arrival split, clock skip /
  refund, held draws, submitted execution) — blocked by §5,
  not by the two fixes.
- A locked rule carrying non-trivial state (held,
  settlements) through a live restart: proven at the DB
  layer (persistence tests, incl. a locked rule and a
  triggered rule with state) and terms-level live (P3R), but
  not both at once, because §5 prevents live state from
  accruing.
- Same-block payout sequences on a live node; a node serving
  peers (networking is broken in this VM — the NetworkService
  multihash failure is in every boot log; the rig is
  single-node by design).
- The F5 covenant's live-node consent-transaction form
  (unchanged from the F5 record's list).

Nothing was posted to GitHub and no email was sent; the
coordinator publishes.
