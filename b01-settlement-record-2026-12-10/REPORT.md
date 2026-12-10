# Settlement payment records + scale/delay statement — measured, closed

Lab only, 2026-12-10. Nothing posted, nothing pushed, prior evidence
untouched. Probe `probe.py` at **engine level** (real `apply_block`,
scripted evaluator, harnesses reused from `tests/test_payout_triggers.py`
+ `tests/test_payouts_apply.py`), run before (`probe-before.out`, on
`tree-pristine/` = the supplement-5 tree) and after (`probe-after.out`,
on `tree/` = that tree + this change). Patch: `fix.patch`, 5 files
(`consensus/payouts.py`, `consensus/engine.py`, `consensus/facade.py`,
`commands/getpayouts.py`, `db.py`), 242 added lines including comments
and the read path. Base is the supplement-5 tree; a dry-run against the
older `p2-569-publish` snapshot fails 3 of 11 `payouts.py` hunks
because that snapshot predates the supplement-4/5 payout changes —
stated, not hidden.

This closes the two maintainer criteria stated 20:28 WIB in comment
7587608712 (to another entry, in general form): (A) each payment as a
record under the block's hash, readable by the payee by its own
address; (B) the number of accounts with a clock rule the design is
meant for, with the delay at that number. Audit:
`~/workspace/audit-tau/MAINTAINER-2028-AUDIT-2026-12-10.md`.

## A. The record, before and after

**Before (measured, same probe):** one rule (due + on_arrival)
settled three ways — clock 500 to BOB in block 21, arrival 500 to BOB
in block 22, submitted legs 300 to BOB + 200 to CAROL in block 23.
Book state held only the settlement id strings
(`clock:<rule>:0`, `arrival:credit-1`,
`submitted:<executor>:invoice-1`), root-covered, plus totals. No
record of amount or payee per payment, no `records` field, no payee
read (`has_records: false`, `has_payments_to: false`). What each step
paid was reconstructible only by replay — exactly the maintainer's
criticism, applying to us.

**The change (smallest consistent):** every settlement also writes a
structured record into the rule's book state, beside the settlements
list, root-covered and serialized with the book:

```
{"id": <settlement id>, "block": <block height>,
 "legs": [[recipient, amount], ...], "verdict": "paid"|"skip"|"refund"}
```

- Written at the one book site (`record_settlement`) for all three
  paths: clock (paid / skip / refund verdicts), arrival, submitted.
  Held legs record the held recipient key, as legs already name it.
