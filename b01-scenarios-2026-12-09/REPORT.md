# B01 — Five Named Scenarios on the Two-Node Rig

Run: 2026-12-09/10 night (WIB), lab only. Nothing in this
report was posted or pushed anywhere.

## What was run, and on what

Each scenario ran as a whole scenario on two networked node
processes (proposer + follower) booted from the filed
forkproven design: the K-05 tree (the `b01-f2f3-run` tree
plus the K-05 amendment — payout book with the 128-step
clock bound and the sweep cursor in the state root), copied
to `b01-scenarios-2026-12-09/tree-src/`. Transactions went
through the production path end to end: `sendtx` RPC,
mempool, block proposal, block apply on both nodes,
libp2p sync, then a post-stop read of both nodes' SQLite
stores (accounts, blocks, payout book, grant book, event
logs) with a parity comparison per step. Wall time was
pinned per step with faketime; both nodes were cold-booted
for every step, so every step boundary is also a restart of
both processes. Genesis base fee is 10, so one confirmed
transaction moves exactly 10 to the block proposer; every
fee statement below is read off that.

Evidence levels used in this report, kept separate on
purpose:

- **Proven on node** — measured in this run, on both nodes,
  from balances and book rows after real blocks.
- **Proven only at clause level** — measured earlier through
  the production apply path in-process (the F3 run,
  `B01-F2F3-RUN-2026-12-04.md`), not on networked nodes.
- **Not proven** — not measured anywhere yet.

Raw records: `scen1/` … `scen5b/` (`facts.jsonl` per
scenario, plus the node trees and logs). Drivers:
`scen1_driver.py` … `scen5b_driver.py` on the shared rig
`rig.py`.

## Scenario 1 — split 101 → 20 and 81, exactly one fee

**Verdict: PROVEN ON NODE.**

Setup: BOB offered the tree's shipped 20% route template
(`TEMPLATE_PERCENTAGE_ROUTE_CLAUSE`) to ALICE; ALICE
accepted and installed an arrival-only rule, recipients
[CAROL], caps 10,000/10,000. Then BOB credited ALICE 101
(tx id `scen1-credit-101`). Balance deltas across the
credit's block, identical on both nodes:

| account | delta |
|---|---|
| BOB (payer) | −111 |
| ALICE (rule owner) | +81 |
| CAROL (route target) | +20 |
| block proposer | +10 |

The payer lost 101 + 10: exactly one fee was charged in the
block, and it is the transfer's own fee — the settlement
charged no second fee. The payout book row for ALICE after
the block: settlements `["arrival:scen1-credit-101"]`,
spent_in_period 20, held 0. Post-stop DB parity between the
two nodes: blocks, accounts, rules, events, grants and
genesis all equal. This is the actual transfer, not the
clause's presence: CAROL's balance moved.

## Scenario 2 — royalty 5% of 101 → 5, paid once per period

**Verdict: SPLIT — the named case as written (the same
payment never pays twice) is PROVEN ON NODE; the stronger
reading (at most one royalty per period, whatever credits
arrive) is NOT a property of the shipped template — it
holds only when the rule's period cap is set to the royalty
amount, and that capped form is also PROVEN ON NODE
(scen2b). All steps ran inside one weekly period (anchor
2026-11-25, frozen clock 2026-12-16 12:00 UTC, period
index 3), so "same period" is exact.**

Owner BOB, shipped royalty template
(`TEMPLATE_ROYALTY_5PCT_CLAUSE`), recipients [CAROL], caps
10,000/10,000:

| step | CAROL | BOB | book after |
|---|---|---|---|
| credit 101 (`scen2-credit-a1`) | +5 | +96 | settlements `[a1]`, spent_in_period 5 |
| replay of the same crediting tx id, fresh sequence — the credit itself lands again | +0 | +101 | settlements still `[a1]`, spent_in_period still 5 |
| second, distinct credit 101 (`scen2-credit-a2`), same period | +5 | +96 | settlements `[a1, a2]`, spent_in_period 10 |

