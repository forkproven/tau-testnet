# Bounty 01 — forkproven design and acceptance evidence (consolidated, 2026-12-08)

Status: design document, submitted for approval. No code in
this document is offered for review before the design is
approved; that is the maintainer's stated order and we follow
it. Every measured figure below names the record it comes
from. Where a figure is a derivation rather than a single
measured run, it is labelled derived. Where something does
not work, this document says so.

Account: forkproven. Issue: #34 (Bounty 01, programmable
payments). Maintainer ruling answered: #34 comment
7484968294 (2026-12-07T14:21:59Z), six points, answered in
§2 as they bear on Bounty 01.

This document covers Bounty 01 only. It consolidates our
Bounty 01 design document of 2026-12-08 with the three lab
runs that closed its remaining open items the same day:
one production block apply stepping 128 real composition
clauses (§5), the month-end / February calendar boundary
isolated and run at three levels (§7), and follower
recovery after a reorg, measured to a verdict (§6). It is
filed as one document so that the design and its complete
evidence stand or fall together.

---

## 1. Scope and acceptance criteria — Bounty 01

**Bounty 01 — programmable payments (#34).** Standing
payments and receive routing expressed as Tau rules: a
payment clause registered once per (owner, stream), stepped
by the node at clock and arrival trigger points, settling
multi-leg payouts into free and held balances, with a bounded
clock sweep and deterministic behaviour across nodes,
restarts, and reorgs. Acceptance evidence offered: the §5
composition trace on two live nodes (record
`K01B-TWONODE-RUN-2026-12-06.md`), the enforced sweep bound
(record `gap-widen-2026-12-07/B01-K05-ENFORCEMENT.md`), the
combined lifecycle run of 2026-12-08 (record
`lab-2026-12-08/item4-lifecycle.md`), its re-run with the
decomposed clause (record
`lab-2026-12-08/item4b-lifecycle-decomposed.md`), the
production block-apply run at the full sweep bound (record
`lab-2026-12-08/item5-production-block-apply.md`), the
February calendar runs (records
`lab-2026-12-08/item6-february-boundary.md` and
`lab-2026-12-08/item6b-february-twonode.md`), and the
follower-recovery run (record
`lab-2026-12-08/item7-follower-recovery.md`).

---

## 2. The maintainer's ruling, answered point by point

From #34, comment 7484968294 (7 Dec), as it bears on
Bounty 01:

**Ruling 1 — PR #178 is not merged (returned 27 Nov, head
unmoved); no design is approved yet for Bounty 01.**
Acknowledged. This document is the Bounty 01 design
submission. Nothing in it asks for code review ahead of
approval.

**Ruling 2 — No stream band is reserved outside an approved
design; there will be one map; per-stream typing is
process-global and sticky.** Our texts use no stream in the
i200–i225 / o200–o228 band (zero occurrences across the
design, the composition run, the addenda, and the budget
note; audit record
`chatgpt-lessons-lab-2026-12-07/ITEM1-REDIRECTED-MAINTAINER-RULINGS.md`).
The complete map our clause actually uses, measured from the
canonical clause text, one width per stream, stated once and
globally:

| Stream | Width | Role |
|---|---|---|
| i1 | bv[24] | gross amount of the triggering event |
| i5 | bv[64] | block timestamp |
| i26 | bv[24] | book fact fed by the node |
| i30 | bv[16] | book fact fed by the node |
| i31 | bv[24] | book fact fed by the node |
| i32 | bv[64] | book fact fed by the node |
| o20–o26 | bv[24] | leg amounts and book outputs |
| o37 | bv[24] | fire verdict (1 = fire) |

An earlier version of our design text named the input map
functionally but published no width table and omitted the
book-fact streams. That gap is closed by the table above.

