# Bounty 01 programmable payments — consolidated design (forkproven)

One text. This file states the final state of the design as of
2026-12-10, consolidating the revision response (comment 7582763120)
and supplements 1–8 (7584079382, 7584736271, 7586042306, 7586419742,
7586879153, 7587982383, 7588271548, 7588591307) on issue #34, plus
six statements closed by a further internal audit recorded here for
the first time (section 12). Where this file and an earlier comment
conflict, this file wins. Every claim below points at the comment
and the measured record behind it (section 14). Numbers are exact
from those records; proposals are labelled proposals, and nothing
unmeasured is claimed as measured. No approval is claimed; no
implementation pull request is opened before a design decision.
This is a living file: it is updated in place as the design is
audited, and every update is announced in a comment on the issue
stating what changed, so no update is silent. The first announced
update is section 12.7–12.12 and the appendix, added the same day
after a further audit of our own definitions (index comment
7590301510). The second announced update is section 16, added the
same day after three further internal audits; where section 16
conflicts with earlier sections, section 16 wins. The third
announced update is section 17, added 2026-12-11 after ten
further internal audits; where section 17 conflicts with earlier
sections, section 17 wins.

Base: main `569b09de`. Evidence branch `b01-evidence-2026-12-09`;
rebased tree branch `b01-implementation-569` (base `569b09de`, head
`4cf1d00f`). Regression over the seven payout/B01 test files:
43 passed, 3 skipped, identical from supplement 4 through 8; on
the combined second-update tree (seven payout/B01 files, the new
packet-shape file, and the miner wake file) 70 passed, 3 skipped,
2 calendar-flow failures by the 208-period horizon refusal,
stated in section 16.6 — not hidden, not test-edited. On the
third-update built tree, the full payout, B01, and K-05 test
files: 125 passed, 27 skipped, 0 failed, including 16 new
closure tests, 10 new payee-completeness tests, and both
calendar-flow tests, stated in section 17.12.

## 1. Model: policy in the rule, machinery in the node

Changeable by re-offer/re-install without changing the node: caps,
time-lock threshold, end condition (final period, max fires, or max
total), period anchor and kind, settlement-window bounds, and
recipients (re-pointing needs the destination's signature, proven on
the node). Not changeable by a rule: the 31st-to-last-day calendar
clamp, the refund sweep as a mechanism (the clause only decides the
verdict), the sweep, the meter, the cursor, book-fact feeding, and
the fee model. Stated plainly: this design has node-side machinery —
book, sweep, calendar; every policy value lives in the rule. A strict
"no node code beyond the engine" reading is not met if that is what
is required. (Revision §1; 7582763120.)

Clause outputs become transfers only through the payout staging
branch. Legs settle in the block-end sweep of the same block apply,
debited to the rule owner from the owner's own settlement, bounded by
install-term caps and the 128-step meter. Clock steps are fee-free
and debit no account; signed interactions (install, remove,
submitted execution) pay main's fee — o9 = 10 per evaluation step,
capped by the signed `fee_limit`, to the block proposer.

Book facts fed by the node, overwriting any custom input:
`i26` amount settled in the current period (bv[24]), `i30` trigger
kind (1 arrival, 2 submitted, 3 clock; bv[16]), `i31` held balance
remaining (bv[24]), `i32` total drawn from held, all periods
(bv[64]). Custom input is never an input to payout evaluation and
cannot touch `i26`–`i32`; another sender can only trigger arrival
evaluation by sending a credit, choosing its own credit amount, not
the split, caps, or recipients. (Revision §2.)

Clause screen: a body writing only `o20`–`o37` with `o20` present is
one logical clause filed under `o24` (o20 count, o21–o36 pairs, o37
verdict, o29 grants); any other body must write exactly one output
stream, not forbidden, in the allowed-target set (`{5}` on main;
extension to `{5, 24, 29}` with a payout-family rule is a requested
interface decision). Three screens bound cost together: 8,192 bytes
(admission bound; 8,042 admitted and seeded, 8,268 refused at
offer), 32 comparisons, depth 32. Our clause measures 1,809 bytes,
31 comparisons, depth 9. The screen does not check output width, but
a width conflict is refused at offer; the boundary is disjoint bands
or unified widths. (Revision §2.)

Fee-query map for signed payout interactions (code-read): one
fee-query step with i1 = 0, i2 = sender parent balance, i3 = i4 = 0,
i16 only while the cooldown stream is active, i5 = timestamp,
i12 = sender; custom sender input merges last and can move only the
presenter's own fee, debited from the presenter under `fee_limit`.
Payout evaluation feeds {i1, i2, i3, i5, i12, i26–i32}, never i16 or
i18–i25, in either activation state, so a clause reading them reads
an unfed stream deterministically on every node. (Supplement 5 §3.)

## 2. One rule, one held balance, no cancel

One rule holds one held balance with one end condition. The book
records per rule: period index, spent in the current period,
settlement ids, total spent, fires, held, total drawn from held. A
second feed in the same period is refused its legs once the period
cap is spent (measured: second credit +101, recipient +0). Held
shares from different arrivals are not tagged with separate
deadlines; one end condition governs the whole held balance. A
per-arrival deadline inside one rule would be a held sub-ledger; it
does not exist in this design. There is no cancel transaction;
removal is the only end path, refused while `held > 0`.

Held starts at 0, is funded only by a settlement leg naming index
255, from the owner's own settlement, under the same caps as other
legs. It ends only by verdict-2 automatic refund (measured 300/300,
full held refunded, fee-free), owner-signed draw-down, or the rule's
single mandatory end condition. A rule without a clock need not have
an end condition, and a clause that never draws locks held for the
rule's life. Proposed default, not implemented: bounded holding with
a hard consensus deadline of 52 weekly periods from first funding,
then refund to origin by the same fee-free sweep. (Revision §3;
supplements 1 and 5.)

Replacement over held, closed and measured: before the fix,
replace-install over held = 300 raised `BlockchainBug: Supply not
conserved` block-wide and the 300 vanished. Now the install branch,
before the lock-consent check, refuses replacement while held > 0 —
"the installed rule holds a balance; replacement is refused while
it holds funds" — receipt `payout_not_installed`, block applies,
held intact. Unconditional; admission unchanged, mirroring removal.
Trade-off: an owner with held > 0 cannot change terms until held is
drawn or refunded to zero. (Supplement 5 §1–2; 7586879153.)

Arrival legs do not chain: a leg paid to an account with a clause is
not an arrival there. Ordinary credits enter `arrival_credits`;
payout legs never do. Proven on the node for the route case and for
clock-only and submitted-execution recipients. (Revision §5.)

Order inside a block: the transaction loop, where arrival and
submitted settle; then the rule-change release sweep, at most 8;
then the block-end clock sweep, at most 128. A rule installed in
this block's loop can step in the same block's sweep if due. It is
not "no step in the install block". (Supplement 7 §5.)

## 3. Clock, refusal, insufficient balance

Amendment A4 (refusal consumes the due point, `missed:` id,
`clock_retries`, 208-period horizon) is integrated into the same
tree supplements 6-8 cite, measured before/after; the full
statement is section 16.5, which replaces the earlier
tree-separation note. What a payee holds
after a missed period: the held balance, the next period's payment,
and the end-condition refund. A refused settlement leaves the
arrival credit whole with the owner. (Revision §4.)

Insufficient balance is a distinct verdict, integrated in the same
tree the later supplements cite. The step returns distinctly from
rule-condition refusal, the occurrence marker is preserved, no due
point is consumed, no `missed:` record is written, the period stays
due, and funding later in the period fires it late in the funding
block. Re-stepping while unfunded counts against the 128-per-block
meter. The arrival path writes no signal. Record form, decided:
signal only, no structured verdict record — the id
`insufficient:<rule>:<period>` sits in the settlements list, written
once per period, root-covered through the row leaf's settlements
root, never pruned. No money moved, so there is no payment to
record; a verdict record would eat one of the 512 record slots, and
at 511 records the funded firing the signal announces would then be
refused at the cap. The attempted amount is not recorded and the
payee read shows nothing for a signal. Measured on the integrated
tree: signal once, records/fires/spent 0, period still due, root
changed, snapshot/restore root equal; funded firing settles late,
record paid 5,000 in block 23; at 511 records the signal takes no
slot and the firing settles as the 512th record. (Supplements 1
and 8; 7584079382, 7588591307.)

Bound: one native evaluation per block per unfunded due rule until
funded or period roll, inside the meter, cursor deferring above
128, rule life capped by the 208 horizon. A period never funded in
is lost by period roll, with the `insufficient:` signal as its
record.

## 4. Admission and the resident-clause cap (proposal)

A built clause lives only in live worker memory; persistence is text
only, and every fresh worker rebuilds. Replay of 16 resident clauses
took 812.8 s, cumulative build 947.9 s, cumulative build of 128
distinct clauses did not finish (9 of 128). Per-step cost rises with
resident distinct count: 0.021 s at 1 clause, median 0.884 s replay /
1.332 s build at 16. Admission replays the full session; replay cost
rose with accepted-clause population (406 entries / 17.2 s, 686 /
26.0–56.0 s, 706 / 25.2–63.8 s) until the 60 s admission budget
(`ADMISSION_TIMEOUT`) ran out around 200 accepted clauses: 300
offers confirmed twice, accepts aborted at 200/300 under heavy
shared-cell contention (load about 9 on 1.5 CPUs). Idle-machine
replay time is not measured and not claimed. Pending offers are
capped at 16 per offerer on main. (Revision §5, §7.)

Population/build-cost curve, 35 trials, one clause shape (1,809
bytes, 31 comparisons, depth 9), cold construction median/p90:
N=1 1.31/3.10 s, 2 3.59/13.09, 4 14.89/30.30, 8 74.23/160.29,
12 296.22/390.65, 16 597.85 (n=1), 24 timeout at 480 s with 13 of 24
seeds landed. Warm is not usefully cheaper than cold. Peak RSS
median 218 MB at N=2; plateau about 1.13 GB at N≥8. (Supplement 2;
7584736271.)

Proposed v1 cap: **2 distinct resident clause texts, aggregate** —
the largest population whose cold-build wall p90 is at most 30 s
(half the admission budget) with peak RSS under 70% of the memory
budget, by a rule declared before the curve ran. N=4 fails that rule
by 0.30 s (p90 30.30 s, no margin); under a median or CPU-time rule
the boundary case supports 4, stated openly for the maintainer to
choose. N=8 fails every trial by more than 5x. The cap is aggregate
over distinct texts whatever the owner; identical texts are cheap
and not priced by this curve. Lifecycle, proposed: a text occupies
its slot while at least one installed rule uses it, from install,
not first step; replace/remove of the last rule using it frees the
slot; identical texts share one slot and are not rebuilt; a third
distinct text is refused at install, fail-closed and named, until a
slot frees; no expiry, so the first two texts can hold slots
indefinitely. A failed install consumes no slot, but its build was
already paid by the presenter under `fee_limit`; node-side cost per
attempt is one screen, about 0.08 ms measured, plus one build,
bounded per block by the loop rows — a build flood is priced per
attempt, capped per block, and cannot consume slots. The cap remains
a proposal for the maintainer to accept or reject, in every
supplement since. (Supplements 2, 5, 7, 8.)

Three bounds, three axes, not one cap: resident population cap,
admission-work bound, per-clause shape screens (8,192 bytes, 32
comparisons, depth 32).

Bounded live drain, measured: 64 due rules, three independent runs,
offers/accepts/installs 64/64/64, settlement 64/64 in the first drain
block, 0 new in the second, 0 duplicates or unresolved,
proposer/follower parity exact, settled state hash identical across
runs. Settle block 4.60–7.33 s; worst single admission send 26.29 s
inside the 60 s budget, about 2.3x margin at population 64 under
recorded contention. The clause was identical (distinct texts = 1),
so this prices the admission-replay axis only. No 300 claim; the
binding population between 64 and 200 is unmeasured. One harness
self-offer incident is preserved in the records. (Supplement 3;
7586042306.)

## 5. Book, meter, scale, delay

Book cap 4,096 rules, one rule per owner. Admission refuses a new
owner at a full book; non-due rules have no mandatory end condition,
expiry, rent, or eviction, so 4,096 inert rules lock out new
registration until owners remove. That lockout is stated, not
hidden. (Supplements 5, 6.)

The clock sweep steps at most 128 due rules per block, resumed by a
persisted cursor, deferral never skipping. The meter is a separate
block-end budget the transaction loop cannot consume, so an arrival,
submitted, or release flood cannot lower the clock floor below 128
attempts per block. A refused, insufficient, or malformed due rule
consumes one attempt and the cursor advances past it: rotation, not
head-blocking (simulated: 256 due, first 128 refusing every block —
block 1 attempts 128 serves 0, block 2 serves the other 128).
Resume is lexicographic — first owner after the cursor key, present
or not — closing a head bias when the cursor owner was removed.
Order is owner order, not due-time order, a stated choice bounded by
ceil(N/128) blocks. (Supplements 6, 8.)

Intended scale, stated: at most 4,096 accounts with a clock rule
sharing at most 2 distinct resident clause texts as proposed. A
small bounded scale chosen as the bound, not a claim of 100,000
accounts. Delay: N simultaneously due are served in ceil(N/128)
blocks — 64 in 1 block (drain-measured), 512 in 4 blocks, about
2 minutes, full book 4,096 in 32 blocks, about 16 minutes at
30 s/block. Per-block cost at the cap is measured: slowest step
median 0.0579 s, worst metered block 7.41 s; evaluation 0.09 s/step
at 2 resident texts, so a full sweep is about 11.5 s of evaluation.
Boot and read at a full book: snapshot rows 3,801,111 canonical
bytes before the `held_delta` field (3,911,703 with it, section 12),
restore median 0.063 s, restore plus cold root 0.164 s, payee scan
0.046 s, due-scan 0.051 s. Sustained clock floor 128 attempts/block
x 2,880 blocks/day = 368,640 attempts/day theoretical, bounded in
practice by the book, each rule's horizon, and the 512-record
lifetime cap: the sustained settlement rate is cap-bound, not
meter-bound. (Supplements 6, 8.)

## 6. Submitted pays-once

The node derives the book key `submitted:<executor>:<raw id>`,
executor the signing sender; a presenter-chosen id alone is never a
key and cannot collide with the clock or arrival namespaces.
Submitted keys are never pruned; bound fail-closed at 512 submitted
settlements per rule installation, the 513th refused with the cap
named. Pruning removes arrival keys only, oldest first, keeping 512.
Clock-family keys (`clock:`, `missed:`, `insufficient:`) are bounded
by the rule horizon and never pruned. Raw settlement id capped at
128 characters at parse time (128 accepted, 129 refused). Measured
before: cross-presenter squat burned a legitimate id, prune replay
settled again after 600 settlements (spent 601 to 603), namespace
squat burned `clock:<rule>:0`, an arrival flood pruned the clock
key. After: squat fails, replay refused, clock key intact after
flood, snapshot root identical. Trade-off: pays-once is per
(executor, id) — a clause admitting two executors pays twice inside
caps and declared recipients; an owner wanting one named presenter
checks the executor input (i3) in the clause. Reinstall resets the
key set, after held reaches zero. (Supplement 4; 7586419742.)

## 7. Payment record, proof, payee read

Every settlement writes a structured record into the rule's book
state, beside the settlements list, root-covered and serialized
with the book:

```
{"id": <settlement id>, "block": <block height>,
 "legs": [[recipient, amount], ...],
 "verdict": "paid"|"skip"|"refund", "held_delta": <signed>}
```

