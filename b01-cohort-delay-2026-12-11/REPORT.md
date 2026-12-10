# B01 due-cohort delay table — exact arithmetic, installed scale vs raised cap (2026-12-11)

Lab/desk only. Nothing posted, nothing pushed. Sources:
`../B01-CONSOLIDATED-DESIGN-2026-12-10.md` §5, §10, §12.2, §12.9,
§16.2, §16.3, §16.4, §16.10; `../b01-drain-2026-12-10/REPORT.md`;
`../b01-population-curve-2026-12-10/REPORT.md`. No other design is
named anywhere in this file; the per-block service comparison in §6
is stated in neutral rate terms only.

## Verdict

At the installed scale the whole book due at once drains in
**32 blocks (≤16 min at 30 s/block, ≤64 s at 2 s/block)** on the
fee-free sweep alone. The same formula extended past the cap —
arithmetic only, conditional on a cap change that does not exist
today — gives **782 blocks (≤6 h 31 min at 30 s)** for a 100,000
due cohort and **7,813 blocks (≤2 d 17 h 6 min 30 s at 30 s)** for
1,000,000. What breaks first at 100,000 is not the delay: it is
(1) distinct resident texts, which already break in single digits
if the proposed 2-text cap is not adopted, and (2) at record-cap
shape, root recompute, which already exceeds one 30 s block at
4,096. At typical shape with ≤2 resident texts, a 100,000 book
still fits a 30 s block on sweep-only wall arithmetic
(~17.4–18.3 s extrapolated), but full sweep + full pull together
(~28.9–29.9 s extrapolated) consume essentially the whole
interval before any loop work. Every number past 4,096 below is
labelled extrapolation or arithmetic, never measurement.

## 1. Conventions

- Sweep meter: **128 attempts/block**, fee-free, no presenter
  needed, separate block-end budget the transaction loop cannot
  consume (§5). Attempts include refused/insufficient/malformed
  due rules; the cursor advances past them (rotation, not
  head-blocking). For a target behind `N` payable and `F`
  non-settling due rules: `blocks = ceil((N + F + 1) / 128)`
  (§12.9). The tables set `F = 0` and count the whole cohort:
  `blocks = ceil(N / 128)`.
- Pull meter: **128 evaluations/block, separate from the sweep**
  (§16.3), so sweep + pull ceiling is 256/block. Pull is a
  ceiling, not a floor: each pull is a signed, presenter-paid
  transaction (fee 10 at o9 = 10 in the measured run), needs a
  live funded presenter and loop capacity, refuses
  skip/insufficient/malformed without burning the period, and
  cannot pull a held-refund firing. The guaranteed floor is the
  128 sweep; 256 assumes presenters cover the other half every
  block.
- Wall time (§16.10 convention): a cohort served over `B` blocks
  spans `(B−1)` block intervals from first to last service and
  waits **at most `B` intervals from due**. Tables give the
  at-most figure first, span in parentheses.
- Live measured drain point: 64 due rules settled 64/64 in the
  first drain block, 3/3 runs, settle block 4.60–7.33 s, 0 new in
  the second block (drain report; identical clause text,
  distinct = 1). Everything above 64 due is formula arithmetic
  over the meter, not a live drain measurement.

## 2. Delay table (exact)

Sweep only, 128/block — the fee-free floor:

| Due cohort N | Blocks ceil(N/128) | At most from due @30 s (span) | At most from due @2 s (span) |
|---:|---:|---:|---:|
| 4,096 | 32 | 960 s = 16 min (930 s) | 64 s = 1 min 4 s (62 s) |
| 10,000 | 79 | 2,370 s = 39 min 30 s (2,340 s) | 158 s = 2 min 38 s (156 s) |
| 100,000 | 782 | 23,460 s = 6 h 31 min (23,430 s) | 1,564 s = 26 min 4 s (1,562 s) |
| 1,000,000 | 7,813 | 234,390 s = 2 d 17 h 6 min 30 s (234,360 s) | 15,626 s = 4 h 20 min 26 s (15,624 s) |

Sweep + pull, 256/block — ceiling, presenter-dependent (see §1):

| Due cohort N | Blocks ceil(N/256) | At most from due @30 s (span) | At most from due @2 s (span) |
|---:|---:|---:|---:|
| 4,096 | 16 | 480 s = 8 min (450 s) | 32 s (30 s) |
| 10,000 | 40 | 1,200 s = 20 min (1,170 s) | 80 s = 1 min 20 s (78 s) |
| 100,000 | 391 | 11,730 s = 3 h 15 min 30 s (11,700 s) | 782 s = 13 min 2 s (780 s) |
| 1,000,000 | 3,907 | 117,210 s = 1 d 8 h 33 min 30 s (117,180 s) | 7,814 s = 2 h 10 min 14 s (7,812 s) |