**Ruling 3 — A design that puts a unit into the shared spec
at registration time is asked all of SharedRuleLimits for it
(32 nodes / depth 8 / 1,024 bytes per rule; 10 rules, 80
nodes total).** Our design is registry-first and does not put
the unit into the shared spec (§3). Our earlier prototype
did seed the unit into the application-rules accumulation at
accept time; measured, that model fails the price on every
axis — unit 139 nodes / depth 15 / 1,419 bytes, seeded total
154 nodes against limits of 32 / 8 / 1,024 and 80 total. The
seeding mechanism is withdrawn. The design text never
depended on it; the prototype did, and the prototype is not
the design.

**Ruling 4 — The shared-spec budget is counted where the
op-0 rule accumulates.** Agreed, and our clause is not an
accumulation case: on main, a text claimed by the o5 clause
routing is, in the engine's own comment, "Registered in the
clause registry, not accumulated"
(`consensus/engine.py`; `counts_toward_shared_budget` gates
the only budget-screen call site in
`consensus/admission.py`). Our payout clause follows the same
routing precedent, extended to its target stream by the
interface in §3.

**Ruling 5 — The o5 clause goes to the clause registry.**
Agreed, and generalised by the design: clauses for
(owner, stream) live in the `ClauseRegistry`, one clause per
(owner, stream), registered by a rules transaction or by
accepting a `rule_offer`. On accept,
`RuleOfferBook.submit_decision` stores the body in
`accepted_clauses[(actor, target)]`
(`consensus/rule_offers.py`); the text never enters the
shared spec.

**Ruling 6 — A seeded design is asked all of
SharedRuleLimits; a non-shared-spec design must state its
own build and step bounds.** Our bounds for the registry
path, all measured 2026-12-07 (record
`chatgpt-lessons-lab-2026-12-07/ITEM1-REDIRECTED-MAINTAINER-RULINGS.md`,
facts `item1-measure-facts.json`):

Build bounds (the clause screens):
- Bytes: canonical clause **1,419 bytes** (1,418 raw) against
  `MAX_OFFER_RULE_BYTES = 8,192` — 17% of the cap. The
  decomposed clause of §4 measures **1,809 bytes** on the
  same counter — 22% of the cap (record
  `lab-2026-12-08/item1b-measure-facts.json`).
- Comparisons: **31** against `MAX_CLAUSE_COMPARISONS = 32`.
  We state plainly that this is 97% of the cap; the byte cap
  sits at 17%. The decomposed form adds no comparisons —
  still **31** (same record).
- Depth: passes the clause screen's bound
  (`MAX_CLAUSE_DEPTH = 32`). The figure 15 sometimes quoted
  for this clause is its depth under the shared-spec counter
  — a different measure, on a path this design does not take.
  (The decomposed text measures 19 on that same counter.)
- Nodes: **139** by `parse_rule_unit`, stated for the record;
  the registry path sets no node limit, and that is precisely
  why the seeding model fails Ruling 3 while this one is not
  asked the question. (Decomposed text: 175, same counter,
  same record.)
- Shape: one clause per (owner, stream);
  `FORBIDDEN_CLAUSE_OUTPUT_STREAMS` unchanged — our clause
  writes o20–o26 and o37, none forbidden.

Step bounds:
- Per block, the clock sweep fires at most **128 rules**
  (`MAX_CLOCK_STEPS_PER_BLOCK = 128`), in canonical rule-id
  order, behind a cursor held in consensus state. Enforced
  and measured: 300 due rules settle **128 / 128 / 44** across
  three blocks, every rule exactly once, the cursor surviving
  a cold restart mid-backlog (record
  `gap-widen-2026-12-07/B01-K05-ENFORCEMENT.md`), and now
  measured again with the real clause in the loop (§5).
- Per-evaluation cost is measured, not bounded in seconds;
  the design claims a bound on the number of evaluations per
  block, over evaluations that are themselves structurally
  bounded (≤ 32 comparisons). Measured costs are in §5.

---

## 3. The generic interface

