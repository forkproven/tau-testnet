# B01 book storage and start integrity — measured, decision stated

Lab only, 11 Dec 2026. Nothing posted, nothing pushed. Tree:
`b01-index-update2-2026-12-10/tree-combined`, interpreter
`venv314-twonode/bin/python` (3.14.9). Probe: `probe.py`, output
`probe.out`. One shared machine, loadavg 5.82 rising to 7.86 during
the run — medians below are from that run, per-rep values are in
`probe.out`, and every time here should be read as loaded-machine,
not idle-machine. Construction is direct state assignment, as in the
10 Dec probes: clock settlement ids, one 500-unit leg per record to a
per-rule recipient, due rules with a `max_fires` end condition. That
construction is why the 4,096x1 canonical size below (4,272,151 B,
row 1,042 B) sits above the posted typical figure (3,911,703 B): the
terms here carry trigger fields the posted typical row did not. The
shapes are comparable to each other, not byte-identical to the posted
typical shape, and the report says so wherever the two meet.

## Verdict in one paragraph

The book stays an in-memory book restored whole at start; a lazy
row-keyed live book (rows read on demand behind a cache, O(1) start
that reads no row) is **rejected at the stated 4,096-rule scale**,
because measured whole-book start is 0.42 s at a full book with one
record per rule and the complexity a lazy book adds — due-order and
root-leaf indexes, cache invalidation across reorg/rollback, per-row
verification paths — buys nothing the 4,096 cap needs. What is
**adopted** is row-keyed discipline where the storage already is a
table: dirty-row writes instead of full-book replace on every block
(measured 254x to 509x cheaper than full replace at full-book shapes
for the 128-row sweep maximum), a stored book root plus row/record
counts written in the same transaction as the rows, and a full-verify
start as the default (shape validation + restore + cold root +
compare against the stored root), priced below. One defect found on
the way outranks the architecture question and must be fixed first:
the database projection drops three root-covered fields, so a rule
with `clock_retries > 0` cannot restart from its own database at all,
and every live-installed rule restarts with a silently different
root. Details and numbers follow.

## 1. What the storage actually is today (code read)

Three layers, three different answers, which is why "snapshot versus
row-keyed" needs stating precisely:

- **Live book: whole, in memory.** `PayoutBook` holds every rule row;
  sweep, due-scan, root, and payee read all walk the in-memory dict.
  There is no lazy row loading and no row cache.
- **Database: a row table, accessed whole.** `payout_rules_v1` is
  keyed by `rule_id` primary key with `owner_pubkey` unique
  (`db.py:484`), and a one-row read by owner already exists
  (`consensus/facade.py` `get_payout_rule`, `WHERE owner_pubkey = ?`).
  But start loads every row (`db.load_payout_state`, `ORDER BY
  owner_pubkey`), the payee read scans every row's `records_json`
  (`get_payout_payments`), and every canonical save **replaces the
  whole table**: `_payouts_state` snapshots all rows
  (`chain_state.py:554`), and `_write_payout_rows` does `DELETE FROM
  payout_rules_v1` plus one insert per rule (`db.py:2739`), inside
  the canonical-state transaction, on every accepted block, whether
  or not the book changed. The sweep cursor rides in a one-row meta
  table; **no book root, row count, or record count is stored
  anywhere**.
- **Restore: one semantic check.** `PayoutBook.restore`
  (`consensus/payouts.py:1178`) recomputes each row's `rule_id` from
  its terms and refuses the load if it does not recompute
  (`_restore_payouts` turns that into `DatabaseError`, fail-closed).
  Nothing else is validated, and the restored root is compared
  against nothing: `restore()` takes no expected root, and the root
  is recomputed lazily from whatever rows were loaded. Section 4
  measures exactly what that lets through.

So the honest one-line description of the current start is: *load
all rows, check each rule id recomputes, trust everything else, and
let the next block or a peer discover any divergence as a state-hash
mismatch.* The rest of this report prices the alternatives.

## 2. Defect found first: the DB projection drops root-covered fields

`snapshot_rows()` carries `clock_retries`, `installed_period`,
`clock_attempts`, and `clock_attempts_period`, and all four are
root-covered (terms payload / row payload). `_write_payout_rows` /
`load_payout_state` persist none of them — the loaded row has exactly
the 22 keys listed in `probe.out`. Measured round trips through the
real write/load functions:

| Row shape | DB round trip |
|---|---|
| Plain rows (no retries, no install period) | Restored, root equal |
| `clock_retries = 2` | **Refused**: `ValueError: payout row id does not recompute` — the retries enter the rule id, the column does not exist, restore rebuilds with 0 and the id no longer matches. A node that installs such a rule can never load its own chain again. Fail-closed, but bricked. |
| `installed_period = 3`, `clock_attempts = 1` | Restored, **root not equal**, no error — both fields silently reset (`None` / 0). |

The second row is not an edge case: the live apply path installs with
`installed_ts` set (`consensus/engine.py:4213`), so every
live-installed rule carries an `installed_period`, and every restart
from database therefore rebuilds a book whose root differs from the
book that was saved — silently, today, with no stored root to catch
it. Earlier restart-parity measurements did not see this because
their installs passed no `installed_ts`. Fix, before any architecture
work: add the four columns (additive migration, the pattern already
used for `records_json` / `held`), persist and load them, and add a
round-trip test that installs through the live path. Until then, any
statement of the form "restart reproduces the book root" is false for
live-installed rules and must not be posted.

## 3. Measured costs at cap shapes

Medians, loaded machine (loadavg 5.82–7.86). Reps: 5 for 4,096x1, 3
for the heavier shapes. `256x512` is the sample of the record-cap
shape; a full `4096x512` book was not built (memory and load on this
machine), and its figures below are linear arithmetic from the
sample, labelled as such, never as measurements.

| Cost | 4096 rules x 1 record | 4096 x 16 | 256 x 512 (sample) | 4096 x 512 (x16 arithmetic) |
|---|---:|---:|---:|---:|
| Canonical snapshot bytes | 4,272,151 | 23,674,903 | 41,942,039 | 671,072,624 |
| `snapshot_rows()` | 0.1239 s | 0.5854 s | 0.6743 s | ~10.79 s |
| Restore (id recompute only) | 0.1123 s | 0.5171 s | 0.3541 s | ~5.67 s |
| Cold root after restore | 0.2998 s | 3.1156 s | 3.5527 s | ~56.84 s |
| Restore + cold root | 0.4121 s | 3.6261 s | 3.8427 s | ~61.48 s |
| Prototype shape validation (section 5) | 0.0079 s | 0.0990 s | 0.1012 s | ~1.62 s |
| Full-verify start (validation + restore + root) | 0.4200 s | 3.7317 s | 4.0080 s | ~64.13 s |
| Payee scan, absent payee, in memory | 0.0049 s | 0.0294 s | 0.0458 s | ~0.73 s |
| Payee scan, absent payee, via SQLite rows | 0.0188 s | 0.1897 s | 0.4366 s | ~6.99 s |
| Full-replace DB write (DELETE + all inserts, commit) | 0.1016 s | 0.6618 s | 0.4038 s | ~6.46 s |
| Load all rows from SQLite | 0.1088 s | 0.6068 s | 0.7309 s | ~11.69 s |
| DB file bytes | 3,661,824 | 26,042,368 | 43,593,728 | ~697,499,648 |
| Peak RSS during shape | — | — | 283.3 MB at sample | not measured |

Reading the table:

- **Start is not the problem at the stated scale.** Full-verify start
  at a full book, one record per rule, is 0.42 s on a loaded machine
  (the posted restore+root figure was 0.164 s on a quieter one; same
  order, construction and load differ). Even at 16 records per rule
  it is 3.73 s, once, at boot — beside resident-clause rebuild,
  which the consolidated design already prices at median 3.59 s /
  p90 13.09 s and which dominates startup. An O(1) start that reads
  no row would save well under a second in the typical full-book
  case and verify nothing in exchange.
- **The per-block snapshot is the real cost.** Every accepted block
  pays `snapshot_rows()` plus full-replace write: 0.2255 s at
  4096x1, 1.2472 s at 4096x16, ~17.25 s by arithmetic at 4096x512 —
  the last past half a 30 s block, every block, even when the book
  did not change. This, not start, is where whole-book persistence
  stops scaling, and it is exactly what dirty-row writes remove
  (section 6).
- **Cold root dominates every whole-book operation** and grows with
  total records, not rules: 0.30 s at 4,096 records, 3.12 s at
  65,536, 3.55 s at 131,072. The consolidated design already states
  the consequence at cap shape (root recompute per settlement past a
  block; incremental per-row root cache is the closure, not built).
  Nothing in this report changes that; it is repeated here because
  any start-verification option that recomputes the root inherits
  the same term.
- **Reaching the heavy shapes is itself bounded**: 4096x512 means
  about 2.1 million settlements first, each refused past the
  512-record cap. The arithmetic column is an envelope, not a
  forecast.

### One-row and payee reads

