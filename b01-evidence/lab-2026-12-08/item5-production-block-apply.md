# Item 5 — One production block apply stepping 128 real composition clauses: MEASURED (Tau B01, lab 2026-12-08)

Lab only, local. Nothing posted, pushed, or emailed.
Closes open item 3 of the B01 design (§8) and replaces the
labelled derivation in §5 with a single measured run class.

## What was missing

Item 2 measured the K-05 saturated sweep with a **scripted**
evaluator (`Chain._multi` returning fixed legs) and measured
the real clause's native evaluation cost **separately**; the
combined saturated-block figure (≈ 5.0 s) was a derivation,
stated as such. No single run had stepped 128 real clauses
through one production block apply.

## The run

Driver `item5_driver.py`; facts `item5-facts.json`. Same
K-05 Chain harness and saturated construction as Item 2
(tree `gap-widen-2026-12-07/b01-k05/tree` @ 5b5e7e4,
`venv314-twonode`), with one change: `Chain._multi` routes
every payout evaluation (stream-3 marker present) to the
**real native Tau interpreter**, seeded exactly as
`item1b_driver.py` seeds it — transfer rule + genesis
consensus rules + one composition clause, here the
**decomposed clause** (the design's current text,
1,809 bytes / 31 comparisons; seed time 1.63 s).

Construction per rep (3 fresh chains): 300 owners install
weekly due rules (max_fires 10) in one block; the book
facts `held = 500`, `held_drawn_total = 250` are then
seeded per owner — the state an organic arrival+draw
history leaves (that provenance is proven on live nodes in
Items 4/4b; it is seeded here to isolate the block-apply
measurement, and the seeding is stated, not hidden). With
those facts the clause's clock branch returns verdict 2
(refund): one leg of the full held balance to recipient 0.
**Every stepped rule fires** — this is not a skip-shaped
sweep. Three empty blocks at the anchor timestamp then run
the block-end sweep through the production
`apply_block`.

## Results — identical shape on all 3 reps

| Block | Rules stepped (native evals) | Block total | Native eval sum | Eval median / p95 | settle_clock calls | Cursor after | SINK cumulative |
|---|---|---|---|---|---|---|---|
| 21 | **128** | 2.97 / 4.11 / 3.17 s | 2.73 / 3.81 / 2.92 s | ≈0.020 s / 0.03–0.06 s | 128 | owners[127] | 64,000 |
| 22 | **128** | 3.10 / 3.19 / 3.06 s | 2.84 / 2.92 / 2.82 s | ≈0.020 s / 0.03–0.05 s | 128 | owners[255] | 128,000 |
| 23 | **44** | 1.32 / 1.11 / 1.02 s | 1.21 / 1.01 / 0.92 s | ≈0.02 s / 0.03–0.05 s | 44 | **None (cleared)** | **150,000** |

- **300 due rules settle 128 / 128 / 44** through the real
  clause — the §2 pattern, now with the interpreter in the
  loop. Zero evaluation errors on any block of any rep.
- During the sweep blocks the only `communicate_with_tau_multi`
  calls are the payout evaluations themselves (base/scripted
  calls: **0**) — the count 128 is the clause evaluations,
  nothing else.
- Every one of the 300 owners ends with **fires = 1,
  held = 0, total_spent = 500, one settlement**; SINK
  receives exactly 300 × 500 = **150,000** per rep.
- The book root after the third block is **identical on
  all 3 reps** (`6c9c6346fbf86170…`, 301 snapshot rows;
  snapshot+root 0.004–0.006 s) — the run is deterministic.
- Install block (300 install transactions, scripted base
  path as in Item 2): 2.10 / 2.83 / 2.58 s.

## What this replaces

§5's derived figure — "a fully native saturated block
≈ 5.0 s ≈ 0.039 s per rule (labelled derived)" — is now
superseded by measurement: a saturated block stepping 128
real decomposed-clause evaluations totals **2.97–4.11 s
(median ≈ 3.1 s), ≈ 0.023–0.032 s per stepped rule**, of
which the native evaluations are 2.7–3.8 s and the book
settlements ≈ 0.0014 s. The measured block is *faster*
than the derivation (the derivation priced every step at
the arrival-evaluation median; the clock-refund evaluation
of the real clause medians ≈ 0.020 s).

## Scope, stated exactly

- The apply path, sweep, budget, cursor, book and evaluator
  are production code and the production interpreter; the
  Chain parent snapshot is the harness's metadata dict, as
  in Items 2 and the K-05 tests. This is an in-process
  apply, not a live-node block — the live-node counterpart
  for settlement correctness is Items 4/4b.
- The clause evaluated is the decomposed composition
  clause, the design's current text — the strongest form of
  the run, not the cheapest.

## Verdict — Item 5

**TERBUKTI.** One production block apply stepping 128 real
composition clauses has now been run — three times, with
the full 300-rule backlog draining 128 / 128 / 44 behind
the consensus cursor, every rule firing exactly once
through the real clause, at a measured ≈ 3.1 s median per
saturated block. Design §8 open item 3 is closed; §5's
derivation is replaced by this measurement.