**Registration and installation are separate acts.** A
clause is *registered* for (owner, stream) by a rules
transaction or by accepting a `rule_offer`; the registered
body lives in the `ClauseRegistry`. A payout rule is then
*installed* against a registered clause:
`payout_rule_install` requires a registered clause for
(owner, 24) at admission and carries no clause text itself.
Each act is owner-signed. This answers the 27 Nov review
point directly: there is a production path that registers a
payout clause — it is the same lifecycle that registers o5
today, extended to the payment streams — and installation no
longer injects clause text by hand.

**The registry is the interface.** If a clause is registered
for (owner, stream), the node steps it at that stream's
trigger points: block-end clock sweeps for standing rules,
arrival credits for receive routing. One clause per
(owner, stream) is a registry invariant.

**Current-main qualification, stated plainly.** On current
main, `ALLOWED_TARGET_STREAMS = {5}` — only o5 can be
registered today. Extending the lifecycle to o24 (payout) is
Part 1 of this design; it is the bounty interface itself,
per Ruling 1. The registry landing above is the path the o5
clause takes today and the path the payout clause takes
under the interface.

**Stream map and widths.** The map in §2 (Ruling 2) is the
complete map for the composition clause. Target stream o24
at bv[24], the width the registry fixes for its current
target (o5).

**Build and step bounds.** As stated in §2 (Ruling 6):
build bounded by the clause screens (8,192 bytes / 32
comparisons / depth 32), with our clause at 1,419 bytes and
31 comparisons (decomposed form: 1,809 bytes, still 31);
step bounded by the enforced count of 128 settlements per
block behind a consensus-state cursor, over structurally
bounded evaluations. Arrival-triggered settlements are
bounded per transaction by the same screens and are
unchanged.

**One registry fact measured on the live path.** The
shipped standing-payment template
(`TEMPLATE_STANDING_PAYMENT_CLAUSE`) cannot be registered
through the live offer path: the policy worker refuses a
clause that reads no input stream (measured verbatim,
record `lab-2026-12-08/item6b-february-twonode.md`). The
tree's own native tests note the same refusal. A template
intended for registration needs one genuine input
dependence; the February run registered the template's
legs behind a trigger-kind guard that is true on every
value the engine feeds. We file this as a measured fact
about the admission screen, for the template's authors as
much as for this design.

---

## 4. Split arithmetic and the bv[24] domain — defect
## disclosed, fix proven

This section discloses a defect in our own stage-1 clause,
found by re-running the boundary regression on 2026-12-08
(record `lab-2026-12-08/item1-split-arithmetic.md`, facts
`item1-facts.json`), and then states the status of its fix,
proven the same day (record
`lab-2026-12-08/item1b-decomposed-fix.md`).

**The domain fact** (first measured on this issue by
marox-cyber): in bv[24] clause arithmetic, the single-product
share form `((amount × share) / 10,000)` is exact only while
`amount × share < 2^24` (16,777,216); at or above it, the
product wraps. His measured case: a 20% share of 8,389
computes 0, not 1,677.

**Our form was the same shape, at our constants.** Our clause
computed each leg as `((i1 × share) / 100)` in bv[24] — 70 /
20 / 10 percent legs. His boundary does not hit us; ours is
higher and is ours:

- Legs are exact up to amount **239,674**.
- At **239,675** the 70% leg wraps to 0 (product 16,777,250
  mod 2^24 = 34; the correct leg is 167,772).
- At 300,000 the 70% leg settles **42,227** instead of
  210,000.
- The 20% leg wraps at **838,861**; at **1,677,722** all
  three legs are 0; at the bv[24] maximum input 16,777,215
  the legs sum to 503,314 and 16,273,901 is left
  unallocated.
- Downstream, measured through the production
  `legs_from_outputs`: a leg wrapped to exactly 0 raises
  `PayoutShapeError` and the whole arrival settlement is
  refused; a leg wrapped to a positive value settles at the
  wrong amount.