Written at the one book site for clock (paid, skip, refund),
arrival, and submitted. Held legs name `held:<rule_id>`; draws out
of held carry signed `held_delta`, negative out, measured -300.
Bound fail-closed: at most 512 records per rule installation, never
pruned; at the cap a new settlement is refused with the cap named
instead of an old record being forgotten. That caps total
settlements of any kind at 512 per installation — a weekly clock
rule reaches it in about 9.8 years, a busy arrival route much
sooner — until reinstall. Pays-once is separate and unchanged; a
settlement refused at the record cap pays and records nothing, so
the bound never reopens a payment. Measured: clock 500 block 21,
arrival 500 block 22, submitted 300+200 block 23, root changed at
each settlement, record sizes 223/167/372 canonical bytes, restart
and database round-trip root/record/read identical, skip and refund
verdicts recorded, 512 settle and the 513th refused by name.
Movement coverage: legs to declared recipients recorded as paid, no
redirection exists; remainder none exists; fee to
beneficiary/proposer is not in the record (the presenting or
crediting transaction's standard fee; clock firings fee-free),
stated; arrival gross is not in the record, legs only; skip consumes
one of the 512. Dust: leg amounts positive by construction, at most
4 legs, one record per settlement, a 1-unit record measures 177
canonical bytes, no per-record fee. (Supplements 6, 8.)

Root shape, final: a two-level Merkle root. Each record leaf commits
owner, rule id, index, and the canonical record; each rule's records
root and settlements root are committed in its row leaf with the row
fields; the book root is the Merkle root of row leaves bound with
the sweep cursor, domain-separated throughout (SHA-256, odd leaf
promoted, fixed empty root). No header-format change, no new root
field. Hash mapping: records to per-rule records root to row leaf to
book root (`payout_rules_root`, omitted from mechanism metadata
while the book is empty, so a chain that never installs a rule
hashes byte-identically to before; no activation height) to
`consensus_meta_hash` to header `state_hash` to block hash. Every
recompute site funnels through the single `consensus_meta_hash()`.
Root recompute after one settlement at a full book: median 0.188 s,
cache invalidated per settlement, a named row in the block budget.
Remainders, not built: the DHT tau-state snapshot carries only rules
text and hashes, so a syncing node cannot reconstruct the book from
it alone and must replay or restore database rows;
`compute_checkpoint_hash` does not include the book, a
test/checkpoint path, named as an exclusion. (Supplement 8.)

Inclusion proof: `payment_proof(owner, settlement_id)` returns the
bundle, `verify_payment_proof(bundle, book_root)` verifies offline.
Measured: proof verifies, a one-unit amount tamper is rejected, full
book proof 12 hashes / 2,549 canonical bytes, one rule at the
512-record cap 9 hashes / 2,289 bytes, bound at most 21 hashes.
After removal the payee read returns nothing, but a bundle kept from
before removal still verifies against the pre-removal root:
archival is the payee's bundle plus the header `state_hash` and the
meta-hash preimage components, not node retention. Honest
remainder: the proof chains to `payout_rules_root`, not to the
header alone; verifying to the block hash additionally needs the
meta-hash preimage and the rules/accounts hashes from a node. A
dedicated header field would remove that at header-format and
activation cost; not built, stated as the trade-off.

Retention, both sides: never-prune with the fail-closed cap stops a
busy rule's payments; prune-by-age would keep paying and forget old
records, softened but not removed by bundle proofs. We keep the
fail-closed side and state the alternative for the maintainer to
pick. Records die with the row on removal/replacement. The block
field is the apply height; paths applying without a height record
`null`.

Payee read, final shape: `getpayouts <pubkey> [limit] [cursor]`
returns one page plus `payments_next_cursor` and
`payments_coverage`. Limit outside 1..100 is an explicit error,
never a silent cap. The cursor is bound to the payee and the book
state it was issued under; foreign, malformed, or stale (any
settlement, install, removal, or reorg between pages) is an explicit
named error, never a shifted page. The coverage label states
installed-rules-only, rules and records scanned, removed or
replaced rules not retained, and exactly what empty does not
distinguish. Measured: 250 entries page 100/100/50 with a null final
cursor; limit 101 and 0, foreign, malformed, and stale cursors all
refused by name. Pagination bounds the answer, not the scan; no
recipient index is built, stated. (Supplement 8.)

## 8. Per-owner isolation (A5) and follower recovery

Resident composition originally shared the leg streams; the last
seeded clause's values governed every owner's evaluation (a 20%
route paid at another owner's 30%; a skip clause seeded last
suppressed both routes to 0). Closure: the node composes each clause
under an owner guard on i12, the policy-owner stream the node itself
feeds — rule owner in payout evaluations, grant sender in grant
evaluations. Offered clauses may not reference i12 (the screen
refuses it), so the guard is the only mention and cannot be spoofed
or widened. Applied at both seed sites; the registry stores the
clause as offered, only the composed unit carries the guard, so
restart/replay rebuilds the same guarded unit, byte-identical on
every node. One file, 65 lines. Proven: in-process probe pays each
owner its own rate; two-node adversarial, four fresh chains, full
database parity each step, each step rebooting both nodes from
persisted state — seed order both ways, arrival order both ways,
same-block arrivals, skip seeded last, all pay the owner's own rate.
Limits: grant two-sender isolation not run; clock/submitted
isolation rests on the same i12 feed (code-read) plus the arrival
proof; clauses seeded before the amendment are not migrated; both
nodes on one host. (Supplement 1 §1.)

Follower adoption fault, classified: a base-node liveness defect,
not a payout-design defect. It reproduces on unchanged main with
ordinary transactions only; boot never re-drives adoption from
stored blocks and reconnect alone is not a re-drive. State
correctness was never violated. Measured recovery: restart without
peer stays stuck; restart with the proposer present stays stuck
240 s; next-block announce re-drives adoption of the whole stored
backlog within 6.0 s with exact parity; wipe-to-genesis resync
converges exact (canonical 6 in 6.0 s payout, 3.1 s ordinary).
Adoption of a 6-block backlog completed 3/3 in both arms, 21.0–24.4 s
ordinary, 27.7/21.1/27.2 s payout. No general recovery guarantee is
claimed; the fix belongs in the node adoption/boot path.
(Supplement 1 §3.)

Reorg: the winning branch settles exactly once, the losing branch's
settlement disappears, no payment twice; replay recompute matches
the header hash. Records are book state written in the same
canonical-state transaction as balances and the tip, so a crash
leaves the whole block or none of it; simulated records never reach
the read; re-apply is idempotent at two levels (commit record,
settlement id); reorg replay full-replaces payout rows and a
pre-reorg cursor fails stale. Stated from code read plus existing
machinery, not a new crash-injection run. (Revision §6;
supplement 8 §5.)

## 9. Kinds, comparison count, block budget

Payout install and remove are kinds 12 and 13 on the rebased base,
above `RULE_CHANGE_KIND_MAX = 11`, handled before the 1..11 range
check, no authority kind aliased. `kind_target(12) = (0, "install")`,
`kind_target(13) = (0, "remove")` — target 0, judged at level 0 like
a policy change, not null, because guard evaluation needs a level.
`escape_eligible` is explicit true by the same target-0 rule; they
are never parked requests, so no escape delay applies. The release
write path refuses kinds 12/13 at entry — "kind 12 is not a parked
rule-change request" — closing a latent defect where the table said
"accept", indistinguishable from kind 3. On the full
sixth-supplement tree the same named constants are 7 and 8 with no
`kind_target` table; the guard there is the same entry refusal
against the named constants, probed directly. Behaviour identical;
only numbering and the table rename differ. Both patches are in the
records. (Supplements 5, 7.)

The clause limit of 32 is `MAX_CLAUSE_COMPARISONS` over main's own
`clause_comparison_count`: the regex `!=|<=|>=|(?<![-<])>|<(?!-)|=`
over the body with `#`-comment lines stripped. Every operator
counts, including output assignment; `==` and `<<` count twice.
Probed: `o5 = 1.` counts 1, `o5 = i1 > 0.` counts 2,
`o5 = i1 == i2.` and `o5 = i1 << 2.` count 3; a body with 31
conditions counts 32 and passes exactly at the limit. No separate
condition-only bound is claimed; depth is `clause_paren_depth` at
most 32. Screen cost measured: 1,000 worst-case screens take
0.079–0.087 s, about 0.08 ms each. (Supplement 7 §2.)

Additive worst-case budget of one block at defaults; the rows add,
and the 7.41 s figure is the sweep row alone:

| Component | Bound | Posted measure |
|---|---|---|
| Clock sweep steps | 128/block | worst metered block 7.41 s; evaluation 0.09 s/step at 2 resident texts |
| Book-root recompute | per settlement | median 0.188 s at a full book |
| Rule-change releases | at most 8/block, each may screen and build | build cost per clause, section 4 |
| Rule transactions in the loop | `max_rule_txs_per_block`, default 8, governance-raisable to 1,024 | per-transaction guard and fee-query step |
| Payout transactions in the loop | block transaction capacity, one fee-query step plus guard each | fee capped by signed `fee_limit`, presenter-paid |
| Arrival/submitted steps | in the loop, per transaction | drain settle block 4.60–7.33 s at 64 |

Outside the sum, stated: governance raising `max_rule_txs_per_block`
above 8 scales the loop rows; ordinary transfer and policy work is
main's, unchanged; resident rebuild after restart (812.8 s replay of
16 clauses) is a restart cost, not per-block, and is the reason for
the proposed 2-text cap; admission replay under its 60 s budget is
mempool-side. The rows reuse posted measures; no new live block run
stands behind the sum.

Exhaustion, separated: clock meter 128 full and release cap 8 full
defer (cursor persists, ceil(N/128) blocks, never skipped; ready
requests wait, lowest id first); resident cap, book cap, submitted
cap 512, and parked payout kind are terminal fail-closed refusals,
named; admission 60 s timeout is terminal per attempt, manual
retry. (Supplement 7 §5.)

## 10. Bounds in one table

| Bound | Value |
|---|---|
| Admission text screen | 8,192 bytes; 32 comparisons; depth 32 |
| Our clause | 1,809 bytes, 31 comparisons, depth 9 |
| Slowest admissible conjunction found | 7,833 bytes, depth 32, step median 0.0579 s, worst metered block 7.41 s (p95 basis 13.44 s) |
| Book | 4,096 rules, one per owner |
| Clock meter | 128 steps/block |
| Horizon | 208 weekly periods from install period |
| `clock_retries` | default 0, max 3 |
| Refused-arrival deadline | 52 weekly periods from first funding — proposal, not implemented |
| Resident cap | 2 distinct texts aggregate — proposal |
| Admission | 60 s budget; 16 pending offers per offerer |
| Submitted | 512 per installation fail-closed; raw id at most 128 characters; key at most about 235 characters |
| Arrival keys kept | 512, oldest pruned first |
| Records | 512 per installation, never pruned; at most 4 legs, positive amounts |
| Held leg index | 255 |
| Fee | o9 = 10 per evaluation step under signed `fee_limit`; clock fee-free |
| Kinds | install 12 / remove 13 rebased (7 / 8 full tree) |
| Releases | at most 8/block |
| Rule transactions | default 8/block, governance to 1,024 |
| Payee read | limit 1..100, explicit error outside |
| Proof | at most 21 hashes |
| Delay | ceil(N/128) blocks; full book 32 blocks, about 16 minutes at 30 s/block |
| Sustained floor | 368,640 attempts/day theoretical, cap-bound in practice |

The worst metered block is the worst found in the run set including
the conjunction variant, not proof that no admissible text steps
slower. Wide arithmetic `bv[384]` seeds and evaluates when typed
consistently; retyping a shared input stream fails at seed. Shipped
route template plus fixed grant clause co-reside; a hand-composed
composition clause does not co-reside with the grant clause in
either seed order. All wall times are shared contended machine;
both nodes on one host in every two-node run; cross-host unmeasured.

## 11. Decisions requested from the maintainer

Seven, with the defaults we will implement unless overridden
(supplement 1 §4, standing in every supplement since):

1. Composition: stock templates only in v1; arbitrary hand-composed
   clauses as a later extension, because the width boundary is
   proven only for shipped shapes.
2. Resident-clause cap: the measured cap from the curve — 2 distinct
   texts aggregate, boundary case 4 stated in section 4.
3. Horizon: 208 weekly periods, counted in the rule's period index
   from its install period.
4. Refusal vs insufficient: refusal consumes the due point with a
   missed record and bounded declared retries; insufficient
   preserves the marker, settles exactly 0, one signal per period,
   fires late on funding within the period.
5. Refused arrivals: bounded holding, hard consensus deadline 52
   weekly periods from first funding, then refund to origin by the
   same fee-free sweep; immediate rejection remains the maintainer's
   override. Not yet implemented.
6. Follower recovery: deterministic replay and state convergence as
   required properties, measured exact; automatic in-protocol
   recovery from every follower fault not promised. Operator paths
   measured in section 8.
7. Bounds: three separate bounds — resident population cap,
   admission-work bound, per-clause shape screens — not one cap.

Additional confirm-or-reject points stated since: submitted
pays-once per (executor, id) with its 512 cap; replacement refused
while held > 0; the payment record and its 512-per-installation
cap; retention never-prune versus prune-by-age; the resident cap
number and lifecycle; a dedicated header field for proofs, not
built; owner order rather than due-time order in the sweep. The
statements in section 12 join this list.

## 12. Six statements closed by the consolidation audit

A further internal audit of our own design found six statements the
nine comments had not made in full. Records:
`b01-consolidation-audit-2026-12-10/` on the evidence branch
(REPORT.md, probe.py, probe.out, idle-wake.patch). One is a
functional gap with a small proposed closure; the rest are
statements, one with a growth term stated honestly.

### 12.1 Idle chain: block production must wake for a due clock rule

Measured and code-read: on main, the 30 s block interval applies
only with a non-empty mempool. With an empty mempool the sole wake
path is a due retractable (2 s scan throttle, SQL `LIMIT 1`); the
builder re-decides under the chain lock and refuses an empty block
otherwise. No clock/payout predicate exists anywhere in the miner,
and the miner and builder in our tree are identical to main. Our
sweep runs at block apply, and a period with no block in it is
skipped, never caught up. Consequence, stated plainly: on a quiet
chain with an empty mempool and a due clock rule, no block is
produced and the sweep never runs — not merely delayed; the period
is lost, and a rule can pass its end period without ever firing.
The delay table in section 5 and the sustained floor assume a
30 s/block cadence that an idle chain does not have. Probe of the
real miner gate with an empty mempool, interval long past, and no
retractable due: `_should_mine = False`.

Proposed closure, smallest, following the retractable pattern
exactly; patch in the records, apply-check and compile verified,
run live on a single node in the second update, section 16.5: `PayoutBook.has_due_clock(ts)` — the sweep's own
due predicate, early exit on the first due rule — as a miner hint
plus a builder re-check under the lock at the candidate header
timestamp, with two throttles the retractable path does not need.
Scan throttle 2 s: the due-scan visits all owners, measured median
0.040 s at a full book with one key per rule and 0.084 s at the
512-key cap, consistent with the posted due-scan 0.051 s; unthrottled
it would cost about 4–9% of one CPU forever on an idle node.
Wake-block throttle 30 s, load-bearing: an insufficient or refusing
rule stays due for its whole period, so an unthrottled wake would
seal an empty block about every 2 s — 43,200 blocks/day for one
unfunded daily rule. With the throttle: at most 2,880 wake
blocks/day, the ordinary cadence, and the full-book cohort still
drains in 32 blocks, about 16 minutes, on a quiet chain, giving the
delay table its idle wall-clock reading. Funding a rule late needs
no wake: the funding transaction fills the mempool and its block's
sweep fires. Idle behaviour after the closure: an empty block only
when a rule is due at the candidate timestamp, at most one per
30 s; no routine empty blocks. Delay is blocks times cadence;
record retention is settlement-count based, not wall-clock; the
horizon is calendar-period based, and the wake guarantees at least
one block per period while an eligible miner is live, the shortest
period (daily) being far longer than 30 s. Consensus is unchanged —
an empty block is always valid and the sweep is deterministic from
the header; only when the proposer chooses to seal changes.
Proposer eligibility can still withhold a wake; that is main's
authority model, unchanged.

