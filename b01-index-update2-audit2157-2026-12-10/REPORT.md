# B01 index update 2 — audit of the 8 internal points (21:57 review, section 4)

Lab only. Nothing posted. The supplement-8 tree was copied to
`tree/` here before any change; the original is untouched
(verified: only the 5 files in `fix.patch` differ, `__pycache__`
aside). All numbers below are from our own code in that copy:
`probe.py` → `probe.out` (venv314, Python 3.14.9, loadavg
5.2/5.8/5.0 — timings are contended-machine), plus code read of
`consensus/payouts.py`, `consensus/engine.py`, `consensus/facade.py`,
`commands/getpayouts.py`, `commands/createblock.py`, `block.py`.

Implemented (smallest closures, in `fix.patch`, apply-check clean
against the pristine supplement-8 tree):

1. Payee-read cursor frozen as format v1 with version + checksum,
   one codec shared by the book path and the RPC path (point 4).
2. Arrival settlement id derived from the crediting transaction's
   body hash instead of its `tx_id` field — this closes a real
   proposer/follower divergence found under points 3/7.
3. Insufficient-balance signals surfaced in the owner read
   (`getpayouts`), latest 32 plus total, read-side only (point 1).

Not implemented, stated precisely instead: a refusal signal
(consensus state + growth term + overlap with amendment A4 — a
decision, like the insufficient form was), a fee reserve (no fee
exists on the clock path to reserve against), a header field for
proofs, an incremental root cache. Reasons per point below.

Regression: the seven payout/B01 test files on the patched copy —
**43 passed, 3 skipped** (64.20 s, `regression.out`), identical
count to supplements 4–8. One test's expectation changed with the
arrival-id derivation (see point 3); it is in the patch.

---

## 1. Refusal outcome readability

Measured at book level (`probe.out` P1) and code-read at engine
level. Per path, what a reader can see without replay:

| Outcome | Written | Readable by | Reason / height / fee |
|---|---|---|---|
| Clock skip (verdict 0) | `skip` record + clock key; root changes | owner via record count; payee read shows nothing (no legs) | verdict + block height in record; fee 0 |
| Clock insufficient | `insufficient:<rule>:<period>` signal once per period, no record, no slot | **now** owner via `getpayouts` `insufficient_signals` (latest 32) + `insufficient_signals_total`; payee read nothing | period only; no height, no attempted amount; fee 0 |
| Clock refusal (caps, no legs), malformed legs/verdict, no clause, verdict-2 held short, max-total overrun, skip at record cap | **nothing** — records, settlements, and root byte-identical before/after (probed for no-legs, over-cap, malformed index, malformed count) | nobody; the rule simply stays due and is re-stepped every block inside the 128 meter | none recorded; fee 0 |
| Arrival refusal / malformed / insufficient / skip | nothing; credit stays whole with owner | nobody (crediting tx receipt shows no payout event) | none; crediting sender paid the tx fee |
| Submitted refusal (incl. skip verdict, verdict 2, caps, already settled, record/submitted cap) | nothing in the book; tx rejected, **no fee charged** (fee charges only accepted txs), settlement id not burned | presenter via receipt `payout_not_executed` + log naming the reason class | reason in receipt log; height is the block the tx was rejected in; fee 0 charged |

So the honest statement: skip and insufficient are readable
(insufficient only by the owner, only the period); refusal,
malformed, and no-clause clock steps are indistinguishable from
"not yet stepped" in state, by construction — they write nothing
so the due point survives. That is the same trade as insufficient
minus the signal.

Smallest closure if wanted, not built: a first-per-period signal
mirroring insufficient — `refused:<rule>:<period>:<class>` with a
closed class set (`no_clause`, `malformed`, `cap`, `no_legs`,
`held_short`, `max_total`), written once per period, no record
slot, root-covered through the settlements root. Cost, stated: it
is consensus state, it grows like the insufficient signal
(point 5), and it overlaps amendment A4's `missed:` record, which
already consumes the due point on refusal in its own tree —
building both would double-record. It should be decided together
with A4 integration, not bolted on here.

Implemented part: `insufficient_signals(settlements, limit=32)` in
`consensus/payouts.py`, surfaced by `getpayouts`. Read-side only;
no root, snapshot, or apply change.

