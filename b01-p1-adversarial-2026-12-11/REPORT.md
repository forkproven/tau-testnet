# B01 P1 adversarial audit — proof/payee, worst block, pays-once recovery, storage

Lab only, 2026-12-11. Nothing posted, nothing pushed. Tree (read-only):
`b01-index-update2-2026-12-10/tree-combined`, interpreter
`venv314-twonode/bin/python` (3.14.9), loadavg 2.21/3.28/3.68 at probe
start. Probe: `probe.py` → `probe.out` (book level + persisted-rows DB
level on throwaway SQLite files). Records read first:
`b01-record-hardening-2026-12-10`, `b01-archive-reorg-2026-12-11`,
`b01-book-start-2026-12-11`, `b01-cohort-delay-2026-12-11`, plus
section 16 of the consolidated design for the posted measures this
audit composes. `4096x512` was never built; every figure at that shape
is labelled arithmetic (×16 from the measured `256x512` sample, or
exact cap arithmetic). Evaluation wall times are the posted measures,
not re-measured here; the cheap book/DB components are measured fresh.

One tree-state note, because it changes two earlier findings: the
tree as found already contains the DB-projection fix (the four
root-covered columns persist and load) and the stored book
root/counts with full-verify start when a root was stored. Both are
re-probed in §3. Dirty-row writes and the per-row root cache are not
in the tree: `_write_payout_rows` still full-replaces, `root()` still
recomputes every row leaf.

## Verdict in one paragraph

Four P1 findings, all measured or exact arithmetic. **(1)** The proof
bundle is small (worst measured 4,628 B, 21 hashes) and verification
is 43.5 µs, but *generating* a proof is O(book): 3.02 s at the
`256x512` sample, ~48 s arithmetic at `4096x512` — so the owed RPC
proof read must not be exposed unauthenticated and uncached, and the
verifier needs input caps (it has none). **(2)** The payee page bounds
the answer, not the work: an all-hit page of 100 costs 1.78 s at the
sample (it builds all 131,072 entries first), ~28.4 s arithmetic per
page at `4096x512`, and full pagination of the worst payee is
20,972 pages ≈ 166 h arithmetic — pagination at cap shape is a
denial-of-service surface and a usability failure at the same time,
mitigated today only by the expensive-RPC tier (0.5/s/connection,
concurrency 2). **(3)** The heaviest block is not 128 sweep + 128
pull: payout transactions are fast-lane, the rule-transaction budget
does not count them, block reservation is 1,000 transactions, and
submitted/arrival evaluations carry no meter — 128 sweep + 128 pull +
872 submitted is 1,128 clause evaluations ≈ 101.5 s at the posted
0.09 s/step (2 resident texts), before root/snapshot/DB rows; at
typical shape with only sweep+pull the block is 15.2/23.4/27.3 s
(slowest-median / evaluation-rate / p95 bases) and fits, at
`4096x16` it is 29.6 s on the p95 basis before any extra loop work,
and at cap shape root+snapshot+full-replace alone are ~90.9 s
arithmetic. **(4)** Pays-once holds across crash, restart, and reorg,
and fails by design across reinstall/renewal: remove + reinstall of
identical terms (same rule id) replays submitted, clock, and arrival
ids, all three measured accepted, with counters reset. And the
2.08 GB storage envelope is a printable-id figure, not the absolute
bound: control-character raw ids take the same shape to ~4.76 GB
arithmetic, and clock-family keys outside the 512 add ~205 MB more.

## 1. Adversarial proof and payee

### 1.1 Bundle size and verify time: small and cheap, worst shape named

| Shape | Bundle | Hashes | Generate (median) | Verify |
|---|---:|---:|---:|---|
| 4,096 rules × 1 record | 2,611 B | 12 | 0.203 s | 43.5 µs/call |
| 1 rule × 512 worst records (128-char ids, 4 legs, 8-digit amounts, 8 recipients) | 3,543 B | 9 | 0.046 s | true |
| **Full book + one deep worst rule (the size worst)** | **4,628 B** | **21** | 0.248 s | true |
| Sample 256 × 512 | 3,066 B | 17 | **3.016 s** | true |
| 4,096 × 512 | ≤4,628 B printable; ~5,268 B with control-char id (+640 B record expansion) | 21 | **~48.3 s arithmetic** (×16 sample) | ~44 µs |