So the template pays once **per settlement**: a replayed
credit cannot pay the royalty twice (settlement-id
idempotency, the case the issue names), but a second
genuine credit in the same period pays a second royalty.
"Once per period" is not in the clause; it is a cap
configuration.

The capped configuration was first attempted with
max_per_period 5 and the default max_per_execution 10,000;
the node refused the install at `sendtx` with
`TX_REJECTED — "Malformed payout_rule_install:
max_per_period must cover one execution"` (the shape rule
is in the book itself: a period cap below one execution can
never be installed). In its installable form
(max_per_execution 5, max_per_period 5), owner MALLORY,
scenario 2b:

| step | CAROL | MALLORY |
|---|---|---|
| credit 101 (`scen2b-credit-1`) | +5 | +96 |
| credit 101 (`scen2b-credit-2`), same period | +0 | +101 (whole — the settlement was refused, the credit landed entire) |

With the cap set to the royalty amount, the second payment
in the period does not happen, on node.

## Scenario 3 — a split result does not trigger a second route

**Verdict: PROVEN ON NODE.**

BOB and CAROL both held 20% arrival route rules: BOB's
target CAROL, CAROL's target MALLORY.

| step | BOB | CAROL | MALLORY | CAROL's own rule |
|---|---|---|---|---|
| DAVE credits BOB 100 | +80 | +20 | +0 | settlements `[]`, spent_in_period 0 |
| DAVE credits CAROL 50 directly | — | +40 | +10 | settlements `["arrival:scen3-credit-carol-50"]` |

The 20 that reached CAROL as BOB's route leg did not fire
CAROL's route — the leg is a payout-class credit, and
payout legs never trigger routes — while a direct credit to
CAROL fired her route in the same run, on the same rule.
The guard is the credit's class, not an inert rule.

## Scenario 4 — day-31 payment follows shorter months

**Verdict: PROVEN ON NODE — 11 of 11 phases exact,
including February in a common year and in a leap year.**

A monthly standing rule paying 500 to CAROL, installed
through the production offer/accept/install path (the
shipped standing template's leg behind the trigger-kind
guard the policy worker requires, as first measured in
item6b; caps 1,000 per execution / 1,500 per period,
max_fires 10). Rule A is ALICE's, anchored 2027-01-31; rule
B is BOB's, anchored 2028-01-31. Each phase is one block
under a pinned wall clock; CAROL's balance is the firing
ledger (+500 per firing), read on the proposer with
post-stop DB parity against the follower at every phase
(all equal, all phases).

| phase (wall clock) | CAROL | A fires | B fires |
|---|---|---|---|
| 2027-01-30 12:00 — install A | 0 | 0 | — |
| 2027-01-31 00:01 — probe | 500 | 1 | — |
| 2027-02-27 23:59 — probe | 500 | 1 | — |
| 2027-02-28 00:01 — probe | 1,000 | 2 | — |
| 2027-03-30 23:59 — probe | 1,000 | 2 | — |
| 2027-03-31 00:01 — probe | 1,500 | 3 | — |
| 2028-01-30 12:00 — install B | 2,000 | 4 | 0 |
| 2028-01-31 00:01 — probe | 3,000 | 5 | 1 |
| 2028-02-28 23:59 — probe | 3,000 | 5 | 1 |
| 2028-02-29 00:01 — probe | 4,000 | 6 | 2 |
| 2028-03-31 00:01 — probe | 5,000 | 7 | 3 |

The day-31 anchor lands on each shorter month's last day:
28 Feb 2027 (common year) and 29 Feb 2028 (leap year — the
28 Feb 23:59 probe does **not** fire), then returns to the
31st in March with no drift to the 28th. The 2028 jump
fires rule A exactly once, for its then-current period:
periods skipped while no block stepped the clock are never
caught up.

## Scenario 5 — grant 5,000: partial spend, expiry refund