### 12.2 Total validator storage and memory, one number each

Canonical snapshot rows at the stated scale (4,096 rules, 2 resident
texts as proposed, 512 records per rule fail-closed):

| Component | Typical (1 record/rule) | Worst (512 records/rule) |
|---|---:|---:|
| Book snapshot rows (terms, counters, settlement keys, records, cursor) | 3,911,703 B | 802,861,056 B |
| Resident clause texts (2 x 1,809 B) | 3,618 B | 3,618 B (screen max 2 x 8,192 = 16,384 B) |
| **Total canonical** | **3,915,321 B, about 3.9 MB** | **802,864,674 B, about 0.80 GB** |

The typical figure is the posted 3,801,111 B plus the `held_delta`
field at 27 B x 4,096, reproduced exactly by probe. The worst row is
the posted 196,011 B at the record cap times 4,096; inside it,
records are about 507 MB and settlement keys about 253 MB — two
copies of the same ids, pays-once key and structured record, already
counted once. On disk, the SQLite JSON payload at the cap measures
0.787 GB across the book, plus page/index overhead that is not
measured and not guessed. Full row replacement each block makes
write amplification proportional to book size per block; that is an
IO cost, not storage, unmeasured at the cap.

One component is not time-bounded, found by this audit: the
insufficient signal key (80 characters, never pruned, no record
slot, by design in section 3) grows one per period forever for an
unfunded rule whose end condition is max-fires or max-total — a
daily rule about 30 KB/year canonical, a full book of unfunded daily
rules about 122.6 MB/year of settlement-key growth, outside the
0.80 GB bound. Smallest closure if a hard bound is wanted, not
built: prune past-period signals (only the current period's signal
holds the marker; a past period is already skipped), or count
signals against a settlement cap. A design decision, stated.

Memory: peak RSS median 218 MB at the proposed 2-text cap, including
baseline seeds and process. The about 1.13 GB plateau is the
population ≥8 regime the cap forbids; no build-cache eviction bound
is enforced in the code read, so the plateau is an observation, not
an enforced bound. In-memory book size at the record cap is larger
than its 0.80 GB canonical form and is not measured; the two figures
are not summed as if one measurement. Startup: restore 0.063 s,
restore plus cold root 0.164 s total, root recompute 0.188 s, all
sub-second and linear in the 4,096 cap; the dominant startup cost is
resident rebuild, cold construction at population 2 median 3.59 s,
p90 13.09 s. There is no separate record index to verify at startup;
the payee scan over a full book measured 0.046 s. Restore plus root
at the 512-record cap is not measured and not extrapolated as a
claim.

### 12.3 Cursor binding

The pagination cursor binds exactly `{payee, book root, offset}`,
verified by decoding it; it does not bind a tip hash, block hash, or
height explicitly, carries no range, and is not signed — a client
can alter its own offset, which only shifts its own page under the
same root. Limit outside 1..100 is an explicit error, verified for
0, -1, and 101. This is functionally equivalent to a tip binding for
page correctness: a page is a pure function of book contents, so the
same root gives the same page at any tip; a reorg that changes the
book changes the root and the cursor fails stale; a reorg landing on
the same root yields the identical page, so there is no shifted page
to prevent. What is not given is proof that a page came from a named
tip; per-record proof already exists through section 7. Adding a
tip field is one field with no consensus change, but it would stale
the cursor on every new block even when the book is unchanged —
more fragile for clients, not more correct. Stated as a choice.

### 12.4 Sweep selection determinism

Selection — which rules step, in which order — is a pure function of
(parent book state, block header timestamp). Owner order is
lexicographic, rotated from the persisted cursor, which is consensus
state bound in the root, so the same parent state gives the same
rotation on every node, across restart and replay; resume is
lexicographic past the cursor key whether that owner still exists.
Due-ness per owner is a pure function of terms, counters, settlement
keys, and the timestamp; period arithmetic is integer and proleptic
UTC calendar, no wall clock, timezone, or float. Balance, clause
contents, and step outcomes do not enter selection; refusing,
insufficient, and malformed rules consume an attempt and the cursor
advances. The one non-state input is the timestamp: the proposer
chooses it within consensus clock tolerance, and that choice decides
which period is due at a boundary. Once the header is fixed, every
validator derives the identical selection. That timestamp freedom is
main's existing property, not one this design adds. Limit: code read
plus the simulated rotation; no live two-node sweep-parity run is
claimed.

### 12.5 Screening before the step

There is no fee-query on the clock path at all: clock firings are
fee-free and no executor signs a fee. Fee-query steps live in the
transaction loop and are presenter-paid under `fee_limit`. The real
layers are three. (1) The due-scan before stepping visits all owners
every block and is not counted against the 128 meter; its bound is
the book cap, 4,096 owners, measured 0.051 s posted, 0.047 s typical
and 0.091 s at the 512-key cap by probe; per owner the settled check
is a linear scan of its settlement list, worst 4,096 x 512 =
2,097,152 string comparisons per block before the meter starts. That
is bounded while settlement lists are bounded — except for the
insufficient signal growth in section 12.2, which makes this scan
grow linearly in time for an unfunded rule; the same past-period
prune closes both. (2) A due rule with no clause consumes one meter
attempt and the cursor advances; there is no free screening to flood
and no starvation. Malformed and refused are the same. (3)
Insufficient has no balance screening before the step: the clause
evaluates in full and only then does `balance < total` separate the
verdict, because the total is the clause's output. A re-step of an
unfunded rule pays the full step cost inside the meter, so the flood
bound is the meter itself: at most 128 clock evaluations per block
whatever their composition, outside the transaction loop. Caps in
one line: due-scan at most 4,096 owner visits per block unmetered,
0.05–0.09 s measured; steps including dormant and insufficient at
most 128 per block metered; clock fee-query zero.

### 12.6 Evidence texts, identified by hash

Main evidence clause (`new_decomposed_clause`, the population and
drain clause): 1,809 bytes, 31 comparisons, depth 9, sha256
`85ad0d5a4a92eeeaead341cc764237b7e6b4b4f38efa4f4f7d81da594fcbbd0c`.
Population variant clause_k(1): 1,809 bytes, sha256
`7863e520fc8a04266510e0df7cb4b0233106ba9c1d0a6014430b46a4d861d003`.
Earlier comparison clause: 1,419 bytes, sha256
`6454a35ea89dca5f4e55439953ee40c1e6d81c5c292385e590499a447ddacce6`.
All population variants are 1,809 bytes by fixed-width substitution.

The nine posted texts, local files as posted (byte equality with the
GitHub comments was not re-verified in this audit), total 104,434
bytes, 2,176 lines:

| Comment | Bytes | sha256 |
|---|---:|---|
| 7582763120 revision | 19,451 | `5e8054f024a22c742e36cf421e07285d14958969f797c0b7cec404160875acdc` |
| 7584079382 supplement 1 | 21,485 | `13e01e0ff1f9fd9138b7b6b14b6a54f7b27f54cc55ed3e5937a7a59aad7bfecc` |
| 7584736271 supplement 2 | 9,459 | `57ee3e0b64f002578c321b1ee87f8734b52bd328a8e9efe18345882cfab939e1` |
| 7586042306 supplement 3 | 5,964 | `7fb76097189b5e126cbea4122729225883e74f24140d0f392f5acf43c2f34f5b` |
| 7586419742 supplement 4 | 7,205 | `3b92c96094c8f4d9d749bc219ff6515cbc4294990bc8de6145f0599e6a90adad` |
| 7586879153 supplement 5 | 7,320 | `0e718d4b902bc112c869d4a77c186758ab8addd2d660bc0a191355c33d1aea62` |
| 7587982383 supplement 6 | 8,898 | `550b3aab609bb5faec9b13370faa140c2353ba8c72b3bb90040095cd846d7cce` |
| 7588271548 supplement 7 | 9,748 | `b3e5dfca914a434dac0575c125d489f4686e7e814a45052ef317ea2b190413db` |
| 7588591307 supplement 8 | 14,904 | `f9a526b72421e91b5294bd9bc60b4f3d9d2fa281380b4639fad6bd339601824d` |

### 12.7 Due, defined in one paragraph

There is no stored eligible/due field and no materialisation
transition: due is a pure derived predicate recomputed at every
block sweep from terms, counters, settlement keys, and the header
timestamp. A clock rule is due for the current period
`idx = period_index_at(anchor_ts, period_kind, ts)`, period `n` being
the half-open interval `[period_start(n), period_start(n+1))` from
the anchor (daily `anchor + n*86400`, weekly `anchor + n*604800`,
monthly the anchor's day-of-month clamped to month end without
drift), so the first timestamp making period `n` due is exactly
`period_start(n)`, inclusive — if and only if `idx >= 0`, the single
end condition is not passed (`idx <= end_period_index`, or
`fires < max_fires`, or `total_spent < max_total`), and the key
`clock:<rule_id>:<idx>` is not yet in settlements. Only the current
period can fire: a period that passes with no block, or with no
attempt because deferral crosses the period boundary, is lost, never
caught up, and leaves no writing; the next due is the new current
period. Insufficient does not consume: the signal
`insufficient:<rule>:<idx>` is written once per period, the clock
key is not written, the period stays due and fires late when funded
in the same period. Explicit skip (verdict 0) consumes: a `skip`
record plus the clock key, no fires or spent. Paid and refund
consume and advance fires/total. Refusal differs by tree, section 3:
under amendment A4 it consumes with a `missed:` record and bounded
declared retries; in the tree supplements 6–8 cite it writes
nothing, stays due, and is re-stepped every block. The stored
`period_index` field is per-period cap accounting, not a due marker;
due is correct even when that field is stale, probed at the anchor,
period, and month-clamp boundaries.

### 12.8 Sweep selection is consensus-mandatory, and through which hash

The miner does not choose steps: the sweep is part of block apply
itself, after the transaction loop, and every validator recomputes
selection and step outcomes from parent state and the same header
rather than trusting the miner. A state-changing step changes the
rule row and/or the cursor, so the book root changes; the book root
enters mechanism metadata as `payout_rules_root` while the book is
non-empty; `consensus_meta_hash` commits it; header `state_hash`
commits the meta hash (and a paid step also moves the accounts
hash); `state_hash` is in the header bytes that form the block hash.
A miner omitting a selected state-changing step — paid, refund,
skip, a period's first insufficient signal, or a cursor advance from
budget exhaustion — either writes the omission's `state_hash`, which
validators' full-sweep recompute rejects as a mismatch, or writes
the correct `state_hash` over an omitted committed state, which
diverges at the same hash on the next block or replay. The
root-bound cursor closes the subtle variant: shifting the resume
point without stepping also changes the root, probed. Two honest
bounds. Omitting a step that changes no state — refusal, malformed,
no clause, an already-written insufficient signal, a completed sweep
with cursor unchanged — yields an identical root and `state_hash`:
undetectable, but state-equivalent; what the miner avoids is only
its evaluation work, not a payment. And while the book is empty
`payout_rules_root` is omitted from the meta hash, so a leftover
cursor on a just-emptied book is not meta-bound until a new rule
installs; small, stated, with unconditional emission the smallest
closure if wanted. Omitting a step inside an existing block is a
validity question detected above; omitting the block on an idle
chain (section 12.1) produces no header and no hash to violate, a
liveness question, not the same statement.

### 12.9 Delay with the refusing cohort counted

Let `N` be due payable rules ahead of a target in rotation order and
`F` due rules ahead whose attempt does not settle (insufficient,
refusal, malformed, no clause). The 128 meter counts every attempt,
so both compete for the same meter in the same rotation and the
delay is one combined term, not a sum of serialised terms:

```
blocks until the target steps = ceil((N + F + 1) / 128)
```

