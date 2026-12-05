# B01 Composition Run — 2026-12-04 (prototype implemented)
# Composition run executed 2026-12-05 (approval given by the user
# 2026-12-05 09:10 WIB, after the plain-words ask of 2026-12-04).

Status: the §5 spec-composition prototype is **implemented in
`b01-f2f3-run/tree/`** (the fixed tree, lineage of `livenode-fix-tree/`)
and `consensus/engine.py` compiles (`py_compile` OK). **The live
trace, parity cases and regression were RUN on 2026-12-05** under
the user's explicit approval to execute code from this tree (given
2026-12-05 09:10 WIB, in reply to the plain-words ask this record's
§6 carried). Result, in one line: **the §5 defect is closed by the prototype
on the live node — every live settlement the fix run could not
produce now occurs, with the harness record's exact amounts, and
parity cases (a)–(d) pass — but the regression is 260 passed /
2 failed (§4): the prototype's verdict scoping breaks two
fire-verdict checks for owners with no registered clause. The
one-line correction is identified in §4 and was NOT applied in
this run; the §8 evidence-index comment is therefore not posted
(its all-green precondition is not met).**

**Correction applied and gates re-run, 2026-12-05 (second
session): the §4 correction is landed in the tree (in the
refined form §4 now records — the literal one-liner was applied
first and measured insufficient, for the reason §4 states), and
every gate is green: fire-verdict file 5 passed; the identical
21-file regression **262 passed / 0 failed** (480.43 s); the
live trace re-run reproduces the §2 table exactly (S4: ALICE
+1,400 / CAROL +200 / held 400; final balances ALICE 11,980 ·
BOB 6,960 · CAROL 960 · miner 100); parity cases (a)–(d) pass
again on the corrected tree (case (c) forward and case (d)
derived-equal modulo the rule_offers_v1 row-order read artefact,
verified sorted-equal, as in the first run). The §8 publication
and evidence-index comment proceed on this all-green state.** Facts: `b01-f2f3-run/livenode-comp-facts.jsonl`
(trace), `b01-f2f3-run/livenode-comp-parity-facts.jsonl` (parity).
Drivers: `b01-f2f3-run/livenode_comp_driver.py`,
`b01-f2f3-run/livenode_comp_parity.py`. Rig note: both the vendored
and the system libfaketime were wiped by VM replacements before
this run; the frozen clock was provided by a minimal local shim
(`~/workspace/audit-tau/ft-shim/faketime.c`, source kept with
this run's artefacts) whose frozen semantics are the rig's own —
the S1 block timestamp lands exactly on the step time, as in the
v1 and fix runs.

## 1. The prototype

One production file changed: `consensus/engine.py`. No test files
changed. Three mechanisms:

### 1a. Registration-time seeding (the §5 step)

- In `TauConsensusEngine.apply`'s offer-decision arm, after
  `offers.submit_decision(decision)` returns the payout stream
  (`PAYOUT_STREAM_INDEX`, 24), the transaction records
  `pending_clause_seed = canonicalize_clause_v1(decision.rule_text)`
  (a new per-transaction local, initialised with the other `pending_*`
  locals).
- In the common per-transaction section, immediately **after the W7
  capture** (`_rule_prior_rules_state` / `_rule_prior_tau_bytes` /
  `_rule_touched_canonical`) and before the rule-execution step, a new
  "Spec composition" block steps the canonical unit into the resident
  spec through the block's own evaluator session:
  `_session.apply_rule(pending_clause_seed, target=0)`, with the same
  receipt check (`last_receipt().accepted`), the same failure verdicts
  (`rule_rejected` / `rule_not_applied` / `rule_type_conflict`), and
  the same exception handling (`tau_shrink.ShrinkTypeConflict`,
  `TauSpecRejected`, `TauSpecIntegrationError`, generic) as the
  application-rule path directly below it.
  - Speculative (proposal/worker) sessions: the unit is staged into
    the canonical application-rules accumulation exactly as the rules
    handler appends it (`chain_state._preprocess_tau_spec_text`),
    `current_tau_bytes` is updated and `_rule_touched_canonical` set —
    so the existing W7 rollback and branch-reject machinery discard
    the seed with the transaction's other effects, and an accepted
    seed enters the proposal journal / canonical state with the block.
  - In-process sessions: `_application_rule_landed` verifies the unit
    reached the resident spec; the rules handler
    (`chain_state.save_effective_tau_spec`) persists it into the
    application-rules accumulation, which is what every restart's
    restore plan replays — so the clause is resident again after a
    restart, and re-seeding on replay/rebuild is the same
    deterministic step the application-rule path already takes.
- Why this is the seeding point: `submit_decision` is the single
  point where a clause becomes *registered* (both registration routes
  converge on it), and registration is the moment the design says the
  clause takes effect. Seeding inside the same transaction's apply —
  through the block's own session, under the block's staging — makes
  the clause steppable from that block onward, on every node that
  applies the block, without any out-of-band state.

### 1b. The deferred route (`_write_rule_change`, ACCEPT_OFFER)

- `_release_rule_changes` / `_write_rule_change` now take the block's
  session (threaded from `_apply_block`, the same expression already
  used for `request_budget`).
- For an ACCEPT_OFFER release whose text targets the payout stream
  (target derived in the checks phase via `normalize_offer_rule_text`),
  a new module-level helper `_seed_payout_clause_unit(session, unit)`
  composes the canonical unit into the resident spec **before**
  `offers.submit_decision` runs; a seed failure returns a problem
  string, the request is marked failed, and the registry is left
  untouched — honouring that function's "every check runs before the
  first write" contract.

### 1c. Verdict scoping (the co-residency rule)

Measured on the pinned engine before this run (harness experiments):
the interpreter emits a value for **every** output stream mentioned
by any resident unit; a stream the stepped clause does not constrain
arrives solver-chosen (0 in every measurement). Legs are safe —
`legs_from_outputs` reads only the first `o20`-count leg pairs — but
**o37 is a cross-clause pollution channel**: once any verdict-writing
clause is resident, every other owner's evaluation receives an o37,
and 0 reads as an explicit skip that consumes the settlement.
Guarding the unit text with the owner literal (i12) does not fix it:
guarding scopes constraints, not emission.

The prototype therefore scopes the verdict read, at both evaluation
sites, to clauses that write the verdict stream:

- `_step_triggered_payout` (arrival + clock): `fire_verdict(outputs)`
  is consulted only when
  `FIRE_VERDICT_STREAM in clause_output_streams(offers.clause_for(owner, PAYOUT_STREAM_INDEX))`;
  otherwise the verdict is `None` (fire), which is exactly the
  pre-composition behaviour for clauses that never wrote o37.
- The `TX_TYPE_PAYOUT_EXECUTE` arm: the same scoping for its
  skip/held-refund verdict checks.

Imports added in `consensus/engine.py`: `FIRE_VERDICT_STREAM` (from
`.payouts`); `canonicalize_clause_v1`, `normalize_offer_rule_text`
(from `.rule_offers`). `clause_output_streams` was already imported.

## 2. Live trace (S1–S9 + restart probes) — RUN 2026-12-05, full parity

Rig as the fix run's: a fresh copy of the composition tree
(`livenode-comp-tree/`), fresh genesis (genesis hash
f5d994cc54717145830da75b3d8d296dbfc442889b84aad91f4f268e62c134af,
identical to the fix run's), one database, a real node restart at
every step, the FULL 31-comparison clause, balances and rules read
back through the node's own queries and from `payout_rules_v1`.
17 steps, every boot READY. The rule id is again
d5ad0df9b8084bdfa694a5a616922f0ab4b5877c733d070174027e9afc3b5d6d
(ids commit to terms, not to clause text).

The §5 mechanism, measured at the storage layer: after S2 (the
accept), `application_rules` grows 627 → 2,047 chars (5 → 6 lines)
and contains the clause unit (o37 and i30 present); after L2
(CAROL's accept) it grows again to 2,213 chars (7 lines). The
persisted `full_tau_spec` snapshot string stays 627 chars — the
composition travels through the application-rules accumulation,
which every restart's restore plan replays into the resident
spec, exactly as §1a designs. Every settlement below therefore
also proves the seed survives restart: each step after S2 is a
fresh boot.

| Step | Parity |
|---|---|
| S1 | MATCH — full 31-comparison clause admitted at sendtx, block 1; BOB 9990, miner 10 |
| S2 | MATCH — accepted, block 2; clause seeded into `application_rules` (627 → 2,047 chars, o37/i30 present) |
| S3 | MATCH (fix run: PARTIAL) — install applied; the period-0 clock skip SETTLES at the install block: settlement `clock:d5ad0df9…:0`, period_index 0 (fix run: settlements [], period_index −1) |
| S3b | MATCH — restart READY, rule read back with the clock settlement intact |
| S4 | **MATCH — the §5 target**: credit 2,000 splits live — ALICE 9,980 → 11,380 (+1,400 free), CAROL +200, held 400, settlement `arrival:sale-credit-2000`, BOB 7,980 (fix run: credit landed whole, held 0, no settlement) |
| S4b | MATCH — restart READY; held 400 and both settlements read back intact |
| S5 | MATCH — draw 100 before the 3 Dec gate refused (no settlement, no balance movement); block-end sweep consumes the period-1 skip (`clock:d5ad0df9…:1`, period_index 1) |
| S6 | MATCH — draw 100 after the gate settles: ALICE +100 (11,480), held 400 → 300, settlement `draw-1` |
| S7 | MATCH — second draw of 100 refused by the pacing cap (150): no settlement, no movement |
| S8 | MATCH — draw 150 in the new period settles (`draw-3`); block-end sweep refunds the 150 remainder (`clock:d5ad0df9…:2`): ALICE +300 on the step (11,780), held 0 |
| S9 | MATCH — executor refund draw with held empty refused; period-3 skip consumed via the `‖ i31 = 0` disjunct (`clock:d5ad0df9…:3`, period_index 3; drawn total 400 ≥ 250, held 0) |
| S9b | MATCH — restart READY, final composition state intact |
| L1–L5 | MATCH — the locked epilogue completes live for the first time: L1 offer (BOB 7,970), L2 CAROL accepts (her route clause seeded too: `application_rules` 2,047 → 2,213 chars), L3 locked arrival rule installed (locked = 1, end_period_index 5), L4 BOB credits CAROL 1,000 and the locked route FIRES — ALICE +200 (11,980), CAROL +800 (960), settlement `arrival:locked-credit-1000` — with ALICE's o37-writing clause co-resident: §1c verdict scoping proven live (without it, CAROL's arrival reads ALICE's o37 and settles nothing). L5 restart: the locked rule and its live settlement read back identical |

Final balances: ALICE 11,980 · BOB 6,960 · CAROL 960 · miner 100
(14 blocks: genesis + 13; every live balance differs from the
harness reading by exactly the 10/tx base fee, no more).

## 3. Parity cases — RUN 2026-12-05, all pass

Method as planned: (a) is the trace itself (a fresh boot at every
step; S4b is the mid-trace restart with the rule holding state —
held 400, two settlements — read back intact; L5 is the locked
rule's restart). (b)–(d) ran in-process against copies of the
trace's final database, initialized exactly as `server.py`
initializes (`db.init_db` → `initialize_persistent_state(authority)`
→ the authority owner from the committed journal), driving the
production `chain_state` machinery. Facts:
`b01-f2f3-run/livenode-comp-parity-facts.jsonl`.

| Case | Result |
|---|---|
| (a) Restart mid-trace, rule holding state | PASS — S4b: boot READY, held 400 + settlements `clock:…:0`, `arrival:sale-credit-2000` read back intact; likewise S3b, S9b, and L5 (locked rule with a live settlement) |
| (b) Replay must not double-settle (pays-once) | PASS — `rebuild_state_from_blockchain(0)`: ok, replayed to block 13; derived state after the rebuild byte-equal to the live final state; all 9 settlement ids unique (no settlement repeats) |
| (c) Reorg/RESET to pre-install height, re-apply | PASS — `reorg_to(block 1)`: True; rules 0, clauses 0, balances back to post-S1 (ALICE 10,000 / BOB 9,990 / CAROL 0 / miner 10; the block-1 offer row remains, as it should). `reorg_to(final head)`: True; derived state byte-equal to the first pass |
| (d) Second follower node | PASS (rebuild-path form) — an independent second database: `reorg_to(genesis)` reset its derived state through the production path (genesis balances, no rules/clauses), then `reorg_to(final head)` re-applied all 13 blocks through the commit protocol; derived state equal to the first node's (the offers table compared order-insensitively: the same two rows in swapped insertion order — a read artefact, recorded in the facts). Labelled as exactly this, not a networked peer sync (networking is unavailable in this VM) |

## 4. Regression — RUN 2026-12-05: **260 passed / 2 failed** (458.02 s)

The identical 21-file family (19-file evidence family 249 +
covenant 9 + persistence 4) on the composition tree, with
`~/workspace/audit-tau/venv314/bin/python`. **The 262 / 0 target is
NOT met.** Both failures are in
`tests/test_payout_fire_verdict.py`, both are caused by the
prototype's §1c verdict scoping, and both are proven
prototype-caused: the same file is **5 passed** on the fix tree
(pre-prototype) in 1.23 s, **3 passed / 2 failed** here.

The two failures:

1. `test_clock_skip_consumes_the_due_point_without_firing` —
   expected the period-1 clock skip to consume the due point
   (settlements `[clock:<id>:1]`); measured settlements `[]`.
2. `test_submitted_execution_with_verdict_0_is_refused` — a
   submitted execution whose evaluation returns verdict 0 must be
   refused; measured: the transaction was accepted.

Root cause (read from the prototype code, both evaluation sites —
`_step_triggered_payout` at engine.py:1779 and the
`TX_TYPE_PAYOUT_EXECUTE` arm at engine.py:3128): the verdict is
consulted only when
`FIRE_VERDICT_STREAM in clause_output_streams(clause_for(owner, 24))`.
When the owner has **no registered clause**, `clause_for` returns
empty, the stream set is empty, and the verdict is forced to None
(fire) — the evaluated o37 is discarded. The two failing tests
drive the evaluator through the harness's scripted stand-in with
no registry entry, which is exactly that case; the pre-prototype
code honoured the evaluated verdict there. The scoping is only
needed when a clause **is** registered and does not write o37
(the co-residency pollution §1c exists to stop — proven live at
L4, where ALICE's clause is registered and CAROL's is, and the
registered-but-non-writing case is the composition trace's own
shape). The one-line correction, **identified but NOT applied in
this run**: consult the verdict when the clause is absent OR
writes o37 — `if not _own_clause or FIRE_VERDICT_STREAM in
clause_output_streams(_own_clause)` — at both sites, then re-run
this file, the full regression, and the live trace.

Consequence for the strategy's §8 sequence: the consolidated
evidence-index comment on issue #34 is **not posted** — its
precondition (trace + parity + regression all green) is not met,
and D-30's "regression after the composition run" number is
260 / 2, not 262 / 0, until the correction lands and the family
is re-run.

### Correction landed (2026-12-05, second session)

The correction above was applied **as written first** — and it
did **not** flip the two tests (still 3 passed / 2 failed). The
record's root-cause sentence was imprecise about the harness:
measured directly, `install_rule` in the test harness **does**
register a clause for the owner —
`accepted_clauses[(owner, 24)] = "always (o20[t] = 1)."` — a
placeholder whose output streams are {20}; it does not write
o37, so under the prototype's scoping (and under the one-liner,
which only adds the absent-clause case) the evaluated verdict
is still discarded. The engine-side fact the one-liner missed:
at the `_step_triggered_payout` site the owner's clause is
always registered (the stepper returns None when `clause_for`
is empty), so "absent" is not the case that bites; the case
that bites is **registered but non-writing, with no foreign
writer resident** — there the evaluated o37 can only be the
owner's own (no co-resident clause exists to pollute it), and
the pre-prototype code honoured it.

The correction as landed therefore scopes the verdict out in
exactly the one case §1c exists for — a foreign registered
clause writes o37 and the owner's does not — and honours the
evaluated verdict in every other case. One module-level helper
in `consensus/engine.py`, used at both evaluation sites:

```python
def _verdict_is_own(registry, owner, own_clause) -> bool:
    if FIRE_VERDICT_STREAM in clause_output_streams(own_clause or ""):
        return True
    try:
        owner_key = normalize_acceptor_pubkey(owner)
    except Exception:
        return True
    clauses = getattr(registry, "accepted_clauses", None) or {}
    for (acceptor, stream), text in clauses.items():
        if stream != PAYOUT_STREAM_INDEX or acceptor == owner_key:
            continue
        if FIRE_VERDICT_STREAM in clause_output_streams(text or ""):
            return False
    return True
```

Both sites now read `fire_verdict(outputs) if _verdict_is_own(...)
else None`. This preserves the live L4 measurement (CAROL's
arrival, ALICE's o37-writing clause co-resident: the foreign
writer exists, CAROL's verdict stays scoped out, the locked
route fires) while restoring the harness contract (no foreign
writer: the owner's evaluated verdict is honoured).

Re-run results on the corrected tree, 2026-12-05:

- `tests/test_payout_fire_verdict.py`: **5 passed** (1.04 s).
- Full regression, the identical 21-file family: **262 passed /
  0 failed** (480.43 s; log `b01-f2f3-run/regression-comp.log`).
- Live trace re-run (`livenode_comp_driver.py`, fresh copy of
  the corrected tree, same genesis f5d994cc…): every step
  matches the §2 table, including S4 (ALICE 9,980 → 11,380,
  CAROL +200, held 400, `arrival:sale-credit-2000`) and L4
  (locked route fires with the o37-writing clause co-resident);
  final balances identical: ALICE 11,980 · BOB 6,960 · CAROL
  960 · miner 100. Facts: `livenode-comp-facts.jsonl` (the
  first run's facts are preserved as
  `livenode-comp-facts.PRE-correction-20261205-023952.jsonl`).
- Parity re-run (`livenode_comp_parity.py`, copies of the
  re-run's final tree; rig: `TAU_DB_PATH=<copy>/data/node.db`
  and the frozen clock at the final step time, 2026-12-16
  12:10:00, via the ft-shim — both required: without the first
  the init provisions a genesis on the wrong DB file, without
  the second the forward reorg refuses block 8's timestamp):
  (a) is the trace's own restart steps, unchanged; (b) replay
  rebuild_ok, derived byte-equal, 9 settlement ids unique —
  identical record to the first run; (c) reorg back to block 1
  identical; forward reorg returns True and the derived state
  equals the final state component-wise (accounts,
  payout_rules_v1, rule_clauses_v1, payout_events, chain_state
  exactly; rule_offers_v1 equal when sorted by offer_id — the
  same row-order read artefact the first run recorded for
  case (d), recheck fact appended); (d) reset-to-genesis
  identical; reapply record identical to the first run.
  Facts: `livenode-comp-parity-facts.jsonl` (first run's
  preserved under the same PRE-correction name; two aborted
  rig-misconfiguration attempts are kept, labelled, in
  `livenode-comp-parity-facts.BOGUS-wal-race.jsonl` and
  `livenode-comp-parity-facts.RIG-nofaketime.jsonl` — neither
  is evidence).

D-30's number is now: regression after the composition run,
with the §1c correction landed, **262 passed / 0 failed**.

## 5. Still unproven / open

- **The §1c no-clause regression (§4)**: CLOSED 2026-12-05 —
  the correction is landed (in the refined form §4 records) and
  the fire-verdict file, the full 262 family and the live trace
  were all re-run green; see §4's correction entry.
- The in-process (non-speculative) seeding branch's landed check
  against a live boot: the live rig runs worker-backed authority
  (the speculative branch, exercised throughout this run); the
  in-process branch is exercised by the harness family in the
  regression (§4), not by a live in-process node.
- Whether the block-end release-path seeding (§1b) composes
  cleanly with the proposal journal when a rule-change release and
  a direct accept land in the same block — the trace does not put
  both in one block; same-block payout sequences on a live node
  remain unrun (case map U-07).
- The covenant's live-node consent-transaction form (U-05) was
  not part of this run.
- A networked second node (K-01b's full form): parity case (d)
  is the production rebuild path on an independent database, not
  a peer sync — the VM's networking is unavailable, as in every
  prior live run.
- The §5 design decision itself: the prototype proves the
  composition step works and is safe on the measured trace; that
  composing registered clauses into the evaluation spec is the
  design's step is for the maintainer's approval comment, per
  the strategy's §8 sequence.

## 6. What is needed to finish

Done — the go-ahead was given (see Status) and the run executed:
the composition driver was written (adapted from
`livenode_fix_driver.py`, same genesis/keys/steps), the trace and
parity cases ran, the regression ran (§4), and §§2–4 carry the
measured verdicts. The §4 correction then landed and every gate
was re-run green (§4's correction entry). What remained after
that — publishing this run's artefacts to the evidence branch
and posting the consolidated evidence-index comment on issue
#34 (the strategy's §8 sequence, gated on all-green) — is done
in the same 2026-12-05 session; the publication record and the
comment URL are appended below when they exist.