The earlier 2,705 B full-book figure was a 1-leg short-id shape; the
honest worst bundle is 4,628 B. That is still small. The asymmetry is
the finding: verification is O(21 hashes), generation is O(book),
because `payment_proof` recomputes every row leaf (each row's records
root and settlements root) to build the row proof. At typical shape
generation is 0.20 s; at cap shape it is ~48 s of node CPU per proof
request. The proof read is not yet on the RPC (archive report's owed
build). When it lands it needs, at minimum: the expensive-RPC tier
`getpayouts` already sits in, and a cached row-leaf/root layer (the
same per-row root cache §2 needs) so generation is O(21) after the
block's root is computed, not O(book) per request. Without that, one
unauthenticated request per ~48 s of CPU is the amplification at cap
shape; with the concurrency-2 heavy-RPC semaphore, two such requests
also lock out every other heavy read.

### 1.2 What a verifying bundle does not prove (all measured)

- **Self-consistent fake book.** A bundle from an attacker-built book
  paying 1,000,000 verifies `true` against its own root, `false`
  against the real full-book root. Inclusion is only as good as the
  anchor: the caller must supply a root chained to a header
  `state_hash` (section 16.3 components), never the bundle's own
  `book_root` field. `verify_payment_proof` requires
  `expected == bundle["book_root"]`, which makes the trap easy to
  fall into if a caller passes the bundle's root as "expected".
- **Inclusion, not validity.** A restored row with a negative leg
  (−500) produces a bundle that verifies, and the payee read returns
  the −500 entry; a `skip` verdict carrying legs likewise verifies
  and reads as a 500 payment. These shapes are unreachable through
  honest apply, but reachable through the restore path book-start
  §4 measured (no shape validation at start; the stored-root check
  now catches them only if the corruption postdates the stored
  root). A verifier must not read "proof verifies" as "payment was
  valid"; validity is the header chain's claim, inclusion is the
  bundle's.
- **Uncommitted fields are ignored, not rejected.** Tampering
  `row_index` to 999999 still verifies (the field is never read);
  an extra top-level field still verifies; an extra record field
  (`fee`) is stripped by the canonical payload and still verifies.
  None of these can fabricate a payment, but a consumer that reads
  `row_index` or a record `fee` from a bundle is reading
  unauthenticated data. The bundle format should say which fields
  are committed (owner, rule id, record index, record, row payload,
  sweep cursor, root) and consumers should ignore the rest.
- **Verifier input caps: none.** `verify_payment_proof` loops over
  however many proof steps it is given: 20,000 steps verify-false in
  0.022 s, 20,000 legs in 0.022 s, a 200k-hex sibling in 0.0005 s.
  Linear and small per byte, so this is a hygiene item, not a
  blow-up — but a verifier exposed to untrusted bundles should cap
  proof length at 21, hash width at 64 hex, legs at 4, and id length
  before hashing. One-line-class closure, priced at nothing.

### 1.3 Payee scan worst case: 4,096 × 512, pagination does not bound work

Worst payee: every record of every rule pays one address —
2,097,152 entries. Measured at the sample (256 × 512, all hit,
131,072 entries):

| Read | Sample measured | 4,096×512 arithmetic |
|---|---:|---:|
| `payments_to` (all entries) | 1.767 s, entries 56,988,161 canonical B | ~28.3 s, ~912 MB of entry dicts |
| `payments_to_page` limit 100, all-hit, warm root | **1.776 s** | **~28.4 s per 100-entry page** |
| `payments_to_page` limit 100, absent payee | 0.044 s | ~0.70 s |
| Facade page 100 (persisted rows: digest + scan + coverage re-parse) | 1.393 s | ~22.3 s per page |
| Full pagination, all-hit | 1,311 pages, ~2,329 s | **20,972 pages, ~596,041 s ≈ 165.6 h** |

