# B01 record archive, size bound, reorg/tamper semantics — measured

Lab only, 2026-12-11. Nothing posted, nothing pushed. Tree:
`b01-index-update2-2026-12-10/tree-combined`, interpreter
`venv314-twonode/bin/python` (3.14.9). Probe: `probe.py` →
`probe.out`, book level plus one persisted-rows full-replace check
in a throwaway SQLite DB. All sizes are canonical-JSON bytes
(sorted keys, no whitespace, UTF-8) unless stated. Shapes are named
with every number, because record and bundle sizes are
shape-dependent; earlier supplement numbers used shorter ids.

Verdict in one line: **a kept bundle survives remove and replace
and verifies offline against the pre-removal root (measured);
archiving all 512 payments of one rule costs the payee 146,147 B
shared, not 1,275,428 B of separate bundles; the record has an
explicit byte bound (748 B worst printable shape, 1,388 B absolute
with id escaping); clock-family records are bounded at 256 per
block; reorg reads return the new branch only and stale cursors
fail by name (measured at book and persisted-row level). One
honest remainder: the proof bundle is a book API today, not yet
exposed on the `getpayouts` RPC, so an external payee cannot fetch
it from a node yet — that small exposure is the owed build, priced
below.**

## A. Archive survival past remove / replace

Measured sequence: rule pays BOB 500 (clock, block 21) and
300/200 to BOB/CAROL (submitted `invoice-1`, block 23); bundle for
the submitted payment taken; rule removed; rule replaced with new
terms (new sequence) and pays BOB 900 (`invoice-2`, block 40).

| Check | Result |
|---|---|
| Bundle verifies before removal | true (1,864 B, 1 hash at 1 rule / 2 records) |
| Payee read after removal | `[]` — node retains nothing, as stated |
| Kept bundle vs pre-removal root, after removal | **true** |
| Kept bundle vs current (post-removal) root | false — the anchor is the root of the block that carried the payment, not today's root |
| Payee read after replace | only `invoice-2`, 900 — old records do not leak into the new row |
| Old bundle vs old root after replace | **true** |
| Old bundle vs new root | false |

So removal/replacement deletes the node's copy, never the
verifiability of a copy the payee already holds. The bundle
verifies to `payout_rules_root` offline; chaining to the header
`state_hash` / block hash additionally needs the node-supplied
meta-hash preimage components (section 16.3 of the consolidated
design; re-probed in C below). What the payee must do is fetch
before removal: a bundle fetched at any point while the rule is
installed proves that payment forever; a payee who never fetched
and whose payer removes the rule has only the block headers and
replay. That is the stated trade-off, now priced.

### Bundle sizes, per payment and per 512

| Shape | Bytes | Hashes |
|---|---:|---:|
| 1 rule, 1 record, submitted 2-leg | 1,774 | 0 |
| Full book, 4,096 rules × 1 record | 2,705 | 12 |
| 1 rule at 512-record cap, per payment | 2,487 min / 2,491 median / 2,495 max | 9 |
| All 512 as separate bundles (naive sum) | 1,275,428 | — |
| **All 512 as one shared final archive** | **146,147 (285.4 B/payment)** | 0 stored per record |
| Slim archive: record + path to records root only | 1,221 | 9 |

The shared final archive is every record once, plus the row
payload, one row proof, owner/rule id, sweep cursor, and book
root, anchored at the final root before removal. No per-record
proof is stored: the verifier recomputes the records root from
the records themselves (probed: recomputed root equals the row's
`records_root`), then folds the row leaf to the book root exactly
as `verify_payment_proof` does. It is 8.7× smaller than 512
separate bundles and needs one fetch at end of life instead of
one per payment — but that fetch must happen before removal, so
it complements, not replaces, per-payment bundles for a payee who
wants cover against a sudden removal. Bound on hashes stands:
at most 21 (⌈log2 512⌉ + log2 4,096).

### The alternatives, priced

**Records also carried in the block body.** Benefit: the node can
serve the record after removal with no payee action. Price: a
second copy of every record, retained in block history for as
long as blocks are retained, paid by every archive node and every
syncing node, forever. Clock-family records alone (the bounded
part, section B): typical shape 244 B × 256 = **62,464 B/block**,
worst clock shape 587 B × 256 = **150,272 B/block** at full
meter. Sustained at 30 s blocks that is 180 MB/day typical /
433 MB/day worst, **65.7 GB/year / 158 GB/year** of duplicate
history. Sustained full meter requires reinstall churn (one
full-book generation holds at most 4,096 × 512 = 2,097,152
records; one generation's block copies total 512 MB typical /
1.23 GB worst-clock), so the yearly figure is a churn bound, not
a steady state — stated as such. Submitted and arrival records
would add on top, tx-driven (section B). Against this, the
current design's node cost ends at removal: records live in state
only while installed, at most 512 per rule.

