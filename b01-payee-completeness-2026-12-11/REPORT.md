# B01 payee completeness, record fields, archive retention — audit

Lab/desk only, 2026-12-11. Nothing posted, nothing pushed, tree and
index untouched. Tree read:
`b01-index-update2-2026-12-10/tree-combined` (`consensus/payouts.py`,
`consensus/engine.py`), consolidated design
`B01-CONSOLIDATED-DESIGN-2026-12-10.md` §7, §12.2, §16.1–16.3, and
records `b01-archive-reorg-2026-12-11/`,
`b01-cohort-delay-2026-12-11/`, `b01-proof-rpc-2026-12-11/`,
`b01-p01-closures-2026-12-11/`. Probe: `probe.py` → `probe.out`
(book level, interpreter `venv314-twonode/bin/python`). Sizes are
canonical-JSON bytes unless stated; every number names its shape.

Verdict in one line: **today a payee can prove each payment they
hold (inclusion bundle, fetchable over RPC while the rule is
installed) and can read a coverage-labelled scan of the installed
book, but cannot prove a negative — "no other payment to me exists
in this range" — from anything the node serves; the gap is closable
at the current tip for about 13 MB worst-case book state (a
declared-recipient index plus per-recipient subroots, neither
updated per settlement in the expensive direction), while a
negative over history that includes removed rules is not closable
from current state at all and remains a retention decision priced
in §3. The record's five fields leave origin partly derivable from
the settlement id and leave funding gross, fee beneficiary,
presenter (pull/arrival), and block timestamp uncommitted; adding
the cheap fields costs 10–17 B/record each, adding an address
field costs ~110 B/record, and any addition is a root-shape change
that needs a versioned leaf or an activation boundary.**

## 1. Completeness per payee: can a payee prove there is no other payment?

### 1.1 What can be proven today

Three distinct things, and they must not be conflated:

1. **Inclusion of one payment.** `payment_proof(owner,
   settlement_id)` returns a two-level Merkle bundle (record leaf →
   per-rule `records_root` → row leaf → book root), bound at most
   21 hashes, worst legitimate shape measured 5,368 B under an
   enforced 8,192 B answer bound, fetchable by an external payee
   since the proof-RPC record (`getpayouts <owner> proof
   <settlement_id>`, expensive rate-limit tier). It verifies
   offline against the book root of the block that carried the
   payment, chains to the header `state_hash`/block hash with
   node-supplied meta components, and keeps verifying after the
   rule is removed or replaced (measured in the archive record).
   It proves *this* record is in *that* rule's record list at
   *that* root. Nothing more.
2. **Completeness inside one rule, by full reveal.** The row leaf
   commits `records_root` **and** `records_count`. A payee handed
   *all* records of one rule can recompute the records root and
   check the count, which proves the set is complete for that rule
   at that root — including that no other leg to them hides in a
   settlement they were not shown. Probe: a 3-record rule's full
   reveal (657 B) recomputes the bundle's `records_root` exactly.
   At the 512 cap this is the shared final archive measured in the
   archive record: 146,147 B once per rule (285.4 B/payment), 8.7×
   smaller than 512 separate bundles. But no RPC serves "all
   records of a rule" as one answer today; the payee would page
   the payee read (their legs only, not the full record list) or
   fetch bundles one by one. Full reveal is possible from the
   state shape, not exposed as a completeness read.
3. **A labelled scan, trusted as a scan.** `getpayouts <pubkey>`
   pages every leg paying that address across the *installed*
   book, with `payments_coverage` stating
   `installed_rules_only`, rules and records scanned,
   `removed_or_replaced_rules_retained: false`, and exactly what
   empty does not distinguish. The cursor binds payee + book state,
   so pages cannot shift silently. This is a complete answer
   *about the installed book at that root* if the node is honest —
   but it carries no proof: the page is not Merkle-bound to the
   book root it names, so a payee cannot verify offline that the
   node scanned everything, skipped nothing, or that the named
   root is the tip's root. Pagination bounds the answer, not the
   scan; no recipient index is built (stated in §7). Per-page cost
   after the P0/P1 slice-before-build closure is ~0.97 s arithmetic
   at the 4,096×512 cap shape, and full pagination is still
   O(pages × scan).

