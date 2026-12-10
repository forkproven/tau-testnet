# B01 resident-clause population / build-cost curve (2026-12-10)

Lab only. Nothing posted, nothing pushed. Companion to R5b
(`../b01-revision-runs-2026-12-10/r5b/`): same tree
(`b01-scenarios-2026-12-09/tree-src`), same distinct-clause
construction (`clause_k`: refund threshold 250−k, first-leg
percentage 70−(k%20); 1,809 bytes / 31 comparisons / depth 9),
same replay path (fresh interface → transfer + consensus seeds →
one `apply_rule` seed per clause, the createblock worker-spawn
trace path). Distinctness drives the cost; R5b's identical-clause
control was flat.

## Verdict

**Proposed v1 aggregate resident cap: 2 distinct resident
clauses**, by the predeclared rule (largest N whose cold-build
p90 ≤ 30 s, half the 60 s admission budget; peak RSS < 70% of
memory). N=4 is the boundary case: median 14.89 s, CPU p90
18.37 s, but wall p90 30.30 s — it fails the rule by 0.30 s on
its worst trial and has no margin. N=8 fails by >5× on every
trial. The honest reading is that per-fresh-worker rebuild of
distinct clauses of this shape does not scale past single
digits; any cap above 4 is preference, not measurement.

## Protocol

- Cold trial = fresh OS process: baseline seeds (transfer +
  consensus, 0.11–1.02 s) + N clause seeds + refund evaluations
  (3 warmup, then min(N,16) timed). Construction = baseline +
  clause build.
- Warm trial = same, then a second fresh `TauInterface` in the
  same process reseeds everything (warm construction) + evals.
  Warm evaluation with no rebuild is the post-build eval median
  in every trial.
- 35 trials, sequential (no self-parallelism). Round 1 ascending
  N; remaining reps shuffled, seed 20261210. Load average,
  MemAvailable, CPU time, wall time, peak RSS (`ru_maxrss`)
  recorded per trial in `trials/*.json`; summary rows in
  `facts.json`; driver log `trials.jsonl` + `driver.log`.
- Machine: shared/contended throughout (4 CPUs visible, cell
  share 1.5; 7,997 MB total, ~1.06 GB available at start).
  Load at trial starts ranged 1.70–13.05 (1-min). No trial was
  discarded, including contention outliers. One VM restart
  (~10:43 UTC) killed the driver mid-trial; completed trials
  were kept, the interrupted trial re-run.
- Reps actually run: cold 1/2/4 ×5, 8 ×4, 12 ×2, 16 ×1, 24 ×1
  (timeout); warm 1/2/4 ×3, 8 ×2, 12 ×1, 16 ×0. Fewer than
  5× at large N because one cold N=16 trial is ~10 min and a
  warm N=16 trial would be two constructions (~20 min) on a
  machine shared with parallel lab work. Honest n, stated.
- 32/48/64/96/128 not run. Lower bound argument: clause sets
  are prefixes of one construction, seeds are sequential
  additions, so construction(N≥24) ≥ construction(24) >
  480 s (the recorded timeout, 13/24 seeds landed). R5b's
  128-clause build likewise stopped at 9/128.

## Curve — cold construction (wall seconds)

| N | trials | median | p90* | min | max | CPU median | CPU p90 | peak RSS median (MB) | eval median (s) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 5 | 1.31 | 3.10 | 1.22 | 3.10 | 1.31 | 1.63 | 141 | 0.02 |
| 2 | 5 | 3.59 | 13.09 | 3.31 | 13.09 | 3.62 | 4.67 | 218 | 0.03 |
| 4 | 5 | 14.89 | 30.30 | 14.17 | 30.30 | 14.89 | 18.37 | 517 | 0.09 |
| 8 | 4 | 74.23 | 160.29 | 66.48 | 160.29 | 70.71 | 85.65 | 1,119 | 0.26 |
| 12 | 2 | 296.22 | 390.65 | 201.79 | 390.65 | 214.38 | 227.23 | 1,124 | 0.54 |
| 16 | 1 | 597.85 | 597.85 | 597.85 | 597.85 | 533.58 | 533.58 | 1,162 | 1.27 |
| 24 | 1 | timeout 480 (13/24 seeds, 368.5 s of landed seeds) | | | | | | | |

*p90 at these n is descriptive (nearest-rank; at n=5 it is the
max). Prior R5b points on the same rig, not pooled: N=16 replay
812.84 s, build 947.9 s — same order, worse contention.

## Curve — warm construction (same process, fresh interface)