The mechanism: `payments_to_page` calls `payments_to` and slices.
Pagination bounds the answer (100 entries) and nothing else; every
page rebuilds every entry dict, legs copied, for the whole book. The
absent-payee page is 40× cheaper than the all-hit page at the same
shape, so the cost is entry construction, not scanning. The facade
path additionally hashes all `records_json` for the cursor digest
and re-parses it for the coverage count — three passes over the
record bytes per page.

Consequences, stated plainly. At cap shape a legitimate worst-case
payee cannot enumerate their payments: 20,972 pages at ~28 s of node
work each, and even with instant pages the expensive-tier rate limit
(0.5/s/connection) makes it 11.7 h per connection. An attacker needs
no worst-case payee to hurt the node: any all-hit-ish payee at a
heavy shape, two connections, keeps both heavy-RPC slots busy
indefinitely (refill 0.5/s ≫ 1 page/22 s), and every other heavy
command returns BUSY. The rate limiter is doing real work here and
should be credited in the design text; it converts node death into
heavy-read starvation, which is better and still a finding.

Closures, priced. (a) **Slice before building entries**: scan records,
count matches, materialise only the page's 100 entries. The scan
itself is the absent-payee cost (~0.70 s arithmetic at cap shape,
0.044 s sample) — a ~40× cut to the all-hit page with no new state
and no index. This is the cheap closure and should land regardless.
(b) **Payee index**: book-start measured the prototype (~324 B/entry
as built, query 0.482 ms for 512 hits at the sample) and rejected it
at stated scale; at 2,097,152 entries it is ~680 MB arithmetic as
built — it trades the scan for a second copy of the book's index
surface. Revisit only with a rowid-keyed slim index. (c) **Cursor
carrying scan position** (owner + record index) instead of offset:
with (a), each page resumes instead of rescanning, making full
pagination O(book) total instead of O(pages × book). Cursor format
v2, same binding discipline.

### 1.4 Cursor abuse: binding holds, replay and minting are by design

Measured on the sample book: foreign payee, stale state, uppercase
hex, odd length, empty, offset beyond entry count, and offset 10^30
are all refused by name; limit 0/101/bool/float/string all refused.
Three properties to state, none of them a break:

- The checksum is unkeyed, so anyone can mint a cursor for any
  offset given payee + current state — measured: a self-minted
  cursor at offset = entry count is accepted and returns the empty
  final page. This is jump-to-any-page, not a leak (the data is
  public book state), but "cursor was issued by the node" must never
  be assumed.
- Replay is unbounded: the same cursor returns the same page forever
  while state is unchanged (measured 3×). Combined with §1.3, one
  454-hex-char cursor is a repeatable full-book-work token; the rate
  limiter is the only brake.
- Decode cost is linear in cursor size: a 4 MiB hex cursor (the RPC
  command cap) is refused in 0.027 s median. A length cap at the
  format maximum (462 hex chars, section 16.2) before hex-decoding
  is a free closure.

## 2. Worst block: composition against the 30 s interval

Posted evaluation measures (records): 256 clock-family evaluations =
14.82 s slowest-step-median basis (0.0579 s/step), 23.04 s at
0.09 s/step (2 resident texts), 26.88 s p95 basis. Fresh cheap
components (medians, this probe): due-scan over 4,096 owners
0.057 s; book-level settle of 256 clock records 0.010 s;
`already_settled` 128 absent checks against 512 keys 0.0007 s
(linear list scan, negligible); snapshot/root/full-replace per shape
below. "Distinct-ish" is read as distinct owners sharing ≤2 resident
texts — the resident cap is still a proposal, and §2.3 prices its
absence.

### 2.1 Sweep + pull only, three book shapes

| Component | 4,096×1 | 4,096×16 | 4,096×512 (arith.) |
|---|---:|---:|---:|
| 128 sweep + 128 pull evaluations | 14.82 / 23.04 / 26.88 | same | same |
| Due-scan (4,096 owners) | 0.057 | 0.057 | 0.057 |
| Book settle 256 records | 0.010 | 0.010 | 0.010 |
| Cold root recompute | 0.192 | 1.800 | 73.33 |
| `snapshot_rows()` | 0.056 | 0.492 | 6.89 |
| DB full-replace write | 0.072 | 0.352 | 10.65 |
| **Total** | **15.21 / 23.43 / 27.27** | **17.53 / 25.75 / 29.59** | **105.8 / 114.0 / 117.8** |

