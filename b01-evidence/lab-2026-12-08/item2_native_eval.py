#!/usr/bin/env python3
"""Item 2 companion: REAL native-engine evaluation cost per clause step.

Same seeding as item1_driver.py (b01-f2f3-run tree, native tau,
COMPOSITION_CLAUSE_V2 canonical seeded once). Then 128 arrival
evaluations (gross 2000, the trace amount) timed individually, plus
128 clock-skip evaluations (trigger 3, i32<250, i31=0) timed
individually -- the two shapes a saturated clock sweep would step.
Writes item2-native-facts.json. Lab only.
"""
import json
import os
import statistics
import sys
import time

LAB = os.path.dirname(os.path.abspath(__file__))
TREE = "/home/hatch/workspace/audit-tau/b01-f2f3-run/tree"
TEXTS = "/home/hatch/workspace/audit-tau/chatgpt-lessons-lab-2026-12-07/item1-texts.json"
NATIVE = ("/home/hatch/workspace/audit-tau/tau-lang/build-Release/"
          "bindings/python/nanobind")
os.environ.setdefault("TAU_NATIVE_PATH", NATIVE)
sys.path.insert(0, NATIVE)
sys.path.insert(0, TREE)
sys.path.insert(0, os.path.join(TREE, "tests"))
os.chdir(TREE)

import chain_state  # noqa: E402
import tau_manager  # noqa: E402
import tau_native  # noqa: E402
from consensus.payouts import PayoutTerms, payout_values  # noqa: E402

GENESIS_TAU = os.path.join(TREE, "genesis.tau")
TRANSFER_RULE = os.path.join(TREE, "rules", "04_handle_valid_transfer.tau")
OWNER = "aa" * 48
ZERO = "00" * 48
TS = 1796467200

texts = json.load(open(TEXTS))
iface = tau_native.TauInterface(GENESIS_TAU)
tau_manager.tau_direct_interface = iface
tau_manager.tau_test_mode = False
tau_manager.tau_ready.set()
chain_state.save_application_rules_state("")
with open(TRANSFER_RULE) as fh:
    tau_manager.communicate_with_tau(
        rule_text=fh.read(), target_output_stream_index=0,
        apply_rules_update=False, source="seed-transfer-rule")
with open(os.path.join(TREE, "data", "genesis.json")) as fh:
    consensus_rules = json.load(fh)["consensus_rules"]
tau_manager.communicate_with_tau(
    rule_text=chain_state._preprocess_tau_spec_text(consensus_rules),
    target_output_stream_index=0, apply_rules_update=False,
    source="seed-genesis-consensus")
t0 = time.perf_counter()
tau_manager.communicate_with_tau(
    rule_text=texts["canonical_clause"], target_output_stream_index=0,
    apply_rules_update=True, source="stage-b-composition-clause")
seed_s = time.perf_counter() - t0

terms = PayoutTerms(
    owner=OWNER, recipients=[OWNER, "bb" * 48],
    max_per_execution=16_777_215, max_per_period=16_777_215,
    period_kind=2, anchor_ts=1795564800, on_arrival=True)


def timed_eval(trigger, gross, held=0, drawn=0):
    values = payout_values(
        {2: str(16_777_215), 5: str(TS)}, terms,
        executor=ZERO, gross=gross, trigger_kind=trigger,
        period_index=0, settled_in_period=0, firings=0,
        total_paid=0, held_balance=held, held_drawn_total=drawn)
    t0 = time.perf_counter()
    out = tau_manager.communicate_with_tau_multi(
        input_stream_values=values, source="item2-native-bench",
        apply_rules_update=False)
    return time.perf_counter() - t0, out


def pct(data, q):
    s = sorted(data)
    return s[min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))]

def dist(data):
    return {"n": len(data), "min": min(data),
            "median": statistics.median(data), "p95": pct(data, 0.95),
            "p99": pct(data, 0.99), "max": max(data),
            "mean": statistics.mean(data), "sum": sum(data)}


# warm-up (first steps carry interpreter warm-up)
for _ in range(3):
    timed_eval(1, 2000)
arrival = [timed_eval(1, 2000)[0] for _ in range(128)]
clock_skip = [timed_eval(3, 0)[0] for _ in range(128)]

facts = {
    "engine": "native tau (tau-lang build-Release nanobind, CPython 3.14)",
    "python": sys.executable, "tree": TREE,
    "clause_seed_s": seed_s,
    "arrival_eval_gross2000": dist(arrival),
    "clock_skip_eval": dist(clock_skip),
    "note": "Per-evaluation wall time of ONE composition-clause step "
            "on the resident spec (transfer rule + genesis consensus + "
            "composition clause). A production clock step additionally "
            "pays the engine apply/bookkeeping measured in "
            "item2-facts.json (scripted-evaluator harness).",
}
with open(os.path.join(LAB, "item2-native-facts.json"), "w") as fh:
    json.dump(facts, fh, indent=1)
print(json.dumps(facts, indent=1))
