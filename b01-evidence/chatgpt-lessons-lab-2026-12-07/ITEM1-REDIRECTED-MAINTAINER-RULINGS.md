# Item 1 (redirected 2026-12-07) — B01 after the maintainer's rulings

**What changed.** The original Item 1 asked whether the
composition clause fits the shared-spec budget; its report stands
as `ITEM1-B01-BUDGET.md` (re-measurement on current main + the
live trace re-run, verdict PROVEN, residue = the seeded-units
question). The maintainer (andrei-idni) then answered the
underlying questions on issue #34, comment 7484968294
(2026-12-07T14:21:59Z, checked against main eb29225), and Item 1
was redirected: audit our own texts against his rulings, confirm
from main's code where our clause lands, and produce the bounds
statement he named as the open point. Code references below are
to the local main copy `chk-main` at head `4220e83` — the same
main line the maintainer checked, at a later head.

## (a) Audit of forkproven's texts

Texts audited: `DESIGN-B01-INTERFACE-2026-11-27.md`,
`B01-COMPOSITION-RUN-2026-12-04.md`,
`ADDENDUM-34-K01B-K05-FINAL-2026-12-07.md`,
`b01-budget-note-2026-12-06.md`, and the docs on branch
`b01-revision-2026-12-02`.

**Does our text use the i200–i225 / o200–o228 band? No.** Zero
occurrences of any stream in that band in any text above (grep
over the band in all five sources). Per ruling 2 we therefore owe
a complete stream map of our own. The map our composition
actually uses, measured from the canonical clause text itself
(every mention typed, one width per stream):

| Stream | Width | Role in the composition |
|---|---|---|
| i1 | bv[24] | gross amount of the triggering event |
| i5 | bv[64] | block timestamp |
| i26 | bv[24] | book fact fed by the node |
| i30 | bv[16] | book fact fed by the node |
| i31 | bv[24] | book fact fed by the node |
| i32 | bv[64] | book fact fed by the node |
| o20–o22 | bv[24] | leg amounts (recipients 0–2) |
| o23–o26 | bv[24] | further leg / book outputs |
| o37 | bv[24] | fire verdict (1 = fire) |

The locked percentage-route template the clause is seeded
alongside reads only i1 (bv[24]) and writes o20–o22 (bv[24]).

**Does our text state that map, with widths? No.** The 27 Nov
design names the input map functionally — "i1 gross, i2 owner
balance, i3 executor, i5 block timestamp, i12 owner, i13 payer
(per-sale) — as today"; outputs "the leg count and legs as today,
plus a fire verdict for triggered evaluations" — but publishes no
width table, and never lists the book-fact streams
(i26/i30/i31/i32) the shipped clause actually reads. Widths exist
implicitly inside the clause text; the design text does not state
its own complete map. A real gap against ruling 2; the table
above is its content.

**Does it state its transaction? Yes.** Part 1 of the design:
"Extend the clause lifecycle that registers o5 today — declare a
clause in a rules transaction, or accept one through `rule_offer`
— to the payment streams: o24 (payout) and o29 (grants)", and
"`payout_rule_install` then *requires* a registered clause for
`(owner, 24)` at admission… Install still carries no clause text;
registration and installation are separate acts, each
owner-signed."

**Does it state its screen? By name, not by value.** "Same
screens on every path: `canonicalize_clause_v1` / `clause_body_v1`,
the build check (`sender_policy.clause_builds`), the rule-change
guard, one clause per `(owner, stream)`,
`FORBIDDEN_CLAUSE_OUTPUT_STREAMS` unchanged." Costs section:
"Clause evaluation is bounded by the frozen clause bounds
(`MAX_CLAUSE_COMPARISONS`, `MAX_CLAUSE_DEPTH`)". No numeric
screen value appears anywhere in our texts. The frozen values on
main: `MAX_CLAUSE_COMPARISONS = 32`, `MAX_CLAUSE_DEPTH = 32`
(consensus/rule_offers.py), `MAX_OFFER_RULE_BYTES = 8,192`.

**Does it state its limits? Only one, and only for stepping.**
The 27 Nov text states no numeric limits of its own. The one
numeric execution limit our lane has stated is the revision's §3,
quoted in the 7 Dec addendum: "Per block: the clock sweep fires
at most 128 rules, in canonical rule-id order…" — since enforced
in code as `MAX_CLOCK_STEPS_PER_BLOCK = 128` (see (c)). No
build-side numeric limit (bytes, nodes, depth) is stated in any
of our texts. That absence is exactly the open point ruling 3
names; (c) fills it.

## (b) Where the clause lands on main: the clause registry

Confirmed from main's code (`chk-main` 4220e83):

