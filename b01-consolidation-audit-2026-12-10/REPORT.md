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
not yet run live or through the full regression, and not claimed
beyond that: `PayoutBook.has_due_clock(ts)` — the sweep's own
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