Checks: 10,000 = 78×128 + 16, so 79 blocks; 100,000 = 781×128 +
32, so 782; 1,000,000 = 7,812×128 + 64, so 7,813. The 100,000
row matches §16.2's stated 782 blocks / about 6.5 hours.

**2 s column caveat, load-bearing:** it is block-count × interval
arithmetic. The 2 s figure in §16.10 is a retractable-seal
throttle under mempool load, not a promised sustained cadence,
and measured full-meter evaluation wall already exceeds 2 s per
block: worst metered sweep block 7.41 s, evaluation 0.09 s/step
at 2 resident texts → ~11.5 s for a full 128 sweep, ~23.0 s for
128 + 128 (§5, §16.4). So a sustained 2 s cadence at full meter
is **not demonstrated**; the column answers "if blocks seal
every 2 s and apply keeps up", nothing more. The 30 s column is
the regime the per-block measures fit inside (§16.4: 256
evaluations = 14.82 s slowest-step-median basis, 23.04 s
evaluation-rate basis, 26.88 s p95 basis, before additive rows).

## 3. Sustained rate per day

Attempts/day = meter × blocks/day. Settlements/day is always
≤ attempts/day and usually far below (see cap-bound note).

| Regime | Blocks/day | Sweep 128/block | Sweep+pull 256/block (ceiling) | 16/block (comparison rate) |
|---|---:|---:|---:|---:|
| 30 s interval (idle/clock-wake regime) | 2,880 | **368,640 attempts/day** | 737,280 eval/day | 46,080/day |
| 2 s sealing sustained (arithmetic only) | 43,200 | 5,529,600 attempts/day | 11,059,200 eval/day | 691,200/day |

- 368,640/day is the design's stated theoretical floor
  (128 × 2,880, §5/§10). It is **cap-bound in practice**: with a
  4,096 book, a 208-weekly-period horizon, and 512 records per
  installation lifetime, the book cannot produce 368,640
  settlements/day; the figure bounds attempts (including
  insufficient re-attempts: a full book of insufficient rules is
  90 attempts/day/rule at this rate, §16.10), not payments.
- The 2 s row is not a sustained-rate claim: §16.10 states
  2,880/day bounds clock-caused wake blocks, not sweep steps,
  and §2's caveat applies — full-meter apply wall (7.41–11.5 s
  sweep alone) exceeds a 2 s interval, so 5.53 M/day would need
  apply throughput that has not been measured.
- Cohort-vs-capacity reading at 30 s: a daily cohort of 100,000
  is inside the 368,640/day attempt capacity and drains within
  one daily period (782 < 2,880 blocks). A daily cohort of
  1,000,000 exceeds daily capacity: it needs 7,813 blocks
  (2.71 days) while a new daily cohort arrives every 2,880
  blocks, so the period rolls mid-rotation and the backlog
  grows without bound at this meter. That is a service-rate
  limit of the formula, stated, not hidden.

## 4. Installed scale vs raised cap — what is real today

- **Installed:** book cap **4,096 rules, one per owner**, enforced
  at admission **and at apply** (install for a new owner at a
  full book refused `payout_not_installed` with the cap named),
  so it is a consensus bound on installed rows (§16.10). Only
  the 4,096 row of §2 is reachable. Inert rules lock out new
  registration until owners remove — stated in §5.
- **Hypothetical:** the 10,000 / 100,000 / 1,000,000 rows are the
  delay formula evaluated past the cap. There is **no governance
  dial today that raises the book cap or the meter**: the meter
  is a node constant (raising it is a code change every node
  takes together, §16.4); the only governance-raisable bound
  named is `max_rule_txs_per_block` (default 8, to 1,024, §9),
  which scales loop work, not book size or sweep rate. So
  "cap raised" means a future consensus/code change, and §5
  prices what that change would have to carry. The resident-text
  cap (2 distinct aggregate) is likewise still a **proposal**,
  not in force (§4, §15) — which matters for the ordering below.

## 5. What breaks first at 100,000 (extrapolations labelled)

Scaling factor 100,000 / 4,096 = **24.414**. Measured bases are
at 4,096 unless noted; ×24.414 figures are linear extrapolations,
not measurements. Ordered by when each term actually binds:

**1. Distinct resident texts — breaks first, in single digits,
independent of account count.** Population curve (35 trials, one
clause shape 1,809 B / 31 comparisons / depth 9): cold-build
median/p90 = 3.59/13.09 s at 2 distinct texts, 14.89/30.30 s at
4, 74.23/160.29 s at 8, 597.85 s at 16 (n=1), timeout at 24;
refund-eval median 0.03 s/step at 2, 0.09 at 4, 0.26 at 8,
1.27 at 16 — a 128-step sweep at the 8-text eval rate is
~33 s of evaluation alone, past one 30 s block, before rebuild.
100,000 accounts sharing ≤2 stock texts are fine on this axis
(identical texts are cheap; drain run distinct = 1); 100,000
accounts with distinct texts are impossible long before 100,000.
This axis is bounded only if the proposed 2-text aggregate cap
is adopted — today it is a proposal (§4).

**2. Root recompute at record-cap shape — already past one block
at 4,096; ×24 worse at 100,000.** No per-row root cache: at
example cap shape (512 records/rule) one rule's records-root
median is 0.0102 s, so a full-book recompute at 4,096 is
arithmetic of ~42 s of records-root time alone, past a 30 s
block (§16.2). Extrapolated to 100,000 rules all at that shape:
~1,020 s (~17 min) per full recompute, hash inputs scaling from
the stated ~1.19 GB to ~29 GB. Reaching that shape book-wide
first requires 512 × 100,000 = **51.2 million settlements**
(2.1 million at 4,096), so this is an end-of-life shape, not a
day-one cost — but the closure (incremental per-row root cache)
is not built at either scale.

**3. Per-block O(book) wall at typical shape — fits sweep-only,
breaks with both meters full.** Measured at 4,096 typical
(1 record/rule): root recompute median 0.188 s/block, due-scan
0.051–0.091 s/block unmetered, restore 0.063 s, restore + cold
root 0.164 s (§5, §12.2, §16.4). Linear extrapolation to
100,000: root ~4.59 s, due-scan ~1.25–2.22 s, restore + cold
root ~4.0 s (startup, not per-block). Per-block wall arithmetic:
sweep evaluation ~11.52 s (0.09 × 128) + root 4.59 + due-scan
1.25–2.22 = **~17.4–18.3 s — inside 30 s**; adding a full pull
meter (+11.52 s) = **~28.9–29.9 s — essentially the whole
interval**, before loop transactions, releases (≤8/block),
transfer/policy work, or write IO. So at 100,000 typical shape
the first *new* wall break is combined-meter saturation, and
the honest statement is sweep-floor fits, sweep+pull ceiling
does not leave room. (At 1,000,000 typical shape the O(book)
terms alone extrapolate to root ~45.9 s + due-scan
~12.5–22.2 s per block — past the interval before any step
evaluates; sweep-only total ~69.9–79.6 s extrapolated.)

**4. Storage worst case — a provisioning bound, not a per-block
break at typical shape.** Canonical snapshot at 4,096 measured:
typical 3,915,321 B (~3.9 MB); example cap shape 762,986,039 B
(~0.76 GB); worst cap shape (512 records, max-length submitted
ids, 4 legs) 2,077,458,453 B (~2.08 GB) (§16.2). Linear
extrapolation to 100,000: typical **~95.5 MB**, example cap
**~18.6 GB**, worst cap **~50.7 GB** canonical — and that is a
floor: SQLite page/index overhead and in-memory book size at cap
are unmeasured at any scale (§12.2, §15). Write amplification is
proportional to changed-row size: 128 settled rows/block at
worst row size (~507,192 B/row) is ~64.9 MB written per block
(extrapolation from row size; IO unmeasured), vs ~122 KB/block
at typical row size (~956 B/row). The insufficient-signal key
also grows outside the envelope: ~124 MB/year for a full 4,096
book of unfunded daily rules (§16.2), extrapolating to
~3.0 GB/year at 100,000, bounded for new installs by the
208-period horizon.

**5. Delay itself — last to bind.** 782 blocks / ≤6 h 31 min at
30 s for the full 100,000 cohort (§2) is inside one daily period
and inside daily attempt capacity (§3). Delay becomes the
binding term only near 1,000,000/day cohorts, where service
rate, not storage or wall, is the limit. Admission is the
unpriced term throughout: live drain is measured at 64
(identical text), the binding admission population between 64
and 200 is unmeasured, and nothing here prices admitting
100,000 owners.