- **Offer accept → registry.** `RuleOfferBook.submit_decision`
  (consensus/rule_offers.py): on accept,
  `self.accepted_clauses[(decision.actor_pubkey, target)] = body`
  — a `ClauseRegistry` (consensus/clause_registry.py), persisted
  through its own storage plan. The text is never appended to
  the shared spec.
- **Apply keeps the two apart.** In consensus/engine.py's rule-op
  handling, a text claimed by `_apply_o5_clause_routing` is — in
  the code's own comment — "Registered in the clause registry,
  not accumulated." Only unclaimed texts proceed to
  `counts_toward_shared_budget` + `screen_shared_rule_budget`
  and then into the application-rules accumulation.
- **Admission mirrors it.** consensus/admission.py:
  `counts_toward_shared_budget` (a text counts unless it writes
  o5) gates the only budget-screen call site; `SharedRuleLimits`
  is asked only of accumulated texts.

So: **a clause accepted from an offer lands in the clause
registry and never enters the shared spec, and the
SharedRuleLimits budget (10 rules, 80 nodes total; 32 nodes /
depth 8 / 1,024 bytes per rule) is not asked of it** — ruling 3,
verified in code.

Two qualifications, stated plainly:

1. **On current main the payout clause cannot be registered yet
   at all.** `ALLOWED_TARGET_STREAMS = {5}` (o5 only, width 24)
   in consensus/rule_offers.py. Extending the lifecycle to o24 /
   o29 is Part 1 of our design — the bounty interface itself,
   per ruling 1. The registry landing above is what the clause's
   path *would be* under that interface, and it is the path the
   o5 policy clause takes today.
2. **Our prototype's registration-time seeding is the model
   ruling 3 prices — and it fails the price.** The composition
   prototype (§1a of the stage-B work) seeds the canonical unit
   into the application-rules accumulation at accept time;
   Item 1's live re-run measured it: `application_rules`
   627 → 2,047 chars at S2. Under ruling 3, a design that puts a
   unit into the shared spec at registration is asked ALL of
   SharedRuleLimits for it, and our unit — 139 nodes, depth 15,
   1,419 bytes canonical, seeded total 154 nodes with the
   template — exceeds every one of those limits (32 per rule,
   depth 8, 1,024 bytes, 80 total). So the seeding step cannot be
   the design's registration story under the ruling. The design
   text itself (27 Nov) is registry-first — "The registry is the
   interface: if a clause is registered for `(owner, stream)`,
   the node will step it at that stream's trigger points" — and
   does not seed. The seeding was a prototype mechanism to make
   trigger points step the clause on the current engine; under
   the ruling it has to be replaced by stepping from the
   registry, and the bounds for that path are (c).

## (c) Bounds statement for our path (the registry model)

What bounds a build, and what bounds a step, on the path our
design states — a clause registered in the clause registry for
(owner, stream), stepped by the node at that stream's trigger
points. All figures measured 2026-12-07 in this lab (Item 1
facts: `item1-measure-facts.json`; K-05 record:
`gap-widen-2026-12-07/B01-K05-ENFORCEMENT.md`).

**A build is bounded by the clause screens, and our clause sits
inside every one of them:**

- Bytes: canonical clause **1,419 bytes** (1,418 raw) against the
  offer screen `MAX_OFFER_RULE_BYTES = 8,192` — 17% of the cap.
- Comparisons: **31** against `MAX_CLAUSE_COMPARISONS = 32`. The
  clause passed `screen_clause_structure` on the production
  lifecycle (composition tests; live trace S1/S2).