### 1.2 The gaps, measured

Probe book: Alice's rule pays BOB 500 (block 21), then DAVE only
700 (block 22, no BOB leg), Carol's rule pays BOB 300 (block 23),
plus a skip record (block 24).

- **Another owner's rule is invisible to a bundle.** BOB's bundle
  for Alice's payment (1,878 B, verifies) contains no trace of
  Carol's rule or her 300 payment. Inclusion proofs are per-rule
  by construction; the book root commits all rows, but a bundle
  reveals one row path, and the sibling hashes on that path commit
  to *something* without saying whether any sibling row declares
  or paid BOB. A payee holding every bundle a node chose to give
  them still cannot prove a payment was not withheld.
- **A settlement with no leg to the payee is invisible to the
  payee read.** Alice's DAVE-only settlement and the skip record
  never appear in BOB's pages (`amount` sums legs to the payee;
  zero means no entry). That is correct for a payments list, but
  it means the read cannot distinguish "the rule settled and paid
  others / skipped" from "the rule did nothing" — relevant when
  the payee's question is not "what did I receive" but "did this
  period fire at all". The insufficient signal and missed id have
  the same shape: owner-readable signals, no payee-visible record
  (§16.1). A payee who is owed a period payment and receives
  nothing cannot prove from served data whether the period was
  skipped, refused, insufficient, or simply not yet due — only
  the owner-facing read names insufficient periods.
- **A removed rule erases the negative and the positive alike.**
  After Carol removes her rule, BOB's read returns only Alice's
  500, coverage drops to 1 rule / 3 records scanned, and the empty
  case is byte-identical in shape to a never-paid address. The
  kept bundle still verifies against the pre-removal root and
  fails against the new root, as designed — archival is the
  payee's bundle, fetched before removal. But a payee who never
  fetched cannot prove the payment existed, and *no* payee can
  prove a removed rule did **not** pay them: current state
  contains no commitment to removed rows at all. Replacement is
  the same: old records do not leak into the new row (measured),
  indexes reset, and the new row's completeness says nothing
  about the old generation. Reinstalling identical terms reuses
  the rule id and resets records/keys/counters (§16.2), so even
  rule-id continuity does not carry the negative.
- **Range completeness is weaker than tip completeness.** Records
  carry `block` (apply height, `null` on paths applying without a
  height), so a payee can filter a full reveal by height. But
  there is no commitment that ties a *range* of heights to a set
  of records: proving "nothing to me in blocks 100–200" today
  means full-revealing every declaring rule at a root at-or-after
  200 and trusting that no rule that paid in the range was
  removed before that root. The header chain commits each block's
  book root, so in principle per-block roots exist — but the node
  serves no historical book state, no per-block index, and no
  proof against a past root except a bundle fetched at the time.
  A rule installed, paying, and removed inside the range is
  invisible at both endpoints. This is the hard core of the gap:
  endpoint state cannot prove an intra-range negative when
  deletion is free.

### 1.3 Closing design: completeness at the tip, priced

The load-bearing fact that makes this cheap: **legs can only pay
declared recipients** (`terms.recipients`, at most
`MAX_RECIPIENTS = 8`, distinct, enforced at install; a leg naming
an undeclared index is malformed and settles nothing) plus the
held pseudo-recipient. So "who could have paid BOB" is a declared
set, not the whole book, and it changes only on
install/remove/replace — never on settlement.