Each rule ahead is attempted exactly once before the cursor passes
the target; the target is attempt `N+F+1`. Verified by simulation of
the exact engine rotation logic over ten cases, including
(N,F) = (0,4095) and (2000,2000), both 32 blocks. A permanently
insufficient `F` does not head-block: it consumes its attempt once
per rotation and the cursor moves on, so the target is still reached
inside the same formula, at most 32 blocks by the book cap. What
repeats is the cost next period: the same `F` consumes `F` attempts
again every period it stays due, so the next period's delay is
`ceil((N'+F+1)/128)` for that period's payable cohort `N'` — never
worse without bound, never better while unfunded. Refusal `F` under
amendment A4 consumes once per period (plus declared retries, at
most 3 attempts) and burdens only that period's first rotation; in
the cited tree refusal does not consume and behaves exactly like
insufficient across periods, section 3. The first-rotation formula
is identical either way. Screening before the attempt, the due-scan
of section 12.5, is unmetered time (0.05–0.09 s per block measured),
not a block term, and there is no clock fee-query to budget. The
formula assumes blocks are produced (section 12.1) and the target
stays due through the window; a 32-block cohort is far inside the
shortest daily period at 30 s cadence, but on a slow chain the
period can roll mid-rotation and the target's due period changes.

### 12.10 Intra-block mutation

Candidates, balances, held, and counters the sweep reads are the
state after the block's transaction loop, not parent state; loop
mutations apply in full to the same block's sweep. A rule removed in
the loop is not a candidate and does not step that block, its
records gone with it. A rule replaced in the loop is a candidate
under its new terms with fresh state in the same block's sweep if
due at the block timestamp; the owner's resident clause does not
change with install, so new terms step under the same clause. A
newly installed rule is likewise a same-block candidate if due,
section 2. A top-up in the loop is read by the sweep — an ordinary
credit to the owner's balance, which is the funded-late-firing
mechanism, and a leg into held likewise; conversely a loop
settlement draining balance or held, or consuming period or record
caps, can make the same block's clock step insufficient or refused.
Record order per rule is settle order: loop records in transaction
order (submitted before arrival within one transaction), then clock
records in sweep rotation order. The record index is that position,
bound in the record leaf, and proofs name it; probed submitted 0,
arrival 1, clock 2 with proof index 2. Skip and refund write records
and take an index; the insufficient signal and a refusal write no
record and take none. Indexes are stable while the rule is
installed; replace resets them, remove deletes them, and a proof
afterwards exists only from the payee's kept bundle, section 7.

### 12.11 Hydration invariants, collected

Restore loads payout rows ordered by owner plus the cursor sentinel,
then rebuilds the book. What is validated: each row's `rule_id` must
recompute from its terms, otherwise loading is refused as corrupt
payout state — the one semantic validation in restore, probed.
Malformed JSON in the stored columns throws at load, fail-closed.
Schema constraints enforce unique `rule_id`, unique owner, and
non-null core columns in the database, not in restore itself. What
is not validated in restore, probed and stated rather than claimed:
the 4,096 book cap (4,097 rows restore; the cap is admission-side),
the 512 record cap (600 records restore), negative counters,
duplicate settlement keys, settlement keys stored as a string,
duplicate owners in the row list (last install wins silently; only
the database constraint prevents it on the real path), and terms
shape, which is not re-checked — an invalid period kind with a
recomputing id restores and fails later at sweep. The restored
book's root is not compared against any stored root or head
`state_hash` at hydration; state hash is recomputed from the
restored book, so a corrupt-but-id-valid row changes the root
silently and is detected only as a mismatch against the next block
or a peer, not at boot. Cursor: a missing sentinel restores as no
cursor, resume from the head; a doubled sentinel, last wins; a
cursor naming a nonexistent owner is accepted as stored and the
sweep resumes lexicographically past that key, section 5; the cursor
value is stringified without pubkey format checks. An empty book
restores as the sentinel alone; its book root is a fixed
cursor-bound hash, omitted from the meta hash while empty,
section 12.8. Smallest closures if wanted, not built: run shape
validation plus cap and non-negativity checks in restore, and
compare the restored root against the stored head before accepting
new blocks. For a node's own local snapshot this is fail-closed at
the most important point, id recompute; no wider validation is
claimed.

### 12.12 Pin precision, and the evidence clause

This design is written against main `569b09de`; the rebased tree is
`b01-implementation-569`, base `569b09de`, head `4cf1d00f`,
regression 43 passed, 3 skipped from supplement 4 through 8. Exactly
what was verified, and where: the fee-query map (supplement 5),
i1 = 0, i2 = sender parent balance, i3 = i4 = 0, i16 only while
cooldown is active and inactive in this tree, i5 = timestamp,
i12 = sender, custom input merging last and moving only the
presenter's own fee, payout evaluation feeding
{i1, i2, i3, i5, i12, i26–i32} and never i16 or i18–i25; the i12
feed (supplement 1), the node-fed policy-owner stream with the
composition guard at both seed sites and offered clauses refused any
i12 mention, proven on arrival two-node with clock/submitted resting
on the same feed by code read, that bound stated in its own text;
kind allocation (supplements 5, 7), install/remove 12/13 above
`RULE_CHANGE_KIND_MAX = 11` on the rebased base — renumbered because
7/8 are authority-chain kinds on this base, found at rebase — with
o24/o29, leg family o20–o37, book facts i26–i32, held index 255, and
settlement key prefixes checked clean; `clause_comparison_count`
(supplement 7), main's own function and regex, probed; and the miner
(section 12.1), verified byte-identical between our tree and a local
main checkout at `4220e83` with no clock predicate — that is not a
verification against `569b09de` and is not stated as one. What
changed in the relevant range, only from posted texts: genesis
changed at `569b09de`, so hashes differ by construction while the
reorg battery's balances, held values, and settlements match the
earlier record to the unit; kinds 7/8 were taken by the authority
chain; a receipt lookup was renamed and per-type transaction size
caps added on main, with a 16,384-byte payout cap as a rebase
decision. We make no claim about any earlier range diff; the
statement is design and rebased tree on `569b09de` with the
mechanisms above verified in that tree, and no "current main does
not change X" claim beyond it. The evidence clause is reproduced
verbatim in the appendix with its hash and counts, recomputable from
this file alone.

## 13. What superseded what

So the chain need not be reconstructed: the flat canonical-rows book
hash (supplement 6) was replaced by the two-level Merkle root
(supplement 8); the unbounded payee-read list (supplement 6) by the
paginated, cursor-bound, coverage-labelled answer (supplement 8);
the insufficient signal lived on a parallel tree in supplement 1 and
was absent from the tree supplements 6–7 cite, then integrated with
its form decided (supplement 8); refusal consuming the due point
applies to rule-condition refusal only, never to insufficient
balance (supplement 1 correcting the amendment); A5 isolation went
from stated-not-implemented (revision) to implemented and proven
(supplement 1); the follower fault from unresolved (revision) to
classified base-node liveness with measured recovery (supplement 1);
submitted pays-once from a shared pruned list to executor-scoped
never-pruned keys (supplement 4); replacement over held from
unguarded to refused (supplement 5); the kind table from "accept" to
named install/remove with an entry refusal (supplement 7), numbering
12/13 on the rebased base and 7/8 on the full tree, behaviour
identical; cursor resume from head-restart to lexicographic
(supplement 8); the resident cap from pending-curve to the proposed
2 with lifecycle and slot accounting (supplements 2, 5, 7), still a
proposal. Where any earlier text differs from this file, this file
is the statement to hold us to.

## 14. Claim to evidence map

Evidence branch `b01-evidence-2026-12-09` throughout; rebased tree
`b01-implementation-569` (base `569b09de`, head `4cf1d00f`) unless a
row says otherwise. Head is the evidence-branch head that comment
cited.

| Claim | Comment | Evidence path | Head |
|---|---|---|---|
| Revision, 7 clusters, 7 decisions | 7582763120 | branch README; `B01-REORG.md`, `B01-REORG-LIVEPAY.md` | `d97b85ac` |
| A5 isolation, insufficient, follower, 7 defaults | 7584079382 | `b01-a5-isolation-2026-12-10/`, `b01-insufficient-balance-2026-12-10/`, `b01-insufficient-balance-fix-2026-12-10/`, `b01-follower-recovery-2026-12-10/` (REPORT, patch, probes, facts) | `61449329` |
| Population curve, cap 2 | 7584736271 | `b01-evidence/b01-population-curve-2026-12-10/` (REPORT, facts, 35 trials, rig) | `e868d43d` |
| Bounded live drain 64, 3/3 | 7586042306 | `b01-drain-2026-12-10/` (REPORT, facts, run1–3, rig, logs) | `2cf15957` |
| Submitted pays-once closure | 7586419742 | `b01-submitted-paysonce-2026-12-10/` (REPORT, fix.patch, probes) | `11cb2cda` |
| Replace-held closure, 6 statements | 7586879153 | `b01-replace-held-2026-12-10/` (REPORT, fix.patch, probes) | `1c94113e` |
| Payment record, payee read, scale/delay | 7587982383 | `b01-settlement-record-2026-12-10/` (REPORT, fix.patch, probes) | `0c3bca57` |
| Kind guard, comparison, block budget, slot, defer/terminal | 7588271548 | `b01-kind-budget-2026-12-10/` (REPORT, fix.patch, fix-full-tree.patch, probes, regression) | `139e11a5` |
| Insufficient integration, Merkle proof, movement coverage, bounded read, retention, reorg, hash map, fairness, sustained rate | 7588591307 | `b01-supplement8-2026-12-10/` (REPORT, fix.patch, probes, regression) | `931b4e6d` |
| Idle-chain wake, storage total, cursor binding, determinism, screening, evidence hashes, due definition, mandatory sweep, delay formula, intra-block mutation, hydration, pin precision; this consolidated text | 7590301510 | `b01-consolidation-audit-2026-12-10/` (REPORT, REPORT2, probes, idle-wake.patch, evidence-clause.txt), `B01-CONSOLIDATED-DESIGN-2026-12-10.md` | `30f95908` |
| Second update: outcomes, fee guarantee, record binding, cursor v1, envelope, rerun, ids, scale choice; request-pull, proof to block hash, sequential bound, meter arithmetic; A4 integration, idle-wake live, combined regression | second update comment | `b01-index-update2-2026-12-10/` (combined.patch, regression-combined.out, regression-miner-combined.out), `b01-index-update2-audit2157-2026-12-10/`, `b01-index-update2-pull-proof-2026-12-10/`, `b01-index-update2-a4-idlewake-2026-12-10/` (REPORT, probes, patches each) | cited in the update comment |

Patch chain, stated: supplement 4 applies cleanly to the supplement
1 insufficient tree; supplement 5 to the rebased tree; supplement 6
on supplement 5's tree (dry run against the older rebased snapshot
fails 3 of 11 `payouts.py` hunks, that snapshot predating supplements
4–5); supplement 7 regression on the full sixth-supplement tree;
supplement 8 combined patch against supplement 7's tree. The idle-wake patch of section 12.1 is integrated and run live
single-node in the second update (section 16.5); the combined
second-update patch applies to the supplement 8 tree.

## 15. Limits, in one place

Shared contended machine for every wall time; one host for every
two-node run; cross-host unmeasured. The resident cap and the
52-period refused-arrival deadline are proposals, not in force. The idle-chain wake is integrated and live-run single-node
(section 16.5); two-node and native-evaluation wake runs remain
unmeasured. The
insufficient signal key grows without a time bound until a prune or
cap decision is taken. SQLite page/index overhead, in-memory book
size at the record cap, restore at the record cap, and per-block
write amplification at the cap are unmeasured. Fairness rotation,
cursor resume, and sweep determinism are simulated and code-read,
not live flood or two-node parity runs. Amendment A4 is integrated (section 16.5) at the price of two
calendar-flow regression failures by horizon refusal, a stated
decision; pre-amendment rows are not horizon-bounded. Restore validates id
recompute only; cap, shape, and restored-root checks at hydration
are not built, section 12.11. Reorg, crash, and
idempotency are code-read plus existing machinery, not crash
injection. Proofs verify to the block hash with node-supplied components
(section 16.3); the DHT-snapshot remainder stands, and execute
`source` / install trigger fields are not yet in the signing
preimage (section 16.7). Grant two-sender
isolation, dedicated clock/submitted isolation, idle-machine
admission timing, and the binding admission population between 64
and 200 are unmeasured. The seven decisions and the additional
confirm-or-reject points in section 11 stand as proposed.

## 16. Second announced update (2026-12-10, same day)

Three further internal audits, records under
`b01-index-update2-audit2157-2026-12-10/`,
`b01-index-update2-pull-proof-2026-12-10/`, and
`b01-index-update2-a4-idlewake-2026-12-10/`, combined patch and
combined regression under `b01-index-update2-2026-12-10/`. Where
this section conflicts with earlier sections, this section wins.
Implemented in the combined patch, each measured below: cursor
format v1, arrival id from the crediting transaction body hash,
insufficient signals in the owner read, request-pull of a due
clock period, proof verification to the block hash, amendment A4
integration, and the idle-chain wake. Not implemented, stated:
a refusal signal, a fee reserve, a dedicated header field, an
incremental root cache, signing-preimage coverage for older
execute/install fields (section 16.7).

### 16.1 Outcomes, fee guarantee, record binding

Last-step outcomes, per path. A clock skip writes a `skip` record
with its block height. A clock step the owner's balance cannot
cover writes one `insufficient:<rule>:<period>` signal per period
— readable by the owner in `getpayouts` (`insufficient_signals`,
latest 32, plus a total; read-side only, no root change), naming
the period only: no height, no attempted amount, no fee. A
refused, malformed, or clause-less clock step now consumes its
due point under amendment A4 (section 16.5) and writes
`clock:`+`missed:` ids, no record; the class of refusal is not
recorded. Arrival refusals write nothing and the credit stays
whole. A refused submitted execution is rejected with receipt
reason `payout_not_executed` and the reason class in its log,
charges no fee, and does not burn its settlement id. A
first-per-period refusal-class signal is the smallest closure if
one is wanted; not built, because it is consensus state with the
same growth term and overlaps the `missed:` id.

No fee reserve is held, because the recurring path has no fee to
reserve against. A clock firing is fee-free: the only cover check
is balance against the legs total, so a balance exactly equal to
the legs fires and leaves zero, and the next period is then
insufficient — signalled once, due preserved, firing late if
funded within the period. What is not guaranteed is the next
period's legs amount; that is owner funding, not escrow. On the
signed paths the fee is the presenter's (submitted/pull) or the
crediting sender's (arrival), under the signed `fee_limit`, and
the owner's balance is checked against legs only. When presenter
and owner are the same account the fee check reads the post-legs
balance: legs-plus-fee-minus-one rejects the whole transaction
atomically, burning neither settlement id nor fee;
legs-plus-fee settles to zero. An arrival shortfall writes no
signal and does not retry that credit.

A payment record commits exactly `{id, block, legs, verdict,
held_delta}`. It carries no fee, transaction position, or
transaction hash, and unknown fields are stripped by the
canonical payload, so those quantities are uncommitted, not
merely absent. Binding to a causing transaction is in the
settlement id. An arrival record's id is `arrival:` plus the
sha256 of the canonical JSON of the crediting transaction body
with any `tx_id` field removed — for a body carrying no `tx_id`,
the persisted form, byte-identical to the transaction hash the
block itself lists — so a payee holding the block body matches
the record to exactly one transaction by hashing, identically on
every node. This derivation replaces the earlier `tx_id`-field
derivation, which the audit found divergent: the proposer
injects `tx_id` into its execution copy and keeps it out of the
persisted body, so proposer and follower derived different
settlement keys and different book roots for the same block, and
a sender-chosen `tx_id` could squat another credit's arrival
key. Both are removed by construction; two distinct credits
carrying the same sender-chosen `tx_id` now both settle, and
re-applying the same credit still settles once. One test
expectation changed accordingly, in the patch. A submitted
record's id binds signing executor and presenter-chosen raw id;
the causing transaction is found by scanning the record's block,
pays-once guaranteeing at most one settled, position derivable
but not committed. A clock record has no causing transaction;
its id binds rule and period. The presenting or crediting
transaction's fee lives in its receipt, not in the record.

### 16.2 Cursor format v1, envelope, ids, scale choice

The payee-read cursor format is frozen at version 1, one codec
for the book path and the RPC path (before, two unversioned
shapes). Wire form: lowercase hex without `0x`, even length, of
the canonical JSON bytes of exactly
`{"chk","offset","payee","state","v"}`; the bytes must re-encode
identically, so key order, spacing, number form, and duplicate
keys are malformed, never repaired. `v` is 1. `payee` is the
96-hex address. `state` is 64 hex: the book root on the book
path, the persisted-rows digest on the RPC path — one format,
two state values, so a cursor is not portable between paths and
fails stale there. `offset` is an integer from 0 to the entry
count; beyond the count is malformed, not a silent empty page.
`chk` is the first 16 hex chars of
`sha256("payout-payments-cursor-v1" ‖ 0x00 ‖
canonical_json({offset,payee,state,v}))` — an unkeyed checksum
against corruption and casual edits, not authentication; the
binding that matters is payee plus state, checked after it, with
named errors for malformed, foreign, and stale cursors. Size is
224 + digits(offset) raw bytes, at most 231 bytes / 462 hex
chars. No tip hash or height is bound, by the choice in section
12.3. Pre-v1 cursors are malformed; they are ephemeral page
tokens and pagination simply restarts. This replaces section
12.3's unversioned description.

Total-live envelope, replacing section 12.2's two-column table.
Canonical snapshot bytes at the stated scale (4,096 rules, 2
resident texts as proposed), measured: typical (1 record/rule)
3,915,321 B total; example cap (512 records + 512 submitted
keys/rule, 1 leg, short ids — the shape behind the earlier
0.80 GB figure) 762,986,039 B; worst cap (512 records,
maximum-length submitted ids, 4 legs, 8-digit amounts)
2,077,458,453 B, about 2.08 GB, of which records
1,572,868,096 B and settlement keys 499,126,272 B. The earlier
0.80 GB was an example shape, not the envelope bound; this
table says so. Resident texts 3,618 B typical, 16,384 B at the
screen maximum. The payee cursor is client-held, not stored;
the sweep cursor sits inside the 21 B sentinel row. Outside the
bound: the insufficient signal key grows one per period per
unfunded rule, about 124,088,320 B/year for a full book of
unfunded daily rules, now bounded for new installs by the
208-period horizon (section 16.5) and unbounded for
pre-amendment rows. SQLite page/index overhead and in-memory
book size at cap remain unmeasured. Root recompute has no
per-row cache: at example cap, one rule's record-leaf hash
inputs are 229,156 B and records-root median 0.0102 s, so a
full-book recompute at cap shape is arithmetic of about 1.19 GB
of hash inputs and about 42 s of records-root time alone —
past a 30 s block. An incremental per-row root cache is the
closure if that shape must be served; not built. Reaching cap
shape book-wide requires about 2.1 million settlements first,
stated as the path, not as a dismissal.

A rule id is the sha256 hex of the canonical JSON of its terms:
`{owner, max_per_execution, max_per_period, recipients,
period_kind, anchor_ts, sequence_number}`, plus the trigger
fields `{due, on_arrival, end_period_index, max_fires,
max_total}` when a trigger is set, plus `{locked: true}` and,
for a locked rule without a trigger, the end-condition fields —
so plain and unlocked rules keep their earlier ids. The clause
text is not in the preimage: the id identifies terms, not
behaviour, destination consent binds terms, and reinstalling
identical terms reuses the id and resets the row's records,
settlement keys, and counters, subject to the held and lock
refusals. `sequence_number` distinguishes generations when
bumped. The book is keyed by owner, so ids cannot alias across
owners; remove and restore check the id against the row, and
restore refuses a row whose id does not recompute. There is no
spawn or credit sub-rule and no spawn id; held is a leg index
inside the one rule. A record's identity is its settlement id
within its rule row — a repeat is refused — and its leaf binds
owner, rule id, and index, so one settlement id under two rules
is two leaves. Hash collision beyond identical terms is the
sha256 birthday bound and is not otherwise handled.

The scale is a choice, stated with its alternative. At most
4,096 accounts hold a clock rule; the sweep steps at most 128
per block; a full book due at once drains in 32 blocks, about
16 minutes at 30 s/block, fee-free, with no presenter who must
be live or funded at the due moment. Submitted execution,
request-pull (section 16.3), and arrival routing exist in the
same design as complements, so a submitted-only shape is
available where presenter dependence is acceptable; at the same
service rate it drains in the same number of blocks but costs
one signed transaction and one fee per firing. The book cap is
where the four linear terms stay inside one block budget:
storage (3.9 MB typical, up to about 2.08 GB worst-cap shape),
the unmetered due-scan (0.05–0.09 s measured at a full book),
root recompute, and drain delay. At 100,000 rules those terms
scale by about 24 — roughly 95 MB typical storage, a due-scan
of roughly 1–2 s per block, and 782 blocks (about 6.5 hours)
to drain at the same meter — so a larger book is a decision
with its price named, not a limit we failed to notice.

### 16.3 Request-pull, proof to the block hash

Request-pull, added and measured: a due clock period can be
presented early by anyone willing to pay the standard
transaction fee. The pull is a signed execution carrying
`pull_clock: true` and no settlement id of its own (anything
else refused at admission and at apply, by name; non-boolean
refused, never coerced); the node derives the due period's own
`clock:<rule_id>:<period>` id, steps the clause as a clock
firing (trigger kind 3, gross 0) with the presenter as the
executor input, and settles through the clock path, so the
period pays once across pull and sweep and the firing counters
advance exactly as a sweep firing's. The flag is in the signing
preimage when present, so a proposer cannot flip a signed
submitted execution into a pull or strip a pull into a
submitted execution. Before the period is due, after it has
paid, or past the rule's end condition, a pull is refused
before any evaluation. A skip verdict, an insufficient
balance, or malformed legs on a pull refuse the transaction
and leave the period due for the sweep — a presenter cannot
burn a period. A held-refund (verdict-2) firing cannot be
pulled; it belongs to the sweep. A pull pays from free balance
only. Pull evaluations carry their own meter of 128 per block,
separate from the sweep's 128, counted only when a due period
is about to be evaluated; a pull refused by the meter leaves
the period to the sweep or a later block. Measured on the node
(scripted evaluator, real apply): pull at due paid once with
the same block's sweep finding nothing due; two pulls in one
block paid once, in transaction order; sweep-then-pull paid
once; early pull refused with zero evaluations; insufficient
pull wrote no signal and the funded pull paid late in the same
period; presenter fee 10 at o9 = 10, leg 100, proposer credited
the fee; meter refusal left the third period to the sweep,
which paid it in the same block. Scope, stated: pays-once
covers the clock period id across pull and sweep. A submitted
execution remains a separate authorization bounded by the
declared caps and the clause's trigger-kind (i30) and
period-spend (i26) inputs — measured: a submitted execution
naming the clock period in its raw id and the same block's
sweep both paid under a clause ignoring kind and a period cap
allowing both, and exactly once under a kind-3 gate or a
one-payment period cap. An owner who wants a period to pay
once across every path gates the clause or sets the period cap
to one payment.

Proof to the block hash, closed and run: a kept payment bundle
plus the components only a node can supply — consensus rules
text, application rules text, accounts hash, and the meta-hash
preimage (host contract, validator set, pending updates, votes,
activation schedule, checkpoint references, mechanism metadata)
— verify to the header `state_hash` and from there to the
block hash. The book root placed in the metadata is recomputed
from the bundle's own Merkle paths, never taken from the node
(a false supplied root is ignored and replaced, probed).
Withholding any component makes verification fail; a false
component yields a state hash that does not match the header; a
one-unit record tamper fails; none can make a false payment
verify. The bundle alone verifies to the book root offline.
Measured bundle 1,425 canonical bytes at one rule/one record
(full-book 2,549 B and 512-record 2,289 B as before, bound 21
hashes); components 745 B in the harness run, dominated in a
live chain by the rules texts, no live size claimed. A
dedicated header field would remove the component supply at
header-format and activation cost; not built, maintainer's
call. This replaces section 7's remainder statement.

### 16.4 Sequential by design; meter arithmetic

Stepping is sequential by design. Selection is a pure function
of parent state and header timestamp, pulls step in transaction
order, the sweep in cursor-rotated owner order, and each step
reads the state earlier steps left — balances, held, period
spend, counters, record order. No parallel scaling is claimed;
a future parallel design owes a partition-independence proof
(shared recipients, an owner balance an earlier step drained,
an insufficient verdict depending on a prior leg) and a
determinism run across worker counts. Wall, arithmetic over
posted measures: at most 256 clock-family evaluations in a
block (128 pull + 128 sweep), 14.82 s at the slowest-step
median (0.0579 s), 23.04 s at the measured evaluation rate
(0.09 s/step at 2 resident texts), 26.88 s on the p95 basis,
inside the 30 s interval before the other additive budget rows
(root recompute median 0.188 s at a full book, due scan
0.051–0.091 s, releases at most 8, loop transactions under
their own caps and fees).

Raising the 128 meter would shorten delay without raising the
stated scale; the meter is a node constant, so raising it is a
code change every node takes together, and there is no
governance path today that names a clause text and grants it
its own step budget. Arithmetic over the posted step measures,
labelled arithmetic: meter 256 drains a full book in 16
blocks (about 8 minutes) at 14.82–26.88 s of sweep wall
depending on basis; meter 512 in 8 blocks (about 4 minutes) at
29.64 s on the slowest-median basis but 46.08 s at the
measured evaluation rate and 53.76 s on the p95 basis, past
the block interval; meter 1024 in 4 blocks at 59.29–107.52 s.
Book machinery at meter 512 measured (full book, every rule
due, medians of 5, shared machine): due scan 0.067 s, settle
and record 0.016 s, root recompute about 0.13–0.19 s, state
growth about 161 KB per full-meter block, 314 bytes per
settlement; the 512-record lifetime cap binds regardless. On
current measures 256 is the largest raise the arithmetic
supports, and it wants a fresh worst-block run before it is
promised. A per-text voted budget is a bound only with a work
counter in the engine; without one it is arithmetic over a
measured step, stated as such.

### 16.5 Amendment A4 integrated; idle wake live

Refusal, missed, retries, and horizon (amendment A4) are
integrated in the same tree supplements 6–8 cite, with three
stated adaptations: `missed:` is ids-only (`clock:`+`missed:`
in settlements, no structured record, no 512-slot — the
original code would have written two `paid` records under the
record machinery and failed at the cap); `clock_retries: 0` is
omitted from the rule-id payload, so retries=0 ids are
byte-identical to supplement 8 and pre-amendment rows restore
exactly (the root still changes: +85 B/row canonical, about
348 KB at a full book); installing before the anchor clamps to
period 0. A refused due step — malformed legs, a cap refusal
including the 512-record cap, a max-total overrun, a malformed
refund, or no clause — consumes the period's due point:
`clock:<rule>:<period>` and `missed:<rule>:<period>` are
written to the settlements list, root-covered, never pruned,
with no structured record and no record-cap slot consumed,
exactly as the insufficient signal is written; the payee read
shows nothing for a missed period, and the missed period is
never caught up — the next period's due point is intact.
Retries are declared at install (`clock_retries`, default 0,
max 3; -1 and 4 refused by name): a refusing rule is stepped
at most 1 + `clock_retries` times in a period. Insufficient
balance is a different class and is unchanged: it consumes
neither the due point nor the retry budget, writes its signal
once per period, and fires late when funded in the same
period; a leg that is both over cap and unfunded is a refusal.
Install caps the end horizon at 208 periods of the rule's own
kind from its install period (208 accepted, 209 refused at
install by name), and the clock is inert past install + 208
whatever end condition was declared, so `missed:` and
`insufficient:` ids are bounded at one per period over at most
209 due periods. The bound is in periods, not wall time: 208
weekly periods is about 4 years, 208 daily about 7 months, 208
monthly about 17 years; a longer-lived payment reinstalls.
Rules installed before this amendment carry no install period
and are not horizon-bounded, measured. Measured on the
integrated tree (engine apply and sweep, scripted legs):
before, a refusing due rule was evaluated once per block with
nothing written and end 208 and 209 were both accepted; after,
refusal consumed once with 0 evaluations for the rest of the
period, retries=2 stepped exactly 3 times then missed with a
fresh budget next period, insufficient-then-refusal preserved
the retry budget, at 511 records a refusal still consumed its
due point and wrote no record, at 512 a conforming due step's
cap-refusal consumed its due point instead of being re-stepped
forever, and missed ids are 145 B/period with snapshot/restore
root equal. Sections 12.7 and 12.9 read with this: refusal
consumes with a `missed:` id and bounded declared retries in
the cited tree (no second tree); refusal `F` burdens only that
period's first rotation, at most 1 + `clock_retries` attempts;
the first-rotation formula `ceil((N+F+1)/128)` is unchanged.

The idle-chain closure of section 12.1 is integrated and run
live on a single node (real miner, builder, database, and
sweep; scripted clause evaluation, eligibility stubbed as in
the retractable-wake tests; empty mempool throughout): a
funded due rule sealed one wake block and fired in it
(recipient +5,000, mempool 0, seal 0.161 s at a 3,600 s
interval so only the clock wake could seal); a not-due rule
sealed nothing; the builder re-check refused an empty block
with nothing due and sealed with a due rule, miner hint
bypassed both ways; an unfunded due rule polled every 0.25 s
at an accelerated 5 s wake interval sealed 3 blocks in 11 s
(0.18 s, 5.44 s, 10.64 s), one insufficient signal total, no
flood; at the default 30 s interval the first wake sealed and
immediate retries sealed nothing, gate closed at 29 s and open
at 31 s, scan throttle 2 s verified. A refusing rule now
consumes its due point in the wake block and stops waking the
chain that period; the sustained wake load is the insufficient
cohort, at most one wake block per interval. Not claimed: a
two-node run, native clause evaluation in the wake block, or
proposer-eligibility behaviour beyond the existing gate.

### 16.6 Combined regression, stated plainly

The three audits' patches were combined onto one supplement-8
tree copy (one constant-insertion conflict resolved by hand)
and the seven payout/B01 test files re-run on the combined
tree: **41 passed, 3 skipped, 2 failed** — both failures
`test_payout_calendar_vectors.py` flow tests installing end
periods far past install+208 (a 4,800-period monthly horizon
to Dec 2399 and a 300-period/25-year dense drive), now refused
by name: "end_period_index exceeds the install horizon cap
(208 periods)". The calendar helper vectors in the same file
still pass. This is a genuine design conflict, not a code
defect: a 208-period life cap and a 25-year monthly standing
payment cannot both hold without reinstall. It needs a
maintainer-visible decision — keep the cap and re-scope those
flow tests to within-horizon schedules (calendar arithmetic
unchanged, helper vectors still cover Dec 2399), or scale the
cap by period kind. The tests were not edited to pass.
`tests/test_miner_retractable_wake.py` on the combined tree:
12 passed. Each audit's own tree separately: 43 passed,
3 skipped (outcome/cursor audit; request-pull audit, plus
admission subset 9 passed) and 41/3/2 (A4 tree). The combined
patch is `b01-index-update2-2026-12-10/combined.patch`
against the supplement-8 tree.

### 16.7 Open items this update adds or confirms

1. Signing preimage: the execute transaction's `source` field
   and the install transaction's trigger/end-condition fields
   (`due`, `on_arrival`, `end_period_index`, `max_fires`,
   `max_total`) are read at apply but are not in the signing
   preimage (only `locked`, and now `pull_clock`, when
   present). A proposer rewriting those fields in flight is not
   stopped by the signature today. Closing them needs the same
   signed-when-present treatment and a replay decision; flagged,
   not folded in silently.
2. The 208-period horizon decision (section 16.6), and
   pre-amendment rows not being horizon-bounded.
3. Refusal-class signal, incremental root cache at cap shape,
   past-period insufficient-signal prune: smallest closures
   stated, not built.
4. Arrival-id derivation change and cursor v1 are behaviour
   changes for clients and for any state written before them;
   cursors restart pagination, arrival ids are pure functions
   of the block from now on.
5. Everything in section 15 not replaced above stands: shared
   contended machine, resident cap and refused-arrival deadline
   proposals, hydration validation limits, DHT-snapshot
   remainder, unmeasured grant isolation and admission
   population.

### 16.8 Rerun vectors

Pins: main `569b09de`; supplement-8 evidence head `931b4e6d`;
index comment 7590301510, evidence head `30f95908`; rebased
tree `b01-implementation-569` head `4cf1d00f`; evidence clause
sha256
`85ad0d5a4a92eeeaead341cc764237b7e6b4b4f38efa4f4f7d81da594fcbbd0c`
(1,809 bytes, appendix). Records for this update:
`b01-index-update2-audit2157-2026-12-10/` (probe.py, probe.out,
fix.patch, regression.out),
`b01-index-update2-pull-proof-2026-12-10/` (probe-pull.py,
probe-proof-block.py, probe-meter.py, probe-admission.py,
outputs, fix.patch, regression.out),
`b01-index-update2-a4-idlewake-2026-12-10/` (probe_a4.py,
probe_idle_live.py, outputs, a4-idlewake.patch,
regression.out, regression-miner.out), and
`b01-index-update2-2026-12-10/` (combined.patch,
regression-combined.out, regression-miner-combined.out).

Exact commands, from a supplement-8 tree checkout with the
combined patch applied, Python 3.14 with the tree's
requirements:

```
python -m pytest tests/test_payouts.py tests/test_payouts_apply.py \
  tests/test_payout_triggers.py tests/test_payout_held_legs.py \
  tests/test_payout_fire_verdict.py \
  tests/test_payout_calendar_vectors.py \
  tests/test_b01_owed_closers.py -q