- **Bound, fail-closed:** `MAX_SETTLEMENT_RECORDS = 512` records per
  rule installation, never pruned. At the cap a new settlement is
  refused with the cap named ("settlement record cap reached for
  this rule (512); records are never pruned, so new settlements are
  refused") instead of an old payment record being forgotten — the
  supplement-4 submitted-cap philosophy applied to records.
- **Pays-once unchanged and separate:** the settlements key list
  keeps its exact retention (submitted and clock-family keys never
  pruned, arrival keys pruned to 512). A settlement refused at the
  record cap pays nothing and records nothing, so the record bound
  never reopens a payment. The record cap is an *additional*
  lifetime bound: at most 512 settlements of any kind per rule
  installation. Reinstall resets records with the rest of the row
  (and removal deletes them with the row — see limits).
- **Payee read:** `PayoutBook.payments_to(payee)` and the persisted
  read behind `getpayouts <pubkey>` (`payments_received`) scan the
  installed rules' records for legs naming the address and return
  payer owner, rule id, settlement id, block, amount received, full
  legs, verdict. `getpayouts` semantics now state the record, the
  payee read, and the cap. Persistence: additive `records_json`
  column on `payout_rules_v1` (migration pattern of the existing
  counters), written/loaded with the canonical rows.

**After (same probe, measured):**

1. Records, in settle order: clock block 21 legs `[[BOB, 500]]`
   verdict paid; arrival block 22 `[[BOB, 500]]` paid; submitted
   block 23 `[[BOB, 300], [CAROL, 200]]` paid. Book root changed at
   each settlement. Record sizes (canonical bytes): 223 / 167 / 372.
2. Payee read by address: BOB reads 3 payments (500 @21, 500 @22,
   300 @23), each naming payer ALICE and the rule id; CAROL reads 1
   (200 @23); MALLORY reads none.
3. Restart parity: snapshot rows → restore — root equal, records
   equal, BOB read equal. DB-row round trip (write canonical rows,
   load, restore) — root equal; facade payee read matches the book
   read exactly; `getpayouts BOB` returns the same
   `payments_received`.
4. Skip/refund verdicts (book level): skip record legs `[]` verdict
   `skip`; refund record legs `[[BOB, 300]]` verdict `refund`.
5. Record cap (book level): 512 submitted settlements settle, 512
   records kept, row 196,011 canonical bytes at cap; the 513th is
   refused named at both `check_execution` and `settle`; replaying
   the first id is still refused "settlement id already settled";
   records after refusals still 512; payee read returns all 512.

Regression: the seven payout/B01 test files — **43 passed, 3
skipped**, identical on the pristine (supplement-5) tree and the
patched tree (both run this session). `test_payouts_grants_persistence.py`
also passes (5 passed) on the patched tree.

## B. Scale and delay, stated

**The scale this design is meant for: at most 4,096 accounts with a
clock rule** (book cap `MAX_PAYOUT_RULES = 4096`, one rule per owner),
**sharing at most 2 distinct resident clause texts** (the aggregate
resident cap proposed in supplement 2, lifecycle in supplement 5).
Outside that scale admission refuses a new owner at a full book —
the lockout consequence stated in supplement 5. This is a small,
bounded scale chosen as the bound, not a claim of 100,000 accounts.

**Delay at that scale:** the clock sweep steps at most
`MAX_CLOCK_STEPS_PER_BLOCK = 128` due rules per block, oldest/resumed
by the persisted cursor, deferral never skipping. N simultaneously
due rules are served in ceil(N/128) blocks:

| Due at once | Blocks | Delay @ 30 s/block |
|---|---|---|
| 64 | 1 | one block (drain-measured, supplement 3) |
| 512 | 4 | ≈ 2 minutes |
| 4,096 (full book) | 32 | ≈ 16 minutes |

Per-block cost at the cap is already measured in posted texts:
slowest step median 0.0579 s, worst metered block 7.41 s (revision);
evaluation per step 0.09 s at 2 resident texts, so a full 128-step
sweep is ≈ 11.5 s of evaluation at the proposed cap (supplement 2
curve); drain of 64 settles in one block at 4.60–7.33 s
(supplement 3). The 128 meter is what makes the delay arithmetic
above a bound rather than a hope.

**Boot/read at a full book (measured this probe):** 4,096 rules, one
record each — snapshot rows 3,801,111 canonical bytes; restore
median 0.063 s; restore + cold root median 0.164 s; payee scan over
all 4,096 rules (4,096 entries returned) median 0.046 s; due-scan
visit of all 4,096 owners median 0.051 s. Medians of 3, shared
machine, loadavg ≈ 2.3. Start and read-all-rows costs at the stated
scale are sub-second; they are linear in the 4,096 cap, which is
the point of stating the scale.

## Trade-offs and honest limits

- **Lifetime settlement bound.** 512 records per installation caps
  total settlements of any kind at 512 per rule installation: a
  weekly clock rule reaches it in ≈ 9.8 years, a busy arrival route
  much sooner, after which settlements refuse named until reinstall
  (held must be zero to replace, supplement 5). That is the price
  of never forgetting a payment record; the alternative — pruning
  records — reopens exactly the maintainer's criticism for old
  payments. Maintainer's call, stated plainly.
- **Aggregate state worst case.** One rule at the record cap is a
  196,011-byte row; if all 4,096 rules filled their records the
  snapshot rows would be ≈ 0.80 GB canonical. Typical state is far
  below that (3.8 MB at one record per rule, measured), but the
  bound is per-rule, and the aggregate worst case is stated, not
  hidden. Record legs name recipient pubkeys (96 hex chars each),
  which dominates record size.
- **Records die with the row.** Removal or replacement deletes the
  rule row and its records; a payee read after removal returns
  nothing for that rule. The record is under the block hash while
  the rule is installed; permanent archival beyond the rule's life
  would need a separate commitment, not built here.
- **Block field** is the apply block height; paths that apply
  without a height record `null` rather than inventing one.
- Probe is engine-level with a scripted evaluator on one tree, not
  a live two-node run; record writing is a pure function of book
  state and legs at apply, so parity follows by construction,
  stated as construction. Scale timings are one shared machine,
  medians of 3, load recorded in `probe-after.out`.
- Root shape changes: rule rows in the book root and snapshot now
  carry `records`; a book with no records roots differently from
  the supplement-5 tree. Declared change, same class as the sweep
  cursor sentinel.

## Verdict: supplement 6 worthy

Yes, and priority is high: the maintainer just stated these two
criteria explicitly. Supplement 6 should not name the other entries;
state it as completeness of our own design: (1) the payment record
— shape, bound fail-closed, payee read, measured clock/arrival/
submitted + restart/DB parity; (2) scale + delay in one statement —
4,096 clock accounts, ≤2 resident texts, ceil(N/128) blocks, full
book 32 blocks ≈ 16 minutes, boot/read measured; (3) limits plain —
512 lifetime settlements per installation, aggregate state worst
case, records die with the row.