**Layer 1 — declared-recipient index root.** A sorted list of
`(payee, owner, rule_id)` entries, one per declared recipient per
installed rule, Merkle-rooted with the entry count, committed
beside the rows root in the book root (one more hash in the root
preimage; root-shape change, same class as the records-root
change already declared in §7). Sorted by `(payee, owner)`, a
range proof for BOB is: all his entries (contiguous), the
predecessor and successor leaves (different payee, or list ends),
each with index + Merkle path, verified against root + count with
consecutive indices. Non-membership — BOB declared nowhere — is
the predecessor/successor pair alone, and by the declared-leg
rule that proves **no installed rule can have paid BOB at all**,
the strongest negative, in two paths. Pricing (probe arithmetic):
entry 292 B canonical; worst book 4,096 × 8 = 32,768 entries ≈
9.6 MB, typical 1 recipient/rule ≈ 1.2 MB. Update cost: only
install/remove/replace touches it (≤8 entries); settlements do
not. Root recompute adds one Merkle pass over ≤32,768 leaves on
lifecycle blocks only, cacheable between them — cheaper than the
existing per-settlement full-book root recompute (median 0.188 s
typical, ~42 s arithmetic at cap shape, §16.2), and the same
incremental per-row cache closure would cover both.

**Layer 2 — per-recipient subroot in the row leaf.** For each
declared recipient of a rule, commit `{root, count, total}` over
that recipient's payment entries in the rule (settlement id,
block, amount to them, record index), in settle order. The row
leaf already commits `records_root`/`records_count`; this adds
≤8 small entries per row. Probe: 104 B per recipient entry, 832 B
per rule at 8 recipients, ≈3.4 MB book-wide worst case. Update
cost per settlement: append to the subroots of the ≤4 recipients
named in legs (held legs append to none, or to a held pseudo-entry
if held completeness is wanted); naive recompute is over that
recipient's entries only (≤512), and an append-only Merkle
frontier makes it O(log n) hashes. Proof for BOB in one rule:
reveal his entries (the payments he wants listed anyway), verify
root + count + total against the row leaf, chain row → book root
as today. Absence in a block range: entries are in settle order
with nondecreasing block height, so the boundary entries
(last ≤ range start, first ≥ range end) plus count prove no
entry inside the range — with one stated exception: `block:
null` records (apply paths without a height) break height
ordering and must be counted as in-range-unknown, or those paths
must be given a height. Combined with Layer 1, the full tip
statement becomes provable: *these are all the installed rules
that declare me (Layer 1 range proof), and in each, these are all
my payments / none in this range (Layer 2), at this book root* —
and the book root chains to the header as bundles already do.

**What this deliberately does not close.** (a) History including
removed/replaced generations: Layers 1–2 commit current state
only. Closing that needs a retained commitment per removed rule
(tombstone root, 310 B, unbounded — §3) or per-block event data
(block-carried records, 65.7–158 GB/year clock-family churn bound
— §3), or payee-side archiving of Layer 1+2 proofs at each tip
they care about (cheap per proof, but a rule that installs, pays,
and removes between two archived tips is still invisible; only
per-block archiving closes it, at one proof per block per payee).
(b) Settlements with no leg to the payee (skip/refused/
insufficient/other-recipient): Layer 2 proves absence of *payment
to me*, not absence of *firing*. Proving firing history to a
payee needs the full record reveal (§1.1.2) or a per-rule
verdict-count commitment; the records root + count already make
full reveal verifiable, so this is an exposure choice, not a
state change. (c) The scan read remains unproven until it serves
Layer 1+2 proofs; the coverage label should then name the proof
scope (`installed_rules_only` stays true and becomes verifiable
instead of asserted).

**Cheaper-looking alternative, priced and rejected:** a global
per-leg payee index (one entry per leg to an address, sorted by
payee). Entry 332 B canonical (probe); worst case
4,096 × 512 × 4 legs = 8,388,608 entries ≈ 2.79 GB — larger than
the entire current worst-cap envelope (2.08 GB) — and it updates
on *every* settlement, the hot path. It buys one-proof
completeness without the two-layer composition, at ~200× the
state of Layers 1+2 combined (~13 MB worst). The two-layer design
wins because declaration is bounded (≤8/rule) while payments are
not (≤512/rule, ≤4 legs each).

## 2. Record fields: origin, beneficiary, timestamp, leg kind

### 2.1 What the record commits today

