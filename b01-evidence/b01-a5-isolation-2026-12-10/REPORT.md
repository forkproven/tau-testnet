# A5 owner-scoping of payout leg outputs — implemented and proven

Lab only, 2026-12-10. Nothing posted, nothing pushed. Tree copy:
`tree-a5/` (copy of `b01-grantfix-2026-12-10/tree-src`; the only
source difference is `consensus/engine.py`, patch in
`amendment-a5-engine.patch`, 65 lines).

## Mechanism

Defect (R5c): the resident spec composes every accepted clause and
the leg streams (o20 count, o21..o36 pairs, o37 verdict; o29 for
grants) are shared, so the most recently seeded clause's values
governed every owner's evaluation — BOB's 20% route paid at
ALICE's 30% rate; a skip clause seeded last suppressed both
routes to 0.

Fix: the node composes not the clause as offered but the clause
under an owner guard. `_owner_scoped_clause_unit(unit, owner)`
(`tree-a5/consensus/engine.py:379`) rewrites

    always ( BODY ).

to

    always ((i12[t]:bv[384] = { #x<owner> }:bv[384]) -> (BODY)) .

i12 is the policy-owner stream the node itself feeds:
`payout_values` sets it to the rule owner (payouts.py:764) and
`grant_values` to the grant sender (grants.py:117), in trigger,
submitted-execution, and grant-draw evaluations alike. In every
other evaluation (another owner's payout, a transfer policy
check) the guard is false and the clause constrains nothing.
Offered clauses may not reference i12 themselves
(`clause_body_v1` rejects `SENDER_STREAM`), so the guard is the
only i12 mention and clause text cannot spoof or widen it.

Applied at both seed sites, the only places an accepted
payout/grant clause enters the resident spec:

- apply-path accept: `pending_clause_seed` assignment,
  engine.py:2635 (owner = `decision.actor_pubkey`);
- released rule-change accept: `_seed_payout_clause_unit` call,
  engine.py:582 (owner = `sender`, the offer recipient).

The registry keeps the clause as offered (screens,
`_verdict_is_own`, roots unchanged). Only the composed unit —
seeded, journalled, and persisted in application-rules state —
carries the guard, so restarts and replays rebuild the same
guarded unit; the transform is a pure function of (unit, owner),
byte-identical on every node. Install terms, caps, meter, and
settlement paths are untouched. `_verdict_is_own` is now
redundant for payout clauses but left in place (harmless).

## In-process probe (`probe_guarded.py`, `probe_guarded.out`)

Seeded guarded BOB 20%, ALICE 30%, CAROL skip last; native eval
per owner (gross 100): BOB o20/o21 = 1/20, ALICE 1/30, CAROL
0/0. Skip-last does not suppress either route.

## Two-node adversarial test (`a5_driver.py`)

Four fresh chains, proposer + follower, full DB parity read
after every step. ALICE 30% route → MALLORY, BOB 20% route →
CAROL, CAROL clock-only skip clause, MALLORY composition clause
(cases A/B). Credits DAVE→BOB 100, DAVE→ALICE 100. Every rig
step reboots both nodes from persisted DB/spec, so the leg step
also proves the guarded unit survives restart/replay. Expected
leg-step deltas: ALICE +70, BOB +80, CAROL +20, MALLORY +30,
DAVE −220 (200 + 2×10 fee), miner +20; book spent BOB 20,
ALICE 30.

| Case | Seed order | Arrivals | Result |
|---|---|---|---|
| A `a5-a-r5c3-control` | skip, comp, bob20, alice30 (original R5c3 order; unguarded both paid 30) | bob, alice | **PASS** — deltas exactly as expected, spent 20/30, parity accounts/rules/blocks |
| B `a5-b-reverse-skiplast` | alice30, bob20, comp, skip LAST (unguarded 0/0) | alice, bob | **PASS** — same deltas/spent/parity |
| C `a5-c-same-block` | bob20, alice30, skip last | both credits in ONE block (both confirmed block 10, hash `65dbef20…`) | **PASS** — same deltas/spent/parity |
| D `a5-d-skiplast` | bob20, alice30, skip last | alice, bob | **PASS** — same deltas/spent/parity |

Seed order both ways, arrival order both ways, same-block
arrivals, and skip-seeded-last all pay each owner's own rate.
Records: `<case>/facts.jsonl` (per-step balances, book rows,
parity, verdict), node logs and trees beside them.

Driver note: the first case-A run recorded a false verdict
(deltas {}) because balances arrive as strings and the delta
parser required ints; the underlying facts already showed
CAROL +20 / MALLORY +30. Parser fixed, all four cases re-run
clean (a runtime restart interrupted the first all-case run
during case C genesis; C/D re-run after).

## Regression (tree-a5, in-process)

- Baseline suite (test_grants, test_grants_clause,
  test_clause_registration_payout_grant,
  test_payouts_grants_admission, test_grants_apply,
  test_grants_shared_cap, test_payouts_grants_persistence):
  **34 passed** — identical to the grantfix baseline.
- tests/test_payouts_grants_native.py: **3 skipped** in this
  copy (baseline report recorded 3 fixture errors on the
  grantfix tree; either way no test ran and none failed).
- Extra payout suites (test_payouts, test_payout_triggers,
  test_payout_fire_verdict, test_payout_held_legs,
  test_payout_facts_feed, test_payouts_apply): **39 passed**.
- Logs: `regression.out`, `regression-native.out`,
  `regression-payout.out`.

## Limits / unproven

- Population/build-cost half of A5 is NOT addressed here (R5b:
  per-fresh-worker rebuild, 812.8 s replay at 16 clauses). The
  guard adds one bv[384] comparison per clause; its effect on
  seed/build cost at population scale is unmeasured.
- Grant clauses get the same guard (same seed sites) but no
  two-sender grant isolation run was made; grant regression
  suites pass and Scenario 5 was not re-run on tree-a5.
- Clock-trigger and submitted-execution isolation rest on the
  same i12 feed (code-read) plus the arrival proof above; no
  dedicated two-owner clock/execute adversarial run.
- Clauses seeded before this amendment (already-composed
  unguarded units in a live spec/journal) are not migrated;
  on a fresh chain every accept seeds guarded. A production
  rollout would need the guard applied at reconstruct/replay
  for pre-existing units or a spec rebuild.
- Both nodes share one host, as in every filed two-node run.