**Why our traces never showed it:** the composition trace
installs caps of 10,000 / 10,000, which keep amounts below
the wrap region. Caps are install parameters; install
validation requires only > 0, with no upper bound. We do
not present the caps as a defence; they are a parameter
choice, not a bound.

**The fix, and its measured status: proven.** The share
legs are computed in decomposed form — with q = i1 / 100
and r = i1 − 100·q, each leg is q·share + (r·share)/100, so
no intermediate product reaches 2^24 (the largest is
q × 100 ≤ 16,777,200) and the result is exactly
floor(amount × share / 100). Stepped on the real engine
through the production input map, on the same harness that
measured the defect (record
`lab-2026-12-08/item1b-decomposed-fix.md`, facts
`item1b-boundary-new.json`, `item1b-compare.json`):

- Exact against unbounded floor math at **every** boundary
  amount in the domain — including 239,675 (leg 167,772),
  300,000 (leg 210,000), 838,861, 1,677,722, and the maximum
  input 16,777,215 (legs sum to 16,777,214, residual 1).
  Remainder conservation holds everywhere: the residual is
  0–2 at every measured amount, pure flooring dust.
- Through `legs_from_outputs`, the three amounts that
  previously aborted the whole settlement now return all
  three legs, and 300,000 settles at exactly 300,000.
- Regression: leg-for-leg **identical** to the old form on
  all 1,401 amounts in the previously safe range ≤ 10,000
  (every amount 0..1,000 plus a deterministic sample of 400
  above it) — nothing that works today changes.
- Cost, measured with the same counter as §2: 1,809 bytes
  (22% of the 8,192 offer cap), **31 comparisons —
  unchanged**, 175 nodes and depth 19 on the shared-spec
  counter, a path this registry-first design does not take.

Scope of the proof, stated exactly: it covers the arrival
branch of the composition clause — the only branch that
computes share legs. Both follow-on runs named here when
this section was first written have since been run, the
same day (2026-12-08):

- **The locked 20% template** (`TEMPLATE_PERCENTAGE_ROUTE_CLAUSE`)
  used the same single-product form and wrapped from
  838,861. Its decomposed form is now proven on the same
  harness (record `lab-2026-12-08/item1c-template20-fix.md`):
  exact at every boundary amount — at 838,861 the shipped
  form's leg collapses to 0 and the route settles nothing;
  at the maximum input it routes 167,771 of the correct
  3,355,443 — and leg-for-leg identical to the shipped
  form on all 1,401 amounts ≤ 10,000 (+130 bytes, zero
  added comparisons).
- **A full two-node lifecycle re-run with the decomposed
  clause installed** has been run (record
  `lab-2026-12-08/item4b-lifecycle-decomposed.md`): every
  non-reorg stage of the §7 lifecycle passes with the
  decomposed clause, parity after every step, and the run
  carries the end-to-end stage the clause-level proof
  could not: a 300,000 arrival settling **210,000 /
  60,000 held / 30,000** on both nodes — the amount whose
  70% leg the old form settled as 42,227. The reorg leg
  was not re-run in that item and nothing in it touches
  §6.

---

## 5. Measured execution budget

Measured 2026-12-08 (records `lab-2026-12-08/item2-benchmark.md`
and `lab-2026-12-08/item5-production-block-apply.md`; facts
`item2-facts.json`, `item2-native-facts.json`,
`item5-facts.json`). This section also corrects a figure of
ours already on the record.

- The 7 Dec record carried "≈ 0.14 s per stepped rule" for
  the saturation run. **That figure does not survive
  measurement and we withdraw it.** Re-measured on the K-05
  harness (130 owners, 5 runs, exactly 128 rules stepped per
  saturated block): a saturated block totals **0.195–0.405 s,
  median 0.321 s** — 0.0015–0.0032 s per stepped rule.
  Components: settlement book 0.0005–0.0011 s per block;
  state serialisation (`snapshot_rows()` + `root()`, 131
  rows) 0.0015–0.0037 s; the remainder is per-block engine
  and state-hash overhead. The harness's scripted evaluator
  is a stand-in (~3 µs per call) and is labelled as such in
  the record; the in-process apply path writes no sqlite DB,
  so no per-block DB-write figure exists on that path and
  none is claimed.