- One rule by owner: in-memory dict get 0.39–0.63 µs; SQLite
  `WHERE owner_pubkey = ?` plus JSON decode of the row, per row:
  0.020 ms at 1 record, 0.068 ms at 16, 1.165 ms at 512 records.
  Row-keyed single-row read already exists and is cheap at every
  shape; the row's own size is the only term.
- Payee read is a scan, in memory or over `records_json`: absent
  payee (full scan, nothing found) 0.0049 s / 0.0188 s at 4096x1,
  0.0458 s / 0.4366 s at the 256x512 sample. The in-memory scan is
  the cheaper path at every shape; the persisted-rows scan pays JSON
  decode of every record. A payee-index prototype
  `(payee, owner, record_index, amount)` was built and measured:
  query 0.015 ms at 4096x1, 0.482 ms returning 512 hits at the
  sample — but index growth was 1,335,296 B for 4,096 entries,
  21,254,144 B for 65,536, 42,479,616 B for 131,072, about 324 B per
  entry as built (96-hex owner text dominates; a rowid-keyed index
  would be slimmer and is not measured). At the stated scale the scan
  is milliseconds and the index roughly doubles stored bytes while
  adding a second structure to keep consistent across install,
  remove, replace, and reorg rollback. **No payee index now**; the
  scan bound is stated, and the trigger to revisit is named in
  section 6.

## 4. Start integrity: what restore catches, what it lets through

47 restore cases in `probe.out` (baseline 3 rules x 2 records, held
300 consistent with its records; one mutation per case). 5 refused,
42 restored. Grouped:

**Refused (fail-closed today):** tampered `rule_id`; terms tampered
without updating the id (both via id recompute — the one semantic
check); missing `settlements` field (`KeyError`); missing `owner`
(`KeyError`); `records` not a list (`TypeError`). At the database
layer: duplicate owner insert (`UNIQUE` constraint), malformed
`records_json` (`JSONDecodeError` at load). These are shape accidents
and the id check, not a validation pass: `KeyError`/`TypeError`
propagate uncaught rather than as a named corruption error, and the
facade read path swallows exceptions into `None` / `[]` (code read),
so a corrupt row can read as "no rule" / "no payments" on that path
while start refuses — stated, not measured here.

**Restored with a different root, no error, nothing compares it:**
held negative (-1, and -7 through the real DB path), held inflated
(999,999), `held_delta` sum inconsistent with held, 514 records over
the 512 cap, bogus verdict (`"paid-ish"`), negative leg amount (and
the payee read then returns a **-500 payment entry**, measured),
zero leg, leg to an undeclared recipient, leg to a garbage
recipient, five legs over the 4-leg maximum, duplicate record id,
duplicate settlement key, record id absent from settlements,
settlements stored as a string (restored as a list of characters),
513 submitted keys over cap, negative counters (`total_spent`,
`fires`, `spent_in_period`, `held_drawn_total`), `period_index`
-99, `clock_attempts` 99, `installed_period` -5, bogus sweep cursor,
doubled cursor sentinel (last wins), missing `records` field
(restored as zero records — payment history silently gone), missing
`held` (restored as 0), missing `legs` (restored as no legs), held
as bool (restored as 1), and terms that are invalid but whose id
recomputes: period kind 99, zero recipients, duplicate recipients,
negative caps, garbage owner, due rule with no end condition,
`clock_retries` 99. A 4,097-rule book over the 4,096 cap also
restores whole; the cap is admission-side only. Every one of these
changes the root — so a stored-root comparison at start would catch
all of them — and today none is caught at start, because there is no
stored root and no comparison. Detection is deferred to the first
block whose state hash disagrees with a peer or the head.

**Restored with the same root (normalisation, invisible even to a
root comparison):** verdict `""` or `None` restored as `"paid"`;
leg amount `500.9` truncated to 500; held `"300"` coerced to 300;
duplicate owner rows (last wins, identical copy); missing cursor
sentinel (restored as no cursor, which the baseline also had);
unknown extra field (dropped). These are canonicalisation choices in
`_records_payload` / `restore`, mostly harmless, but they mean the
root attests to the normalised book, not to the bytes that were
stored — a stored-root check cannot distinguish them, and the design
should say so rather than claim byte-level integrity.

**Root mismatch, stated plainly:** corrupting held to 999,999
restores cleanly and yields root `fa0c054a…` against baseline
`f7c76cfb…`; `restore()` accepts no expected root, so the mismatch is
observable only to a caller who kept the old root and compares. No
caller does.

## 5. Start options, priced