**Proposed consolidated wording:**

> Last-step outcomes, per path. A clock skip writes a `skip`
> record with its block height. A clock step the owner's balance
> cannot cover writes one `insufficient:<rule>:<period>` signal
> per period — readable by the owner in `getpayouts`
> (`insufficient_signals`, latest 32, plus a total), naming the
> period only: no height, no attempted amount, and no fee, because
> the clock step is fee-free. A refused, malformed, or clause-less
> clock step writes nothing at all — records, settlement keys, and
> book root are byte-identical before and after — and stays due,
> re-stepped every block inside the 128 meter; in state it is
> indistinguishable from a rule not yet stepped, and we state that
> rather than claim a last-outcome record we do not have. Arrival
> refusals likewise write nothing and the credit stays whole. A
> refused submitted execution is rejected as a transaction with
> receipt reason `payout_not_executed` and the reason class in its
> log, charges no fee, and does not burn its settlement id. A
> first-per-period refusal signal mirroring the insufficient
> signal is the smallest closure if one is wanted; it is not
> built, because it is consensus state with the same growth term
> and it overlaps the `missed:` record of amendment A4, so the two
> should be decided together.

## 2. Next-firing fee guarantee

There is no reserve, and on the clock path there is no fee to
reserve against: clock firings are fee-free, no fee-query step
exists in the sweep, and the only cover check is `balance >= legs
total`. Sequence at exact balance (probe P2, legs L=5,000, total
fee F=20 as the worked example):

- **Clock:** balance == L fires, leaves 0. Next period the same L
  against 0 is insufficient: signal once, period stays due,
  re-stepped inside the meter, fires late in the funding block if
  funded within the period, lost at period roll otherwise. No fee
  is ever owed by anyone, so no arming reserve is needed; what is
  not guaranteed is the *legs* amount next period — that is the
  owner's funding, stated, not escrowed.
- **Submitted, presenter ≠ owner:** owner balance == L settles and
  leaves 0; the presenter pays F under their signed `fee_limit`.
  The next execution needs the owner re-funded to L and the
  presenter to pay F again. Neither is reserved; a presenter who
  cannot pay F simply cannot present, and the id is not burned.
- **Submitted, presenter == owner:** legs are staged first, then
  the fee check reads the staged balance. Balance L+F−1 passes the
  legs check, fails the fee check, and the whole transaction is
  rejected — no settlement, no fee, id reusable. Balance L+F
  settles and leaves 0.
- **Arrival:** the crediting sender pays F; the owner needs L
  covered by balance including the credit. Shortfall writes no
  signal, the credit stays whole, and that credit's route does
  not retry — the next credit is a new arrival.

Who bears what, in one line: clock nobody, submitted the
presenter, arrival the crediting sender; the owner's balance is
only ever checked against legs, never legs-plus-fee, except when
the owner is also the presenter, where the fee check then applies
to the post-legs balance and rejects atomically.

**Proposed consolidated wording:**

> No fee reserve is held, because the paths that recur have no
> fee to reserve against. A clock firing is fee-free: the only
> cover check is balance against the legs total, so a balance
> exactly equal to the legs fires and leaves zero, and the next
> period is then insufficient — signalled once, due preserved,
> firing late if funded within the period — until the owner
> re-funds. What is not guaranteed is the next period's legs
> amount; that is owner funding, not escrow, and we state it as
> such. On the signed paths the fee is the presenter's (submitted)
> or the crediting sender's (arrival), under the signed
> `fee_limit`, and the owner's balance is checked against legs
> only. When presenter and owner are the same account the fee
> check reads the post-legs balance: legs-plus-fee-minus-one
> rejects the whole transaction atomically, burning neither the
> settlement id nor a fee, and legs-plus-fee settles to zero. An
> arrival shortfall writes no signal and does not retry that
> credit.

## 3. Record-to-transaction binding

Record fields are exactly `{id, block, legs, verdict,
held_delta}` (probed). No fee, no transaction position, no
transaction hash field. Adding a `fee` or `tx_index` field to a
record does not change its leaf or proof verification — the
canonical payload strips unknown fields (probed: both tampers
still verify `True`), while amount+1 and block+1 fail. So those
quantities are not merely absent, they are uncommitted: nothing
in the proof speaks to them.