Exactly `{id, block, legs: [[recipient, amount], ...], verdict,
held_delta}` (§16.1), canonicalised by `_records_payload`, which
**strips unknown fields** — probe-verified: a record carrying
`ts`/`origin` payloads back to the five-field shape. So anything
not in the five is not merely absent, it is uncommitted: two books
differing only in such a quantity root identically. The leaf
additionally binds owner, rule id, and record index; the row leaf
binds terms (including recipients, anchor, caps), counters, held,
settlements root/count, records root/count.

Derivable today, without new fields:

- **Origin family, mostly.** The settlement id prefix names it:
  `clock:<rule>:<period>`, `arrival:<tx-hash>`,
  `submitted:<executor>:<raw-id>`. Exceptions: a **pull** settles
  under the clock id and is indistinguishable in the record from
  a sweep firing (presenter, fee, and early presentation are
  nowhere in the record); skip/refund are verdicts, not origins;
  missed/insufficient write no record at all.
- **Funding source, partly.** `held_delta < 0` means held-funded
  (submitted held-source draw, or clock refund with verdict
  `refund`); `held_delta > 0` means part of the legs paid *into*
  held; a `held:<rule_id>` leg names held-in explicitly. But the
  free-balance side is unlabelled: clock legs debit the owner's
  free balance, arrival legs debit the owner against the crediting
  gross, submitted legs debit the owner (presenter pays only the
  fee) — the record does not say which, beyond what the id prefix
  implies, and the **arrival gross and remainder are not recorded**
  (legs only, stated in §7): a 20%-route record shows the 20, not
  the 100 it was 20% of, so the payee cannot verify the percentage
  from the record alone.
- **Recipient identity.** Legs name the recipient address directly
  (96-hex) or `held:<rule_id>`. Recipients are distinct within a
  rule, so the declared index is recoverable *given the terms* —
  which the bundle's row payload carries, but a standalone record
  (archive, full reveal without row) does not. There is no leg
  kind: pay vs refund-leg vs held-in is inferred from verdict +
  recipient shape, and two legs to the same recipient in one
  settlement (legal: ≤4 legs, indices may repeat) are
  indistinguishable in kind and merge in the payee read's amount
  sum.

Not present at all:

- **Beneficiary vs recipient.** The leg recipient is the declared
  payee. The *fee* beneficiary — governance `fee_beneficiary` if
  active, else the proposer — is not in the record, nor is the fee
  amount, nor the presenter who paid it (submitted executor is in
  the id; pull presenter and arrival crediting sender are not).
  Clock firings are fee-free, so for clock records there is
  nothing to record; for submitted/pull/arrival the fee lives in
  the causing transaction's receipt (§16.1), findable by scanning
  the record's block — position derivable, not committed. A payee
  auditing "who else got paid because I got paid" cannot answer
  from the record.
- **Block timestamp.** `block` is apply height only (`null`
  possible). The header timestamp is an input to every settle
  call (`ts` is passed and used for period rolling) but is not
  stored. Period index is recoverable for clock records from the
  id; wall-clock time of an arrival/submitted settlement is
  recoverable only by fetching the header for `block` — fine
  while headers are served, unprovable from the bundle alone, and
  impossible for `block: null` records.
- **Causing transaction position/hash** (submitted/pull): id binds
  executor + raw id; the transaction is found by block scan,
  pays-once guaranteeing at most one settled (§16.1). Arrival is
  the exception: its id *is* the crediting transaction's hash
  derivation.

### 2.2 Adding fields: size, root shape, migration

