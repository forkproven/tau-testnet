# B01 Case → Test Map — the consolidated evidence index

Date: 2026-12-04 (late). Scope: Bounty 01 (#34, with #35/#63),
forkproven's design. This file is the single mapping the gap audit's
D-12 asked for: every requirement — the bounty criteria, every
maintainer demand on record, and every item on the strongest rival's
own owed-list — pointed at the artefact that proves it, with the
exact measured number, or marked OWED with the run that closes it.

**Status vocabulary (used strictly).** PROVEN = a named artefact
with a named, measured result covers the cell. OWED = no artefact
covers it yet; the closing run is named. ANSWERED = a design-text
position is the whole answer the cell admits (no run could close
it); kept out of both counts. A cell is never PROVEN on a summary —
the artefact and the number are in the row.

**Artefacts.** All under `~/workspace/audit-tau/` unless a branch
path is given. Evidence branch: `b01-revision-2026-12-02` on the
forkproven fork, public, head `a035ae34` after the fix-run
publication (sync record
`publish-livenode-fix-20261204.muse-github-snapshot-sync.json`).
Engine pinned at tau-lang `6ea436e8` throughout. Records:
`B01-F2F3-RUN-2026-12-04.md` (F2/F3), `B01-F4-RUN-2026-12-04.md`
(F4), `B01-F5-COVENANT-RUN-2026-12-04.md` (F5/§6A),
`B01-LIVENODE-RUN-2026-12-04.md` (live v1),
`B01-LIVENODE-FIX-RUN-2026-12-04.md` (live fix run),
`B01-GAP-AUDIT-2026-12-04.md` (demand provenance: comment ids for
every demand text). Posted: revision 7369191220, pre-answer
7409473636, F2/F3 addendum 7414192610, §6A amendment 7415779028,
live-node note 7417141846.

**Headline counts.** 56 rows: **40 PROVEN · 13 OWED · 3 ANSWERED.**
Every OWED row traces to one of three roots: the §5
spec-composition gap (live settlement), the restart/reorg/RESET
parity run not yet run, or a single named small run. No OWED row
is a design hole.

---

## Section A — Bounty criteria and maintainer demands (D-01…D-30)

Demand provenance and verbatim sources are in the gap audit; the
D-numbers below are its numbering, carried over so the two files
read together. Statuses here supersede the gap audit's where the
F5 run, the live-node runs or the fix run landed after it.

### A.1 Acceptance criteria (7215221686)

| # | Requirement | Status | Artefact + measured result / closing run |
|---|---|---|---|
| D-01 | Design first: one architecture text; approval before implementation; amendments approved | PROVEN | Revision 7369191220 — one text superseding all 11 prior posts (§10); no code PR opened since |
| D-02 | General interface: arbitrary valid Tau rules originate and compose payment actions within documented limits | PROVEN | Revision §1 (input map) + §6 (limits: 1 rule/owner, ≤8 legs, frozen clause screens, o20..o37 family); registration measured end-to-end in F2 (`B01-F2F3-RUN` §F2a) |
| D-03 | Policy through rules: rent, splits, royalties, allowances, time locks, refunds via reusable interfaces; no new node handlers per combination | PROVEN | Clause-computed legs under one registration path (revision §1/§2/§6); royalty and split cases measured — F3 cases 1–2 (table in A.3) |
| D-04 | Defined execution: triggers, fees, time, state updates, conflicting conditions, termination of triggered chains | PROVEN | Revision §2 (fire verdict o37), §3 (grid + sweep), §5 (ceilings), §8 (fees); "chains cannot form" §6 |
| D-05 | Composition demonstrated: split; share under allowance + time condition; partial spending; automatic refund of remainder while owner offline | PROVEN | §7 composition trace in `test_stage_b_composition.py` (5 passed, 10.63 s) incl. the clock-refund form — held 150 → 0 with no executor transaction in the block, settlement `clock:<rule_id>:2` (F2/F3 record; gap audit D-20) |
| D-06a | Complete integration, live layer: the trace's setup half through normal node interfaces (`sendtx` on a live node process) | PROVEN | Live v1: S1 offer MATCH (block 1, ts 1796040000 = 30 Nov 12:00 UTC exactly), S2 accept MATCH (registry readback sha256 prefix `b2161dce8511859a`), S3 install MATCH on rule state (live rule id `d5ad0df9…afc3b5d6d`; balances differ by exactly the 10/tx base fee). Fix run: S1 MATCH stronger (full 31-comparison clause admitted at sendtx), S2 MATCH |
| D-06b | Complete integration, live layer: settlement parity live (arrival split, draws, clock refund through `sendtx`) | **OWED — §5-blocked** | Fix run measured the block: S3 install-block settlement absent, S4 credit 2,000 landed whole (ALICE 11980, CAROL 0, held 0, settlements []), S5–S9 not reached. Root cause is §5 (Section C, U-03). Closes with: the spec-composition fix (a design-level change, coordinator's call) + the §4 trace re-run live with restarts per step |
| D-07a | Reliable operation: restart | PROVEN | Fix run: restart probes S3b/S4b/S9b all boot READY, rule read back byte-identically through `getpayouts`; composition rule id `d5ad0df9…afc3b5d6d` identical to the v1 live run; locked-rule restart P3R READY (id `01739195…d9947c8c7`, terms intact) |
| D-07b | Reliable operation: chain reorganization over the composition trace | **OWED** | Closes with: the §4 trace across a reorg spanning the 9 Dec clock sweep, balances and roots compared (rides with the D-25 RESET run as one parity note) |
| D-08 | Clear scope: unfinished stages identified | PROVEN | Revision §10 supersession; every run record carries a "Still unproven" section (F2/F3, F4, F5, live v1, fix run) |

### A.2 The #177 review and the 2 Dec review of us

| # | Requirement | Status | Artefact + measured result / closing run |
|---|---|---|---|
| D-09 | A production path must register a payout clause (then: offers allowed only o5; tests wrote the registry directly) | PROVEN | F2 registered clauses through the production offer lifecycle (offer → admission → accept → registry), no direct writes; §6 Stage A extends offer targets to o20..o37 |
| D-10 | Schedule/caps/end/refund owner must not be Python/host terms; an action must create a restricted balance | ANSWERED | Restricted balance measured (held, created by an arrival split: 400 into held — F2a/F3). Residue stated in revision §5: recipient set, ceilings, period grid (anchor, kind) and one hard-end bound remain signed terms, argued as node-enforced bounds the clause can tighten but not loosen. No artefact is owed; acceptance is a maintainer judgement, untested |
| D-11 | (Retained praise) node-started clock and arrival events, clause-computed legs, settlement ids are the right pieces | PROVEN | All three are the spine of the revision (§1–§3) and of every run since |
| D-20 | The refund must be automatic: a clock path debits a held balance; an input carries the held balance and total drawn | PROVEN | i31 (held remaining) + i32 (total drawn) persisted in the state root; native test: at the 9 Dec block end, no executor transaction in the block — held 150 → 0, S +150, settlement `clock:<rule_id>:2`; the 16 Dec executor submission is refused (F2/F3 record §7) |
| D-21 | "The schedule is still signed period terms, stepped by the node" | ANSWERED | Revision §3: the grid (anchor, kind, one hard end) stays signed and node-stepped; every firing *decision* (fire, skip, refund, weekday/month shapes) is clause text over i5/i27 — the monthly-on-the-31st behaviour is measured (F3 case 4). No run can close this cell; it closes only by maintainer acceptance |
| D-22 | i14–i16 are consensus inputs on main, i18/i19 approval slots; o37 cannot be registered | PROVEN | Book facts moved to i26–i32 (revision §1); payout family o20..o37 registrable via the Stage A constant set (§6); F2 measured registration end-to-end |
| D-23 | Eight rules share one clause; no input says which rule is stepping; a held pool is shared by all arrivals | PROVEN | Withdrawn and replaced: one payout rule per owner, book keyed by owner (§0/§6); F2b measured one rule per owner with the second owner's state field-for-field identical after the first owner's arrival |
| D-24 | "The design is eleven posts with errata" | PROVEN | One text (7369191220) supersedes them all (§10); since then only short notes that leave the revision standing |

### A.3 gmikeyg's gate (7025966250) and spec additions (5939247518)

| # | Requirement | Status | Artefact + measured result / closing run |
|---|---|---|---|
| D-12 | Map each acceptance case in #34, #35 and #63 to the test that runs it — one consolidated mapping | **OWED** | The artefact is built — this file. What is owed is the posting: one consolidated evidence-index comment on #34 (strategy, Endgame step 2). No run is owed behind any row |
| D-13 | Name the suite failures that also fail on main (separate own failures from main's) | PROVEN | Revision §7: full regression 3,860 passed / 97 failed with provenance — the parent commit fails the same set (71 in common) and more (120); zero failures in any payout/stage file |
| D-14 | The five named cases as named tests | PROVEN | F3: 5/5 on the revised map (2.99 s) + native forms 3/3 (2.38 s), posted in 7414192610. Case 1: 101 at 20% → CAROL 20 / BOB 81, exactly one fee of 7. Case 2: 5% royalty on 101 pays exactly 5, once; replay pays nothing. Case 3: a routed share never re-routes (MALLORY 0; a direct 50 credit fires the route normally, MALLORY 10). Case 4: monthly on the 31st → fires 28 Feb, silent 30 Mar, fires 31 Mar. Case 5: 5,000 grant, two draws of 500, deadline refund exactly 4,000 |
| D-15 | A "paid for this period" fact other rules can read, per authorization and period | **OWED** | The facts exist in the evaluation map (i26 settled-this-period, i29 clock-paid total, i32 total drawn — §1, committed in the state root) but no run has a *second* clause reading the fact and acting on it. Closes with: one small run — a second clause reads the paid-for-period fact after a settlement and fires/refuses on it |
| D-16 | A required end condition; no open-ended authorization by default | PROVEN | Clock rules: exactly one hard end enforced, install refused without one (§3/§5; measured F4f). The route caveat the gap audit carried here is closed by D-17/D-18 below |
| D-19 | Rule-computed payouts within declared caps: anyone may submit an execution; legs apply atomically or none; the DAO work-escrow case (split computed by a rule, summing exactly to the locked amount) | PROVEN | §6 caps and atomic settlement; Stage C work-escrow settlement sum run natively on the revised map (`test_stage_c_escrow.py`, 1 passed, 3.01 s; inside §7's Stage C 12 passed) |

### A.4 Issue #35 — binding routes (5939558299)

| # | Requirement | Status | Artefact + measured result / closing run |
|---|---|---|---|
| D-17 | A route must not be removable by the recipient alone during its term — destination-signed removal, or a lock until expiry — "otherwise it is a setting, not a covenant" | PROVEN | F5 (§6A implemented and measured, 9/9, 15.27 s; amendment posted 7415779028): locked route settles (1,000 → CAROL +200 / ALICE +800); owner-alone remove refused (`payout_not_removed`, lock reason) and owner-alone re-point refused (`payout_not_installed`); a stranger's consent (EVE) also refused; destination-signed remove admitted (F5d, book size 0); destination-signed change admitted only when the consent names that replacement (F5e: consent for a different replacement refused; consent naming `ae57f166…` accepted, next credit pays EVE +200) |
| D-18 | Expiry mandatory for locked routes, so no route is permanent by accident | PROVEN | F5b: locked-without-expiry refused in all 4 spellings (no end; `max_fires` as the end; two ends; `end_period_index = -1`). F5f: expiry releases — owner-alone remove refused 1 Dec (period 0), accepted 3 Dec (period 1), no consent anywhere in the test; same for re-point. F5i: the lock on the clock form (fires CAROL +500 in period 0; remove refused inside, accepted past the end) |
| D-17a | (Attached defect, from F4) removing a rule with held > 0 raised `BlockchainBug: Supply not conserved` (parent_total 110,000 vs post_total 109,600 — exactly the 400 held) | PROVEN (fixed) | F5g, F4d's exact scenario: the block now applies; the remove is refused in its receipt (`payout_not_removed`, held reason); the rule is intact at held 400 and keeps routing (second 2,000 credit settles identically, held 800). F5h: a verifying destination consent does **not** override the held refusal — check order (held before lock) makes that structural |

### A.5 The B02 review pattern (7408812323), as it transfers to B01

| # | Requirement (transferred) | Status | Artefact + measured result / closing run |
|---|---|---|---|
| D-25 | Governance activation: answers survive re-initialization from stored units (a RESET) | **OWED** | Design-level only (§9: every counter lives in committed rule state / the held book, never in evaluator text). Closes with: the §4 trace across a governance activation RESET, answers compared before/after — one run with D-07b |
| D-26 | Histories distinguished by journal/committed state, not stored units | PROVEN | Pre-answer §2 + §9: counters, held balance and settlement ids in the state root distinguish histories that print the same text |
| D-27 | `holds` / named exits for every unit not in force | PROVEN | Pre-answer §3 names an exit for every holding state; F3 case 5 measures the deadline exit (refund exactly 4,000) |
| D-28 | Replay fails closed; a repeated firing is held to the recorded outcome | PROVEN | Measured twice: F2b replay (credit lands, settlement does not repeat — held stays 400, settlement list unchanged, no payout events) and F3 case 2 (no second royalty). §6 correction in 7414192610 confirms the fail-closed behaviour while correcting where the refusal sits (execution admission, `NO_PAYOUT_CLAUSE`, and trigger evaluation — not the install) |
| D-29 | Stream widths independent of worker order / first registrant | PROVEN | Pre-answer §5: the o20..o37 family and the §1 widths are fixed constants of the design, identical for the first clause registered and the last |
| D-30 | Evidence reproducible by a reader on the pinned engine; nothing rests on private code | PROVEN | Branch `b01-revision-2026-12-02` public: revision, all run records, harnesses and raw facts, blob-identical to local (per-publication sync records; head `a035ae34` after the fix-run publication). Regression after the fix run: **262 passed, 0 failed** (403.36 s) = the identical 19-file family 249/249 + covenant 9 + persistence 4 |

**Section A counts: 33 rows — 26 PROVEN · 5 OWED (D-06b, D-07b,
D-12, D-15, D-25) · 2 ANSWERED (D-10, D-21).**

---

## Section B — kioway-dev's owed list (7417291911, "Evidence gate")

His one-text (23:21 WIB tonight) is the field's most complete
design text. Its own evidence is one native rule-text run (the
allowance composition at the text level; his text states it
"proves the step logic… not the node path"), and its "Evidence
gate" section lists what he still owes *after* approval. Each
item is mapped below to the equivalent cell on our map. His terms
(holdings, fee reserves) are translated to ours where the
mechanism differs, and the difference is stated, not smoothed.

| # | His owed item | Status on our map | Artefact + measured result / closing run |
|---|---|---|---|
| K-01a | Composition through block apply — proposer side | PROVEN | The §7 composition trace runs through the production block-apply path on signed transactions in blocks (Stage B 5/5; F2/F3 record); live-node S1–S3 parity in D-06a |
| K-01b | Composition through block apply — follower side | **OWED** | No two-node run exists: the rig is single-node by design (the NetworkService multihash failure is in every boot log of both live runs; VM networking). Closes with: a two-node proposer/follower run of the §4 trace once a serving node is possible |
| K-02a | Restart | PROVEN | = D-07a (fix run: 3/3 restart probes READY + locked restart 1/1, ids stable) |
| K-02b | Replay | PROVEN | = D-28 (F2b replay no-op; F3 case 2 no second royalty) |
| K-02c | Reorg | **OWED** | = D-07b (same closing run) |
| K-03 | Two holdings on one account | PROVEN (design-excluded shape; the underlying isolation is measured) | Our map holds one payout rule per owner (D-23 — the maintainer's own objection, withdrawn and replaced), so two rules on one account cannot exist to be tested. The isolation property the item exists to prove is measured across owners: F2b — T's rule state field-for-field identical after S's arrival (held 0, settlements []); and re-registration of the identical text is a no-op (F2a step 5: `clauses_root` `15b1ce06…` unchanged, rule state field-identical) |
| K-04 | Second-arrival isolation | PROVEN | F2a step 6: the next arrival settles under the same rule — 1,000 splits 700 / 200 held / 100, held 400 → 600, same rule id, settlements `[arrival:f2a-sale-1, arrival:f2a-sale-2]`; F2b: the other owner's counters do not move |
| K-05 | Wake deferral at the step budget | **OWED** | The budget is stated (§3: 128/block) but no run saturates it and measures deferral of due points. Closes with: a budget-saturation run — more due rules than the block budget, deferral and next-block catch-up measured |
| K-06 | Fee-reserve exhaustion | ANSWERED | No per-holding fee reserve exists on our map — the mechanism is his, not ours. The fee facts we do hold are measured: F3 case 1 — the proposer's gain in the block is exactly one fee of 7 and the route settlement charges no second fee; live runs — every live balance differs from the harness reading by exactly the 10/tx genesis base fee, no more |
| K-07 | Close exact-spend | PROVEN | Rule-computed splits sum exactly to the locked amount: Stage C escrow settlement sum (1 passed); the grant remainder refunds exactly 4,000 of 5,000 (F3 case 5); the composition refund moves held 150 → 0 exactly, no residue (D-20) |
| K-08 | Credit fail-closed | PROVEN | F2a step 2: with no clause registered, the credit lands whole — no settlement, no event, no money moves under the rule; execution without a clause is refused at admission (`NO_PAYOUT_CLAUSE`, `test_payouts_grants_admission.py` 5 passed) |
| K-09 | Close termination when o5 refuses a leg | **OWED** | No run measures a close/refund whose leg the owner's o5 policy refuses. Our refund path is a clock firing, not a close packet, and no redirect-on-refusal behaviour is in the record. Closes with: an o5-refusal run on the pinned engine — the refund leg refused by o5, termination (or the stated refusal semantics) measured |
| K-10 | Stream-whitelist / width rejection | PROVEN | The measured instance is the clause-structure screen at live admission: the shipped 33-comparison clause was **refused at `sendtx`** in live v1 ("clause has 33 comparisons; the limit is 32", `MAX_CLAUSE_COMPARISONS = 32`, consensus/rule_offers.py:46); the fixed 31-comparison text was admitted live at S1 (fix run setup fact: `served_clause_comparisons 31`, `served_clause_screen null`). Registration screens: `test_clause_registration.py` 24 passed |
| K-11 | Absent-output defaults | PROVEN | The equivalent guarantee — absent rule output moves no money — is measured: execution-without-clause settles nothing (`test_payouts_apply.py`, incl. execution-without-clause, 4 passed) and a trigger evaluation with an empty clause settles nothing (F2a step 2) |
| K-12 | The bv[24] share boundary | PROVEN | `test_stage_c_bps_lemma.py`: 10 passed, **1,678 no-wrap checks** over 10 bps values (442.29 s); F3 case 1 at the boundary's small end: 101 at 20% → exactly 20 / 81 |

**Section B counts: 15 rows — 10 PROVEN · 4 OWED (K-01b, K-02c,
K-05, K-09) · 1 ANSWERED (K-06).**

---

## Section C — Cells only we hold

No rival's text or evidence on record touches these. Each was
produced by running the evidence at the live-node layer the
maintainer's pattern demands.

| # | Cell | Status | Artefact + measured result / closing run |
|---|---|---|---|
| U-01 | Live-node restart: the defect, its fix, and the proof | PROVEN | Live v1 found it: a node that applied an install with due/on-arrival/end terms **cannot restart** — `DatabaseError: corrupt payout rule state: payout row id does not recompute` (consensus/payouts.py:569 via chain_state.py:2437), because `payout_rules_v1` persisted an 11-column projection (no `due`/`on_arrival`/`end_period_index`/`max_fires`/`max_total`, counters silently zeroed). Fix run: full terms + book state persisted (additive ALTER migration, 10 columns); every restart boots READY; persistence suite 9/9 (4 new + 5 pre-existing), incl. a triggered rule round-tripping with held 300 / held_drawn_total 100 |
| U-02 | The clause-comparison defect: found at live admission, fixed with zero semantic difference | PROVEN | The shipped clause's 33 comparisons exceeded the node's own 32 cap — invisible to the harness, which never runs the admission screen. Fix: the draw-refuse and clock-skip cases shared one consequent, merged by the identity (A→C)∧(B→C) ≡ (A∨B)→C → **31 comparisons**; the full clause admitted live at sendtx (fix run S1); §7/F3 amounts match the F2/F3 record exactly; regression 249 → 262 with the identical family still 249/249 |
| U-03 | The §5 measurement: registered clauses never enter the node's evaluation spec | PROVEN (as a measurement) | Fix run §5: the persisted full Tau spec is **627 chars / 4 units** with no clause unit (no i30, no o37); `application_rules` identical; the registry does hold the clause (`getruleoffers` reads it back, target_stream 24). Both evaluation paths step the bare session spec (`_session.evaluate(..., apply_rules_update=False)`), so arrival credits land whole, clock sweeps settle nothing, and a submitted execution (probe P4R: gross 100, gate and pacing satisfied) was queued at admission and **dropped from block 9** — empty block, no fee, no settlement. The harness works only because the suites seed the clause unit manually; no production path does. Composing registered clauses into the evaluation spec is the remaining production step — a consensus-visible, design-level change |
| U-04 | A locked rule carrying live state (held, settlements) through a live restart | **OWED — §5-blocked** | Proven at the DB layer (persistence tests: a locked rule round-trips; a triggered rule round-trips with held 300 / held_drawn_total 100) and terms-level live (P3R), but not both at once — §5 prevents live state from accruing. Closes with: the §5 fix + one live restart of a locked rule holding a balance |
| U-05 | The covenant's live-node consent-transaction form (`sendtx`) | **OWED — §5-blocked** | F5 measured the consent path at the production apply layer (the consent verifies from the same transaction dict `sendtx` admits — read, not run). The live `sendtx` form was not run. Closes with: the §5 fix + a live consent-carrying remove/install pair |
| U-06 | Payout signatures are network-bound | PROVEN | Live v1 finding 2: payout transaction types are in `NETWORK_BOUND_TYPES`; an external signer must pin `tx_signing.set_network_binding(<genesis hash>)` (live genesis `896f80ca…c13`) or installs/draws are rejected `INVALID_SIGNATURE`. Plain transfers are not network-bound and verified throughout |
| U-07 | Same-block payout sequences on a live node | **OWED — §5-blocked** | The apply-layer property is stated (F5: the install lock check reads the book as the block opens — the pending-install mechanism); the live form was not run and cannot settle until §5 closes. Closes with: the §5 fix + the live re-run |
| U-08 | Held drawn to zero, then remove — chained end-to-end | **OWED** | Carried from the F4 and F5 still-unproven lists: F5g/F5h measure the refusal at held 400; F4c measures the clean remove at held 0; the two were never chained in one run (sweep the held balance out, then remove). Not §5-blocked — harness-level. Closes with: one chained run on the pinned engine |

**Section C counts: 8 rows — 4 PROVEN · 4 OWED (U-04, U-05, U-07
§5-blocked; U-08 a single chained run).**

---

## The OWED list, in one breath

Thirteen cells: live settlement parity (D-06b), the covenant's
live consent form (U-05), a locked rule with live state through a
live restart (U-04) and same-block live sequences (U-07) — all
four behind the §5 spec-composition fix, which is a design
decision before it is a run; reorg parity (D-07b = K-02c) and the
governance RESET parity (D-25), one combined run; follower-side
block-apply parity (K-01b), which needs a serving second node;
wake deferral at the step budget (K-05); close termination under
an o5 leg refusal (K-09); a second clause reading the
paid-for-period fact (D-15); the held-to-zero-then-remove chain
(U-08); and the posting of this map itself (D-12). Everything
else on the criteria, on the maintainer's record, and on the
strongest rival's own owed list is PROVEN with a named artefact
and a measured number, or ANSWERED as a stated design position.

*Mapping only — no test was run for this file, nothing was
posted. Where a cell's proof is a test, the test and its recorded
result are cited; where a run is still owed, the cell says OWED
and names the run. The coordinator publishes.*


---

## Update — 2026-12-05 (composition run)

The §5 spec-composition fix landed in the prototype tree and
the §4 trace was re-run live (262 passed / 0 failed regression;
live trace S1–S9 + L1–L5 all matching, restart / replay / reorg
parity measured). Six cells closed by
`B01-COMPOSITION-RUN-2026-12-04.md` and the evidence-index
comment on #34: **D-06b, U-04, D-07b (= K-02c), D-25, D-12** —
and K-02c with D-07b. Standing after this update: **46 PROVEN ·
7 OWED (D-15, K-01b, K-05, K-09, U-05, U-07, U-08) · 3
ANSWERED.** The rows above are the 4 Dec record and are not
rewritten; this note carries the change.

## Update — 2026-12-06 (OWED-closers run)

`B01-OWED-CLOSERS-RUN-2026-12-06.md` ran the six remaining
closable cells on the pinned engine in the composition tree.
Five closed, one measured-but-not-closed:

- **D-15 — PROVEN.** A second clause (B), registered after the
  settlements, reads the paid-for-period facts: direct probe —
  clause A alone at i32 = 250 / i31 = 150 gives o37 = 0 (no
  close case); A+B gives o37 = 2 with a 150 leg. On-chain: the
  9 Dec sweep under B refunds 150 (held 0, drawn total 400,
  fires 1); the control chain (drawn total 100) skips, held 300.
- **K-09 — PROVEN.** Refusal semantics measured: a refused
  close consumes its due point and does not fire (period 1:
  held 150, fires 0); the authorization closes one period later
  when the policy stops refusing (refund 150, held 0); refused
  at every period it steps to its hard end (end_period_index 3)
  and stops — no step past the end, the 150 remainder stays
  held, not auto-refunded.
- **U-05 — PROVEN.** Live `sendtx` consent form: remove without
  `destination_signature` refused (`payout_not_removed`, rule
  resident); re-point install to [EVE, ALICE] with CAROL's
  consent (action=replace) admitted (new rule `9c0dafda…`, next
  credit pays EVE +200); remove with EVE's consent
  (action=remove) admitted (`removed` at block 13); final
  credit lands whole (+1,000). A consent signed with
  `new_rule_id=""` instead of omitting the field fails
  verification — measured on the first attempt and recorded.
- **U-07 — PROVEN, with a correction.** Live same-block pairs:
  install + credit in one block — the credit **routes** (both
  events in block 3; ALICE +200); two credits in one block —
  both settlements execute (block 5; ALICE +400). The live
  semantics are sequential in-block application; the F5-era
  "pending until block end" phrasing does not describe the
  arrival trigger on the live node.
- **U-08 — PROVEN.** One chained run: remove at held 400
  refused (`payout_not_removed`); draws + the 9 Dec sweep take
  held to 0 (drawn total 400, settlement `clock:<rule>:2`);
  remove then accepted (book empties); a post-remove 1,000
  credit lands whole with no payout events.
- **K-05 — still OWED, now measured.** The saturation run ran:
  130 due rules, **130 stepped in the first due block, 0
  deferred**. The §3 budget (128/block behind a persisted
  cursor) is not implemented in the pinned engine — the
  block-end sweep iterates all owners. The cell cannot close on
  this engine; the gap is recorded in the run file, not assumed.
- **K-01b — still OWED, unchanged.** Not attempted: the rig is
  single-node (NetworkService multihash failure; VM
  networking). Same closing condition as the row states.

**New headline counts: 56 rows — 51 PROVEN · 2 OWED (K-01b,
K-05) · 3 ANSWERED.** By section: A — 31 PROVEN · 0 OWED ·
2 ANSWERED (D-15 was its last OWED cell). B — 12 PROVEN ·
2 OWED (K-01b, K-05) · 1 ANSWERED. C — 8 PROVEN · 0 OWED ·
0 ANSWERED.

---

## Appended note — 2026-12-06 (evening): K-01b closed

- **K-01b — PROVEN.** The two-node run ran. The blocker was the
  environment, not the design: in `venv314` the top-level
  `multihash` module is pymultihash 0.8.2 (no `encode`), so
  py-libp2p 0.8.0's `ID.from_pubkey` raised AttributeError at
  NetworkService boot and no node could serve. A NEW venv
  (`venv314-twonode`: py-multihash 3.0.0 + py-cid 0.5.0, no
  pymultihash; venv314 untouched) passes the diagnostic
  (`multihash.encode` present) and both nodes boot with
  NetworkService listening. Two node processes on one host,
  loopback libp2p, own genesis (`tau-livenode-k01b`, genesis
  block `f5d994cc…` — the same genesis block as the K-01a run):
  proposer (mining on, validator key) and follower (mining off,
  bootstrap = proposer's peer id). The full §4 trace (S1–S9 +
  locked epilogue L1–L5) was submitted to the proposer only;
  after EVERY step the follower confirmed the same transaction
  (or the same refusal, for the three refused draws), reached
  the identical head, and its database matched the proposer's
  on blocks (hash + header state hash), accounts, payout rules
  and payout events. Final trace balances on BOTH nodes: ALICE
  11,980, BOB 6,960, CAROL 960, miner 100 — the K-01a finals.
  State-hash parity, the cell's closing condition: offline
  recompute of `compute_consensus_state_hash` from EACH node's
  own restored state equals the head header's state hash on
  both (head block 14 `235c21fe…`, state hash `6040a7ca…`,
  recomputed = header on proposer AND follower). Cold restart
  of both nodes + a fresh 555 transfer also propagated (block
  14; locked route fired again). Scope honesty: two processes,
  one host, own genesis — not the public testnet, not two
  physical machines. Record:
  `K01B-TWONODE-RUN-2026-12-06.md`, facts in
  `k01b-twonode-run/`. Nothing posted to GitHub.

**New headline counts: 56 rows — 52 PROVEN · 1 OWED (K-05) ·
3 ANSWERED.** By section: A — 31 PROVEN · 0 OWED · 2 ANSWERED.
B — 13 PROVEN · 1 OWED (K-05) · 1 ANSWERED. C — 8 PROVEN ·
0 OWED · 0 ANSWERED.