Binding that does exist, per trigger:

- **Arrival:** the settlement id is `arrival:<hash>` where the
  hash is now (this patch) sha256 of the canonical JSON of the
  crediting transaction body with any `tx_id` field removed —
  byte-identical to `block.compute_tx_hash(body)` for a body
  carrying no `tx_id`, which is the persisted form, i.e. the id
  the block's own `tx_ids` list carries. A payee with the block
  body matches the record to exactly one transaction by hashing.
  **Finding that motivated the patch:** before it, the id was
  `arrival:<tx_id>` with `tx_id` taken from the execution copy.
  The proposer injects `tx_id = <reserved hash>` into its
  execution copy and keeps it out of the persisted body
  (`commands/createblock.py`), so the proposer derived
  `arrival:<hash>` while a follower applying the persisted body
  derived `arrival:<index>` (the receipt-key fallback) — different
  settlement keys, different book roots, for the same block
  (probed both derivations). A sender-chosen `tx_id` in the body
  was also honoured, so one credit could squat another's arrival
  key. The body-hash derivation is a pure function of the block
  and ignores any `tx_id` field (probed). Behaviour change,
  stated: two distinct credits carrying the same sender-chosen
  `tx_id` now both settle (they are different transactions);
  re-applying the same credit still settles once. One test
  expectation changed accordingly, in the patch.
- **Submitted:** id `submitted:<executor>:<raw id>` binds the
  signing executor and the presenter-chosen raw id, not the
  transaction. Binding to a transaction is by elimination plus
  the record's block height: scan that block's body for the
  `payout_execute` with this owner, executor, and raw id; pays-once
  guarantees at most one settled. Position in the block is
  derivable from the body, not committed in the record.
- **Clock:** id `clock:<rule_id>:<period>`; there is no
  transaction. The step is deterministic from parent state and
  header timestamp, and the record's block height names where it
  settled.

Without a trusted node: the proof bundle plus the header
`state_hash` and the meta-hash preimage components verify the
record's content and its claimed block height against the root
committed at that height (the remainder stated in section 7 of
the consolidated text stands: proof chains to
`payout_rules_root`, not to the header alone). Which transaction
caused it additionally needs the block body, as above. The fee
paid by the presenting or crediting transaction is in that
transaction's receipt, not in the record, and the clock firing
has no fee; we do not claim the record proves a fee.

**Proposed consolidated wording:**

> A payment record commits exactly `{id, block, legs, verdict,
> held_delta}`. It carries no fee, no transaction position, and
> no transaction hash, and unknown fields are stripped by the
> canonical payload, so those quantities are uncommitted, not
> merely absent. The binding to a causing transaction is in the
> settlement id. An arrival record's id is `arrival:` plus the
> sha256 of the canonical JSON of the crediting transaction body
> with any `tx_id` field removed — for a body carrying no
> `tx_id`, the persisted form, byte-identical to the transaction
> hash the block itself lists — so a payee holding the block body
> matches the record to exactly one transaction by hashing, on
> every node identically, because the derivation is a pure
> function of the block. A submitted record's id binds the signing
> executor and the presenter-chosen raw id; the causing
> transaction is found by scanning the record's block for that
> owner, executor, and raw id, pays-once guaranteeing at most one
> settled, with position derivable from the body but not
> committed. A clock record has no causing transaction; its id
> binds rule and period and the step is deterministic from parent
> state and header timestamp. Verifying any of this without a
> trusted node needs the proof bundle, the header `state_hash`,
> the meta-hash preimage components, and, for the transaction
> match, the block body. The presenting or crediting
> transaction's fee lives in its receipt, not in the record.

## 4. Cursor format byte-exact — frozen and implemented (v1)

Before this patch there were **two** cursor shapes: the book path
bound `{payee, root, offset}` and the RPC path bound
`{payee, digest, offset}` (digest over the persisted record rows),
neither versioned nor checksummed, both accepting uppercase hex,
spaced JSON, extra keys, and out-of-range offsets (silent empty
page). Now one codec (`encode_payments_cursor` /
`decode_payments_cursor` in `consensus/payouts.py`) serves both.

