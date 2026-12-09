#!/usr/bin/env python3
"""Item 2 (2026-12-08 lab): worst-case per-block benchmark, K-05 sweep.

Tree: gap-widen-2026-12-07/b01-k05/tree (commit 5b5e7e4), harness
tests/test_k05_sweep_budget.py + tests/test_payout_triggers.py Chain.

WHAT THE HARNESS IS (stated, not hidden): the Chain patches
tau_manager.communicate_with_tau_multi with a SCRIPTED evaluator
(Chain._multi returns fixed legs instantly). So in this harness:
  - "eval" time = scripted-evaluator call cost (a stand-in, NOT the
    native Tau interpreter);
  - everything else (engine apply loop, clock sweep, book settle,
    snapshot/state-hash) is the real production Python code.
The real native evaluation cost of our composition clause is measured
separately in item2_native_eval.py and reported alongside.

Instrumentation (all time.perf_counter, in-process):
  - install_block_s: block that installs 130 due rules
  - sweep_block_s:   block at JAN1 that steps exactly 128 of them
  - eval_calls / eval_s_total / per-call list during the sweep block
  - settle_calls / settle_s_total (PayoutBook.settle_clock +
    settle_clock_skip wrapped) during the sweep block
  - state_write_proxy_s: PayoutBook.snapshot_rows() + root() after
    the sweep block (the apply path itself writes no sqlite DB;
    snapshot serialisation is the state-write cost visible here)
  - residual_s = sweep_block_s - eval - settle (engine loop, block
    build, snapshot creation, state hash, bookkeeping)

Repeats: N fresh saturated chains. Lab only; writes item2-facts.json.
"""
import json
import os
import statistics
import sys
import time

LAB = os.path.dirname(os.path.abspath(__file__))
TREE = "/home/hatch/workspace/audit-tau/gap-widen-2026-12-07/b01-k05/tree"
sys.path.insert(0, TREE)
sys.path.insert(0, os.path.join(TREE, "tests"))
os.chdir(TREE)

from consensus.payouts import PayoutBook  # noqa: E402
import test_k05_sweep_budget as K05  # noqa: E402
from test_payout_triggers import JAN1  # noqa: E402

N_REPEATS = 5
timers = {"eval_calls": 0, "eval_s": 0.0, "eval_each": [],
          "settle_calls": 0, "settle_s": 0.0}

_orig_multi = None


def timed_multi(self, **kwargs):
    t0 = time.perf_counter()
    out = _orig_multi(self, **kwargs)
    dt = time.perf_counter() - t0
    timers["eval_calls"] += 1
    timers["eval_s"] += dt
    timers["eval_each"].append(dt)
    return out


_orig_settle_clock = PayoutBook.settle_clock
_orig_settle_skip = PayoutBook.settle_clock_skip


def timed_settle_clock(self, *a, **kw):
    t0 = time.perf_counter()
    r = _orig_settle_clock(self, *a, **kw)
    timers["settle_calls"] += 1
    timers["settle_s"] += time.perf_counter() - t0
    return r


def timed_settle_skip(self, *a, **kw):
    t0 = time.perf_counter()
    r = _orig_settle_skip(self, *a, **kw)
    timers["settle_calls"] += 1
    timers["settle_s"] += time.perf_counter() - t0
    return r


def pct(data, q):
    if not data:
        return None
    s = sorted(data)
    i = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return s[i]


def dist(data):
    if not data:
        return None
    return {"n": len(data), "min": min(data),
            "median": statistics.median(data),
            "p95": pct(data, 0.95), "p99": pct(data, 0.99),
            "max": max(data), "mean": statistics.mean(data)}


runs = []
for rep in range(N_REPEATS):
    # build saturated chain (130 owners) with install timed separately:
    # _saturated does install internally; time it whole, then reset
    # timers and time the sweep block alone.
    t0 = time.perf_counter()
    ch, owners = K05._saturated(K05.B + 2)
    build_s = time.perf_counter() - t0

    from test_payout_triggers import Chain
    _orig_multi = Chain._multi
    Chain._multi = timed_multi
    PayoutBook.settle_clock = timed_settle_clock
    PayoutBook.settle_clock_skip = timed_settle_skip
    timers.update({"eval_calls": 0, "eval_s": 0.0, "eval_each": [],
                   "settle_calls": 0, "settle_s": 0.0})
    t0 = time.perf_counter()
    ch.block([], height=21, ts=JAN1)
    sweep_s = time.perf_counter() - t0
    Chain._multi = _orig_multi
    PayoutBook.settle_clock = _orig_settle_clock
    PayoutBook.settle_clock_skip = _orig_settle_skip

    fires = K05._total_fires(ch, owners)
    t0 = time.perf_counter()
    rows = ch.book.snapshot_rows()
    root = ch.book.root()
    state_write_s = time.perf_counter() - t0

    run = {
        "rep": rep, "build_install_block_s": build_s,
        "sweep_block_total_s": sweep_s,
        "rules_stepped_fires": fires,
        "eval_calls_in_sweep_block": timers["eval_calls"],
        "eval_scripted_s": timers["eval_s"],
        "eval_each_dist": dist(timers["eval_each"]),
        "settle_calls": timers["settle_calls"],
        "settle_book_s": timers["settle_s"],
        "state_write_proxy_snapshot_rows_plus_root_s": state_write_s,
        "snapshot_rows": len(rows), "root_prefix": root[:16],
        "residual_engine_loop_snapshot_hash_bookkeeping_s":
            sweep_s - timers["eval_s"] - timers["settle_s"],
        "per_stepped_rule_total_s": sweep_s / fires if fires else None,
    }
    runs.append(run)
    print(json.dumps(run), flush=True)

facts = {
    "tree": TREE,
    "python": sys.executable,
    "harness": "test_k05_sweep_budget._saturated(130) + Chain.block, "
               "scripted evaluator (Chain._multi) -- see docstring",
    "repeats": N_REPEATS,
    "runs": runs,
    "sweep_block_total_dist": dist([r["sweep_block_total_s"] for r in runs]),
    "per_stepped_rule_dist": dist(
        [r["per_stepped_rule_total_s"] for r in runs]),
}
with open(os.path.join(LAB, "item2-facts.json"), "w") as fh:
    json.dump(facts, fh, indent=1)
print("WROTE item2-facts.json")