- Depth: the clause screen's own bound is `MAX_CLAUSE_DEPTH =
  32`, and the clause passed it. (The figure 15 sometimes quoted
  for this clause is its node-tree depth under the *shared-spec*
  counter `parse_rule_unit` — a different measure, on a path this
  design does not take.)
- Nodes: **139** by `parse_rule_unit`. The registry path sets no
  node limit; the figure is stated for the record, and it is the
  reason the seeding model in (b) fails while this one is not
  asked the question.
- Shape: one clause per (owner, stream) (registry invariant);
  `FORBIDDEN_CLAUSE_OUTPUT_STREAMS = (0,1,2,3,4,6,7,8,9)` — our
  clause writes o20–o26 and o37, none of them forbidden. Target
  stream o24 at bv[24], the width the registry fixes for its one
  current target (o5).

**A step is bounded by count, over structurally bounded
evaluations:**

- Per block, the clock sweep fires at most **128 rules**
  (`MAX_CLOCK_STEPS_PER_BLOCK = 128` — our revision §3's figure,
  enforced and measured 2026-12-07: 300 due rules settle
  128 / 128 / 44 across three blocks, every rule exactly once,
  the deferral cursor held in consensus state and surviving a
  cold restart mid-backlog).
- Per-evaluation cost, measured on this lab machine: the full
  composition trace — 14 block applies including registration,
  installs, and the arrival + clock evaluations of this 139-node
  clause with their settlements — completes in **1.97 s**
  in-process on the native engine (pytest call duration,
  `test_stage_b_composition_trace_native`, re-run today); the
  clock-refund scenario completes in **2.63 s**. The K-05
  saturation test (300 due rules over 3 blocks, the owed-closers
  harness) took **41.36 s**, ≈ 0.14 s per stepped rule including
  block apply and bookkeeping. These are measurements, not a
  protocol bound: the bound the design claims is the count bound
  (128) over clauses whose evaluation is structurally bounded
  (≤ 32 comparisons) — in the addendum's own words, "a bound on
  the number of evaluations per block, not a bound in seconds."
- The other triggers are bounded per transaction: a submitted
  execution or an arrival credit fires each matching rule at
  most once, and arrival legs are bounded by the credit itself
  (addendum: "The budget bounds clock-sweep steps only… they are
  already bounded per transaction").

**How this differs from marox-cyber's v9 answer — and why the
difference is in kind, not in numbers.** marox answered the same
open point on #34 three minutes after the maintainer's comment
(comment 7485052537), and his answer is a small-clause
admission-screen bound: a v9 text registered as an o5 clause,
stated (as he reports it) at 593 bytes, 9 comparisons, depth 3,
writing o5 only, bounded by the clause screens — max 32
comparisons, 32 paren depth, 8 KiB text, ~3 ms per small
evaluation, max 64 transfers per transaction, one clause per
(account, stream), o5 excluded from RULE_BUDGET. He takes no
i200 band either. Those figures are his; they are not ours, and
nothing below borrows them.

Our numbers, all measured on our own path, are of a different
scale and a different kind:

| | marox v9 (his statement) | our composition (measured here) |
|---|---|---|
| Text size | 593 bytes | 1,418 bytes raw / 1,419 canonical |
| Comparisons | 9 | 31 — one below the 32 cap |
| Depth | 3 (paren) | 15 by the shared counter; passes the clause screen (max 32) |
| Nodes | not stated | 139 |
| Writes | o5 only | o20–o26 + o37 (payout legs + fire verdict) |
| What the bound covers | admission screens on a minimal clause | enforced settlement bound + measured step cost at composition scale |

Three differences matter:

1. **His bound is admission; ours is enforcement.** Passing the
   clause screens is only the build half of our statement, and
   our clause sits at 97% of the comparison cap (31/32) — near
   its ceiling, stated plainly, with the byte cap at only 17%
   (1,419/8,192). The step half of our statement is not a screen
   at all: it is the 128-per-block settlement bound, enforced in
   code and measured (300 due rules settling 128/128/44,
   exactly once, cursor in consensus state). A minimal o5 clause
   never exercises that bound; the composition does, on every
   clock sweep.
2. **His evaluation figure is per small evaluation; ours is
   measured on the heavy clause on the live path.** The full
   14-block composition trace — registration, installs, arrival
   and clock evaluations of the 139-node clause, settlements —
   completes in 1.97 s in-process on the native engine; the
   saturation run steps 300 rules at ≈ 0.14 s per step including
   block apply and bookkeeping. Those are measurements of *this*
   clause at *this* scale, not of a 9-comparison policy text.
3. **His text is an o5 policy clause; ours is the payout clause
   the bounty is about.** The registry landing in (b) is shared
   ground — one clause per (owner, stream), and the clause
   registry excluded from the shared budget — but only our text
   exercises the payment interface: multi-leg settlement, held
   balances, clock sweeps, arrival composition. A bound that
   covers only the admission of a small clause does not cover
   that; ours is stated against the composition that does.

So the maintainer's open point now has two answers on record,
and the window to be "first to close it" is contested. Ours is
not the smaller or the first one; it is the one measured on the
composition itself, at the scale the composition actually has,
with the step bound enforced rather than merely screened.

## Verdict for the redirected Item 1

**ANSWERED, with one design consequence.** (a) Our texts do not
use the i200–i225/o200–o228 band, do not state a complete stream
map with widths (the measured map is tabled above), state the
transaction and name the screens, and state no build-side limits
and exactly one step limit (128). (b) On main, an offer-accepted
clause lands in the clause registry and never enters the shared
spec — code paths named — so SharedRuleLimits is not asked of
it; but our prototype's seeding step is precisely the model the
ruling prices, and at 139 nodes / depth 15 / 1,419 bytes it would
be refused under that price. The design text is registry-first
and survives the ruling; the prototype's seeding mechanism does
not, and replacing it with registry stepping is now a stated
design obligation, not an open question. (c) The bounds statement
the maintainer named is produced above, with measured numbers.

Nothing was posted or pushed; lab only.