# 41 passed, 3 skipped, 2 failed (horizon refusals, section 16.6)
python -m pytest tests/test_miner_retractable_wake.py -q
# 12 passed (needs data/genesis.json present)
```

Raw vector values a rerun must reproduce exactly: probe clock
rule id
`c7b7664432fab99d9acb3dbeb1c51881f01bdd33e1ddaf5bebe9027815b7c55a`;
plain-terms rule id
`60d1dc0bb47eb47253381f41b17ff914206ad7bd39ebd239beed4aab87ed38af`
(preimage 326 canonical bytes); arrival id
`arrival:302be5ff48d921f3ac4d07582ed4f74c0ae64efa525a89401ef8ae62ab79f06d`;
record leaf
`6545146fcc53e099acdcc45706aaca0fa713614dfc4f1032efaa9ad4183eb58b`;
book root after that settlement
`ffd622e510196c8eda0d4b028a7cfd21c0897794a5fb39c828ed4d2e8177d3fb`;
typical full-book snapshot 3,911,703 canonical bytes, root
`ac6f75d8c37748c9b10112a37a7c0870b32339a2cc389c53857f097448061333`;
cursor example offset 100: 227 raw bytes, 454 hex chars,
`chk` `7fe259a3083aba24`. Timings and RSS are machine figures
and are labelled as such wherever they appear; every hash,
byte count, and verdict above is exact.

### 16.9 Packet shape, clause identity, tx envelope, payee-read bound

The staging packet is canonical: `o20` is the leg count (0 to 4,
absent reads as 0), pairs `o21/o22` to `o27/o28` up to the count
are the legs, `o37` is the verdict, and every leg field beyond
the count must be absent or zero. A nonzero, negative, or
unparseable field beyond the count is a malformed packet, checked
before any declared leg is read, so a no-leg packet carrying a
stray amount or recipient index is refused as malformed — on the
clock a refusal under amendment A4, never a skip; on a pull the
period stays due; submitted, no fee and no settlement id burned.
A skip verdict carrying legs is likewise malformed. Packet fields
parse strictly: a garbage count, amount, index, or verdict is
malformed, never zero. This corrects section 1: staging reads
four leg pairs, not eight; `o29` is the grant verdict stream and
`o30`–`o36` are unread. The appendix clause's four branch packets
pass this rule with fields beyond the count absent or zero. The
rule binds evaluated outputs and relies on unwritten streams
materializing as 0; a nonzero witness refuses fail-closed.

Clause identity is the canonical body. A clause is submitted as
raw `rule_text` by offer and repeated on accept (raw ≤ 8,192
bytes); `canonicalize_clause_v1` strips comments (preserving
`#b`/`#x` literals) and directive lines, collapses whitespace,
and fixes one trailing period, and `clause_body_v1` requires
exactly one `always ( body ).` unit with balanced parentheses,
no nested temporal operator, and no `i12` reference. The
registry stores and its root commits to the body bytes; the
offer id hashes the raw submission, so comment and whitespace
variants share a body and a resident identity but not an offer
id, while token respelling (`o20 [t] : bv[24]`, `{#x01}`, `#x01`
for `#x000001`) is a different body, hash, root, and — under the
proposed resident cap — a different resident text. The
comparison count is a single regex count over the body with no
condition/assignment split; spacing cannot move it.

