# B01 payee completeness — build (Layer 1 + Layer 2 + record src/ts)

Tree: `b01-index-update2-2026-12-10/tree-combined`, built in place.
Source design: `b01-payee-completeness-2026-12-11/REPORT.md` §1.3+§2.
Nothing posted. Interpreter `venv314-twonode/bin/python`.
Probe: `probe/probe.py` → `probe/probe.out`. Patch: `fix.patch`
(verified to apply cleanly to a copy of the pre-build tree).

Verdict in one line: **both layers are built, not proposed — a
payee can now fetch one bounded bundle
(`getpayouts <payee> completeness`, same expensive tier as the
proof form) and verify offline, against the book root, either
every installed rule declaring them plus every payment to them in
each, or that no installed rule declares them at all (which, legs
paying only declared recipients, proves no installed rule can have
paid them); records additionally commit origin (`src`) and block
timestamp (`ts`) under a v2 leaf domain, with old records rooting
byte-identically under v1. Scope is the installed book at one
root: removed/replaced generations remain uncovered, by the same
retention decision as before, and the bundle says so.**

## 1. Layer 1 — declared-recipient index

- Entries `(payee, owner, rule_id)`, one per declared recipient
  per installed rule, sorted by `(payee, owner, rule_id)`, leaf
  domain `payout-declared-recipient-v1`. At most
  4,096 × 8 = 32,768 entries; entry 292 B canonical (probe).
- The index root **and count** are bound in the book root
  (v3 preimage: rows root + declared root +
  `{sweep_cursor, declared_count, rows_count}`), so the count a
  range proof relies on cannot be chosen by the server.
- Cached separately (`_declared_cache`), invalidated only on
  install/remove/replace (restore installs); settlements do not
  rebuild it — pinned by test. Root at cap shape (32,768
  entries) computes in ~1.3-1.7 s (probe, two runs); that is a lifecycle-block
  cost, and only on the first root after a lifecycle change.
- Proof form: the payee's entries (contiguous indices),
  predecessor and successor leaves, and a Merkle multiproof
  (`_merkle_multiproof`, odd-promotion tree, every node consumed
  exactly once or verification fails). Non-membership is the
  adjacent predecessor/successor pair (or one list end, or the
  empty index). At cap shape: absent bundle 2,346 B / 15 proof
  nodes; one declaring rule 8,761 B / 27 nodes (probe).

## 2. Layer 2 — per-recipient subroots in the row leaf

- `_row_root_payload` gains `recipient_subroots`: per declared
  recipient, in declared order, `{payee, root, count, total}`
  over that recipient's payment entries
  `{record_index, id, block, amount[, src, ts]}` in settle order,
  leaf domain `payout-recipient-entry-v1`. Repeated legs to the
  same payee in one settlement merge into one entry amount, as
  in the payee scan. Held legs pay no address and appear in no
  subroot.
- Subroot entry 204 B canonical (probe; the audit's 104 B
  estimate did not carry the payee address — the built form
  does, so the row payload is self-describing). Derived, not
  stored: snapshot rows gain no subroot/index bytes; the cost is
  root computation (one pass over a rule's records per row-leaf
  build), not state.
- Declared-but-unpaid is a first-class proof: count 0, total 0,
  empty-tree root, entries `[]` (test).

## 3. Exposure and bound

- `PayoutBook.payee_completeness(payee)` +
  `verify_payee_completeness(bundle, expected_book_root)`;
  facade `get_payout_completeness` with the same
  restore-and-check-stored-root discipline as the inclusion
  proof (factored into `_restored_payout_book_checked`);
  RPC `getpayouts <payee> completeness` — same command, same
  expensive tier (bucket + concurrency), pinned by test.
- Bound `MAX_PAYEE_COMPLETENESS_BYTES = 1,048,576`, fail-closed
  with named `PAYOUT_COMPLETENESS_TOO_LARGE`, never truncated.
  Measured (probe): typical declared+paid 4,775 B; typical
  undeclared 957 B; one rule at the 512-record cap with worst
  submitted-id shape paying the payee every time 172,556 B
  (build ~0.1-0.3 s). The bound bites where the answer is
  inherently large: a payee declared by all 4,096 rules would
  be 6,797,708 B and is refused by name; the paged scan remains
  available for that shape, unproven as before. There is no
  per-owner slicing of the completeness form in this build —
  stated, not hidden.
