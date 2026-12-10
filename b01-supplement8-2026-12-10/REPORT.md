# Supplement 8 gate — insufficient signal integrated + record hardening

Lab only, 2026-12-10. Nothing posted. Tree: supplement-7 full tree
+ record hardening (`../b01-record-hardening-2026-12-10/REPORT.md`,
8 points) + the supplement-1 insufficient-balance signal
(`../b01-insufficient-balance-fix-2026-12-10/REPORT.md`) integrated
into the same tree. `fix.patch` is the combined diff against the
supplement-7 tree: 4 files (`consensus/payouts.py`,
`consensus/engine.py`, `consensus/facade.py`,
`commands/getpayouts.py`).

## Insufficient form decided: signal only, measured

Decision: **signal id only, no structured verdict record.**
`insufficient:<rule>:<period>` in the settlements list, once per
period, root-covered through the row leaf's `settlements_root`,
serialized with the book, never pruned. Reasons, stated: no money
moved, so there is no payment to record; and a verdict record
would consume one of the 512 record slots — at 511 records the
signal would eat the last slot and the funded firing it announces
would be refused at the cap. The attempted amount is not recorded;
the payee read shows nothing for a signal (no false payment).

Engine integration: `_step_triggered_payout` returns
`([], total, "insufficient_balance")` distinctly on
`balance < total`; the clock sweep checks that verdict before the
skip branch and calls `record_clock_insufficient`, preserving the
occurrence marker (no due-point consumption, no missed record).
The arrival caller reads empty legs as settles-nothing and writes
no signal, unchanged. Re-stepping while unfunded counts against
the 128/block meter.

Probe `probe-insufficient.py` → `probe-insufficient.out`
(book level, loadavg ≈2.1–2.5): signal written once (second call
same period false), records 0, fires 0, spent 0, due period still
0 after signal, root changed by signal, payee read empty;
snapshot/restore root equal, signal present, due still 0; funded
firing then settles late same period (record paid 5,000 block 23,
payee read 5,000@23, due cleared). Cap slot: 511 records → signal
→ still 511 → funded firing settles as the 512th record.

Limits: book-level probe for the signal; engine branch by code
integration + regression, no live two-node run. The signal has no
Merkle inclusion proof of its own (proofs cover payment records);
it is committed through the settlements root in the row leaf.

## Hardening 8 points (from the hardening report, re-probed here)

`probe-hardening.py` → `probe-hardening.out` on this tree:
proof verifies, one-unit tamper rejected, bundle still verifies
after removal against pre-removal root; pages 100/100/50 null
cursor; full-book proof 12 hashes 2,549 bytes; 512-record rule
proof 9 hashes 2,289 bytes; bound ≤21 hashes; dust record 177
bytes; root recompute after one settlement at full book median
0.188 s in the hardening run (0.207 s on re-probe here, shared
machine) — a named row in the additive block budget.
`held_delta` signed on records (−300 measured held draw).
Pagination limit 1..100 explicit error, cursor bound to payee +
book state, stale/foreign/malformed refused by name, coverage
label installed-rules-only. Retention both sides stated
(fail-closed 512 kept; prune-by-age alternative named). Reorg /
crash / idempotency by construction. Hash mapping exact to header
`state_hash`; DHT snapshot cannot reconstruct the book, stated.
Fairness: rotation simulated 256 due / first 128 refusing —
block 2 serves tail; cursor-removal lexicographic resume.
Sustained honesty: 368,640 attempts/day theoretical, settlement
rate cap-bound not meter-bound.

## Regression

Seven payout/B01 test files on this tree: **43 passed, 3 skipped**
(41.99 s), identical count to supplements 4–7. `regression.out`.