The signed envelope is a per-type allowlist in
`signing_message_bytes`: common fields `sender_pubkey`,
`sequence_number`, `expiration_time`, `fee_limit`, `tx_type`,
`expire_at_height` when present, and the injected `network_id`;
install adds caps, recipients, period kind, anchor, and `locked`
when present; remove adds `rule_id`; execute adds owner,
settlement id, gross, and `pull_clock` when present. Read but
unsigned today: install trigger/end fields and `clock_retries`,
execute `source` (section 16.7, extended); the destination
consent signature is verified on its own preimage. Stray fields
(`operations`, `custom_inputs`, foreign-type fields) are ignored
at apply and leave the signature valid — envelope malleability
with unchanged semantics, stated; a structural allowlist
rejection is a maintainer decision. A branch-refused payout tx
and a hard-rejected one alike charge no fee and consume no
sequence; a successful install or execution pays one fee-query
step (`o9 + o8`) under the signed `fee_limit` and increments the
sequence, a successful remove increments the sequence fee-free,
and clock/arrival firings are fee-free. `fee_limit` is an int or
decimal string in `0 .. 2^63 - 1`, never rewritten, signed in
its exact representation; a fee above it hard-rejects with no
fee, settlement, or sequence.

The payee read is request-bounded, not only answer-bounded:
`getpayouts` sits in the expensive RPC tier — general bucket
burst 10 refill 5/s plus expensive bucket burst 2 refill 0.5/s
per connection, at most 2 expensive calls in flight globally,
excess refused `RATE_LIMITED` or `BUSY` before the handler runs.
The scan itself remains unindexed (every installed rule's records
per call, up to 4,096 × 512) and carries no read deadline; an
indexed read or a cooperative deadline is the remaining closure,
not built.

### 16.10 Debit matrix, representability, wall-clock regimes,
screen reading, pins

Debit by stage, one reading. Envelope hard rejects (expiry,
sequence, signature, structural checks, malformed `fee_limit`),
admission refusals, clause screen/guard refusals, and every
payout refusal — install shape/lock/held/guard, remove
shape/lock/held/guard, submitted and pull refusals at parse,
no-rule, no-clause, not-due, meter, skip or refund verdict,
malformed legs, already-settled, record/submitted/per-execution/
period caps, max-total, held cover, and balance cover — debit
nothing: no legs, no fee, no sequence consumed, no settlement id
burned, and a refused pull leaves its period due. The fee stage
runs after staging, so a fee above `fee_limit` or above the
sender's post-legs balance rejects the whole transaction
atomically with the same zero outcome. Accepted install pays one
fee-query step (o9+o8) under `fee_limit` and consumes its
sequence; accepted remove pays no fee — it is not a fee-bearing
type — and consumes its sequence; accepted submitted/pull pays
the presenter's fee and debits the owner's free balance or the
held balance by the leg total; an arrival refusal leaves the
credit whole and writes nothing, the crediting transaction paying
its own per-transfer fee; clock paid/refund/skip/insufficient/
missed are fee-free with no sequence, debiting owner or held
only on paid/refund. Correction to section 1: remove does not
pay main's fee. A skip verdict at the 512-record cap
cannot write its record; the clock settlement id alone goes on
the books (ids-only, no missed id), so the due point is consumed
instead of re-stepping every block — a clock id with neither a
record nor a missed id is exactly this case (probe:
records stay 512, clock id present, no missed id).
Canonical state is a property of the apply path: hydration
validates rule-id recompute only, and non-canonical rows
(negative held/counters, bogus verdicts, duplicate keys, records
past the cap) restore and root silently until they mismatch a
peer or the next block. The 4,096 book cap is enforced at
admission and, in this update, at apply: an install for a new
owner at a full book is refused `payout_not_installed` with the
cap named, so a proposer cannot install past it; replacement of
an installed row is unaffected. Every scale bound in this text
is therefore a consensus bound on installed rows.

Representability is disclosed, not guarded. Caps, `max_total`,
presented gross, held, and balances have no upper bound at
install, admission, or apply; staging checks leg totals in exact
integer arithmetic against caps and cover and never truncates.
Book-fact and gross feeds are unmasked: read at bv[24], a settled
or held value above 16,777,215 is seen modulo 2^24, and clause
arithmetic wraps modulo its declared width, so a pacing guard
such as `i26 + i1 ≤ 150` can pass on wrapped arithmetic while
node caps still bind the legs. Widths are clause-chosen: the
screen requires one explicit width per stream, not bv[24] for
the leg streams, so the 16,777,215 leg bound is a property of
the evidence clause's typing, not of the node. o9 is
governance-emitted (absent = fee model inactive; present =
0..2^63−1 or the step fails), `fee_limit` is 0..2^63−1 with
absent = 0 and malformed a hard reject, and the clock path has
no fee to represent. Smallest closures, not built: a declared
bound on caps/gross, feed clamping or refusal above width,
and prescribed leg/feed widths in the screen. (Staging refusal
of unparseable outputs is implemented in section 16.9.)

Wall clock is regime-dependent. The 30 s interval holds while
the mempool is below threshold and for clock-caused idle wake
blocks (at most 2,880/day); sustained mempool load seals faster,
and a due retractable seals on a 2 s throttle with the sweep
running in that block, so 2,880/day bounds clock-caused wakes,
not sweep steps. An insufficient cohort holds the wake open one
block per interval for the whole period — alone 2,880
evaluations/day, in a full book 90/day/rule at 368,640
attempts/day total — ending at funding, period roll, removal,
or the 208-period horizon (pre-amendment rows unbounded).
Retention is settlement-count based (512 records/keys, ≤ 209
clock-family ids), not wall-clock: 512 weekly settlements is
about 9.8 years, and the same cap can be reached in a busy day
on the submitted/arrival paths. Delay is blocks; wall time is
(blocks−1) intervals span, at most blocks intervals from due:
full book 32 blocks = 930 s span / ≤ 960 s from due at 30 s,
62/64 s at 2 s. A4 retries=3 is 4 attempts, spanning 3 intervals
if reached every block and 96 blocks (48 min idle) under full
rotation, inside a daily period either way.

Bounded means shape and counts: text 8,192 bytes / 32
comparisons / depth 32, at most 4 staged legs, 512 records and
keys, 128 + 128 clock-family evaluations per block, 4,096
admitted owners. Engine work per step, clause build wall time,
due-scan, and root recompute are measured, not bounded by the
screens or the meter, until a deterministic work counter exists;
the resident-text cap remains a proposal. Section 1's "three
screens bound cost together" reads as shape only.

Screen reading: a clause is exactly one `always ( body ).` unit;
two wrappers joined by `||` are rejected, never read as
alternatives. Inside the one wrapper a disjunction — of
conjunctions or of single-output assignments — passes the screen
as one logical clause, comparisons counted across alternatives,
one width per stream across the body; staging reads the emitted
leg values, and which satisfiable alternative the engine emits
is not pinned. Bodies writing o29–o36 beside o20 file as payout
clauses, but staging reads o20–o28 only. The written form the
native engine returns for a surviving disjunctive body is not
measured and not claimed.

Pins: main `569b09de`; engine tau-lang
`6ea436e8d3113a7d90635b9d06113e5bc506176c` via the standalone
image's `TAU_LANG_REF`; parser
`7623ab8ddc19aeb33e1918342092a6d7092c40c4` as tau-lang's
`external/parser` submodule at that ref, inherited through the
engine pin and not pinned by this repo's Dockerfile; evidence
heads as section 16.8.

## 17. Third announced update (2026-12-11)

Ten further internal audits, records under
`b01-book-start-2026-12-11/`, `b01-archive-reorg-2026-12-11/`,
`b01-cohort-delay-2026-12-11/`, `b01-db-roundtrip-fix-2026-12-11/`,
`b01-proof-rpc-2026-12-11/`, `b01-p0-horizon-repr-2026-12-11/`,
`b01-p1-adversarial-2026-12-11/`, and
`b01-p01-closures-2026-12-11/`,
`b01-payee-completeness-2026-12-11/`, and
`b01-payee-completeness-build-2026-12-11/` on this branch. Where this section
conflicts with earlier sections, this section wins. Built and
measured in the lab tree, not only proposed: the database
projection fix with stored root and full-verify start, the
payment-proof RPC read with an enforced answer bound, one
256-evaluation meter for the whole payout family, the payee page
slicing before entry construction with a cursor length cap,
submitted-id and representability bounds with overflow-refusing
pacing, a per-kind install horizon (month 299), one-id
renewal carry-over, payee completeness (declared-recipient
index plus per-recipient subroots), and record origin and
timestamp fields. Stated open, not built, in section 17.11:
dirty-row writes, start shape validation, cursor format v2, the
late-renewal gap, the submitted pays-once reset across
reinstall, root recompute at cap shape, and the resident-text
cap. No approval is claimed and no implementation pull request
is opened before a design decision.

### 17.1 Book storage and start integrity; projection defect found and fixed

The book is held whole in memory and restored whole at start;
rows persist in a keyed table (`rule_id` primary key, owner
unique), one rule reads by owner in 0.020 ms at one record and
1.165 ms at the 512-record cap, and the payee read is a scan
(section 17.7 prices its worst case and its closure). A lazy
row-keyed live book with O(1) unverified start is rejected at
the stated 4,096-rule scale: measured full-verify start is
0.42 s at a full book with one record per rule, 3.73 s at 16
records per rule, and about 64 s by arithmetic at the
512-record cap book-wide, a shape that needs about 2.1 million
settlements to reach; the lazy book would save under a second
of boot in the typical full-book case and verify nothing, at
the price of due-order, root-leaf, and rollback machinery the
cap does not need. The per-block cost is the real term, not
start: snapshot plus full-table replace is 0.2255 s per block
at 4,096x1, 1.2472 s at 4,096x16, and about 17.25 s by
arithmetic at 4,096x512, paid on every accepted block whether
or not the book changed (dirty-row closure, section 17.11).

One defect found by round-trip measurement outranked the
architecture question and is fixed. The database projection
dropped four root-covered fields — `clock_retries`,
`installed_period`, `clock_attempts`, `clock_attempts_period`
— so a rule installed through the live apply path with
`clock_retries = 2` could not restart from its own database at
all (the restored id did not recompute), and every
live-installed rule restarted with a silently different root
because its install period was dropped. The four fields are
now columns in `payout_rules_v1`, added by the same additive
migration pattern as `records_json` and `held`, written and
read back by the canonical row write and load, and carried by
the one-row facade read, which had the same omission. After
the fix, the same live install — due rule, two declared
retries, one spent by a sweep refusal in the install period —
restarts with an identical root and identical snapshot rows,
steps again through the sweep, and exhausts its remaining
retry budget on schedule; the budget is not reset by a
restart. Existing databases migrate additively: old rows
default to no retries, no install period, no attempts, exactly
what the old projection could represent, and root as before.

The book root and rule/record counts are now stored in
`payout_book_meta` in the same transaction as the rows, and
start verifies the restored book against them by default,
refusing to load on mismatch — tampering a stored held balance
is refused at boot with both roots named — at the full-verify
start cost stated above. A database written before the stored
root boots unverified as before and gains a stored root at the
next canonical write; deleting the stored meta likewise boots
unverified, stated, not hidden. The stored root is integrity
against corruption and stale or partial writes, not against a
writer who rewrites rows and root together; that anchor
remains the head state hash. What restore let through before
is measured, 47 cases: negative or inflated held, records over
cap, bogus verdicts, negative legs (the payee read then
returned a -500 entry), duplicate ids, a 4,097-rule book — all
restored with a changed root and nothing comparing it. The
stored-root comparison catches every root-changing case in
that list at boot. Normalised fields (empty verdict read as
paid, float amounts truncated, string held coerced) attest as
their normalised form; the root does not claim byte-level
identity with stored JSON. Shape validation beyond the root
comparison is a measured prototype, not built
(section 17.11).

### 17.2 Record archive and the proof RPC read, bound 8,192