- Native evaluation of the real composition clause, 128
  evaluations per form: arrival median **0.037 s** (p95
  0.092); clock-skip median **0.023 s**.
- **The combined run has now been run** (record
  `lab-2026-12-08/item5-production-block-apply.md`). The
  earlier version of this section carried a derived figure
  (≈ 5.0 s for a fully native saturated block, labelled
  derived); it is superseded by measurement. Three fresh
  chains, 300 due rules each, the **decomposed composition
  clause evaluated by the real interpreter inside the
  production apply path**: the backlog drains **128 / 128 /
  44** behind the consensus cursor, every stepped rule
  firing (verdict 2, refund of the full held balance),
  zero evaluation errors, every one of the 300 owners
  ending with fires = 1, held = 0, and the recipient
  receiving exactly 300 × 500 = **150,000** per chain. A
  saturated block totals **2.97–4.11 s (median ≈ 3.1 s),
  ≈ 0.023–0.032 s per stepped rule**, of which the native
  evaluations are 2.7–3.8 s and the book settlements
  ≈ 0.0014 s; the book root after the third block is
  identical across all three chains. The measured block is
  faster than the derivation it replaces. Scope, stated
  exactly: an in-process production apply, not a live-node
  block; the live-node counterpart for settlement
  correctness is the §7 lifecycle.
- The expensive operation on this path is installation, not
  stepping: ≈ 0.29 s per install transaction, measured the
  same day. The withdrawn 0.14 s figure most plausibly came
  from an interval that covered 130 separate install blocks
  plus the sweep block.

The bound the design claims remains the count bound of §2:
128 evaluations per block, each structurally bounded. The
measurements above are the cost record behind it, corrected
where our earlier record was wrong.

---

## 6. Reorg, replay, and recovery — including our position
## on PR #255

**What is proven.** Reorg with a payment in flight, on the
canonical chain: the winning branch settles exactly once,
the losing branch's settlement is gone, and no payment is
made twice (records `gap-widen-2026-12-07/B01-REORG.md`,
`B01-REORG-LIVEPAY.md`; reproduced inside the 2026-12-08
lifecycle, `lab-2026-12-08/item4-lifecycle.md`). Replay from
genesis is deterministic: recompute matches the header state
hash on the canonical chain (`a149229ea296…`, record
`lab-2026-12-08/item3-pr255-alignment.md`).

**What is broken, stated plainly.** A follower that adopts a
new head through sync can be left with persistent state from
the losing branch. Measured 2026-12-08 (same record): after
the reorg the follower's RPC heals to the new head, but its
database still holds the losing branch (held 300 and the
losing branch's draw still present; parity false at four
layers). A plain cold restart then refuses to boot,
fail-closed, with `AuthorityMismatch`. Restarting with the
journal discarded boots — and does not converge: the node
stays on the losing branch with that branch's balances.
Bootable is not consistent, and we do not present the
fail-closed refusal as recovery. This defect is ours, it is
measured, and it is the main open item in this design.

**What does work on the failure side:** a rebuild killed
mid-replay (SIGKILL 4 s in) leaves blocks and accounts
byte-identical with the prior head intact, and a boot with
an invalid rebuild directive is refused with the database
unchanged. The prior head is never corrupted. But no
in-protocol mechanism in our tree resolves the parked
follower; that is the gap the next paragraphs measure.

