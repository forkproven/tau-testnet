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