**Root-only archive in state.** On removal the node keeps one
entry per removed rule — `{owner, rule_id, records_root,
records_count, removed_block}` measures **310 B** — root-covered,
so the anchor survives in current state and the payee's kept copy
shrinks to the slim 1,221 B record-plus-path (no row payload, no
row proof, no old-header components). Price: 310 B of hot state
per removed rule, **forever, with no cap** — removals are not
bounded by the 4,096 book cap, so 1,000,000 historical removals
are 310 MB of state every node carries and every root recompute
walks, growing without limit across generations. It also does
not remove the fetch-before-removal requirement for the record
itself. Cheaper per rule than block-carried records, but it
converts a bounded state into an unbounded one. Not adopted;
maintainer's call with the price named.

**Kept-bundle archive (current design).** Node cost after
removal: zero. Payee cost: 1,774–2,705 B per payment fetched
while installed, or 146,147 B once for a full 512-record rule.
Failure mode: payee never fetched. That is the trade-off we keep,
stated plainly.

**Owed build, named:** `payment_proof` exists on the book; the
`getpayouts` RPC returns pages and coverage but no proof, and the
facade has no proof read. Until a proof read is exposed (one
settlement id in, one bundle out — answer bounded by the 2,705 B
full-book shape above), the archive path is available to a
node-local caller, not to an external payee over RPC. This is a
small read exposure, no consensus change; it should land before
the archive statement is made to users as a payee feature.

## B. Record size bound

Record shape: `{id, block, legs, verdict, held_delta}`. Legs at
most 4 (`MAX_LEGS`), recipients are 96-hex addresses (the held
key `held:<rule_id>` is 69 chars), amounts are bv[24] leg outputs
(at most 16,777,215, 8 digits; `held_delta` magnitude at most the
leg total, 8 digits with sign). Ids: clock `clock:<64-hex>:<period>`
74 chars at period 208; arrival `arrival:<64-hex>` 72;
submitted `submitted:<96-hex executor>:<raw id>` with the raw id
capped at 128 characters, so the book key is at most 235 chars.
Block height in the table is 6 digits; add one byte per extra
digit of height or period.

| Shape | Bytes |
|---|---:|
| Minimum record: clock skip, 0 legs, block 1 | 133 |
| Minimum paid: clock, 1 leg, amount 1, block 1 | 235 |
| Typical clock, 1 leg, 500 | 244 |
| Typical arrival, 1 leg, 500 | 242 |
| Typical submitted, 1 leg, 500, raw id `invoice-1` | 286 |
| Typical submitted, 2 legs, 300/200 | 391 |
| Held leg, 1 leg, 500, `held_delta` 500 | 219 |
| Clock, amount 500, legs 1 / 2 / 3 / 4 | 244 / 349 / 454 / 559 |
| Submitted max-id, 8-digit amounts, legs 1 / 2 / 3 / 4 | 410 / 520 / 630 / 740 |
| Worst arrival: 4 legs, 8-digit, `held_delta` −67,108,860 | 585 |
| Worst clock: 4 legs, 8-digit, `held_delta` −67,108,860 | 587 |
| **Worst submitted: 4 legs, 8-digit, raw id 128 chars** | **748** |

Each additional leg costs 105 B at 3-digit amounts, 110 B at
8-digit (96-char address plus amount and punctuation). The
explicit per-record bound is therefore **748 B** for any record
with a printable-ASCII raw id, at 6-digit block height.

One correction to state with it: the 128 cap is characters, not
bytes, and canonical JSON is UTF-8 with escaping. Measured at the
worst shape, a 128-char raw id of quotes or backslashes gives an
876 B record, of 4-byte UTF-8 characters 1,132 B, and of control
characters (each `\u00XX`, 6 bytes) **1,388 B** — and
`parse_payout_execute` accepts all of them today. So the absolute
canonical bound is 1,388 B, or the raw id needs a byte/charset
cap to make 748 B the bound. Either statement is honest; "128
characters" alone is not a byte bound. (The same expansion
applies to the settlement key stored beside the record.)

### Per block, and row at cap

Clock-family records per block are bounded by the two meters:
128 sweep steps + 128 pull steps = **at most 256 records per
block**, each a clock-id record (worst 587 B, typical 244 B):
**62,464 B/block typical, 150,272 B/block worst** in records,
plus the settlement keys stored beside them (74-char clock id,
77 B with punctuation: 19,712 B at 256), for worst state growth
of **169,984 B/block** from the clock family. Skip records are
smaller (133 B shape); refused/insufficient steps write no
record at all.