| N | trials | median | p90* | min | max | CPU median | peak RSS median (MB) | eval median (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | 3 | 1.27 | 1.97 | 1.24 | 1.97 | 1.37 | 188 | 0.02 |
| 2 | 3 | 3.88 | 6.09 | 3.79 | 6.09 | 4.09 | 330 | 0.05 |
| 4 | 3 | 17.45 | 30.13 | 17.29 | 30.13 | 17.52 | 859 | 0.08 |
| 8 | 2 | 127.00 | 150.11 | 103.90 | 150.11 | 114.25 | 1,119 | 0.25 |
| 12 | 1 | 239.99 | 239.99 | 239.99 | 239.99 | 237.38 | 1,131 | 0.50 |

Warm construction is not cheaper than cold in any useful sense
(medians within noise, sometimes worse): the cost is solver
work per distinct clause, not process/OS-cache startup. There
is no warm-worker rescue.

## Marginal admission cost (last-seed time, cold trials)

Seeding clause k+1 into a resident population of k is the
accept/admission-side replay cost at that population:

| population before seed | last-seed seconds across trials |
|---|---|
| 0 | 1.11–2.53 |
| 1 | 2.10–6.51 |
| 3 | 5.49–15.34 |
| 7 | 14.19–40.25 |
| 11 | 31.46–35.74 |
| 15 | 87.32 (seed k=13 alone: 220.8 s) |

A single accept at population ≥11 can itself consume half or
more of the 60 s admission budget under contention; at 15 it
exceeded it. This corroborates the R7a admission bound from
the in-process side.

## Memory

Peak RSS medians: 141 (N=1) → 218 (2) → 517 (4) → 1,119 (8) →
1,124 (12) → 1,162 MB (16). Growth accelerates 1→8
(~77, ~150, ~151 MB per added clause across the doublings)
then plateaus near ~1.13 GB — consistent with a solver-cache
ceiling, not linear per-clause state. Against 70% of total
RAM (5,598 MB) memory never binds; against 70% of the
~1.06 GB actually available on this contended box (~742 MB)
it binds from N=8. Time binds first at every N.

## Evaluation cost (warm, no rebuild)

Refund-eval median grows with population: 0.02 s (N=1) →
0.03 (2) → 0.09 (4) → 0.26 (8) → 0.54 (12) → 1.27 s (16).
At N=16 a 128-step metered sweep at that per-step cost is
~163 s of evaluation alone, before any rebuild. The meter
cap and the population cap are separate bounds; both are
needed.

## Cap derivation

Predeclared rule: largest N with cold-build wall p90 ≤ 30 s
and peak RSS < 70% of memory budget.

- N=2: p90 13.09 s ✓, RSS 220 MB ✓.
- N=4: p90 30.30 s ✗ (fails by 0.30 s; 4 of 5 trials
  14.17–15.70 s, worst trial under load 2.60→2.05; CPU p90
  18.37 s would pass a CPU-time rule).
- N=8: min 66.48 s ✗ on every trial, CPU min 68.29 s ✗ too.

**Proposal: v1 aggregate cap = 2 distinct resident clauses**
under the rule as declared. If the maintainer prefers a
CPU-time or median-based rule, the same data supports 4 —
stated here so the choice is explicit, not smuggled. Above 4
nothing in this data defends a cap.

Per-owner vs aggregate: the cost driver is the aggregate
distinct population in the one resident spec, regardless of
owner. A per-owner cap without an aggregate cap does not
bound rebuild cost (20 owners × 2 = population 40, deep in
timeout territory). Any per-owner allowance must sit under
the aggregate cap. Conversely, identical texts are cheap
(R5b control flat): a population of copies of one stock
template is not measured here and must not be read off this
curve — distinctness is the priced quantity, so the cap
should be stated on distinct resident clause texts.

## Limits

- Contention: every number is wall time on a shared box under
  documented load (starts 1.70–13.05). Idle-machine times are
  unmeasured; CPU-time columns are the contention-robust
  companion and tell the same story at N≥8. Cap 2 is a
  contended-machine number; on an idle validator N=4 would
  likely pass the 30 s rule — unmeasured, not claimed.
- Clause-shape dependence: one shape only (1,809 B, 31
  comparisons, depth 9, bv[24] legs). Wider/deeper admissible
  texts (R5a conjunction) will cost more per clause; the cap
  is shape-relative and needs the per-clause shape limit
  beside it.
- In-process rig: excludes subprocess spawn/IPC of the live
  node worker path, so live construction is this plus spawn
  overhead (Measurements-2: 1–3 fresh sessions per
  admission/block step).
- Small n at large N (12 ×2, 16 ×1, 24 timeout ×1); p90
  descriptive only. Seed k=13 is a recurring outlier
  (220.8 s here, 484.6 s in R5b build) — population cost is
  not smooth in k.
- Warm N=16 not run (two constructions ≈ 20 min under
  contention); warm≈cold at every measured N, so no
  contrary expectation, stated as unmeasured.

## Files

- `pop_worker.py`, `pop_driver.py`, `analyze.py` — rig.
- `trials/*.json` — per-trial facts (per-seed times, load,
  memory, CPU/wall, RSS, eval times).
- `facts.json` — flattened per-phase rows. `trials.jsonl`,
  `driver.log` — driver record incl. VM-restart note.