At typical shape the metered block fits with 2.7 s headroom on the
p95 basis, before any loop work beyond the pull transactions
themselves. At 16 records/rule the p95 total is 29.59 s — the
interval is consumed before releases, rule transactions, transfers,
or signature checks, none of which are in the table. At cap shape
the block does not fit on persistence alone: root + snapshot +
full-replace ≈ 90.9 s arithmetic, every block, even if the book did
not change (full-replace is unconditional in the canonical save).
The closures are the already-named ones — per-row root cache and
dirty-row writes (book-start §6 measured dirty writes 254–509×
cheaper at full-book shapes) — and this table is the price of not
having them: they stop being optimisations somewhere between 1 and
16 records per rule on the p95 basis. Root recompute is once per
meta-hash after settlements (cached), not per settlement; proposer
simulation and each validator pay it independently.

### 2.2 The loop is the unbounded term: submitted/arrival have no meter

Code read, this tree: payout install/remove/execute transaction
types are fast-lane (`consensus/lanes.py` slow set does not include
them); the per-block rule-transaction budget (default 8,
governance to 1,024) counts clause-build transactions and does not
count payout executions (`_counts_against_rule_budget`); block
builder reservation is `limit=1000` transactions with the slow lane
capped at the rule budget; no consensus transaction-count cap was
found in apply. Pull evaluations are metered (128/block); submitted
executions and arrival routings are not metered anywhere.

Arithmetic over the posted step measure, labelled as such: a block
of 128 pull + 872 submitted executions (1,000 reserved) plus the
128-step sweep is 1,128 clause evaluations — **101.5 s at
0.09 s/step, 65.3 s at the slowest-step median** — before root,
snapshot, DB, fees, and signatures. Even modest loop load breaks
the §2.1 fit: at typical shape the p95 headroom (2.73 s) buys ~30
extra submitted evaluations; the evaluation-rate headroom buys ~73.
128 extra submitted evaluations (+11.5 s) exceed the interval on
every basis. Feasibility of the shape: 872 distinct owners with
installed rules, caps and balances permitting, presenters paying
fees under `fee_limit` — the fee caps presenter cost, not node
wall; every validator re-evaluates. Arrival routings are the same
shape through crediting transfers (each also pays its transfer fee
step). This is the heaviest-block finding: the additive budget's
"block transaction capacity" row has a number now, and the number
does not fit.

Closures, priced. (a) **One evaluation meter for the payout family**:
sweep + pull + submitted + arrival steps share a per-block cap
(e.g. 256 total, or 128 sweep reserved + 128 loop). Cost: submitted
throughput per block becomes explicit and deferrable (refused by
name, retry next block, id unburned — the pull-meter refusal shape
already exists). (b) Count payout executions against
`max_rule_txs_per_block`: reuses governance, but couples payout
throughput to the clause-build budget and at default 8 would strangle
submitted executions to 8/block — a policy choice, stated. (c) A
separate submitted/arrival meter at 128: worst block becomes
384 evaluations = 34.6 s at 0.09 s/step — still past the interval
with §2.1 rows, so the meter total, not each meter, is what must be
budgeted against 30 s. Option (a) with a 256 total is the only one
of the three whose arithmetic fits the posted measures.

Releases (≤8/block, each may screen and build) and rule transactions
(≤8 default) are additive rows not in the tables: a release that
builds a clause at population 2 sits inside the cold-build curve
(median 3.59 s / p90 13.09 s for the 2-text population,
consolidated §4) — one such release can consume the entire p95
headroom several times over. Unpriced per-release in the records;
named here so the sum is not read as complete.

### 2.3 Without the resident cap, distinct texts break first

The 2-text resident cap is a proposal in every supplement. Measured
curve (cohort report §5): refund-eval 0.09 s/step at 4 distinct
texts, 0.26 s/step at 8. At 8 distinct texts the 256 metered
evaluations alone are 66.6 s arithmetic — past the interval before
every other row, at any book shape, with a book of eight owners.
Every fit in §2.1 is conditional on the cap or on owners voluntarily
sharing texts. That conditionality should be in the same sentence
as any worst-block claim.