Probe sizes on a typical clock 1-leg record (243 B at 6-digit
height; archive record's typical clock shape is 244 B):

| Added field | Δ B/record | Δ per rule at 512 | Δ book at 4,096×512 |
|---|---:|---:|---:|
| `src` 1-char origin enum (clock/pull/arrival/submitted) | +10 | +5,120 B | +21.0 MB |
| `origin` word form | +17 | +8,704 B | +35.7 MB |
| `fund` funding source (free/held/arrival-gross) | +14 | +7,168 B | +29.4 MB |
| `gross` (arrival/submitted input amount) | +15 | +7,680 B | +31.5 MB |
| `ts` block timestamp | +16 | +8,192 B | +33.6 MB |
| `period` index explicit | +12 | +6,144 B | +25.2 MB |
| `executor`/presenter 96-hex | +110 | +56,320 B | +230.7 MB |
| `fee_to` 96-hex + `fee` amount | +117 | +59,904 B | +245.4 MB |
| leg kind int, per leg | +2/leg (+8 at 4 legs) | — | — |
| leg kind word, per leg | +6/leg (+24 at 4 legs) | — | — |

Against the worst-cap envelope (2.08 GB, of which records
1.57 GB), the cheap scalar fields are ~1–2% each; address fields
are ~11% each and should be justified individually. Two offsets
exist: legs by declared index instead of address would *save*
97 B on a 1-leg record (146 B vs 243 B, probe) — but then a record
is meaningless without the terms, standalone archives break, and
the payee read must join terms per rule; not recommended as a
record change, worth naming because it shows the address is the
record's dominant cost (105–110 B per additional leg, archive
record). Executor is already in submitted ids, so an executor
field only adds information for pull/arrival/clock — a `src` enum
plus presenter-only-when-pull is the honest minimal form. Fee
beneficiary is a per-block/per-transaction quantity, not a
per-settlement one: committing it per record duplicates the
receipt; if wanted, it belongs in the bundle's meta components or
a block-level commitment, not the record.

**Root shape.** Any added field changes `_records_payload`, hence
every record leaf, records root, row leaf, and book root for
rules with records — a declared root-shape change of the same
class as the two-level root itself. Consequences that must be
stated with it: (1) bundles issued before the change verify only
under the old payload definition, so verification needs a version
— cleanest is a leaf-domain version bump (`payout-record-leaf`
→ v2 domain) with the bundle naming its version, keeping old
bundles verifiable forever under v1; (2) restore must not
silently rewrite history: old rows restore with the new field
absent/`null`, and if the payload then emits `null` where the old
payload emitted nothing, the restored book roots differently from
the snapshotted book — the exact failure `_records_payload`'s
one-shape-everywhere discipline exists to prevent. The safe forms
are: absent-stays-absent in the payload (field emitted only when
set; old records root byte-identically, new records commit the
field), or an activation height after which all nodes emit the
new shape and pre-activation roots are historical. Absent-stays-
absent is smaller and needs no activation coordination, at the
price of two record shapes coexisting in one rule's list (old
records without `ts`, new with) — completeness and proof code
must treat absent as "not committed", never as a default value.
(3) The 8,192 B proof bound and the 748 B worst-record bound
(archive record; absolute with id escaping now closed by the
printable-ASCII id cap in the P0/P1 record) must be recomputed
with the new fields; scalar additions keep both bounds intact
with headroom, address additions consume ~110 B of the record
bound and ~110 B of bundle headroom (worst bundle 5,368 B →
~5,478 B, still under 8,192). (4) Snapshot/DB rows carry records
as JSON, so no schema migration is needed beyond the payload
rule in (2); SQLite overhead remains unmeasured as before.

**Recommendation shape, if fields are added at all:** `src`
(1-char enum, closes the pull-vs-sweep blindness, +10 B) and `ts`
(+16 B, makes the bundle self-dating and range-by-time provable
without header fetch) are the two with proof value per byte;
`gross` (+15 B) only if percentage-route verification by the
payee is a stated goal; leg-kind int (+2 B/leg) only if a second
leg kind beyond pay/held-in is ever introduced — today kind is
fully inferred. Executor/fee-beneficiary per record: not worth
110+ B/record against receipt/block-scan derivability. All of
this is a maintainer decision; none of it is built.

## 3. Archive on remove, unbounded retention vs cap 512, cohort delay

### 3.1 The position today, measured