Stated limit: submitted and arrival records are tx-driven — one
per submitted execution, one per credited on-arrival owner per
crediting transaction — and carry no payout-specific per-block
cap in this tree; their bound is block transaction inclusion,
the per-rule 512 lifetime cap, and fees. The 256 figure is the
clock-family bound, not a whole-block record bound, and should
never be quoted as the latter.

Row at the 512-record cap, canonical snapshot bytes, measured:

| Shape | Row | of which records | of which settlement keys |
|---|---:|---:|---:|
| Example: 1 leg, amount 1, short submitted ids | 204,982 | 143,763 | 59,795 |
| Worst: 4 legs, 8-digit amounts, raw ids 128 chars | 501,658 | 378,369 | 121,857 |

At the cap the 513th settlement is refused by name (fail-closed,
measured in supplement 6); the row figures above are the
per-rule state ceiling the cap buys. A full book of worst-shape
rows is 4,096 × 501,658 ≈ 2.05 GB of snapshot rows, consistent
with the 2.08 GB worst-cap envelope in the consolidated design
(section 16.2); the example shape book-wide is ≈ 0.84 GB.

## C. Reorg and tamper read semantics

Semantics, stated in one place:

- Records are book state, written in the same canonical-state
  transaction as balances and the tip (`commit_prepared_block`,
  one SQLite transaction; payout rows full-replace inside it via
  `_write_payout_rows`: `DELETE` + re-insert of the whole book).
  A crash leaves the whole block or none of it.
- Reorg rebuilds state by replay of the new branch and
  full-replaces the payout rows, so records of reorged-out blocks
  leave the read with the state that contained them. A read after
  a reorg returns the new branch's records only — never a merge,
  never the orphaned branch.
- A pagination cursor is bound to payee and book state (book root
  on the book path, persisted-rows digest on the RPC path). Any
  settlement, install, removal, or reorg between pages makes it
  stale: an explicit named error, never a shifted page.
- A kept bundle from an orphaned branch still verifies against
  that branch's root — it proves the payment was in that state —
  and does not verify against the new branch's root. Canonicality
  comes from the header chain, not from the bundle.
- Tampering with a kept copy is rejected by the root: the record
  leaf commits owner, rule id, index, and the canonical record;
  the row leaf commits the records root and count.

Measured (probe section C): branch A pays BOB 500 at block 21 on
top of three pre-fork payments; branch B, restored from the
pre-fork snapshot, pays BOB 900 at block 21 instead.

| Check | Result |
|---|---|
| Branch A read | pre-0/1/2 (100 each) + branch-a 500 |
| Read after reorg to branch B (book) | pre-0/1/2 + branch-b 900; branch-a gone |
| Read after full-replace of persisted rows (facade) | same: pre-0/1/2 + branch-b 900 |
| Cursor issued on branch A, used on branch B (book) | `cursor is stale: the payout book changed since it was issued` |
| Cursor issued before row full-replace, used after (RPC path) | same named stale error |
| Same-branch cursor, control | pages normally (page 2, 2 entries) |
| Branch A bundle vs branch A root | true |
| Branch A bundle vs branch B root | false |
| Coverage label after replace | `installed_rules_only`, 1 rule, 4 records scanned, `removed_or_replaced_rules_retained: false`, empty-means text unchanged |

Tamper matrix on a kept bundle copy — every variant rejected
(`verify_payment_proof` false), untampered control true: amount
+1; recipient swapped; verdict flipped; block height changed;
`held_delta` changed; leg dropped; leg added; record index
changed; `records_count` changed; sweep cursor changed;
`book_root` changed; proof hash flipped; proof side flipped.
State-hash chaining: a false supplied `payout_rules_root` in the
meta components is ignored and replaced by the bundle's own root
(same state hash as with the true root supplied); a tampered
record yields no state hash (`None`). Withholding a component
fails verification; no variant makes a false payment verify.

What is code-read, not probed here: the reorg path itself
(`reorg_to` → rebuild by replay → canonical save) and crash
atomicity are existing node machinery, read in `chain_state.py`
and `db.py`, not driven end-to-end in this probe; the probe
drives the two read surfaces (book, persisted rows) across the
state replacement a reorg performs. A live two-node reorg run
remains the stronger evidence and is not claimed.

## Limits, in one place

Book-level probe plus persisted-row full-replace on one tree; no
live node, no two-node reorg, no crash injection. Bundle and
record sizes are canonical-JSON bytes for the named shapes;
SQLite page overhead and RPC envelope bytes are not included.
The 748 B record bound assumes a printable-ASCII raw id and
6-digit height; the absolute bound with id escaping is 1,388 B.
The 256/block bound is clock-family only. Archive survival
requires the payee to fetch while the rule is installed, and the
proof read is not yet exposed on the RPC — both stated above,
neither hidden.