Frozen format v1:

- Wire: lowercase hex, no `0x`, even length, of the canonical
  JSON bytes (sorted keys, `,`/`:` separators, UTF-8) of exactly
  `{"chk","offset","payee","state","v"}`. The bytes must
  re-encode identically, so key order, spacing, number form, and
  duplicate keys are malformed, never repaired.
- `v` = 1 (integer; anything else malformed). `payee` = 96
  lowercase hex. `state` = 64 lowercase hex: the book root on the
  book path, the persisted-rows digest on the RPC path — same
  field, different value, so a cursor is not portable between
  paths and fails stale there. `offset` = integer ≥ 0 and at most
  the entry count (equal yields an empty page and a null next
  cursor; greater is malformed, not a silent empty page).
- `chk` = first 16 hex chars of
  `sha256(b"payout-payments-cursor-v1" ‖ 0x00 ‖
  canonical_json({offset,payee,state,v}))`. Unkeyed: corruption
  and casual-edit detection, not authentication; anyone can
  recompute it. The binding that matters is payee+state, checked
  after the checksum, with the existing named errors
  (`malformed payments cursor` / `cursor was issued for another
  payee` / `cursor is stale: …`).
- Size: raw bytes = 224 + digits(offset); hex chars = 448 +
  2·digits(offset). Worked example (offset 100, probed): 227 raw
  bytes, 454 hex chars,
  `{"chk":"7fe259a3083aba24","offset":100,"payee":"000…003","state":"cfbd4f6a…d0","v":1}`.
  Maximum offset is bounded by entries ≤ 4,096·512 = 2,097,152
  (7 digits): at most 231 raw bytes / 462 hex chars.
- No tip hash, height, or range is bound — the choice already
  stated in the consolidated text stands (a page is a pure
  function of book contents; same state, same page).
- Pre-v1 cursors are malformed. Cursors are ephemeral page
  tokens, so there is no migration; a client holding one restarts
  pagination. Stated, not silent.

Probed rejections, all named `malformed payments cursor` unless
noted: old-format cursor, offset tampered with stale checksum,
uppercase hex, `0x` prefix, extra key, spaced JSON, offset beyond
entries; foreign payee and stale state with valid checksums give
their named errors. Pages 250 entries = 100/100/50, final cursor
null, unchanged.

**Proposed consolidated wording:**

> The payee-read cursor format is frozen at version 1. Wire form:
> lowercase hex without `0x`, even length, of the canonical JSON
> bytes of exactly `{"chk","offset","payee","state","v"}`; the
> bytes must re-encode identically, so key order, spacing, number
> form, and duplicate keys are malformed, never repaired. `v` is
> 1. `payee` is the 96-hex address the page is for. `state` is 64
> hex: the book root on the book path, the persisted-rows digest
> on the RPC path — one format, two state values, so a cursor is
> not portable between the paths and fails stale there. `offset`
> is an integer from 0 to the entry count; beyond the count is
> malformed, not a silent empty page. `chk` is the first 16 hex
> chars of `sha256("payout-payments-cursor-v1" ‖ 0x00 ‖
> canonical_json({offset,payee,state,v}))` — an unkeyed checksum
> against corruption and casual edits, not authentication; the
> binding that matters is payee plus state, checked after it,
> with named errors for malformed, foreign, and stale cursors.
> Size is 224 + digits(offset) raw bytes, at most 231 bytes /
> 462 hex chars at the largest offset the book can produce. No
> tip hash or height is bound, by the choice already stated.
> Cursors issued before version 1 are malformed; they are
> ephemeral page tokens and pagination simply restarts.

## 5. Total-live envelope, one table

Canonical snapshot bytes at the stated scale (4,096 rules, 2
resident texts as proposed), measured by probe P5. Three shapes:
typical (1 record/rule), example cap (512 records + 512 submitted
keys/rule, 1 leg, short ids — the shape behind the earlier
0.80 GB figure), and worst cap (512 records with maximum-length
submitted ids — 235-char keys, raw id 128 — 4 legs, 8-digit
amounts, 8 recipients). The worst column is the envelope bound;
the earlier figure was an example shape, and this table says so.