- **Remove/replace deletes the node's copy; the payee's kept
  bundle is the archive.** Measured end to end (archive record):
  bundle verifies before removal, payee read returns `[]` after,
  kept bundle verifies against the pre-removal root after removal
  and after replacement, fails against the current root; old
  records do not leak into a replacement row. Node cost after
  removal: zero. Payee cost: 1,774–2,705 B per payment fetched
  while installed, or 146,147 B once for a full 512-record rule
  shared archive. Failure mode, stated plainly: payee never
  fetched before removal → only headers + replay remain. The
  proof-RPC record closed the exposure half of this (external
  payee can fetch; named errors distinguish record-not-found from
  rule-not-installed, with the archive obligation in the error
  text); the fetch-before-removal obligation itself is inherent
  to delete-on-remove.
- **Cap 512 is fail-closed, never pruned.** At 512 records the
  513th settlement is refused with the cap named; nothing is
  forgotten, pays-once is never reopened by the bound, and a
  refused settlement pays and records nothing (§7). Skip records
  consume a slot; insufficient/missed signals do not (by design,
  so a refusal at the cap can still consume its due point).
  Lifetime at cadence: weekly clock ≈ 9.8 years, daily ≈ 1.4
  years, busy arrival/submitted route much sooner — until
  reinstall, which resets records/keys/counters (subject to held
  and lock refusals; renewal carry-over now seeds one clock id so
  early renewal cannot double-pay the current period, P0/P1
  record). The cap is what makes the storage envelope a bound:
  typical book 3,915,321 B, example cap shape 762,986,039 B,
  worst cap shape 2,077,458,453 B canonical (§16.2), per-record
  bound 748 B printable shape (id charset cap now makes the
  envelope absolute), clock-family records ≤256/block
  (128 sweep + 128 pull; the P0/P1 meter now caps the whole
  payout family at 256 evaluations/block, 128 loop + 128 sweep
  reserve, so submitted/arrival are inside the same per-block
  ceiling as evaluations, though records per block from the loop
  families remain tx-driven within that meter).
- **One unbounded term already exists and is named:** the
  insufficient signal key, one per period per unfunded rule,
  never pruned, ~124 MB/year for a full book of unfunded daily
  rules, now bounded for new installs by the 208/208/299-period
  horizon (P0/P1 record) and unbounded only for pre-amendment
  rows. It is the template for judging any new unbounded term:
  small per rule, linear in time, outside the envelope, closure
  named (prune past-period signals) but not built.
- **Cohort delay is meter-bound, not retention-bound.** Sweep
  floor 128 attempts/block fee-free, pull ceiling +128
  presenter-paid; full installed book due at once drains in
  ceil(4096/128) = 32 blocks, ≤960 s from due at 30 s/block
  (≤480 s with pull covered). Refusing/insufficient cohort F
  enters the same term: ceil((N+F+1)/128), at most 32 blocks by
  the book cap, repeating next period while unfunded (§12.9).
  Retention interacts only at the edges: a rule at the record cap
  refuses (named, terminal until reinstall) rather than delaying;
  root recompute at cap shape (~42 s arithmetic full-book, no
  per-row cache) is the per-block wall that retention shape
  *does* control, and it already exceeds one 30 s block at
  4,096 cap-shape rules — reaching that shape first requires
  ~2.1 M settlements book-wide. Delay past the cap is formula
  arithmetic only (782 blocks at 100,000 due, 7,813 at
  1,000,000, sweep-only; cohort record), conditional on a cap
  change for which no governance dial exists today.

### 3.2 Trade-off: unbounded retention vs cap 512

"Unbounded" comes in three different shapes; they must not be
averaged together.

