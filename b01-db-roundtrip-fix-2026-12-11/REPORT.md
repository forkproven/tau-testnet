# B01 DB projection round-trip fix — measured, stored root adopted, dirty-row writes proposed

Lab only, 11 Dec 2026. Nothing posted, nothing pushed. Tree:
`b01-index-update2-2026-12-10/tree-combined`, interpreter
`venv314-twonode/bin/python` (3.14.9). Patch: `fix.patch` (4 files:
`db.py`, `chain_state.py`, `consensus/facade.py`,
`tests/test_b01_livenode_fix_persistence.py`; verified to apply
cleanly to the pre-fix files and reproduce the tree byte-for-byte).
Probe: `probe.py`, output `probe.out` (27/27 checks), pre-fix output
`probe-before.out` (9/20, restart bricked). Regression:
`regression-baseline.out`, `regression.out`, `regression-extra.out`.

## Verdict in one paragraph

The projection defect is fixed: `clock_retries`, `installed_period`,
`clock_attempts`, and `clock_attempts_period` are now columns in
`payout_rules_v1` (fresh schema plus the existing additive-migration
pattern), written by `_write_payout_rows`, read back by
`load_payout_state`, and carried by the facade one-row read
(`get_payout_rule`), which had the same omission. A rule installed
through the live apply path with `clock_retries = 2` now restarts
from its own database with an identical root and steps again with
its retry budget intact; before the fix the same live path bricked
restart (`ValueError: payout row id does not recompute`, surfaced at
boot as `DatabaseError: corrupt payout rule state`). The cheap
adoption is also in: the book root plus rule/record counts are
stored in `payout_book_meta` in the same transaction as the rows,
and boot (`chain_state._restore_payouts`) refuses a restored book
that does not reproduce them. Dirty-row writes are **not** forced:
they are stated below as a measured proposal, because correct dirty
tracking touches every book mutation site and a missed owner is
exactly the silent disk/memory divergence class this fix closes.

## 1. The fix

- **Schema** (`db.py`): four columns appended to the
  `payout_rules_v1` create-table and to the additive migration list
  beside `records_json` / `held`: `clock_retries INTEGER NOT NULL
  DEFAULT 0`, `installed_period INTEGER` (nullable: `None` is the
  pre-field value), `clock_attempts INTEGER NOT NULL DEFAULT 0`,
  `clock_attempts_period INTEGER NOT NULL DEFAULT -1`. An existing
  row therefore migrates to exactly what the old projection could
  represent — no retries, no install period, no attempts — and
  roots as it did before (probe section 6, and the extended
  11-column migration test).
- **Write** (`_write_payout_rows`): the insert carries the four
  fields from the snapshot row, with the same defaults for a row
  dict that lacks them (`0 / None / 0 / -1`), so old snapshot dicts
  still write.
- **Load** (`load_payout_state`): the select and the row dict carry
  the four fields; `PayoutBook.restore` already consumed them with
  those defaults, so restore needed no change.
- **Facade** (`consensus/facade.py` `get_payout_rule`): same four
  fields added to the one-row select and result dict. This was the
  same projection omission on the read path; admission reads this
  dict, so a retries rule previously read back as if it had none.
- **Stored root + counts** (adopted, section 3): `chain_state.
  _payouts_state` now returns `{"rows": ..., "root":
  book.root()}`; `_write_payout_rows` writes `book_root`,
  `rule_count`, and `record_count` into `payout_book_meta` in the
  same transaction as the rows and the sweep cursor.
  `db.load_payout_book_meta()` reads them back (`None` when no root
  was stored). A direct row write that carries no root **deletes**
  any stored root/counts instead of leaving a stale root to verify
  new rows against; the canonical path (block apply, reorg) always
  carries the root, because both go through `_payouts_state`.

No consensus change: rule ids, terms payload, row payload, and the
book root are untouched. A book that never had the four fields set
writes defaults and restores byte-identically; a live-installed
book now restores to the root it was saved with instead of a
silently different one.

## 2. Live-path round trip, measured

Probe construction is the live path, not direct state assignment:
`payout_rule_install` transactions through
`TauConsensusEngine.apply_block` (the `tests/test_payouts_apply.py`
harness), a plain rule and a due rule with `clock_retries = 2`,
weekly periods anchored 2026-01-01, installed 2026-01-15. No clause
is registered for the due rule, so the block-end sweep refusal
spends one declared retry in the install period through the
engine's own `_refuse_clock_step`. State at write time:
`installed_period = 2`, `clock_attempts = 1`,
`clock_attempts_period = 2`, `clock_retries = 2`; the plain rule
carries `installed_period = 0`.

