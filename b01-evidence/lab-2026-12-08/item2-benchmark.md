# Item 2 — Worst-case per-block benchmark, K-05 saturated sweep (lab 2026-12-08)

Lab only, local. Nothing posted, pushed, or emailed.
Raw facts: `item2-facts.json` (K-05 harness, 5 repeats),
`item2-native-facts.json` (real native evaluation cost).
Drivers: `item2_driver.py`, `item2_native_eval.py`.
Machine/env: this VM (shared cell, 1.5 CPU / 6 GB as provisioned),
`venv314-twonode` (CPython 3.14.9), K-05 tree
`gap-widen-2026-12-07/b01-k05/tree` at commit 5b5e7e4;
composition tree `b01-f2f3-run/tree` for the native measurements.
`chk-main` is at 4220e83 (context only; not the benchmarked tree).

## What was measured, and what each number includes

Two measurements, kept separate because the K-05 harness and the
production path differ in exactly one place — the evaluator:

**A. K-05 harness sweep (scripted evaluator).**
`test_k05_sweep_budget._saturated(130)` + one empty block at the
due timestamp: exactly **128 rules step** (fires = 128 in all 5
repeats), 2 deferred. The harness `Chain` patches
`communicate_with_tau_multi` with a scripted legs function, so its
"evaluation" is a stand-in that returns instantly. Everything
else — engine apply loop, clock sweep, book settle, snapshot
creation, state hash — is the real production Python code,
instrumented with `perf_counter` wrappers.

**B. Real native evaluation (composition clause).**
The native Tau interpreter (same seeding as Item 1) stepping
COMPOSITION_CLAUSE_V2: 128 arrival evaluations (gross 2,000) and
128 clock-skip evaluations (trigger 3), timed individually after
warm-up. This is the per-step cost the scripted harness replaces
with ~0.

## A. Saturated block, component split (5 repeats)

| component | per saturated block (128 steps) | notes |
|---|---|---|
| **Total sweep block** | **0.195 / 0.372 / 0.321 / 0.405 / 0.199 s** (reps 0–4; median **0.321 s**) | whole `apply_block` for the empty due block |
| per stepped rule (total ÷ 128) | 0.0015 – 0.0032 s (median ≈ 0.0025 s) | derived from the totals above |
| scripted evaluation | 0.0004 – 0.0012 s total; per call min ~2 µs, median ~3 µs, p95 ~7 µs, p99 ~9 µs, max 0.72 ms | stand-in evaluator — NOT the native interpreter |
| book settlement (`settle_clock`, 128 calls) | 0.0005 – 0.0011 s total | real `PayoutBook` code |
| residual: engine loop + snapshot + state hash + bookkeeping | 0.194 – 0.404 s | total − eval − settle; this is per-BLOCK fixed cost, not per-rule |
| state-write proxy: `snapshot_rows()` + `root()` (131 rows) | 0.0015 – 0.0037 s per call | measured separately after the block |

DB/state write, stated precisely: the in-process apply path
writes **no sqlite DB** — persistence to `node.db` happens in the
live server around apply, not inside it, so there is no DB-write
component to time in this harness. The state serialisation that
does exist in-process (`snapshot_rows()` + `root()`) costs
~2–4 ms for the 131-row book. Anyone quoting a "DB write" figure
for the sweep is quoting something this path does not do.

Setup cost, for contrast: the block installing all 130 rules at
once took 35.2 – 41.6 s in this harness (~0.29 s per install
transaction, BLS verification included) — two orders of magnitude
above the sweep block itself.

## B. Native evaluation cost per clause step (128 each, after warm-up)

| evaluation shape | min | median | p95 | p99 | max | mean | sum of 128 |
|---|---|---|---|---|---|---|---|
| arrival, gross 2,000 | 0.019 s | **0.037 s** | 0.092 s | 0.159 s | 0.173 s | 0.048 s | 6.10 s |
| clock-skip (trigger 3) | 0.017 s | **0.023 s** | 0.084 s | 0.116 s | 0.121 s | 0.037 s | 4.72 s |

Clause seeding (one-time spec revision) measured 2.08 s, not
counted in any per-step figure. Caveat: the resident spec here
holds one composition clause; a production spec carrying many
registered clauses may step slower — that scaling was **not**
measured.

**Derived combined estimate** (labelled derived, not a single
measured run): a native saturated sweep of composition-size
clauses ≈ native eval sum (4.72 s, clock-skip shape) + the
harness's non-eval block cost (median ≈ 0.32 s) ≈ **≈ 5.0 s per
saturated block, ≈ 0.039 s per stepped rule**.

## Verdict on the old "≈ 0.14 s per stepped rule (≈ 17.9 s per sweep of 128)"

**Refuted as a sweep figure.** No component measured today
reproduces it:

- The sweep block itself (scripted evaluator, real apply path):
  0.20–0.41 s total, i.e. 0.0015–0.0032 s per stepped rule —
  ~50–90× below the old figure.
- Real native evaluation of our clause: median 0.023–0.037 s per
  step; even summing 128 native evaluations plus all apply
  bookkeeping gives ≈ 5 s per saturated block (~0.04 s/rule),
  ~3.5× below 17.9 s.

What the old number most plausibly was: the VERDICT of
2026-12-07 called it an aggregate "including block apply and
bookkeeping", and the only 2026-12-07 record in that range is
the owed-closers K-05 run's wall-clock interval
(ts 1796629266.560 → 1796629286.909 = 20.35 s), which covers
**130 separate install blocks** (one per owner, each stepping the
native interpreter for consensus/transfer) **plus** the sweep
block. Divided by the step count it yields ~0.14 s, but most of
that interval is install-block cost, not sweep cost. Today's
split shows installs are indeed the expensive part (~0.29 s per
install tx in one combined block) and the sweep is not.

## Verdict — Item 2

Worst case per saturated block, measured: **0.20–0.41 s** for the
apply path with a scripted evaluator (median 0.32 s), of which
evaluation ≈ 0, settlement ≈ 0.001 s, state serialisation
≈ 0.002–0.004 s, and the rest is per-block engine/snapshot/hash
overhead. With the real native interpreter, one clause step
costs median **0.023 s (clock-skip) – 0.037 s (arrival)**, so a
fully native saturated block is derived at **≈ 5 s**. The old
≈ 0.14 s-per-rule / ≈ 17.9 s-per-sweep figure is **not
confirmed**; it conflated 130 install blocks with the sweep.