Summary of ordering at 100,000: distinct texts (single digits,
if uncapped) → record-cap root recompute (already >1 block at
4,096 cap shape) → combined sweep+pull wall at typical shape
(~29–30 s extrapolated) → worst-case storage provisioning
(~50.7 GB canonical extrapolated floor) → delay (6.5 h, inside
period). Raising the cap without the resident cap, a per-row
root cache, and a row-keyed store is not defended by these
numbers; raising it with those three is a priced decision.

## 6. Service rate per block, neutral comparison

Two public per-block service rates for a due cohort, same
cohort, same 30 s interval, payable cohort, no refusals counted
on either side. Floor rates only — the presenter-dependent pull
ceiling (256/block, §2) is excluded from this comparison because
it is not a floor.

| Due cohort | 128/block: blocks | 128/block: at most from due @30 s | 16/block: blocks | 16/block: at most from due @30 s |
|---:|---:|---:|---:|---:|
| 4,096 | 32 | 960 s = 16 min | 256 | 7,680 s = 2 h 8 min |
| 10,000 | 79 | 2,370 s = 39 min 30 s | 625 | 18,750 s = 5 h 12 min 30 s |
| 100,000 | 782 | 23,460 s = 6 h 31 min | 6,250 | 187,500 s = 2 d 4 h 5 min |
| 1,000,000 | 7,813 | 234,390 s = 2 d 17 h 6 min 30 s | 62,500 | 1,875,000 s = 21 d 16 h 50 min |

128/block is exactly **8×** the service rate of 16/block
(368,640 vs 46,080 attempts/day at 30 s), so at equal cohort
size the delay in blocks is 8× smaller up to ceiling rounding
(79 vs 625 at 10,000 is 7.9×; 7,813 vs 62,500 at 1,000,000 is
8.0×). Storage capacity and service rate are different axes: a
book that can *hold* N accounts but services 16/block still
needs ceil(N/16) blocks to drain N simultaneously due, and any
scale statement is incomplete without its drain delay attached.
That sentence is the whole point of publishing this table.

## 7. Limits

- All wall times behind the bases are shared contended machine,
  one host; idle-machine and cross-host unmeasured (§15).
- Past-4,096 figures are linear extrapolations of O(book) terms
  and formula arithmetic over the meter. Superlinear terms
  (cache behaviour, SQLite overhead, in-memory size at cap,
  write IO) are unmeasured and could bind earlier than §5's
  ordering; the ordering is among the priced terms only.
- Refusing/insufficient cohorts consume attempts: replace N
  with N + F (§1). A permanently insufficient cohort re-consumes
  its attempts every period it stays due.
- The 2 s columns and 2 s sustained row are cadence arithmetic,
  not demonstrated throughput (§2 caveat).
- Resident cap and refused-arrival deadline remain proposals;
  if the resident cap is rejected, §5 item 1 is the binding
  scale limit regardless of book cap.

## 8. Suggested index-update text (English, ready to adapt)

> Delay, extended past the stated scale so service can be
> compared, not only storage. Installed scale is unchanged:
> book cap 4,096 enforced at admission and apply, sweep floor
> 128 attempts/block fee-free, full book due at once drains in
> ceil(4096/128) = 32 blocks, at most 960 s from due at
> 30 s/block. The same formula evaluated past the cap —
> arithmetic conditional on a future cap change, for which no
> governance dial exists today — gives 79 blocks (≤39 min 30 s)
> at 10,000 due, 782 blocks (≤6 h 31 min) at 100,000, and
> 7,813 blocks (≤2 d 17 h 6 min 30 s) at 1,000,000, sweep only;
> a presenter-paid pull meter of a further 128/block halves
> those block counts where presenters cover it, and is a
> ceiling, not the floor. Sustained floor at 30 s is
> 128 × 2,880 = 368,640 attempts/day theoretical, cap-bound in
> practice. What binds first at 100,000 is not delay (inside one
> daily period) but, in order: distinct resident texts
> (single-digit break if the proposed 2-text cap is not
> adopted), root recompute at record-cap shape (already ~42 s
> arithmetic at 4,096, ~17 min extrapolated at 100,000, closure
> is a per-row root cache, not built), combined sweep+pull
> per-block wall at typical shape (~28.9–29.9 s extrapolated of
> a 30 s interval), and worst-case storage (~50.7 GB canonical
> extrapolated floor; typical ~95.5 MB). A per-block service
> rate is part of any scale claim: at 16/block the same cohorts
> need 256 / 625 / 6,250 / 62,500 blocks — exactly 8× the delay
> of a 128/block floor at equal cohort size.