**(a) Never-prune without the cap (records kept, settlements
never refused for record count).** Per rule-year, canonical
records only (probe arithmetic; add the settlement key beside
each record, 77 B clock shape to ~237 B max submitted shape):
weekly clock ≈12.7 KB/year, daily clock ≈89 KB/year, busy route
at 10 settlements/day ≈1.04 MB/year. Those per-rule figures look
harmless; the book figure is the bound that matters. At the
clock meter ceiling (256 records/block, 30 s blocks) sustained
growth is 65.7 GB/year typical shape / 158 GB/year worst-clock
shape — but sustained full meter requires reinstall churn today
precisely because the cap stops each generation at
4,096 × 512 = 2,097,152 records (one generation's records
≈512 MB typical / 1.23 GB worst-clock in block-copy terms,
archive record). Remove the cap and the churn requirement
disappears: the same 4,096 rules can generate the meter ceiling
forever, state grows without bound, root recompute (already
~42 s at cap shape) grows linearly past any block budget, the
payee scan and due-scan grow with total records, and restore
time follows. The cap is therefore not only a storage bound; it
is the bound that keeps root recompute, scan, and restore inside
a stated envelope, at the price of stopping a busy rule's
payments until reinstall. Prune-by-age is the mirror trade:
payments never stop, old records are forgotten, bundle proofs
soften but do not remove the forgetting (§7) — and pruning
breaks Layer-2-style completeness for pruned ranges by
construction. We keep the fail-closed side and state the
alternative for the maintainer to pick, as §7 already does; the
numbers above are the price of the other side.

**(b) Tombstone root per removed rule (archive anchor retained,
records still deleted).** `{owner, rule_id, records_root,
records_count, removed_block}` = 310 B, root-covered, so the
anchor survives in current state and a payee's kept copy shrinks
to the slim 1,221 B record-plus-path. Price: 310 B of hot state
per removal, forever, removals unbounded by the 4,096 book cap —
1,000,000 historical removals = 310 MB every node carries and
every root recompute walks. It also does not remove
fetch-before-removal for the record itself, and for completeness
it helps only if paired with a declared-recipient index over
tombstones too (otherwise the payee still cannot prove which
tombstones declare them). It converts a bounded state into an
unbounded one to save the payee ~0.5–1.5 KB per archived payment.
Not adopted; maintainer's call with the price named (archive
record). A bounded variant exists if wanted: tombstones pruned
after a stated age/height window, with the coverage label naming
the window — completeness then holds inside the window and is
explicitly not claimed outside it, the same honesty shape as
`installed_rules_only`.

**(c) Records also carried in the block body (node serves history
forever, no payee action).** Second copy of every record in block
history, paid by every archive and syncing node forever:
clock-family alone 62,464 B/block typical / 150,272 B/block worst
at full meter, 180–433 MB/day, 65.7–158 GB/year churn-bound
(archive record), submitted/arrival on top. This is the only
shape that closes historical completeness (§1.2) without payee
archiving, and it is priced accordingly: two orders of magnitude
more retained bytes than the state it mirrors, forever, to serve
reads that bundles already serve for payees who fetched. A
hash-only variant — per-block settlement-event root in meta,
data served by archive nodes — moves the bytes off validators
but makes completeness depend on archive-node data availability,
which must then be stated as the trust assumption instead of
hidden.

**Net position.** Cap 512 + delete-on-remove + payee bundle is
the only combination measured here that keeps validator state
bounded (≤2.08 GB worst canonical, 3.9 MB typical), per-block
work inside a stated budget at typical shape, and inclusion
provable after removal — at the stated costs: busy rules stop at
512 until reinstall, archive requires fetching before removal,
and no negative over history is provable. Each relaxation is
priced above in bytes/year or bytes/removal so the maintainer
picks with the price attached, not by assertion.

## 4. Limits of this audit

Book-level probe plus desk arithmetic over the four named
records; no live node, no new regression run, tree untouched.
Index/subroot designs in §1.3 are proposals with priced state and
update costs, not built and not measured as code; Merkle range
proof sizes are hash-count arithmetic (≤15 hashes for the
32,768-entry index, ≤9 for a 512-entry subroot, plus boundary
leaves), not bundle measurements. Field-addition sizes are
canonical-JSON deltas on named shapes; SQLite/RPC envelope bytes
excluded, as in the source records. Historical-completeness
impossibility in §1.2 is argued from deletion + endpoint state,
not from a formal model. Nothing here changes any posted number;
where this audit extends a posted figure (per-leg index,
unbounded growth), it is labelled arithmetic.

## 5. Statement ready for the index (English)

