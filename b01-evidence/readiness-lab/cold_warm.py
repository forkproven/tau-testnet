#!/usr/bin/env python3
"""Readiness C1 (2026-12-09): cold vs warm evaluation cost of ONE
composition-clause step on the native Tau interpreter, in-process
direct interface -- the same harness family as lab item2
(item2_native_eval.py), except that here the FIRST evaluations after
the clause seed are timed individually instead of discarded as
warm-up, and the seed (spec build) itself is timed.

One process invocation = one rep. The driver runs this script
3 times in fresh processes and aggregates.

Shapes (input maps built by consensus.payouts.payout_values, the
production map):
  arrival:    trigger 1, gross 2000 (the item2 shape)
  clock_skip: trigger 3, held 0, drawn 0 (clause returns verdict 0)
Lab only. Prints one JSON object on stdout.
"""
import json
import os
import statistics
import sys
import time

TREE = "/home/hatch/workspace/audit-tau/b01-f2f3-run/tree"
TEXTS = ("/home/hatch/workspace/audit-tau/lab-2026-12-08/"
         "item1b-texts.json")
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

t_start = time.perf_counter()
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
t_setup = time.perf_counter() - t_start

texts = json.load(open(TEXTS))
t0 = time.perf_counter()
tau_manager.communicate_with_tau(
    rule_text=texts["new_decomposed_clause"],
    target_output_stream_index=0,
    apply_rules_update=True, source="seed-decomposed-clause")
t_clause_seed = time.perf_counter() - t0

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
    tau_manager.communicate_with_tau_multi(
        input_stream_values=values, source="readiness-cold-warm",
        apply_rules_update=False)
    return time.perf_counter() - t0


def pct(data, q):
    s = sorted(data)
    return s[min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))]


def dist(data):
    return {"n": len(data), "min": min(data),
            "median": statistics.median(data), "p95": pct(data, 0.95),
            "max": max(data), "mean": statistics.mean(data)}


first3 = [timed_eval(1, 2000) for _ in range(3)]
warm_arrival = [timed_eval(1, 2000) for _ in range(128)]
first3_skip = [timed_eval(3, 0) for _ in range(3)]
warm_skip = [timed_eval(3, 0) for _ in range(128)]

print(json.dumps({
    "setup_s": t_setup,
    "clause_seed_s": t_clause_seed,
    "arrival_first3_s": first3,
    "arrival_warm": dist(warm_arrival),
    "clock_skip_first3_s": first3_skip,
    "clock_skip_warm": dist(warm_skip),
    "python": sys.executable,
}, indent=1))