Before the fix (`probe-before.out`): the four columns do not exist,
the loaded row has none of the fields, `PayoutBook.restore` raises
`ValueError: payout row id does not recompute`, and the boot path
raises `DatabaseError: corrupt payout rule state` — the node cannot
load its own chain. The plain rule's `installed_period` is likewise
dropped, which is the silent root change on every live-installed
rule.

After the fix (`probe.out`, 27/27):

- Loaded row fields equal the live values (`2 / 2 / 1 / 2`); the
  plain row keeps `installed_period = 0`.
- Restored root is identical to the pre-write root
  (`f3849d5b…` both sides), and the restored snapshot rows are
  identical dict-for-dict.
- Facade `get_payout_rule` returns the four fields with the live
  values.
- Stored meta is `{root: f3849d5b…, rule_count: 2, record_count:
  0}`; boot through `_restore_payouts` succeeds with the identical
  root.
- Tampering `held` to 999,999 in the database is refused at boot:
  `DatabaseError: corrupt payout rule state: restored book does
  not match stored root/counts (root cc2bc679… vs stored
  f3849d5b…, rules 2 vs 2, records 0 vs 0)`.
- The restored rule steps after restart through the engine sweep:
  still due in period 2, the next block spends the second (last)
  retry (`clock_attempts = 2`), and the block after that exhausts
  the budget and consumes the due point as missed
  (`missed:<rule_id>:2` on the books, no longer due). The retry
  budget was not reset by the restart.
- A pre-fix 22-column database gains the four columns additively
  at `init_db`; its plain row loads with defaults `0 / None / 0 /
  -1`, roots equal to a book that never had an install period,
  and boots unverified (no stored root) exactly as before. The
  next canonical write stores a root and counts.

Three tests pin this in the tree
(`tests/test_b01_livenode_fix_persistence.py`):
`test_clock_retries_and_install_period_round_trip_through_db`
(install with `installed_ts`, one retry spent, DB round trip, root
equal, budget intact after restart, facade fields),
`test_stored_root_verifies_boot_and_refuses_tampered_rows`, and
`test_row_write_without_root_clears_stored_root`; the existing
11-column migration test now also asserts the four columns and
their defaults.

## 3. Stored root + counts: adopted, priced

This was small enough to adopt with the fix: one extra key in
`_payouts_state`, three meta writes inside the existing canonical
transaction, one meta loader, and one comparison in
`_restore_payouts`. What it buys, stated exactly:

- Every root-changing corruption or field-loss class found in the
  book-start measurement (held tampering, counters, records,
  install-period loss) becomes a boot-time refusal instead of a
  silent divergence discovered by a peer's state hash — for
  databases written by the canonical path. The tamper case above
  is measured, not asserted.
- Cost: `book.root()` at `_payouts_state` time is the book's cached
  root, already computed for the meta hash on the apply path
  (probe: 512-rule book, cold root 0.0144 s, cached root
  0.000001 s). The real new cost is at boot: when a stored root is
  present, `_restore_payouts` recomputes the restored book's cold
  root to compare — the full-verify start priced in the book-start
  report (0.42 s at a full 4,096-rule book with one record per
  rule, 3.73 s at 16 records per rule, loaded machine). That is
  the adopted default from that report, now actually wired for
  canonically-written databases.
- Bounds, stated: a database with no stored root (pre-fix, or last
  written by a direct row write) boots unverified, as before; the
  stored root is integrity against corruption, bit-rot, and stale
  or partial writes, not against a writer who rewrites rows and
  root together — that anchor remains the head `state_hash`.
  Normalised fields attest as their normalised form; the root
  does not claim byte-level identity with stored JSON. Shape
  validation at start (the prototype in the book-start report) is
  **not** in this patch; the root comparison catches the same
  root-changing classes, and shape rules still need
  invariant-by-invariant proof against real histories before they
  can refuse honest books.

## 4. Dirty-row writes: measured proposal, not forced

The benefit is already measured (book-start report, loaded
machine): full-book replace on every accepted block costs
0.1016 s at 4,096 rules x 1 record and 0.6618 s at 4,096 x 16,
against 0.0004 s / 0.0013 s for rewriting the 128 sweep-maximum
rows — 254x to 509x — plus `snapshot_rows()` for unchanged rows
(0.1239 s / 0.5854 s) likewise skipped. The reason it is a
proposal here and not part of this patch is the completeness
surface, counted in the tree:

- `PayoutBook` has 9 root-cache invalidation sites (install,
  remove, settle, settle-clock, skip, insufficient, missed,
  clock-attempt, sweep cursor); a dirty set must mark the owner
  (or the cursor) at every one, including `roll_period` side
  effects inside the settle paths, and handle remove as a row
  delete and same-owner reinstall as a replace.
- The write path must distinguish dirty mode from full mode:
  first write after boot, schema/version change, and reorg
  rollback (whole-book restore today) must fall back to full
  replace, and the dirty set must be discarded or rebuilt with
  the book it belongs to when the engine adopts a staged
  lifecycle manager. `_payouts_state` currently snapshots all
  rows; dirty mode needs a per-owner snapshot variant plus
  deleted-owner plumbing through the canonical transaction.
- The failure mode of a missed owner is silent disk/memory
  divergence — the class this patch closes. The stored root now
  makes a miss a boot-time refusal instead of silent forever, but
  refusal bricks the node until resync, so the net is a detector,
  not a licence to be approximate. The completeness proof has to
  be a differential test: random operation sequences where the
  dirty-written database and a full-replace database restore to
  identical roots after every block, including remove/reinstall
  and cursor-only moves.

That is a separate, testable change across `consensus/payouts.py`,
`db.py`, and `chain_state.py`, with the stored root from this patch
as its safety net. It should land on its own, with the differential
test, not folded into a defect fix.

## 5. Regression

Same set as the stated baseline — the seven payout/B01 files
(`test_payouts`, `test_payouts_apply`, `test_payout_triggers`,
`test_payout_held_legs`, `test_payout_fire_verdict`,
`test_payout_calendar_vectors`, `test_b01_owed_closers`) plus
packet-shape (`test_payout_packet_shape`, 17) plus miner wake
(`test_miner_retractable_wake`, 12) = **70 passed, 3 skipped,
2 failed** baseline — run here together with
`test_b01_livenode_fix_persistence` and
`test_payouts_grants_persistence`:

- Before the patch: **79 passed, 3 skipped, 2 failed**
  (`regression-baseline.out`; 70 + 4 + 5).
- After the patch: **82 passed, 3 skipped, 2 failed**
  (`regression.out`; the +3 are the new persistence tests). Both
  failures are the same two horizon failures as the baseline
  (`test_monthly_vectors_flow_through_standing_payment_settlement`,
  `test_monthly_31st_dense_drive_25_years_through_the_flow` —
  calendar flows installing past install+208, refused by the
  horizon cap), unchanged.
- Extra set touching the changed paths
  (`test_payouts_grants_admission`, `test_k05_enforcement`,
  `test_payout_facts_feed`, `test_b01_f2_registration`,
  `test_b01_f4_route_binding`, `test_b01_f5_covenant`):
  **14 passed, 18 skipped** (`regression-extra.out`).

## 6. Statement ready for the index update

> Database projection, fixed and verified. The payout row store
> now persists every root-covered field: `clock_retries` (which
> enters the rule id), `installed_period`, `clock_attempts`, and
> `clock_attempts_period` are columns in `payout_rules_v1`, added
> by the same additive migration pattern as `records_json` and
> `held`, written and read back by the canonical row write/load,
> and carried by the one-row facade read. We found the omission by
> round-trip measurement and state it plainly: before the fix, a
> rule installed through the live apply path with
> `clock_retries = 2` could not restart from its own database at
> all (the restored id did not recompute), and every
> live-installed rule restarted with a silently different root
> because its install period was dropped. After the fix, the same
> live install — due rule, two declared retries, one spent by a
> sweep refusal in the install period — restarts with an identical
> root and identical snapshot rows, steps again through the sweep,
> and exhausts its remaining retry budget on schedule; the budget
> is not reset by a restart. Existing databases migrate
> additively: old rows default to no retries, no install period,
> no attempts, exactly what the old projection could represent,
> and root as before. The book root and rule/record counts are now
> stored in the same transaction as the rows, and start verifies
> the restored book against them by default, refusing to load on
> mismatch — tampering a stored held balance is refused at boot
> with both roots named — at the full-verify start cost already
> stated (0.42 s at a full book with one record per rule). A
> database written before the stored root boots unverified as
> before and gains a stored root at the next canonical write; the
> stored root is integrity against corruption and stale or
> partial writes, not against a writer who rewrites rows and root
> together, whose anchor remains the head state hash. Dirty-row
> writes remain the measured next step (128 sweep rows at
> 0.0004 s against 0.1016 s full replace at a full book), landed
> separately with a differential completeness test, because a
> missed dirty owner is a silent divergence and the stored root
> is its detector, not its excuse.