> Payee completeness, record fields, and retention, stated with
> prices. Today a payee can prove inclusion of each payment they
> hold — bundle bound at most 21 hashes, worst legitimate shape
> 5,368 B under an enforced 8,192 B bound, fetchable over RPC
> while the rule is installed, verifying after removal against
> the pre-removal root — and can read a coverage-labelled scan of
> the installed book (`installed_rules_only`, rules/records
> scanned, removed rules not retained). What a payee cannot prove
> today is a negative: no other payment to me in a range. An
> inclusion bundle reveals one rule's path and says nothing about
> other owners' rules; a settlement with no leg to the payee
> (other recipient, skip) never appears in the payee read, so
> firing history is not payee-provable; a removed or replaced
> rule's records are deleted, empty is indistinguishable from
> never-paid, and a rule that installs, pays, and removes inside
> a range is invisible at both endpoints. Completeness inside
> one rule is provable by full reveal against the committed
> records root and count (146,147 B shared archive at the
> 512-record cap), but no read serves it as a completeness proof,
> and the scan page itself is not Merkle-bound to the root it
> names. The tip negative is closable cheaply because legs pay
> only declared recipients (at most 8 per rule): a sorted
> declared-recipient index root (at most 32,768 entries, about
> 9.6 MB worst, updated only on install/remove/replace, never on
> settlement) proves which installed rules declare a payee — or
> that none do, which proves no installed rule can have paid
> them — and a per-recipient subroot with count and total in each
> row leaf (832 B per rule worst, about 3.4 MB book-wide, appended
> only for recipients named in a settlement's legs) proves the
> complete payment set, or absence in a block range, per declaring
> rule. A global per-leg payee index would cost about 2.79 GB
> worst-case and update on every settlement; the two-layer form
> is about 13 MB worst. Neither layer closes history including
> removed rules: that requires retained commitments per removal
> (tombstone root 310 B, unbounded — 310 MB per million removals,
> walked by every root recompute), block-carried records
> (65.7–158 GB/year clock-family churn bound), or payee-side
> archiving, and remains a retention decision. The payment record
> commits exactly `{id, block, legs, verdict, held_delta}`;
> origin family is derivable from the settlement id except pull
> versus sweep, which the record cannot distinguish; funding
> source is partly derivable from `held_delta`, but arrival gross
> and remainder, fee amount and fee beneficiary (governance
> beneficiary or proposer; clock firings fee-free), pull presenter
> and arrival sender, and block timestamp are not committed —
> unknown fields are stripped by the canonical payload, so they
> are uncommitted, not merely absent. Adding scalar fields costs
> 10–17 B per record each (origin enum 10 B, block timestamp
> 16 B, gross 15 B; 21–36 MB book-wide at the record cap),
> address fields about 110 B per record (231–245 MB book-wide);
> any addition is a root-shape change needing a versioned record
> leaf so old bundles keep verifying, and absent-stays-absent
> payload handling so restored old rows root byte-identically.
> Retention position unchanged and measured: records die with the
> row on removal/replacement, the payee's kept bundle is the
> archive (fetch before removal; node cost after removal zero),
> and the 512-record cap is fail-closed and never pruned — the
> 513th settlement refused by name, nothing forgotten, pays-once
> never reopened — which is what bounds validator state
> (3.9 MB typical, about 2.08 GB worst canonical) and keeps root
> recompute, scan, and restore inside a stated envelope. Removing
> the cap without pruning lets the same 4,096 rules sustain the
> 256-record/block clock ceiling indefinitely (65.7 GB/year
> typical, 158 GB/year worst-clock shape, records only) with
> root/scan/restore growing linearly in time; prune-by-age keeps
> payments flowing and forgets old records, softened but not
> removed by bundle proofs. Cohort delay is meter-bound, not
> retention-bound: full book due at once drains in 32 blocks,
> at most 960 s from due at 30 s/block on the fee-free sweep
> floor, refusing cohort included in the same
> ceil((N+F+1)/128) term. We keep the fail-closed cap and
> delete-on-remove, and state each alternative with its price
> for the maintainer to pick.