**Verdict: SPLIT — creation, escrow and the expiry refund
are PROVEN ON NODE; the draw (the partial spend itself)
CANNOT BE COMPLETED on the live node path with the shipped
canonical grant clause. The full named case (draw 500 +
500, refund exactly 4,000) remains PROVEN ONLY AT CLAUSE
LEVEL from the F3 run.**

What ran on node, in order:

1. **Registration of the shipped canonical grant clause
   failed at the offer.** BOB offered
   `CANONICAL_GRANT_CLAUSE` (from the tree's
   `consensus/grants.py`) to ALICE; the node's `sendtx`
   refused the offer transaction itself:
   `TX_REJECTED — "Shared rules: i24 is an approval slot
   and must be typed bv[384], found bv[64]"`. The canonical
   text types the draws-counter input `i24` as `bv[64]`;
   the node's shared spec types stream 24 as `bv[384]`.
   The accept then failed with "Unknown rule offer", and
   `getruleoffers` for ALICE showed `accepted_clauses: []`.
2. **Creation and escrow work.** `grant_create` (ALICE →
   BOB, total 5,000, cap 500/week, opens 2026-12-01,
   deadline 2026-12-22) confirmed on both nodes: ALICE
   −5,010 (5,000 escrowed + the create's own fee 10), the
   grant row present with remaining 5,000, grant id
   `88753b98…a05e` matching the id derived from the terms.
3. **Every draw was refused before reaching a block.**
   BOB's draws of 500 (week 0), 1 (week 0) and 500 (week 1)
   were each rejected at `sendtx` with
   `NO_GRANT_CLAUSE — "The grant sender has published no
   grant clause."` — the admission-side echo of the failed
   registration. BOB's balance never moved.
4. **The expiry refund works exactly, with no grantor
   action.** Past the deadline, a block carried only by an
   unrelated CAROL → DAVE transfer of 1 returned the full
   remainder to ALICE in that block: ALICE +5,000 (the
   remainder was 5,000 because no draw had landed), grant
   row remaining 0, `refunded` set, a `refunded` grant
   event recorded in the block. The refund charged no fee
   (the block's only fee, 10, is the carrier transfer's,
   paid by CAROL). ALICE sent no transaction after
   creation. A second post-deadline block refunded nothing
   (ALICE +0): no double refund.

Why the draw cannot complete — two stacked blockers:

- **Blocker 1 (measured, four attempts):** the shipped
  canonical clause lays its draw facts on inputs
  `i24`–`i31` typed `bv[64]`, but the node's spec
  environment has already pinned that region of the stream
  space at `bv[384]` (stream typing is process-global and
  sticky). The attempts, each changing only the named
  streams' widths in the canonical text:
  1. canonical text — refused at the offer by the
     approval-slot screen (`consensus/approvals.py`:
     streams 18–25 are co-signature approval slots and
     must be typed `bv[384]` in any offered rule):
     "i24 is an approval slot and must be typed bv[384],
     found bv[64]".
  2. `i24`, `i25` at `bv[384]` — refused by Tau rule
     validation: "Incompatible type information in i27,
     expected :bv[384], found :bv[64]".
  3. plus `i27` at `bv[384]` — refused: same message at
     `i26`.
  4. plus `i26` at `bv[384]` — refused: same message at
     `i30`.
  Each correction surfaces the next pinned stream; the
  clause's fact layout does not compose with the live
  spec environment, and re-typing the counters at
  `bv[384]` would in any case no longer be the shipped
  clause. (Runs `scen5`, `scen5c`, `scen5d`, `scen5e`; an
  earlier variant, `scen5b`, was mis-shaped by the driver
  and refused on shape — recorded, not used.)
- **Blocker 2 (located in source, not reachable in this
  run because blocker 1 stops registration first):** even
  a registered grant clause would not decide a draw. The
  draw path (engine, `grant_draw`) requires a registered
  clause for (sender, 29), then evaluates the **resident
  spec** session and reads the verdict from `o29`
  (`draw_approved`). But the accept path composes a
  registered clause into the resident spec only when its
  target stream is 24 (`pending_clause_seed`, with the
  engine's own comment: "the registry entry alone does
  not make the clause steppable — payout evaluation steps
  the resident spec"). No path in the tree seeds a
  stream-29 clause, so `o29` can never be produced by a
  draw evaluation. This blocker is established by reading
  the tree's code, and is stated as such; it was not
  measured on node because blocker 1 prevents the
  experiment that would reach it.

What is missing for the full named case on node: a grant
clause whose fact streams compose with the node's pinned
typings, **and** a registration path that seeds a
stream-29 clause into the resident spec (or a draw path
that evaluates the registered clause itself). Until both
exist, the grant's spend half is an apply-path proof (F3:
draws of 500 + 500 landed, refund exactly 4,000), not a
node proof. The refund half needs neither fix: it is a
book sweep, and it is proven on node above.

## Determinism battery (on the scenario-1 chain)

**Verdict: PROVEN ON NODE, all three.**

- **D1 — same canonical order, two nodes.** Head block 4 on
  both nodes: block hash
  `8734f052…34e8`, state hash
  `e4ba75c3…c7c2` — identical on proposer and follower.
- **D2 — replay from genesis.** A third node with a fresh
  data directory (genesis only) synced the chain from the
  proposer: 5 blocks replayed, head state hash
  `e4ba75c3…c7c2`, accounts equal to the proposer's.
- **D3 — restart mid-sequence.** Both nodes were cold-
  booted for every step of the battery (the rig's pattern),
  plus one explicit no-transaction restart step between
  install and credit; the final head state hash still
  matched on all three stores.
- Offline recompute (the state-hash recomputation helper
  over each store's committed blocks) reproduced
  `e4ba75c3…c7c2` from all three databases — proposer,
  follower and replay — matching the header value in each.

## Closing verdict table

| # | scenario / test | verdict | level |
|---|---|---|---|
| 1 | Split 101 → 20 / 81, exactly one fee | PASS — CAROL +20, ALICE +81, payer −111, proposer +10 (one fee) | proven on node |
| 2 | Royalty 5% of 101 → 5, once per period | SPLIT — replay of the same credit pays no second royalty (settlements unchanged); a second distinct credit in the period pays again under the plain template; with both caps set to 5 the second payment does not happen | proven on node, both halves |
| 3 | Split result triggers no second route | PASS — route leg left CAROL's rule unfired (settlements `[]`, MALLORY +0); a direct credit fired it (+10) | proven on node |
| 4 | Day-31 payment follows shorter months, incl. February | PASS — 11/11 phases exact; 28 Feb 2027 fires, 29 Feb 2028 fires, 28 Feb 2028 23:59 silent, no drift | proven on node |
| 5 | Grant 5,000: partial spend, expiry refund | SPLIT — create/escrow PASS; expiry refund PASS (exact remainder, fee-free, no grantor action, no double refund); the draw CANNOT BE COMPLETED on the live node path with the shipped canonical clause (registration refused: fact-stream typings collide with the node's pinned `bv[384]` streams; a second, source-located blocker waits behind it). The full case (draws 500 + 500, refund 4,000) stands as measured in F3 | refund half proven on node; full case proven only at clause level |
| D1 | Same canonical order on two nodes → identical final state hash | PASS — head block 4, state hash `e4ba75c3…c7c2` on both | proven on node |
| D2 | Follower replay from genesis → same hash | PASS — fresh third node replayed 5 blocks to the same head state hash; offline recompute matched on all three stores | proven on node |
| D3 | Restart mid-sequence → same final hash | PASS — both nodes cold-booted at every step, plus an explicit mid-sequence restart; final hash unchanged | proven on node |

Net: four of the five named scenarios are now proven whole
on the two-node rig (scenario 2 in both of its readings).
Scenario 5 is proven in its create and refund halves on
node; its spend half is blocked by a real incompatibility
in the shipped tree between the canonical grant clause and
the node's spec typing environment, with a second blocker
(the unseeded stream-29 verdict) located in source behind
it. That is the one place where the filed design, as it
stands, cannot yet do on a live node what its book code
does in-process.