Removal and replacement delete the node's copy, never the
verifiability of a copy the payee already holds, measured: a
bundle taken while the rule is installed verifies offline
against the pre-removal root after removal and after
replacement, and does not verify against the current root —
the anchor is the root of the block that carried the payment.
The payee read after removal returns nothing and old records
do not leak into a replacement row. Archiving all 512 payments
of one rule costs the payee 146,147 B as one shared final
archive (285.4 B per payment, records once plus row payload
and one row proof; the verifier recomputes the records root),
not 1,275,428 B of separate bundles; per-payment bundles
measure 1,774 B at one rule and 2,705 B at a full book with
one record per rule, at most 21 hashes. The alternatives are
priced and not adopted: records also carried in the block body
cost 62,464 B per block typical and 150,272 B worst at full
clock meter, duplicated in history forever (65.7 GB per year
typical and 158 GB worst as a churn bound, not a steady
state); a root-only archive entry in state measures 310 B per
removed rule but is unbounded across generations (1,000,000
removals are 310 MB of hot state) and still needs the record
fetched before removal. Kept-bundle archive stands: node cost
after removal zero, payee cost one fetch while installed,
failure mode a payee who never fetched, stated plainly.

The owed exposure is built: an external payee fetches one
payment's bundle from a node with
`getpayouts <owner> proof <settlement_id>`, byte-identical to
the book API's bundle, in the same expensive rate-limit tier
as the page read (burst 2, refill 0.5/s, concurrency 2),
because serving a proof restores the whole persisted book.
The settlement id is the verbatim remainder of the command
line, never lower-cased, so a submitted raw id with spaces and
mixed case round-trips. Named errors: `PAYOUT_RECORD_NOT_FOUND`
for an installed rule with no such record,
`PAYOUT_RULE_NOT_INSTALLED` when no rule is installed for the
owner — its message states that removed or replaced rules are
not retained and the bundle must be fetched before removal —
`PAYOUT_PROOF_TOO_LARGE` over the bound, and
`PAYOUT_PROOF_UNAVAILABLE` when persisted rows do not
reproduce the stored root, rather than serving a proof under
a root the node cannot vouch for. The answer bound is
enforced in the book API itself
(`MAX_PAYMENT_PROOF_BYTES = 8192`, canonical-JSON bytes), so
no caller can be handed an unbounded answer and over-bound is
a named error, never a truncated bundle. Worst legitimate
shape measured 5,368 B (4,096 rules, target at the 512-record
cap, 8 recipients, worst record, sweep cursor set, 21
hashes); enforcement is demonstrated with a digit-stuffed
terms shape whose bundle is 10,535 B and is refused by name.
Terms integers are now bounded at install (section 17.8),
which closes that corner for new installations.

What a verifying bundle does not prove, all measured: a bundle
from a self-built book verifies against its own root, so the
caller must supply a root chained to a header `state_hash`
(section 16.3), never the bundle's own `book_root` field;
inclusion is not validity — a restored row with a negative leg
produces a verifying bundle, and validity remains the header
chain's claim; uncommitted fields (`row_index`, extra fields)
are ignored, not rejected, so consumers must read only the
committed fields (owner, rule id, record index, record, row
payload, sweep cursor, root). Verification is 43.5
microseconds; generation is O(book) — 0.203 s at 4,096x1,
3.016 s at the 256x512 sample, about 48 s by arithmetic at
4,096x512 — because it recomputes every row leaf. The
expensive tier is therefore load-bearing, and a cached
row-leaf layer is the named closure (section 17.11), not
built. The verifier itself has no input caps; capping proof
length at 21, hash width at 64 hex, and legs at 4 before
hashing is a one-line-class hygiene item, stated.

### 17.3 Due-cohort delay table; service rate stated neutrally

Installed scale is unchanged: book cap 4,096 enforced at
admission and apply, sweep floor 128 attempts per block
fee-free. Delay, sweep only, exact arithmetic; the 2 s column
is block-count times interval only and is not demonstrated
throughput, because measured full-meter evaluation wall
already exceeds 2 s per block.

| Due cohort | Blocks at 128/block | At most from due, 30 s | At most from due, 2 s |
|---:|---:|---:|---:|
| 4,096 | 32 | 960 s = 16 min | 64 s |
| 10,000 | 79 | 2,370 s = 39 min 30 s | 158 s |
| 100,000 | 782 | 23,460 s = 6 h 31 min | 1,564 s |
| 1,000,000 | 7,813 | 234,390 s = 2 d 17 h 6 min 30 s | 15,626 s |

Rows past 4,096 are arithmetic conditional on a future cap
change, for which no governance dial exists today; they are
labelled arithmetic, never measurement. A presenter-paid pull
meter of a further 128 per block halves those block counts
where presenters cover it (4,096 drains in 16 blocks, 100,000
in 391, 1,000,000 in 3,907); it is a ceiling, not the floor,
and section 17.6 now bounds the family total. Sustained floor
at 30 s is 128 x 2,880 = 368,640 attempts per day theoretical,
cap-bound in practice: a 4,096 book cannot produce that many
settlements, and the figure bounds attempts including
insufficient re-attempts. A daily cohort of 100,000 drains
inside one daily period; a daily cohort of 1,000,000 exceeds
daily capacity and the backlog grows without bound at this
meter, stated as a service-rate limit of the formula.
Refusing or insufficient cohorts consume attempts, so N reads
as N plus refusals.

Service rate is part of any scale claim, stated neutrally at
equal cohort size and equal 30 s interval, floor rates only:
at 16 per block the same cohorts need 256 / 625 / 6,250 /
62,500 blocks — exactly 8x the delay of a 128-per-block floor
up to ceiling rounding (368,640 against 46,080 attempts per
day). A book that can hold N accounts but services 16 per
block still needs ceil(N/16) blocks to drain N simultaneously
due; storage capacity and service rate are different axes,
and a scale statement is incomplete without its drain delay
attached. What binds first at 100,000 is not delay, which
stays inside one daily period, but distinct resident texts
(single-digit break if the proposed 2-text cap is not
adopted), root recompute at record-cap shape (already about
42 s arithmetic at 4,096, about 17 min extrapolated at
100,000; closure is a per-row root cache, not built),
combined sweep-plus-pull per-block wall at typical shape
(about 28.9–29.9 s extrapolated of a 30 s interval), and
worst-case storage (about 50.7 GB canonical extrapolated
floor; typical about 95.5 MB).

### 17.4 Record and storage bounds, absolute

Record shape `{id, block, legs, verdict, held_delta}`, at most
4 legs, 96-hex recipients, amounts at most 16,777,215.
Measured canonical-JSON sizes: typical clock 1 leg 244 B,
typical submitted 2 legs 391 B, worst clock 587 B, worst
submitted 748 B (4 legs, 8-digit amounts, 128-character raw
id, 6-digit block height). The 128 cap was characters, not
bytes: a 128-character raw id of control characters expanded
the record to 1,388 B and the settlement key by the same
640 B, taking the section 16.2 envelope from about 2.08 GB to
about 4.76 GB canonical arithmetic — the 2.08 GB figure was a
printable-shape bound, not the absolute bound, and is
corrected here. The closure is built (section 17.8): the
submitted raw id is at most 128 characters, printable ASCII
without quote or backslash, checked in the one parse function
shared by admission and apply, so 128 characters are exactly
128 canonical bytes per copy and the 2.08 GB envelope
(2,077,458,453 B decomposed: records 1,572,868,096 B,
settlement keys 499,126,272 B, row overhead 5,464,085 B) is
the absolute bound. Spaces remain legal; non-ASCII, tab,
quote, and backslash ids that were legal before are now
refused by name, stated as a refusal of previously legal ids.
Settled keys are untouched.

Outside that envelope, stated: clock-family ids-only keys
(missed, insufficient, skip at cap) consume no record slot and
are never pruned — over the horizon a rule can add about 627
such keys, about 50 KB per rule and about 205 MB book-wide on
top of the envelope, for a rule that also holds 512 submitted
records; pre-amendment rows have no horizon bound on this
term. SQLite page overhead and in-memory book size at cap
remain unmeasured; canonical bytes are a floor. Reaching the
envelope needs about 2.1 million settlements; it is a
provisioning bound, not a forecast, and the typical full book
is 3.9 MB. Both sentences belong together. Nobody pays for
storage: install and submitted/pull pay the standard
transaction fee, arrival rides the crediting transaction's
fee, clock firings are fee-free, and no fee is earmarked for
the nodes that replicate the book — a subsidy from node
operators, sized by the envelope, stated rather than
discovered from it. Mitigations are priced in the record:
record cap 512 to 256 halves the worst canonical size to
about 1.04 GB and halves installation lifetime; prune-by-age
keeping the last 64 records with keys kept floors at about
0.70 GB because keys dominate; a per-record fee deters dust
and churn but does not internalise storage without a rent or
distribution mechanism that does not exist.

### 17.5 Reorg and tamper read semantics

Stated in one place, measured at book and persisted-row level.
Records are book state, written in the same canonical-state
transaction as balances and the tip; a crash leaves the whole
block or none of it, demonstrated at database level by
rollback leaving the prior branch's rows and root intact.
Reorg rebuilds state by replay of the new branch and
full-replaces the payout rows, so a read after a reorg returns
the new branch's records only — never a merge, never the
orphaned branch. A pagination cursor is bound to payee and
book state; any settlement, install, removal, or reorg
between pages makes it stale with the named error
`cursor is stale: the payout book changed since it was issued`,
never a shifted page; the same-branch control pages normally.
A kept bundle from an orphaned branch still verifies against
that branch's root and does not verify against the new
branch's root; canonicality comes from the header chain, not
from the bundle. Tampering with a kept copy is rejected by
the root in every measured variant — amount, recipient,
verdict, block height, `held_delta`, leg dropped or added,
record index, records count, sweep cursor, book root, proof
hash, proof side — with the untampered control verifying; a
false supplied `payout_rules_root` in the meta components is
ignored and replaced by the bundle's own root, and a tampered
record yields no state hash. Pays-once holds across crash,
restart, and reorg, measured: duplicate submitted, clock, and
arrival ids are refused by name, restart from database
reproduces the root and refuses replay, and the stored-root
check refuses a tampered held balance at boot. What is
code-read, not probed: the reorg path itself and crash
atomicity are existing node machinery; no live two-node reorg
run or crash injection stands behind this, and none is
claimed.

### 17.6 One meter for the payout family: 256 per block

The heaviest block was not 128 sweep plus 128 pull. Payout
transactions are fast-lane, the rule-transaction budget does
not count them, block reservation is 1,000 transactions, and
submitted and arrival evaluations carried no meter: 128 sweep
plus 128 pull plus 872 submitted is 1,128 clause evaluations,
about 101.5 s at the posted 0.09 s per step (2 resident
texts), before root, snapshot, and database rows. At typical
shape with sweep and pull only the block is 15.2 / 23.4 /
27.3 s on the slowest-median, evaluation-rate, and p95 bases
and fits; at 4,096x16 it is 29.6 s on the p95 basis before
any extra loop work; at cap shape root, snapshot, and
full-replace alone are about 90.9 s arithmetic. Every fit is
conditional on the resident-text cap or on owners sharing
texts: at 8 distinct texts the 256 metered evaluations alone
are 66.6 s arithmetic (section 17.11).

Built: sweep, pull, submitted, and arrival share one total of
256 evaluations per block, with the loop family (pull,
submitted, arrival, which runs before the sweep) bounded at
128 and 128 reserved for the block-end sweep, so a submitted
flood cannot push a clock period past its due point, which
never catches up. Refusal semantics, all named, pays-once
intact: submitted and pull are refused before evaluation with
the meter named and the settlement id unburned, and the same
id settles in a later block exactly once; arrival keeps its
credit, settles nothing, and logs the named deferral with the
arrival id unburned — stated plainly, there is no arrival
retry mechanism because the crediting transaction cannot
enter twice, so a meter refusal loses that credit's routing
rather than deferring it, and what is guaranteed is no
double-pay and no silence; the sweep defers through its
persistent cursor without consuming the due point. Counting
is conservative: a step the meter admits counts even if the
clause then refuses. Grant evaluation is not payout family
and is not in this meter. Submitted throughput per block is
now explicit and deferrable, which is the stated price.

### 17.7 Payee read: slice before building, cursor length cap

Pagination bounded the answer, not the work, measured: an
all-hit page of 100 cost 1.78 s at the 256x512 sample because
every entry was built before slicing, about 28.4 s arithmetic
per page at 4,096x512, and full pagination of the worst payee
was 20,972 pages at about 166 h arithmetic — a denial-of-
service surface and a usability failure at the same time,
mitigated only by the expensive-RPC tier. Built: the scan
counts matches and materialises only the requested page's
entries, on both the book path and the persisted-rows path,
entry order identical to the full list; the persisted path
parses each row once instead of three passes. Measured at the
sample, page of 100: 2.283 s before, 0.061 s after, 37.5x on
that run (26.7x on an earlier run; shared-machine variance,
same order); absent payee 0.042 s. Arithmetic at 4,096x512:
about 36.5 s per page before, about 0.97 s after. Stated:
full pagination remains O(pages x scan); a scan-position
cursor (format v2) and a payee index are not built
(section 17.11). The index prototype measured about 324 B per
entry as built, about 680 MB arithmetic at 2,097,152 entries,
and stays rejected at stated scale.

Cursor abuse, measured: foreign payee, stale state, uppercase
hex, odd length, empty, offset beyond entry count, and offset
10^30 are refused by name, as are malformed limits. The
checksum is unkeyed, so anyone can mint a cursor for any
offset given payee and current state — jump-to-any-page over
public book state, not a leak, but "issued by the node" must
never be assumed; replay of one cursor is unbounded while
state is unchanged, which is why the rate limiter is
load-bearing. Built: a cursor length cap of 462 hex
characters, the longest cursor the format can issue, checked
before hex-decoding.

### 17.8 Representability bounds and overflow-refusing pacing

Disclosed in section 16.10, now guarded. The defect class:
caps, gross, held, and balances had no upper bound, feeds were
unmasked, and a value above 16,777,215 read at bv[24] wrapped
modulo 2^24, so a pacing guard `i26 + i1 <= 150` passed on
wrapped arithmetic, the shipped percentage templates paid the
wrong leg from gross 838,861, and held of exactly 2^24 read as
0 so the refund never fired and funds stayed behind the
replace/remove refusal. Node caps always bound the legs in
exact integer arithmetic; what wrapped was the owner's clause
policy, not a consensus cap or another account's funds, stated
exactly. Widening feeds to bv[64] was rejected as the smallest
closure: it breaks the evidence clause's typing and does not
raise the maximum leg.

Built, with the 1,809 B evidence clause byte-identical:
install bounds `max_per_execution <= 67,108,860` (four bv[24]
legs; the standing `max_per_period >= max_per_execution`
invariant makes the effective per-execution bound
16,777,215, and the four-leg ceiling is the representability
cap refused when crossed), `max_per_period <= 16,777,215` so
the spent feed is exact, `max_total <= 2^64-1`, and
`anchor_ts <= 253402300799`; gross bounded
`0 <= gross <= 16,777,215` in the shared parse, admission and
apply identical (apply previously did not check negative);
a settlement taking held past 16,777,215 refused by name
before staging on every engine path, with a book-level
backstop, so the held-equals-2^24 trap is impossible for new
installations and draw-down is never refused by this bound;
overflow-refusing pacing — `spent + gross >= 2^24` refused
before evaluation on all three paths (submitted named with id
unburned and retry next period, clock consuming the due point
as missed or retry, arrival keeping its credit with a named
log, pull left to the sweep, which refuses it as missed in
the same block because spent does not fall inside a period);
defensive feed clamping saturating the bv[24] feeds at
16,777,215, which never fires for new installations and turns
legacy-row wrap into saturation, stated as a deterministic
behaviour change; and the example percentage templates
rewritten in exact division form. Every bound is tested at
its edge, accepted at the maximum and refused at maximum
plus one. Stated not supported: period throughput and held
accumulation above 16,777,215 for new installations; if that
becomes a product need, the path is prescribed widths and a
new clause, not loosening the bound. Legacy rows above the
bounds still restore; held above the maximum drains in
clamped refund legs instead of locking.