| Component | Typical | Example cap | Worst cap |
|---|---:|---:|---:|
| Book snapshot rows (terms, counters, settlement keys, records, sweep-cursor sentinel 21 B) | 3,911,703 B | 762,982,421 B | 2,077,442,069 B |
| — of which records | — | 507,064,320 B | 1,572,868,096 B |
| — of which settlement keys (pays-once) | — | 253,308,928 B | 499,126,272 B |
| Resident clause texts | 3,618 B (2×1,809) | 3,618 B | 16,384 B (2×8,192 screen max) |
| **Total canonical** | **3,915,321 B** | **762,986,039 B** | **2,077,458,453 B ≈ 2.08 GB** |
| Payee cursor | 454 hex chars, client-held, not stored | same | ≤462 hex chars |
| Sweep cursor | 96-hex owner or null, inside the 21 B sentinel row above | same | same |

Outside the bound, stated: the insufficient signal key (80 chars,
never pruned, no record slot) grows one per period per unfunded
rule — a full book of unfunded daily rules adds about
124,088,320 B/year canonical, outside every column above, until
the past-period prune or cap decision is taken. SQLite
page/index overhead is unmeasured (JSON-column payload at example
cap was 0.787 GB in the consolidation audit). In-memory book size
at cap is unmeasured and larger than canonical; process RSS after
building the typical full book measured 65.3 MB on this contended
machine, which is a process figure, not a book figure, and the
two are not summed.

Hashing cost per root recompute: typical full-book cold root
median 0.39–0.50 s across two probe runs under load (posted
recompute figure 0.188 s stands as the earlier measurement; root
recompute has no per-row cache, every row leaf is rebuilt). At
example cap, one rule's record-leaf hash inputs are 229,156 B and
settlement-key hash inputs 61,330 B, records-root median
0.0102 s/rule — arithmetic over 4,096 rules: about 1.19 GB of
hash inputs and about 42 s of records-root time alone per full
recompute, before settlement roots and row leaves. That is
arithmetic from a one-rule measurement, not a full-book cap
measurement, and it means a book actually at cap shape cannot
recompute its root from scratch inside a 30 s block; an
incremental per-row root cache is the closure if that shape must
be served, not built. The sustained settlement rate remains
cap-bound (512 records/installation), so reaching cap shape
book-wide requires about 2.1 million settlements first — stated
as the path, not as a dismissal.

**Proposed consolidated wording:** the table above, with the
three shape definitions, the signal-growth line, and the hashing
paragraph, replacing the two-column table in section 12.2. (No
shorter wording is honest here; the table is the wording.)

## 6. Rerun vectors from the index

What a reader needs, in one place. Pins: main `569b09de`;
supplement-8 evidence head `931b4e6d`; rebased tree
`b01-implementation-569` head `4cf1d00f`; evidence clause sha256
`85ad0d5a4a92eeeaead341cc764237b7e6b4b4f38efa4f4f7d81da594fcbbd0c`
(1,809 bytes, appendix of the consolidated text). This audit's
probe and patch sit beside this report on the evidence branch
under `b01-index-update2-audit2157-2026-12-10/` (probe.py,
probe.out, fix.patch, regression.out).

Exact commands, from a checkout of the supplement-8 tree with
`fix.patch` applied, Python 3.14 with the tree's requirements
(venv314 here):

```
python probe.py            # 8-point vectors; deterministic except
                           # loadavg, timings, RSS lines
python -m pytest tests/test_payouts.py tests/test_payouts_apply.py \
  tests/test_payout_triggers.py tests/test_payout_held_legs.py \
  tests/test_payout_fire_verdict.py \
  tests/test_payout_calendar_vectors.py \
  tests/test_b01_owed_closers.py -q
# 43 passed, 3 skipped
```