- Verification rejects (tests): withheld declaring rule,
  withheld payment entry, inflated amount, rewritten entry
  src/ts, dropped boundary leaf, extra unexamined proof node,
  wrong root. Terms in each shown row must recompute to the
  rule id the index names; Layer 2 sections must correspond
  exactly to Layer 1 entries.
- Remove semantics, stated in bundle and tests: scope
  `installed_rules_only`,
  `removed_or_replaced_rules_retained: false`. A bundle kept
  from before removal verifies against the pre-removal root and
  fails against the new root; after removal the same payee
  proves the negative over what remains installed, which says
  nothing about the removed generation. Fetch-before-removal is
  unchanged. Settlements with no leg to the payee are not
  listed: absence of payment is proven, absence of firing is
  not.

## 4. Record fields src + ts

- `src`: one char — `c` clock sweep, `p` request-pull, `a`
  arrival, `s` submitted. This closes the pull-vs-sweep
  blindness (same settlement id, presenter-paid vs fee-free).
  Wired at every engine settle site: pending execution
  (`p`/`s`), arrival (`a`), sweep paid/refund/skip (`c`, the
  `settle_clock`/`settle_clock_skip` default).
- `ts`: block timestamp, committed only when the apply path has
  a block height (`record_ts` pairs with `block`; height-less
  apply commits neither rather than a fabricated 0).
- Absent-stays-absent: `_records_payload` emits `src`/`ts` only
  when set; explicit null is absent; present-but-invalid is
  refused by name, never stripped. Leaf domain is versioned by
  presence: v1 `payout-record-leaf` when neither field is
  committed (byte-identical to the pre-field leaf — records root
  of an all-old rule is unchanged, proven against a hand-built
  v1 leaf in tests), v2 `payout-record-leaf-v2` otherwise.
  Inclusion bundles name `record_leaf_version`; a mismatch with
  the record's own shape fails verification, and stripping
  src/ts from a v2 record re-roots it as v1 and fails against
  the committed records root.
- Size: +26 B/record for src+ts together on the probe shape
  (179 → 205 B; audit priced +10/+16 separately). At the
  4,096×512 cap that is +54.5 MB arithmetic on stored records —
  the only stored-state growth in this build.
- Root-shape changes declared: book root v2 → v3 (declared
  index + counts bound), row leaf gains `recipient_subroots`,
  record leaf v2 for new-shape records. Pre-v3 inclusion
  bundles keep verifying under the v2 formula against their
  historical root (test constructs the legacy shape); new
  bundles carry `declared_index` + `rows_count` so the v3 root
  recomputes. Inclusion-bundle worst shape grows by the
  declared pair + version + src/ts (~160 B arithmetic on the
  measured 5,368 B worst), still far under the 8,192 B bound.
- Payee scan entries (book, page, facade) carry `src`/`ts` only
  when the record commits them; old entries are unchanged.

## 5. Tests and regression

New `tests/test_payout_payee_completeness.py` (10 tests):
completeness set equals scan set; absence for undeclared payee
(before/between/after), empty book, declared-unpaid; tamper
matrix; remove semantics; src/ts commit + absent-stays-absent +
invalid refused + snapshot round-trip; inclusion proof still
verifies, src tamper rejected, legacy bundle shape verifies;
bound fail-closed; index changes only on lifecycle; RPC form,
expensive tier, usage error.

Regression (payout* + b01* + k05*, the 115/27/0 baseline set):
**125 passed / 27 skipped / 0 failed** (`regression.out`, 398 s) -- the 115/27/0 baseline plus the 10 new tests, nothing else moved.

## 6. Limits

Book-level build + probe; no live node run. Completeness is
tip/installed-book only — history including removed generations
and intra-range negatives remain exactly as unprovable as the
audit §1.2 states, and no tombstone/retention change is made.
Range-by-block absence is not a separate form: entries carry
block (and now ts), so a verifier can filter the proven complete
set by range, but the bundle does not prove a range statement
smaller than the full set. The 1 MiB bound refuses the
declared-by-everyone shape by name rather than slicing it.
Root recompute at cap shape remains the pre-existing wall
(audit §16.2); subroots add one records pass per row-leaf build
and the declared index adds a lifecycle-only pass, neither
measured at full 4,096×512 book shape here.