## 3. Pays-once recovery: crash, reorg, restart, reinstall, renewal

Measured at book/DB level (probe section D); engine guards are code
read and labelled.

| Path | Result |
|---|---|
| Duplicate submitted (same executor + raw id) | refused: `settlement id already settled` |
| Same raw id, other executor | accepted — pays-once is per (executor, id), by design; clause must gate executor |
| Duplicate clock period / arrival id | refused, same name |
| Restart from DB (clock_retries=2, installed_ts set) | root equal to pre-restart root; replay refused. The book-start projection defect is fixed in this tree |
| Stored root/counts present, held tampered in DB | restored root ≠ stored root — full-verify start refuses (code read: `_restore_payouts` raises `DatabaseError`) |
| Stored meta deleted, held tampered to 999,999 | `load_payout_book_meta()` = None; tampered book restores and trusts held. No stored root = no verification, by the stated older-database path |
| Crash mid-commit (transaction rollback of a branch-B full-replace) | branch A rows and root intact after rollback — atomicity of the canonical transaction, demonstrated at DB level |
| Reorg to branch B | records of orphaned branch leave the read; pre-reorg cursor fails stale by name; orphan bundle still verifies against orphan root (archive report, measured) |
| **Remove + reinstall identical terms** | **same rule id; submitted, clock, and arrival replays all accepted; fires/records/counters reset to 0** |
| Arrival prune at record cap | 513th arrival refused by record cap; first arrival key retained — prune is unreachable in honest state |
| Legacy settlements-only row (600 arrival keys, 0 records) | one settle prunes to 512 keys, oldest key forgotten, its replay accepted |

Crash and reorg semantics hold by construction and now by probe:
records are book state in the same SQLite transaction as balances,
tip, and commit record (`commit_prepared_block`, execution-id
idempotent — a retry after crash-after-commit returns `already`
and does not re-apply); simulation proposals are disposed unless
promoted; reorg rebuilds by replay and full-replaces rows. No
crash-injection or live two-node reorg run stands behind this;
the rollback probe demonstrates the transaction property the
argument rests on, nothing more.

The reinstall gap is the finding. Pays-once is per installation,
and an unlocked owner with zero held can remove and reinstall
identical terms unilaterally (engine code read: removal/replacement
refused only while held > 0 or the lock binds without destination
consent), resetting settlement keys, records, `fires`,
`total_spent`, period spend, and the 512 caps — then the same
invoice id, the same clock period, and the same arrival credit all
pay again. Renewal after the 208-period horizon or the 512 cap is
the same reset with a legitimate reason, and it is indistinguishable
in the record from a replay-motivated reset: the record carries no
generation, sequence, or install height, and identical terms reuse
the rule id. An executor or payee who treats `(owner, invoice id)`
as pays-once forever is wrong; the true scope is
`(owner, installation, executor, id)`, and the installation is not
named anywhere a payee can read.

Closures, priced. (a) **State the scope** wherever pays-once is
claimed, and expose installation identity in the owner read
(sequence number is already in terms; install height is not
recorded). Zero consensus cost; leaves the replay possible but
documented. (b) **Monotonic sequence tombstone**: refuse reinstall
with sequence ≤ any previously removed sequence for that owner.
Needs per-owner tombstone state surviving removal — the root-only
archive entry shape (310 B, archive report) per removed rule,
unbounded across generations unless capped by owner (one entry per
owner, overwritten: 4,096 × 310 B ≈ 1.27 MB worst, bounded). This
makes renewal explicit (sequence must bump) and identical-terms
replay impossible, while still resetting keys under the new
generation — pays-once scope becomes `(owner, sequence, executor,
id)` and is at least nameable. (c) **Retain submitted keys across
reinstall** (tombstone key set): strongest, and converts the
bounded book into unbounded key retention — the 499 MB key term of
§4 with no cap. Not recommended; priced so the choice is informed.
Option (b) plus (a) is the smallest closure that makes renewal
honest.