Raw vector values a rerun must reproduce exactly (probe P3–P7):
rule id for the probe's clock terms
`c7b7664432fab99d9acb3dbeb1c51881f01bdd33e1ddaf5bebe9027815b7c55a`;
plain-terms rule id
`60d1dc0bb47eb47253381f41b17ff914206ad7bd39ebd239beed4aab87ed38af`
(preimage 326 canonical bytes); arrival id for the probe's
crediting tx
`arrival:302be5ff48d921f3ac4d07582ed4f74c0ae64efa525a89401ef8ae62ab79f06d`;
record leaf
`6545146fcc53e099acdcc45706aaca0fa713614dfc4f1032efaa9ad4183eb58b`;
book root after that one settlement
`ffd622e510196c8eda0d4b028a7cfd21c0897794a5fb39c828ed4d2e8177d3fb`;
typical full-book snapshot 3,911,703 canonical bytes, root
`ac6f75d8c37748c9b10112a37a7c0870b32339a2cc389c53857f097448061333`;
cursor example in point 4; drain ceil(4096/128) = 32 blocks =
16 min at 30 s/block. Timings and RSS are machine figures and are
labelled as such wherever they appear; every hash, byte count,
and verdict above is exact.

**Proposed consolidated wording:** an appendix subsection
"Rerun" carrying the pins, the two commands, and the raw-value
list above verbatim, so the consolidated file alone suffices.

## 7. Rule/record id preimage and collision

Rule id, exact preimage (code-read `compute_rule_id`, probed):
`sha256(canonical_json(payload))` hex, where payload is
`{owner, max_per_execution, max_per_period, recipients,
period_kind, anchor_ts, sequence_number}`, plus
`{due, on_arrival, end_period_index, max_fires, max_total}` if
either trigger is set, plus `{locked: true}` and, for a locked
rule without a trigger, the three end-condition fields. A plain
rule therefore keeps its pre-trigger id, and an unlocked rule its
pre-lock id — the conditional fields are the compatibility
mechanism, stated. Canonical JSON is sorted keys, `,`/`:`
separators, UTF-8. Worked sizes/ids in probe P7 (plain preimage
326 bytes for the probe terms).

What the id does **not** bind: the clause text. Same terms under
any clause are the same rule id (probed). Consequences, stated:
the id identifies terms, not behaviour; destination consent binds
rule ids, so consent to a replacement is consent to its terms,
with the clause read from the owner's published offer; and
reinstalling identical terms — same id — replaces the row and
resets records, settlement keys, fires, and counters (probed:
1 record/1 key → 0/0), subject to the held>0 and lock refusals.
`sequence_number` is the generation distinguisher: bumping it
changes the id (probed); not bumping it reuses the id and the
reset semantics above. A different owner with identical other
terms is a different id (owner is in the preimage, probed). There
is no spawn or credit sub-rule in this design, hence no spawn id:
held is a leg index (255) inside the one rule, and a held draw
is a settlement of that rule, not a child object.

Collision behaviour: the book is keyed by owner, one rule per
owner, so an id collision across owners cannot alias rows — the
row is found by owner and the id is checked against it on remove
and on restore (restore refuses a row whose id does not
recompute). Two different term sets colliding in sha256 is the
usual 2^128 birthday bound and is not otherwise handled; identical
terms are the same id by design, with the reset semantics above,
not an error class. Record identity is scoped per rule row: the
settlement id string (`clock:`/`arrival:`/`submitted:`/
`insufficient:` forms in points 1–3) is unique within the row's
settlements list — a repeat is refused `settlement id already
settled` — and the record leaf additionally binds owner, rule id,
and record index, so the same settlement id under two rules is
two different leaves. Submitted raw ids collide only within
(executor, raw id); arrival ids collide only on a transaction
body-hash collision; clock ids only within (rule, period).

**Proposed consolidated wording:**

> A rule id is the sha256 hex of the canonical JSON of its terms:
> `{owner, max_per_execution, max_per_period, recipients,
> period_kind, anchor_ts, sequence_number}`, plus the trigger
> fields `{due, on_arrival, end_period_index, max_fires,
> max_total}` when a trigger is set, plus `{locked: true}` and,
> for a locked rule without a trigger, the end-condition fields —
> so plain and unlocked rules keep their earlier ids. The clause
> text is not in the preimage: the id identifies terms, not
> behaviour, destination consent binds terms, and reinstalling
> identical terms reuses the id and resets the row's records,
> settlement keys, and counters, subject to the held and lock
> refusals. `sequence_number` distinguishes generations when
> bumped. The book is keyed by owner, so ids cannot alias across
> owners; remove and restore check the id against the row, and
> restore refuses a row whose id does not recompute. There is no
> spawn or credit sub-rule and no spawn id; held is a leg index
> inside the one rule. A record's identity is its settlement id
> within its rule row — a repeat is refused — and its leaf binds
> owner, rule id, and index, so one settlement id under two rules
> is two leaves. Hash collision beyond identical terms is the
> sha256 birthday bound and is not otherwise handled.