### 17.9 Horizon per kind, month 299; renewal carry-over

The 208-period install cap and a 25-year monthly standing
payment could not both hold: end period 299 (300 monthly
payments) and 4799 were refused by name, which is exactly the
two calendar-flow failures stated in section 16.6. Built:
the horizon is per period kind, `{day: 208, week: 208,
month: 299}`, read by the install gate and the due-period
backstop, with the error naming the kind's number. Day and
week are unchanged; month 299 is 300 firings inclusive. The
worst-case storage envelope does not rise, because 300 paid
firings stay under the 512-record cap; a 600-period monthly
horizon would buy no dense payments, since the record cap
refuses the 513th settlement — one installation's dense
monthly maximum is 512 payments, about 42.7 years, whatever
the horizon. Horizon is a live-row and re-consent bound, not
a cumulative storage bound. The calendar flow test was
re-scoped inside the horizon (end 4799 to end 299, jumping to
period 299); the 62-schedule by 4,800-period helper grid to
Dec 2399 is untouched, and the dense 300-period 25-year test
passes as written. Rows installed before the amendment
without an install period remain horizon-unbounded, as
before, stated.

Renewal, measured before the closure: renewing early, inside
a period the old rule already paid, paid that period again
under the new rule id; the safe window was exactly the first
period after expiry; renewing late skipped periods
permanently; reinstalling identical terms reset every counter
and replayed submitted, clock, and arrival ids. Built, small:
when install replaces a rule that already paid (paid or
refund verdict) the current period, the new row is seeded
ids-only with that period's clock id under the new rule id,
so early renewal does not double-pay, the next period fires
normally, renewal at expiry plus one is unaffected, skip and
missed carry nothing, and identical-terms reinstall inside a
paid period does not refire. Export the proof archive before
renewal: the old row's payee read does not survive it
(section 17.2). Drain held before expiry: replace and remove
stay refused while held is above zero, and a clause that
allows refund only through the clock path locks held after
the horizon passes; held carry-over across replace would
change that stated refusal and is a separate decision, not
folded in silently.

### 17.10 Payee completeness and record origin/timestamp, built

Audited first, then built, records
`b01-payee-completeness-2026-12-11/` and
`b01-payee-completeness-build-2026-12-11/`. Before this build a
payee could prove inclusion of each payment held and read a
coverage-labelled scan of the installed book, but could not
prove a negative — no other payment to me in a range — from
anything the node serves: an inclusion bundle reveals one
rule's path and says nothing about other owners' rules, a
settlement with no leg to the payee never appears in the payee
read, a removed rule's records are deleted so empty is
indistinguishable from never-paid, and a rule that installs,
pays, and removes inside a range is invisible at both
endpoints. Completeness inside one rule was provable by full
reveal against the committed records root and count, but no
read served it, and the scan page was not Merkle-bound to the
root it names.

Both layers are now built, not proposed. Layer 1 is a sorted
declared-recipient index — entries `(payee, owner, rule_id)`,
one per declared recipient per installed rule, at most
4,096 x 8 = 32,768 entries at 292 B canonical each — whose
root and count are bound in the book root (v3 preimage: rows
root, declared root, sweep cursor, declared count, rows
count), so the count a range proof relies on cannot be chosen
by the server. It is cached separately and invalidated only
on install, remove, or replace; settlements do not rebuild
it, pinned by test. Root at cap shape computes in 1.317 s, a
lifecycle-block cost only on the first root after a lifecycle
change. Layer 2 commits per-recipient subroots
`{payee, root, count, total}` in each row leaf, in declared
order, over that recipient's payment entries in settle order;
repeated legs to one payee in a settlement merge into one
entry, held legs appear in no subroot, and declared-but-unpaid
is a first-class proof (count 0, total 0, empty-tree root).
Subroots are derived, not stored: snapshot rows gain no
subroot or index bytes, and the cost is root computation, not
state. The audit's two-layer price was about 13 MB worst-case
book state against about 2.79 GB for a global per-leg payee
index updating on every settlement; the built form carries
the payee address in each subroot entry (204 B canonical
against the audit's 104 B estimate) so the row payload is
self-describing.

Exposure: `getpayouts <payee> completeness`, same command and
same expensive tier as the proof form, with the same
restore-and-check-stored-root discipline. One bounded bundle
verifies offline against the book root either every installed
rule declaring the payee plus every payment to them in each,
or that no installed rule declares them at all — which, legs
paying only declared recipients, proves no installed rule can
have paid them. Bound 1,048,576 B, fail-closed with the named
error `PAYOUT_COMPLETENESS_TOO_LARGE`, never truncated.
Measured: typical declared-and-paid 4,775 B, typical
undeclared 957 B, absent at cap shape 2,346 B with 15 proof
nodes, one declaring rule at cap shape 8,761 B, one rule at
the 512-record cap paying the payee every time 172,556 B
built in 0.306 s. The bound bites where the answer is
inherently large: a payee declared by all 4,096 rules would
be 6,797,708 B and is refused by name; there is no per-owner
slicing of the completeness form in this build, stated, and
the paged scan remains available for that shape, unproven as
before. Verification rejects a withheld declaring rule, a
withheld payment entry, an inflated amount, rewritten entry
origin or timestamp, a dropped boundary leaf, an extra
unexamined proof node, and a wrong root; shown terms must
recompute to the rule id the index names.

Scope is the installed book at one root, and the bundle says
so: `installed_rules_only`,
`removed_or_replaced_rules_retained: false`. A bundle kept
from before removal verifies against the pre-removal root and
fails against the new root; after removal the same payee
proves the negative over what remains installed, which says
nothing about the removed generation. History including
removed generations and intra-range negatives remain
unprovable from current state; closing them needs retained
commitments per removal (tombstone root 310 B, unbounded,
310 MB per million removals), block-carried records
(65.7–158 GB per year clock-family churn bound), or payee-side
archiving, and remains a retention decision, priced in the
audit record. Settlements with no leg to the payee are not
listed: absence of payment is proven, absence of firing is
not. Range-by-block absence is not a separate form: entries
carry block and timestamp, so a verifier can filter the
proven complete set by range, but the bundle does not prove
a range statement smaller than the full set.

Record fields, built with it: records now commit origin
(`src`, one character — clock sweep, request-pull, arrival,
submitted), closing the pull-versus-sweep blindness where both
settled under the same clock id, and block timestamp (`ts`),
committed only when the apply path has a block height;
height-less apply commits neither rather than a fabricated
zero. Absent-stays-absent: the payload emits `src`/`ts` only
when set, explicit null is absent, present-but-invalid is
refused by name and never stripped. The record leaf domain is
versioned by presence — v1 when neither field is committed,
byte-identical to the pre-field leaf so an all-old rule's
records root is unchanged, v2 otherwise — and inclusion
bundles name their leaf version; stripping `src`/`ts` from a
v2 record re-roots it as v1 and fails against the committed
records root. Size is +26 B per record for both fields
together on the probe shape, +54.5 MB arithmetic at the
4,096x512 cap, the only stored-state growth in this build.
Root-shape changes are declared: book root v2 to v3, row leaf
gains recipient subroots, record leaf v2 for new-shape
records; pre-v3 inclusion bundles keep verifying under the v2
formula against their historical root, and the inclusion
worst shape grows by about 160 B arithmetic on the measured
5,368 B, still far under the 8,192 B bound. What remains
uncommitted, stated: funding gross and remainder, fee amount
and fee beneficiary, pull presenter and arrival sender, and
leg kind — address fields at about 110 B per record each
(231–245 MB book-wide at cap) against receipt and block-scan
derivability, a maintainer decision, not built.

### 17.11 Open items this update adds or confirms

1. Dirty-row writes are a measured proposal, not built:
   128 sweep rows write in 0.0004 s at 4,096x1 and 0.0013 s at
   4,096x16 against 0.1016 s and 0.6618 s full replace,
   254x to 509x cheaper at full-book shapes for the sweep
   maximum. They land separately with a differential
   completeness test, because a missed dirty owner is a
   silent disk/memory divergence and the stored root is its
   detector, not its excuse. Until then every block pays the
   full-replace term in section 17.1.
2. Start shape validation is a measured prototype, not built:
   book cap, duplicate owners, record cap, non-negative
   counters, attempts within budget, duplicate keys and ids,
   verdict and leg shape, held-delta sum — 0.0079 s at
   4,096x1 beside the root recompute. Each invariant must
   first be proven to hold for every legitimately reachable
   history, including signal keys without records and
   arrival-key pruning, or validation will refuse honest
   books. The stored-root comparison in section 17.1 is what
   ships now.
3. Cursor format v2 carrying scan position, and a payee
   index, are not built: full pagination stays O(pages x
   scan) at about 0.97 s arithmetic per page at cap shape
   (section 17.7). The per-row root cache that would make
   proof generation and cap-shape root recompute O(21) after
   the block's root is likewise not built; root recompute at
   cap shape remains about 73 s arithmetic cold, and the
   block does not fit at that shape on persistence alone
   (sections 17.2, 17.6).
4. The late-renewal gap stands: periods skipped by a late
   renewal never catch up. The submitted and arrival
   pays-once reset across reinstall stands: pays-once scope
   is per installation — `(owner, installation, executor,
   id)` — and remove plus reinstall of identical terms
   replays all three id families with counters reset,
   measured. The one-id carry-over closes only the clock
   double-pay inside a paid period. A monotonic sequence
   tombstone (one bounded entry per owner, about 1.27 MB
   worst) is the priced smallest closure that would make
   renewal explicit and identical-terms replay impossible;
   retaining submitted keys across reinstall is priced and
   not recommended, as it converts the bounded book into
   unbounded key retention.
5. The resident-text cap remains a proposal, and every
   worst-block fit in this section is conditional on it or on
   owners sharing texts. The refused-arrival deadline,
   refusal-class signal, signing-preimage coverage, and
   everything in sections 15 and 16.7 not replaced above
   stand.
6. Payee completeness is tip and installed-book only
   (section 17.10): history including removed generations,
   intra-range negatives, absence of firing, and per-owner
   slicing of the completeness bundle are not built; the
   1 MiB bound refuses the declared-by-everyone shape by
   name. Funding gross, fee beneficiary, presenter, and leg
   kind remain uncommitted record fields, priced in
   section 17.10.
7. Arrival meter refusal loses that credit's routing rather
   than deferring it (section 17.6); making it deferrable
   needs new queue state and is a separate design decision.
   Verifier input caps for untrusted bundles are stated in
   section 17.2 and not built.

### 17.12 Regression and rerun

Full payout, B01, and K-05 test files on the built tree:
**125 passed, 27 skipped, 0 failed**, including 16 new
closure tests, 10 new payee-completeness tests, and the two
calendar-flow tests that failed under the flat 208 horizon;
the records are
`b01-p01-closures-2026-12-11/regression.out` (115 passed,
27 skipped, 0 failed at that stage) and
`b01-payee-completeness-build-2026-12-11/regression.out`
(125 passed, 27 skipped, 0 failed, 398 s). The path there
is stated, not smoothed: the projection fix moved the stated
baseline from 82 passed, 3 skipped, 2 failed; the proof RPC
read added 5 tests for 87 passed, 3 skipped, 2 failed, both
failures the calendar horizon refusal; the per-kind horizon
and the closures close both. Probes for every audit in this
section are on this branch beside their reports, with patches
where code changed (`b01-db-roundtrip-fix-2026-12-11/`,
`b01-proof-rpc-2026-12-11/`, `b01-p01-closures-2026-12-11/`,
`b01-payee-completeness-build-2026-12-11/`),
each patch verified to apply cleanly to the tree before its
task and reproduce the built tree. All wall times are one
shared contended machine unless stated; figures at 4,096x512
are labelled arithmetic from the 256x512 sample or exact cap
arithmetic, never measurement.

## Appendix. Evidence clause, verbatim

The main evidence clause of section 12.6, reproduced byte for byte
(no trailing newline in the measured text): 1,809 bytes, sha256
`85ad0d5a4a92eeeaead341cc764237b7e6b4b4f38efa4f4f7d81da594fcbbd0c`,
31 comparisons and depth 9 under main's own
`clause_comparison_count` and `clause_paren_depth`, verified with
the cited tree's functions. The same bytes are published as
`b01-consolidation-audit-2026-12-10/evidence-clause.txt`.

```
always ( (i30[t]:bv[16] = { #x0001 }:bv[16] -> (o20[t]:bv[24] = { #x000003 }:bv[24] && o21[t]:bv[24] = (((i1[t]:bv[24] / { #x000064 }:bv[24]) * { #x000046 }:bv[24]) + (((i1[t]:bv[24] - ((i1[t]:bv[24] / { #x000064 }:bv[24]) * { #x000064 }:bv[24])) * { #x000046 }:bv[24]) / { #x000064 }:bv[24])) && o22[t]:bv[24] = { #x000000 }:bv[24] && o23[t]:bv[24] = (((i1[t]:bv[24] / { #x000064 }:bv[24]) * { #x000014 }:bv[24]) + (((i1[t]:bv[24] - ((i1[t]:bv[24] / { #x000064 }:bv[24]) * { #x000064 }:bv[24])) * { #x000014 }:bv[24]) / { #x000064 }:bv[24])) && o24[t]:bv[24] = { #x0000ff }:bv[24] && o25[t]:bv[24] = (((i1[t]:bv[24] / { #x000064 }:bv[24]) * { #x00000a }:bv[24]) + (((i1[t]:bv[24] - ((i1[t]:bv[24] / { #x000064 }:bv[24]) * { #x000064 }:bv[24])) * { #x00000a }:bv[24]) / { #x000064 }:bv[24])) && o26[t]:bv[24] = { #x000001 }:bv[24] && o37[t]:bv[24] = { #x000001 }:bv[24])) && ((i30[t]:bv[16] = { #x0002 }:bv[16] && i5[t]:bv[64] >= { #x000000006b10b100 }:bv[64] && i26[t]:bv[24] + i1[t]:bv[24] <= { #x000096 }:bv[24]) -> (o20[t]:bv[24] = { #x000001 }:bv[24] && o21[t]:bv[24] = i1[t]:bv[24] && o22[t]:bv[24] = { #x000000 }:bv[24] && o37[t]:bv[24] = { #x000001 }:bv[24])) && (((i30[t]:bv[16] = { #x0002 }:bv[16] && (i5[t]:bv[64] < { #x000000006b10b100 }:bv[64] || i26[t]:bv[24] + i1[t]:bv[24] > { #x000096 }:bv[24])) || (i30[t]:bv[16] = { #x0003 }:bv[16] && (i32[t]:bv[64] < { #x00000000000000fa }:bv[64] || i31[t]:bv[24] = { #x000000 }:bv[24]))) -> (o20[t]:bv[24] = { #x000000 }:bv[24] && o37[t]:bv[24] = { #x000000 }:bv[24])) && ((i30[t]:bv[16] = { #x0003 }:bv[16] && i32[t]:bv[64] >= { #x00000000000000fa }:bv[64] && i31[t]:bv[24] > { #x000000 }:bv[24]) -> (o20[t]:bv[24] = { #x000001 }:bv[24] && o21[t]:bv[24] = i31[t]:bv[24] && o22[t]:bv[24] = { #x000000 }:bv[24] && o37[t]:bv[24] = { #x000002 }:bv[24])) ) .
```