**A. Current start (trust rows, id check only).** Cost: load all
rows + restore — 0.1123 s restore at 4096x1 on this machine, root
deferred to first use. Verifies: rule ids recompute; DB uniqueness
and JSON well-formedness on the way in. Does not verify: anything in
section 4's restored lists, the root, caps, counters, verdicts, legs,
or that the rows are the rows the head block committed to.

**B. Full-verify start (adopted as default).** Load rows, run shape
validation, restore, recompute cold root, compare against a stored
root (plus row/record counts) written in the same transaction as the
rows. The prototype validation in `probe.py` checks: book cap,
duplicate owners, record cap, non-negative held / held-drawn /
total-spent / fires / spent-in-period, `clock_attempts` within the
declared retry budget, duplicate settlement keys, duplicate record
ids, record id present in settlements, verdict in
{paid, skip, refund}, at most 4 legs, positive leg amounts, leg
recipient declared or the held key, and `held_delta` sum equal to
held. It costs 0.0079 s at 4096x1, 0.0990 s at 4096x16, 0.1012 s at
the sample — noise beside the root recompute it accompanies.
Full-verify totals: **0.4200 s / 3.7317 s / 4.0080 s** at the three
measured shapes, ~64.13 s by arithmetic at 4096x512. What it
verifies: every corruption class in section 4 that changes the root
or breaks a shape rule, at boot, fail-closed, before accepting
blocks. What it does not verify, stated: (1) normalisation cases —
the root attests to the normalised book; (2) an attacker who can
write the database can rewrite rows and stored root together — the
stored root is integrity against corruption, bit-rot, partial or
stale writes, and the section-2 field-loss class, not against a
hostile DB writer; the adversarial anchor remains the head
`state_hash` (via the meta-hash preimage) or a peer, and comparing
the restored root against the head is the stronger variant where the
preimage is available; (3) invariants the prototype does not check
(e.g. `total_spent` / `fires` against clock records,
`spent_in_period` against the current period's records) — each
added invariant must first be proven to hold for every legitimately
reachable history, including missed/insufficient signal keys without
records, skip-at-cap clock ids without records, held legs, and
arrival-key pruning, or validation will refuse honest books.
Validation that has not been run against real histories is a
prototype, and is labelled one.

**C. O(1) trust-the-stored-root start with lazy row reads
(rejected).** Reads meta root/counts, loads no row, verifies nothing
about rows until touched. To be safe it needs, at minimum: stored
per-row leaves (or Merkle paths) so a touched row can be checked
against the root; a due-order index so the sweep and due-scan do not
degenerate into loading the book anyway; a clock-order structure for
cursor resume; cache invalidation and snapshot isolation across
reorg/rollback, where today whole-book restore is the rollback; and
a payee path that does not scan. Each is a new consensus-adjacent
invariant with its own divergence class, bought to save 0.42 s at
boot at the stated scale and to hold a book the 4,096 cap forbids.
At a larger cap this trade reverses; at 4,096 it does not. Rejected
with the trigger named below, not dismissed as impossible.

## 6. Decision

1. **Fix the DB projection first** (section 2): persist
   `clock_retries`, `installed_period`, `clock_attempts`,
   `clock_attempts_period`; round-trip test through the live install
   path. No architecture statement is honest until restart
   reproduces the root.
2. **Reject the lazy row-keyed live book** at the 4,096-rule scale,
   for the measured reasons in sections 3 and 5C. The in-memory
   whole book, restored whole, stays; its start cost is stated per
   shape in the table, including the record-cap arithmetic.
3. **Adopt dirty-row writes.** Track owners whose row changed during
   a block (install, remove, settle, sweep step, cursor move) and
   write only those rows — insert/replace/delete — inside the same
   canonical transaction that today full-replaces. Measured
   prototype (rewrite `records_json`, commit, temp file): 1 row
   ~0.0000–0.0001 s, 128 rows (the sweep maximum) 0.0004 s at
   4096x1, 0.0013 s at 4096x16, 0.0437 s for 128 cap-sized rows in
   the sample — against full-replace 0.1016 s / 0.6618 s / 0.4038 s
   for the same shapes. `snapshot_rows()` for unchanged rows is
   likewise skipped. Costs and risks, stated: the dirty set is new
   state that must be exactly the changed set (a missed owner is a
   silent disk/memory divergence — the failure mode full-replace
   cannot have); reorg/rollback must discard or rebuild the dirty
   set with the book it belongs to; schema/version change falls back
   to full replace; and the temp-file commit times are a floor (page
   cache, no durability fsync claim), so the ratio is the finding,
   not the absolute microseconds. The stored root and counts (next
   item) are the safety net that makes a dirty-set miss detectable
   at next start instead of silent forever.
4. **Store the book root and counts with the rows.** One meta row —
   root, rule count, total record count, sweep cursor (already
   stored) — written in the same transaction as the row writes, so
   rows and root can never be from different blocks. This is the
   comparison target full-verify start needs, and it converts every
   section-4 root-changing corruption, including a dirty-write miss
   and the section-2 field loss, into a boot-time refusal.
5. **Full-verify start is the default** (option B), with shape
   validation promoted from prototype only invariant-by-invariant
   against real histories. A trust-stored-root fast start may exist
   as an explicit operator option, labelled as verifying nothing
   about rows; it is not the default and not the claim.
6. **No payee index now.** Scan costs are stated per shape; the
   index prototype's storage and consistency cost is measured above.
   Revisit if the persisted-rows payee scan becomes a served hot
   path at heavy shapes, or if the cap rises.

**Revisit triggers, named:** raising the 4,096 book cap (every term
in the table scales and option C reopens); average records per rule
approaching the cap book-wide (root recompute and full-verify start
both pass a block by arithmetic — the incremental per-row root
cache, already named in the consolidated design, is the prerequisite
closure there, ahead of any storage change); or a served payee-read
load where the scan, not the sweep, is the bottleneck.

## 7. Bounds of this measurement

- 4096x512 was not built; its column is x16 arithmetic from the
  256x512 sample. Root and validation are linear in records by
  construction; SQLite write/load linearity is assumed, not shown.
- One machine, loadavg 5.82–7.86, medians of 3–5; absolute times are
  loaded-machine figures. Ratios (dirty vs full-replace, scan vs
  index query) are the robust part.
- Construction is direct state assignment with clock ids and one leg;
  submitted ids at maximum length, four legs, and eight-digit amounts
  are the posted worst-cap shape (about 2.08 GB) and are not
  re-measured here. Live apply, resident-clause rebuild, and block
  production are excluded; this is book storage and start only.
- SQLite timings use a temp file with the schema copied from
  `db.py` and the real `_write_payout_rows` / `load_payout_state`
  functions; page-cache resident, no fsync durability claim, no
  concurrent readers.
- The validation prototype and dirty-update and payee-index
  prototypes are probe code, not tree code; none is built into the
  node, and no regression suite was run for them. The integrity
  cases are restore-level and DB-level, not live-node.

## 8. Statement ready for the index update

> Book storage and start, stated with measurements. The book is held
> whole in memory and restored whole at start; rows persist in a
> keyed table (`rule_id` primary key, owner unique), one rule reads
> by owner in 0.020 ms at one record and 1.165 ms at the 512-record
> cap, and the payee read is a scan — 0.0049 s in memory at a full
> 4,096-rule book with one record per rule, 0.0458 s at a
> 256-rule x 512-record sample, about 0.73 s by linear arithmetic at
> 4,096 x 512. Start today loads all rows and checks only that each
> rule id recomputes; we measured what that lets through (negative
> or inflated held, records over cap, bogus verdicts, negative legs,
> duplicate ids, a 4,097-rule book — all restore, root changed,
> nothing compares it) and we are closing it in three parts: the
> database projection is fixed to persist every root-covered field
> (it currently drops `clock_retries` and the install-period
> counters, which we found by round-trip measurement and state
> plainly); the book root and row/record counts are stored in the
> same transaction as the rows; and start verifies by default —
> shape validation, restore, cold root, compare against the stored
> root — costing 0.42 s at a full book with one record per rule,
> 3.73 s at 16 records per rule, about 64 s by arithmetic at the
> 512-record cap book-wide, a shape that needs about 2.1 million
> settlements to reach. A lazy row-keyed book with O(1) unverified
> start is rejected at the 4,096 scale: it would save under a second
> of boot in the typical full-book case and verify nothing, at the
> price of due-order, root-leaf, and rollback machinery the cap does
> not need. What does change is per-block persistence: full-book
> replace on every block (0.1016 s at 4096x1, 0.6618 s at 4096x16,
> about 6.46 s by arithmetic at cap shape) is replaced by dirty-row
> writes for the at most 128 sweep-touched rows plus transaction
> installs (0.0004 s / 0.0013 s measured for 128 rows at those
> shapes), inside the same canonical transaction, with the stored
> root making any missed row a boot-time refusal rather than a
> silent divergence. The stored root is integrity against
> corruption and stale or partial writes, not against a writer who
> can rewrite rows and root together; that anchor remains the head
> state hash. Normalised fields (empty verdict read as paid, float
> amounts truncated) attest as their normalised form; the root does
> not claim byte-level identity with stored JSON.
