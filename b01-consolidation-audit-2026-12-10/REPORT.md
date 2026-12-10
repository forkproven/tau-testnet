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

## 13. What superseded what