## 8. Submitted/pull scale as a choice

The stated scale — 4,096 clock accounts, 128 steps/block, full
book drained in 32 blocks ≈ 16 min — is a choice for automaticity
at bounded validator cost, and the alternative shapes are already
in the design as complements, not omissions: submitted execution
exists (presenter-signed, fee-paid, capped 512 per installation,
pays-once per executor+id) and arrival is pull-by-credit. A
submitted-only design at the same 128-per-block service rate
drains the same cohort in the same number of blocks, but costs N
signed transactions, N presenter fees, and N presenters who must
be live and funded at the due moment, where the clock costs zero
transactions, zero fees, and no one's liveness but a proposer's.
That trade — automaticity against presenter dependence — is why
the clock is the primary path and submitted the complement, and
it should be read as the design's centre, not as a missing
submitted path.

Why not simply a larger book: every per-block and storage term is
linear in book size at fixed meter. Arithmetic from the measured
typical shape (probe P8): at 100,000 rules the typical snapshot
is about 95,500,561 B and the worst-cap shape about
18.6 GB (example-cap row) to about 50.7 GB (worst-cap row,
507,188 B × 100,000); the due-scan scales ×24.4 over the measured
full-book scan (0.047–0.091 s → roughly 1.1–2.2 s per block
before the meter starts); root recompute scales the same way;
and drain at the unchanged 128 meter is ceil(100000/128) = 782
blocks ≈ 6.5 h at 30 s/block, so a larger book without a larger
meter trades registration scale for firing delay, and a larger
meter trades it for per-block evaluation time (0.09 s/step at 2
resident texts: 128 steps ≈ 11.5 s already). 4,096 is where
drain delay (16 min), scan, root, and storage all stay inside
one block budget with margin; raising it is a maintainer decision
with those four terms priced, not a silent limit. The resident
cap (2 distinct texts, proposed) is orthogonal and unchanged by
book size.

**Proposed consolidated wording:**

> The scale is a choice, stated with its alternative. At most
> 4,096 accounts hold a clock rule; the sweep steps at most 128
> per block; a full book due at once drains in 32 blocks, about
> 16 minutes at 30 s/block, fee-free, with no presenter who must
> be live or funded at the due moment. Submitted execution and
> arrival routing exist in the same design as complements — a
> presenter-signed, fee-paid execution capped at 512 per
> installation, and a route pulled by the credit itself — so a
> submitted-only shape is available where presenter dependence is
> acceptable; at the same service rate it drains in the same
> number of blocks but costs one signed transaction and one fee
> per firing. The book cap is where the four linear terms stay
> inside one block budget: storage (3.9 MB typical, up to about
> 2.08 GB at worst-cap shape), the unmetered due-scan
> (0.05–0.09 s measured at a full book), root recompute, and
> drain delay. At 100,000 rules those terms scale by about 24 —
> roughly 95 MB typical storage, a due-scan of roughly 1–2 s per
> block, and 782 blocks (about 6.5 hours) to drain at the same
> meter — so a larger book is a decision with its price named,
> not a limit we failed to notice.

---

## Limits of this audit

Book/code level only: no live node, no Tau step, no two-node run.
Fee order and receipt behaviour are code-read, not re-measured
live. Root and scan timings are contended-machine medians.
Cap-shape root cost is arithmetic from a one-rule measurement.
The arrival-id divergence is proven at derivation level (proposer
execution copy vs persisted body); a live two-node arrival run
reproducing the root mismatch was not run — the patch removes
the divergence by construction either way, and the regression
suite passes with it. Nothing here was posted; the proposed
wordings are for the next announced consolidated-file update.