Two smaller notes. Arrival-key pruning reopening a key is reachable
only from legacy/corrupt settlements-only rows (measured above);
in honest state the record cap refuses first, and the crediting
transaction cannot re-enter (sequence), so the pruned-key replay
needs a new crediting transaction with the same body hash — the
same transaction. Stated, not a live gap. And `settle()` itself
does not check `already_settled` — the check lives in
`check_execution` and the due-period derivation; every engine path
goes through one of those (code read), but the book API will happily
record a duplicate if a future caller settles directly. Moving the
check into `record_settlement` is a one-line hardening.

## 4. Storage worst case: decomposition, who pays, mitigations priced

### 4.1 Decomposition of the 2.08 GB, and what is outside it

Posted worst-cap shape (section 16.2): 4,096 rules × 512 records,
max-length submitted ids, 4 legs, 8-digit amounts.

| Term | Bytes | Share | Per unit |
|---|---:|---:|---:|
| Records | 1,572,868,096 | 75.71% | 750.0 B/record |
| Settlement keys | 499,126,272 | 24.03% | 238.0 B/key |
| Row overhead, terms, cursor sentinel | 5,464,085 | 0.26% | 1,334 B/rule |
| **Total canonical snapshot** | **2,077,458,453** | 100% | 507,192 B/rule |

Outside that envelope, arithmetic from measured shapes:

- **Id escaping.** The 128 cap is characters. A 128-char raw id of
  control characters expands the record by 640 B (748 → 1,388 B,
  archive report) and the settlement key by the same 640 B. Both
  copies, every settlement: +1,280 B × 2,097,152 = +2.68 GB, for an
  absolute worst of **~4.76 GB** canonical. Four-byte UTF-8 ids:
  ~3.69 GB. The 2.08 GB figure is the printable-ASCII bound and
  must be quoted as such, or the raw id needs a byte/charset cap
  (128 bytes printable-ASCII makes 2.08 GB the true bound; closure
  cost is refusing ids that are legal today).
- **Clock-family keys beyond the 512.** Missed, insufficient, and
  skip-at-cap clock ids are ids-only, consume no record slot, and
  are never pruned. Over the 208-period horizon a rule can add up
  to ~627 such keys (~80 B canonical each) ≈ 50 KB/rule ≈
  **~205 MB book-wide** on top of the envelope, for a rule that also
  holds 512 submitted records. Pre-amendment rows have no horizon
  and no bound on this term (section 16.2 states the insufficient
  term; the missed/skip terms are the same shape).
- **SQLite and memory.** Page/index overhead and in-memory book size
  at cap remain unmeasured (book-start: DB file ~697 MB arithmetic
  at the 1-leg example shape; canonical bytes are a floor). Every
  block also rewrites the whole table (§2.1): at cap shape the
  full-replace write is ~10.65 s arithmetic and writes the full
  book's rows whether or not anything changed — write amplification
  is part of the storage price, paid in IO and wear by every node.

Reaching the envelope needs ~2.1M settlements; it is a provisioning
bound, not a forecast. The typical full book is 3.9 MB. Both
sentences belong together.

### 4.2 Who pays

Nobody pays for storage. Install and submitted/pull executions pay
the standard transaction fee to the proposer (or governance fee
beneficiary); arrival rides the crediting transaction's fee; clock
firings are fee-free by design. No fee is earmarked for, or
distributed to, the nodes that replicate the book, recompute its
root, scan it for payee reads, and full-replace it in SQLite every
block. The owner pays legs only. Amplification: one install plus
512 fee-free clock firings of 1 unit each leaves ~507 KB of
worst-shape state (typical clock shape ~321 B/record+key) replicated
on every node until removal, for 512 units paid out; dust legs make
state-bytes-per-unit-paid unbounded as amounts approach 1. Churn
(remove/reinstall generations) keeps state bounded by the cap but
repeats the write and root costs per generation. This is the same
shape as any state-growing feature without rent; it should be
stated as a subsidy from node operators, sized by the envelope,
not discovered from it.

### 4.3 Mitigations, priced

Linear arithmetic on the §4.1 terms (overhead fixed); record/key
terms scale with the cap.