**Recovery, measured to a verdict (2026-12-08, record
`lab-2026-12-08/item7-follower-recovery.md`).** The defect
above was re-verified on a fresh instance (RPC converges
to the winning head while the database keeps the losing
branch — held 300 with the losing draw against the
winner's held 250; parity false at four layers), and every
candidate recovery path was then run:

- *Plain cold restart* fails closed, with the engine's own
  message: "committed anchors disagree: committed tip
  `0c51a4557db5…` is not the one the last commit record
  names (`f5d994cc5471…`)". The message names the discard
  remedy; we tested it.
- *The discard restart, plus one more block:* the node
  boots on the losing branch, and after the proposer mines
  a further block (head 7) its persistent state still
  holds the losing branch — parity false at all four
  layers. The discard path does not heal as the chain
  grows. It is a trap, and we say so.
- *The operator resync:* park the data directory, boot a
  fresh one (genesis only) against the winning branch.
  The node serves the proposer's head (7, `962035ef9fde…`)
  after 3.3 s of sync — but sync alone does not restore
  persistent state: its accounts are the genesis accounts,
  it holds no payout rules or events, and the offline
  recompute reads its canonical head as block 1. This is
  the same mechanism as the defect — sync-driven head
  adoption never reaches the persistent rows — measured
  now on a fresh node as well.
- *The resync, completed by the next block:* on the
  resynced node's next boot, the first block it applies
  through the normal path (head 8; a fresh 555 transfer,
  confirmed on the follower) rebuilds its state
  completely — accounts, rules (held 250, the winning
  branch's draw), and events byte-equal to the proposer's,
  canonical head (8, `66f63d673319…`) with matching state
  hash, and a block table that is exactly the canonical
  chain. The only residual difference in the comparison
  sits on the proposer's side: its table retains one
  orphaned row, the losing branch's block 5, which the
  resynced follower never had.

So the recovery procedure for a reorged follower is now
measured end to end — resync, then one block — and the
in-protocol gap it works around is exactly the defect
above. The port remains the fix; the operator path is the
measured remedy until it lands.

**Position on PR #255 (tklip).** #255's mechanism — isolated
replay into a staged store, published by a single-transaction
swap — closes this defect by design, and its direction is
the direction we adopt. It cannot be adopted as-is, for
three exact reasons, each measured or read from the diff
(record `lab-2026-12-08/item3-pr255-alignment.md`, diff
`item3-pr255.diff`):

1. **Base divergence.** #255 is built on main
   `eb29225258bf`. Our tree has no staged store at all; its
   rebuild writes directly into live state and its
   prior-head restore repairs memory only. A port must also
   confirm the replay snapshot carries the composition
   payout book and registry state.
2. **Different failure surface.** Our defect occurs in
   sync-driven head adoption, which never reaches the
   persistent rows. A port must route reorg-driven sync
   through the staged path, not only the local reorg call
   site.
3. **Different recovery semantics.** Our discard path
   revives the node on the losing branch — a silent
   split-brain, measured above. #255 has no such trap, and
   the port must not reintroduce one.

We have not verified the PR author's stated test count; we
cite the mechanism, not the claim.

---

## 7. Test matrix and two-node reproducibility

Native suite: composition regression **262 passed** at the
composition baseline; differential **144 against a baseline
of 136** (record `B01-COMPOSITION-RUN-2026-12-04.md` and the
7 Dec addendum). K-05 test set T1–T10 as specified in the
addendum (budget boundary, exact boundary, resume order, no
starvation, two-node determinism, restart mid-backlog, reorg
across a budget block, period rollover, deferred ≠ skipped,
regression). The split boundary set of §4 (239,674 /
239,675; 838,860 / 838,861; 1,677,722; maximum input;
remainder conservation) is now measured on both forms —
defect on the old, exact on the decomposed form (records
`lab-2026-12-08/item1-split-arithmetic.md`,
`lab-2026-12-08/item1b-decomposed-fix.md`) — and the same
holds for the locked 20% template's boundary set
(838,860 / 838,861; 1,677,722; maximum input), defect on
the shipped form, exact on its decomposed form (record
`lab-2026-12-08/item1c-template20-fix.md`).

Two-node reproducibility, all on one host, loopback, own
genesis, stated as that scope and no wider:

- K-01b composition trace: follower parity at all 18 steps;
  block-14 hash `6040a7ca…` identical on both nodes; cold
  restart of both processes, then a fresh 555 transfer
  propagated and confirmed on the follower.
- Combined lifecycle (2026-12-08): one continuous chain,
  head 0→18 — send, split, held allowance, partial spend,
  time-lock refusal, pacing-cap refusal, expiry refund sweep,
  restarts mid-lifecycle, insufficient-funds refusal at
  admission (`INSUFFICIENT_FUNDS`; balance 6,395, required
  1,000,009, accounts unchanged), rule update by re-offer
  and accept — parity at every non-reorg step; the reorg
  step is exact on the canonical chain and fails on the
  follower, as §6 states.
- The same lifecycle re-run with the decomposed clause of
  §4 installed (2026-12-08, record
  `lab-2026-12-08/item4b-lifecycle-decomposed.md`): one
  continuous chain, head 0→25 — every stage above passes
  again with parity after every step, plus a 300,000
  arrival settling exactly 210,000 / 60,000 held / 30,000
  on both nodes under the decomposed clause (the old form
  settles 42,227 for the first leg at that amount), and a
  closing offline state-hash recompute matching the head
  header on both nodes. The reorg step was not re-run in
  that item.
- **The February calendar, isolated and run** (2026-12-08,
  records `lab-2026-12-08/item6-february-boundary.md` and
  `lab-2026-12-08/item6b-february-twonode.md`). The period
  arithmetic: a 31st anchor clamps to February's real last
  day — the 28th in 2027, the **29th in leap-year 2028** —
  and returns to the 31st the next period, from January and
  March anchors alike; boundary instants belong to the new
  period with no gap or overlap; a settlement window of
  exactly February's 28 days is accepted and one second
  longer is refused. The apply path, at exact-second
  timestamps (20 of 20 steps as expected): fires at
  2027-01-31, 2027-02-28, 2027-03-31, 2027-04-30,
  2027-05-31; no fire one second early, no second fire one
  second late; in the leap year, no fire on 2028-02-28 and
  a fire on 2028-02-29; a rule whose last period ends
  exactly on the boundary instant
  (`end_period_index = 1`, period [2027-02-28, 2027-03-31))
  is inert at 2027-03-31T00:00:00Z itself. Two live nodes
  under controlled wall time then executed the same
  calendar: 11 of 11 phases as predicted, parity at every
  layer after every phase — including the live measurement
  of skip semantics: after a ten-month gap with no blocks,
  the rule fires exactly once, for its then-current period,
  and the skipped periods are not caught up.
- Independent corroboration: our K-01b numbers were
  reproduced by another participant on this issue with zero
  failures (#34, comment 7463386493). We cite it as
  corroboration of the numbers, nothing more.

Not run, stated exactly: a refund to the sender conditioned
on the recipient being offline (this design has no such
path — the refund is a block-end sweep to the rule owner);
cancellation of an installed payout rule (no such
transaction exists in the composition tree).

---

## 8. Open issues and decisions requested

Open issues, in order:
1. Follower reorg recovery (§6) — the in-protocol defect
   is unchanged and remains the port of the staged
   replay/swap approach, with the three named differences.
   What changed with this filing: the recovery question is
   no longer open. The operator path (resync, then one
   applied block) is measured end to end, and the two
   in-protocol paths are measured failures with their
   mechanisms named — the discard restart above all, which
   must not be mistaken for recovery.
2. Split arithmetic (§4) — closed as evidence: the
   decomposed form is proven at clause level for the
   composition clause and for the locked 20% template, and
   end-to-end in a two-node lifecycle with a 300,000 split.
   What remains is landing it in the shipped texts — a code
   change, not a measurement.
3. One production block apply stepping 128 real composition
   clauses — **closed**: run three times, §5; the derived
   figure it replaces is withdrawn in favour of the
   measurement.
4. Month-boundary period case — **closed**: isolated and
   run at three levels, §7, including leap-year February
   on two live nodes.

Decisions requested from the maintainer:
1. Approve the registry-first interface (§3), or name the
   change required.
2. The sweep budget value: 128 is our design's figure; the
   mechanism does not depend on the value.
3. The budget unit: stepped due rules, as proposed —
   counting owners scanned instead would spend budget on
   rules that are not due, and we do not propose it.
4. Deferral across a period boundary loses the deferred
   period (the same rule that already applies to a period
   that sees no block — measured live in §7's February run).
   Accepting it keeps the due test as it is; pinning a
   deferred rule to its period is a larger change and is
   not part of this design.
5. Cursor placement: inside the payout book's root and
   snapshot rows, as proposed — the smallest change that
   makes it consensus state.
6. The decomposed share form (§4) as the required shape for
   share clauses, ours included — now proven on the engine,
   not only specified.

---

## 9. Differentiation — what others have proven on
## Bounty 01, what we have proven, where the measured
## difference is

Claims are marked as claims. Everything attributed to us
names its record above.

| Participant | What they have proven (measured, public) | What remains claim or gap | Where our measured record differs |
|---|---|---|---|
| clHODL | The most explicit bounds statement among rivals (#34, 7486299444); a per-block cap design (16/block) in PR #178 | The payout path he cited does not exist on main — his own correction (#34, 7451447843): it lives only in the unmerged PR #178 machinery, and that PR's own shape validation rejects his texts (width `None` across the i200–i225 / o200–o228 band), so a screen pass is not installability. PR #178 unmerged; its cap is a proposal, not engine behaviour | Our payout path is measured on two live nodes, and our 128 bound is enforced in code with a consensus-state cursor — a bound that runs, not a bound that is stated |
| marox-cyber | The strongest public evidence culture among rivals; found the bv[24] wrap class (§4) | Fresh-node catch-up by live sync failed in his hands, by his own statement (header-sync stall, #34, 7464745391); his published trigger design does not cover the offline-refund case | On the wrap: we confirmed the class against our own clause, measured our own boundary, and proved the decomposed fix on the engine (§4) — the defect is closed in our design, with the regression to show nothing else changed |
| jimb000o | Design breadth across the programme | His evidence is mostly private, by his own admission (#34, 7411237693); no code pushed publicly; no two-node record | Every figure in this document names a run record; our two-node parity and lifecycle runs are reproducible from the records |
| Jayanng | — (on Bounty 01) | On Bounty 01 he is an announcement (#34, 7493277166) — no text, no run yet; the announcement claims calendar semantics across a February boundary, which no published run of his shows | Our February case is not announced but run: the period matrix, the apply path at exact-second boundaries, and two live nodes across Feb 2027 and leap Feb 2028 (§7) — filed with the design |
| tklip | PR #255: a real staged-replay mechanism (§6), read from the diff | No presence in the issue discussions; the PR is unreviewed under the same rule; his stated test count is his statement, which we have not verified | We measured his mechanism against our own defect and named the three exact differences a port must close (§6) — the comparison is in this document, with numbers |

The difference, in one paragraph. Every rival above is
strong somewhere we are not: clHODL's bounds prose is more
explicit, and marox-cyber's evidence culture is the one we
measure ourselves against. What no rival record currently
shows, in one place, is the combination this document files
for Bounty 01: a payout composition measured on two live
nodes with an enforced per-block bound, its saturated block
measured with the real clause in the loop, its calendar
executed across February on live nodes — and, filed with
it, the two defects we found in our own work, each with its
boundary measured: the follower recovery failure (§6), its
fix direction named and its operator recovery path now
measured; and the split wrap (§4), its fix **proven on the
engine** — exact across the whole bv[24] domain, identical
to the old form everywhere the old form was right. We would
rather file our defects with numbers than have them found
without them.

— forkproven
