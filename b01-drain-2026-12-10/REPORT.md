# B01 bounded live drain — N=64 × 3 (2026-12-10)

Lab only. Nothing posted, nothing pushed. R7a decomposition
follow-up: same workload as R7a attempt 7 (identical verdict-0
`SKIP_CLAUSE` offered/accepted/installed per owner, due weekly
rule, anchor 2026-01-01, recipients [CAROL], install at faketime
2026-11-20 period −1, drain at 2026-12-16 period 3), scaled to
N=64 and staged in batches of 16 with per-send admission latency
and contemporaneous load recorded at every checkpoint. Original
R7a evidence untouched. Ports 20611/20621 RPC, 4741/4742 P2P
(verified free before and after). Detached launches
(`setsid nohup ./run-one.sh`), sequential runs, fresh genesis +
trees per run. Interpreter
`/home/hatch/workspace/audit-tau/venv314-twonode/bin/python`.

**Clause distinctness caveat, load-bearing:** all 64 rules carry
the identical clause text (distinct resident texts = 1). This
prices the R7a workload and the admission-replay axis; it does
not price distinct-clause construction, which the population
curve caps at 2 distinct texts. The two bounds are separate.

## Verdict: N=64 × 3 gate MET

Three independent runs, each: offers 64/64 confirmed, accepts
64/64, installs 64/64, settlement 64/64 in the first drain
block, 0 new in the second, 0 repeats/duplicates, 0 unresolved,
proposer/follower parity all-equal (blocks/accounts/rules/
events/grants/genesis), heads and state hashes equal — and the
settled state hash is identical across all three runs
(`f228bacc7d10…` after settle-1, `260a71808196…` after
settle-2): deterministic end-to-end.

| Run | Wall (s) | Offers (s) | Accepts (s) | Installs (s) | Settle block createblock (s) | 2nd block (s) |
|---|---|---|---|---|---|---|
| run1 | 1,028.9 | 93.1 | 402.9 | 458.3 | 4.97 | 0.36 |
| run2 | 903.7 | 89.9 | 346.5 | 394.5 | 4.60 | 0.45 |
| run3 | 922.7 | 87.0 | 346.6 | 404.3 | 7.33 | 0.46 |

Acceptance per run (N_accepted = N_installed = N_settled = 64,
0 unresolved/duplicates, roots match): **met 3/3**.

## Admission curve (per-send `sendtx` latency, seconds)

Pooled over 3 runs; checkpoint = cumulative population after
the batch. Median-of-medians / worst single send / load1 range
at checkpoints.

| Phase | @16 | @32 | @48 | @64 |
|---|---|---|---|---|
| offers | 0.56 / 2.05 | 0.89 / 2.90 | 1.16 / 2.78 | 1.46 / 4.10 |
| accepts | 3.05 / 5.85 | 4.47 / 9.67 | 6.57 / 19.70 | 7.53 / 18.43 |
| installs | 6.90 / 26.29 | 7.62 / 13.07 | 7.51 / 13.63 | 8.39 / 16.09 |

Load1 at checkpoints ranged 0.71–10.98 (accepts@48 run1 spike);
typical 2–6, vs ≈9 sustained in R7a attempt 7. Per-phase
latency medians: offers 0.89–0.98 s, accepts 3.94–4.39 s,
installs 7.76–8.37 s. Worst single admission send anywhere:
26.29 s (installs, run1) — inside the 60 s admission budget,
with ~2.3× margin at N=64 under this contention.

Reading: admission cost grows with phase/population exactly as
R7a's replay mechanism predicts (accepts ≈4× offers, installs
≈2× accepts at the same population, because each phase's
replay carries the previous phases' entries), but at N=64 it
binds nowhere. Nothing here extrapolates to 300: R7a's
measured wall (accept abort at 200/300, `ADMISSION_TIMEOUT`,
load ≈9) stands as the upper data point, and the binding
population between 64 and 200 under comparable load is
unmeasured. No 300-capacity claim is made.

## Settlement

One live point, N=64 resident due rules: the first drain block
settles all 64 (meter 128 not reached) with createblock wall
4.60–7.33 s across runs (load1 4.23–5.32); the second drain
block settles 0 new (all due points consumed) in 0.36–0.46 s.
Follower parity exact after both blocks, all runs. A
settlement-vs-population curve beyond this point was not run
live (the in-process eval curve in the population report is
the companion data); no settlement claim above 64.

## Harness incident (recorded, not a result)

First launch aborted at offers 6/64: `TX_REJECTED "rule_offer
recipient must differ from the offerer"` — my offerer mapping
made owner r006 its own offerer. Harness bug, fixed (8
offerers × 8 pending, offerer = first owner of previous group,
mapping sanity-checked: 0 self-offers), records preserved in
`run1-harnessbug-selfoffer/`, run1 relaunched from clean
setup. No test logic or expectation changed.

## Limits

- Contention: shared VM throughout; load recorded per
  checkpoint (facts.jsonl), idle-machine timing unmeasured.
  R7a's abort was at load ≈9; these runs mostly 2–6 with
  spikes to 10.98 — the N=64 margin is a contended-machine
  margin, stated as such.
- Identical clause text (distinct=1): see caveat above.
  Distinct-clause populations remain bounded by the
  population curve, not by this run.
- One host, two nodes; cross-host unmeasured. Skip-clause
  settlement (verdict 0, settles 1 unit record per rule) —
  payout-leg settlement at population is not measured here.
- Binding point between 64 and 200 unmeasured; 300 not
  attempted and not claimed.

## Files

- `drain_driver.py`, `drain_setup.py`, `run-one.sh` — rig
  (adapted from `r7a_driver.py`; per-send latency, checkpoint
  load, hard abort on first send error, no silent retry).
- `facts.json` — aggregate per-run/checkpoint/settlement facts.
- `run{1,2,3}/facts.jsonl` — full per-checkpoint records
  (latencies, load, mem, parity, heads, state hashes);
  `run{1,2,3}-driver.log`, node logs in each run dir.
- `run1-harnessbug-selfoffer/` — preserved harness-bug abort.