| Mitigation | Worst canonical | What it costs |
|---|---:|---|
| Record cap 512 → 256 | 1,041,461,269 B (~1.04 GB) | Lifetime settlements per installation halved; renewal (and its §3 reset) twice as often |
| Record cap 512 → 128 | 523,462,677 B (~0.52 GB) | Quarter lifetime; a weekly rule renews every ~2.5 years instead of ~10 |
| Record cap 512 → 64 | 264,463,381 B (~0.26 GB) | Eighth lifetime |
| Prune-by-age, keep last 64 records, keys kept | 701,198,869 B | Pays-once intact (keys are 499 MB of the remainder); pruned payments provable only from a payee bundle fetched before pruning (shared archive 146,147 B per 512, archive report) against the pre-prune root; root changes at prune, so the archive anchor is historical, not current |
| Prune-by-age, keep 32 records, keys kept | 602,894,613 B | Same, keys dominate: record pruning alone cannot go below ~0.50 GB |
| Prune records and keys, keep 64 | 264,463,381 B | Submitted pays-once reopened for pruned ids — the §3 legacy-arrival result, now for invoices. Only safe if ids carry an expiry the clause enforces |
| Byte/charset cap on raw id | Removes the +2.68 GB escaping term; 2.08 GB becomes absolute | Refuses currently-legal ids; no state or semantics change |
| Per-record fee F (owner-paid) | No state reduction; deterrence only | At F = 10 (the measured pull fee at o9 = 10), a full generation pays 20,971,520 fee units for 2.08 GB — ~99 B of replicated state per fee unit, paid to proposers, not to storing nodes. Clock firings stop being fee-free: balance check becomes legs + F, insufficient semantics change, and a reserve or owner debit path must be designed. Dust deterrence is real (1-unit leg + F = 10 is a 10× cost floor); storage internalisation is not achieved without a rent/distribution mechanism that does not exist |

Reading of the table: the cap is the only lever that bounds state
without touching pays-once or proof semantics, and it trades
directly against installation lifetime. Prune-by-age with keys kept
plus bundle archival is the better lifetime trade (unbounded
settlements, bounded records) at a ~0.70 GB floor set by keys, and
it depends on the proof read existing (§1.1) before pruning can be
fair to payees. The id byte cap should land regardless — it is the
difference between a bound and a shape. A per-record fee is a dust
and churn deterrent, honestly labelled, not a storage price.

## 5. Closures ranked by price of not doing them

1. **Payout-family evaluation meter** (§2.2): without it the worst
   block is ~101.5 s arithmetic at stated scale with the resident
   cap assumed. Budget the total against 30 s.
2. **Payee page slice-before-build + cursor position** (§1.3):
   40× page-cost cut now, O(book) full pagination with cursor v2.
3. **Proof generation cache + expensive-tier RPC + verifier caps**
   (§1.1–1.2): before the proof read is exposed, not after.
4. **Raw-id byte cap** (§4.1): makes 2.08 GB a bound instead of a
   shape; removes a 2.68 GB arithmetic term.
5. **Pays-once scope statement + monotonic sequence tombstone**
   (§3): renewal stays possible, replay becomes nameable and
   identical-terms replay impossible.
6. **Per-row root cache + dirty-row writes** (§2.1): already
   decided in book-start; this audit prices the delay — p95 block
   fit is gone by 16 records/rule without them.
7. Hygiene: cursor length cap before decode (§1.4),
   `already_settled` inside `record_settlement` (§3), committed-
   field list for the bundle format (§1.2).

## 6. Limits of this measurement

Book/DB level only: no live node, no two-node run, no crash
injection, no native clause evaluation re-measured (evaluation wall
is the posted measures composed, labelled). `4096x512` figures are
×16 arithmetic from the `256x512` sample or exact cap arithmetic;
SQLite linearity, cache behaviour, and in-memory size at cap are
assumed, not shown. One shared machine, loadavg 2.21–3.68; medians
of 3 unless stated. Direct state assignment for heavy shapes (clock
ids, 1 leg to one payee; worst shape only where named). The
872-submitted block is arithmetic over reservation/lane/budget code
read plus the posted step measure — feasibility of caps, balances,
sequences, and fees for that exact block was not driven live.
Storage mitigation figures are linear in the decomposed terms;
SQLite page overhead excluded throughout.
