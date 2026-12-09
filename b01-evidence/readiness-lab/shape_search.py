#!/usr/bin/env python3
"""Readiness C2 (2026-12-09): search over admissible clause shapes
for the slowest per-step evaluation cost at the clock trigger.

Family: the composition clause's own branch skeleton (arrival /
submitted / skip / clock-refund) with m extra guard comparisons in
the clock branch, m = 0..8, plus the design's real decomposed
composition clause as the anchor variant. Every variant is passed
through the tree's own clause screen (rule_offers
.clause_comparison_count / screen_clause_structure, byte length);
only screen-passing variants are seeded and timed.

Shapes timed per variant (production input map, payout_values):
  refund: trigger 3, held 500, drawn 250 -> verdict 2 expected
  skip:   trigger 3, held 0,   drawn 0   -> verdict 0 expected
64 evals per shape after 3 warm-ups. Facts JSON written to --out.
Lab only.
"""
import argparse
import json
import os
import statistics
import sys
import time

TREE = "/home/hatch/workspace/audit-tau/b01-f2f3-run/tree"
K05 = "/home/hatch/workspace/audit-tau/gap-widen-2026-12-07/b01-k05/tree"
NATIVE = ("/home/hatch/workspace/audit-tau/tau-lang/build-Release/"
          "bindings/python/nanobind")
os.environ.setdefault("TAU_NATIVE_PATH", NATIVE)
sys.path.insert(0, NATIVE)
sys.path.insert(0, TREE)
sys.path.insert(0, os.path.join(TREE, "tests"))
os.chdir(TREE)

ap = argparse.ArgumentParser()
ap.add_argument("--variant", required=True,
                help="m value 0..8, or 'real'")
ap.add_argument("--out", required=True)
args = ap.parse_args()

import chain_state  # noqa: E402
import tau_manager  # noqa: E402
import tau_native  # noqa: E402
sys.path.insert(0, K05)
from consensus.payouts import PayoutTerms, payout_values, fire_verdict  # noqa: E402
from consensus.rule_offers import (  # noqa: E402
    clause_comparison_count, screen_clause_structure,
    MAX_OFFER_RULE_BYTES)

GUARDS = [
    ("i32[t]:bv[64] >= { #x00000000000000fa }:bv[64]",
     "i32[t]:bv[64] < { #x00000000000000fa }:bv[64]"),
    ("i31[t]:bv[24] >= { #x000001 }:bv[24]",
     "i31[t]:bv[24] = { #x000000 }:bv[24]"),
    ("i26[t]:bv[24] <= { #x000096 }:bv[24]",
     "i26[t]:bv[24] > { #x000096 }:bv[24]"),
    ("i28[t]:bv[24] < { #x000064 }:bv[24]",
     "i28[t]:bv[24] >= { #x000064 }:bv[24]"),
    ("i29[t]:bv[64] >= { #x0000000000000000 }:bv[64]",
     "i29[t]:bv[64] < { #x0000000000000000 }:bv[64]"),
    ("i27[t]:bv[64] < { #x00000000ffffffff }:bv[64]",
     "i27[t]:bv[64] >= { #x00000000ffffffff }:bv[64]"),
    ("i5[t]:bv[64] >= { #x0000000000000000 }:bv[64]",
     "i5[t]:bv[64] < { #x0000000000000000 }:bv[64]"),
    ("i1[t]:bv[24] = { #x000000 }:bv[24]",
     "i1[t]:bv[24] != { #x000000 }:bv[24]"),
]
T0 = "{ #x000000006b10b100 }:bv[64]"


def build(m):
    g = [GUARDS[i][0] for i in range(m)]
    ng = [GUARDS[i][1] for i in range(m)]
    guard = " && ".join(["i30[t]:bv[16] = { #x0003 }:bv[16]"] + g)
    if m:
        notguard = ("(i30[t]:bv[16] = { #x0003 }:bv[16] && ("
                    + " || ".join(ng) + "))")
    else:
        notguard = "(i30[t]:bv[16] = { #x0003 }:bv[16] && i31[t]:bv[24] = { #xffffff }:bv[24])"
    return (
        "always ( "
        "(i30[t]:bv[16] = { #x0001 }:bv[16] -> ("
        "o20[t]:bv[24] = { #x000003 }:bv[24]"
        " && o21[t]:bv[24] = ((i1[t]:bv[24] * { #x000046 }:bv[24]) / { #x000064 }:bv[24])"
        " && o22[t]:bv[24] = { #x000000 }:bv[24]"
        " && o23[t]:bv[24] = ((i1[t]:bv[24] * { #x000014 }:bv[24]) / { #x000064 }:bv[24])"
        " && o24[t]:bv[24] = { #x0000ff }:bv[24]"
        " && o25[t]:bv[24] = ((i1[t]:bv[24] * { #x00000a }:bv[24]) / { #x000064 }:bv[24])"
        " && o26[t]:bv[24] = { #x000001 }:bv[24]"
        " && o37[t]:bv[24] = { #x000001 }:bv[24]))"
        " && ((i30[t]:bv[16] = { #x0002 }:bv[16]"
        " && i5[t]:bv[64] >= " + T0 +
        " && i26[t]:bv[24] + i1[t]:bv[24] <= { #x000096 }:bv[24]) -> ("
        "o20[t]:bv[24] = { #x000001 }:bv[24]"
        " && o21[t]:bv[24] = i1[t]:bv[24]"
        " && o22[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000001 }:bv[24]))"
        " && (((i30[t]:bv[16] = { #x0002 }:bv[16] && (i5[t]:bv[64] < " + T0 +
        " || i26[t]:bv[24] + i1[t]:bv[24] > { #x000096 }:bv[24]))"
        " || " + notguard + ") -> ("
        "o20[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000000 }:bv[24]))"
        " && ((" + guard + ") -> ("
        "o20[t]:bv[24] = { #x000001 }:bv[24]"
        " && o21[t]:bv[24] = i31[t]:bv[24]"
        " && o22[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000002 }:bv[24]))"
        " )."
    )


if args.variant == "real":
    clause = json.load(open(
        "/home/hatch/workspace/audit-tau/lab-2026-12-08/"
        "item1b-texts.json"))["new_decomposed_clause"]
    label = "real-decomposed"
else:
    clause = build(int(args.variant))
    label = f"synthetic-m{args.variant}"

facts = {
    "variant": label,
    "comparisons": clause_comparison_count(clause),
    "bytes": len(clause.encode("utf-8")),
    "screen": screen_clause_structure(clause),
    "bytes_ok": len(clause.encode("utf-8")) <= MAX_OFFER_RULE_BYTES,
}
if facts["screen"] is not None or not facts["bytes_ok"]:
    facts["seeded"] = False
    json.dump(facts, open(args.out, "w"), indent=1)
    print("SCREEN FAIL", label, facts)
    sys.exit(0)

GENESIS_TAU = os.path.join(TREE, "genesis.tau")
TRANSFER_RULE = os.path.join(TREE, "rules", "04_handle_valid_transfer.tau")
OWNER = "aa" * 48
ZERO = "00" * 48
TS = 1796467200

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
    rule_text=clause, target_output_stream_index=0,
    apply_rules_update=True, source="seed-variant-clause")
facts["clause_seed_s"] = time.perf_counter() - t0
facts["seeded"] = True

terms = PayoutTerms(
    owner=OWNER, recipients=[OWNER, "bb" * 48],
    max_per_execution=16_777_215, max_per_period=16_777_215,
    period_kind=2, anchor_ts=1795564800, on_arrival=True)


def timed_eval(held, drawn):
    values = payout_values(
        {2: str(16_777_215), 5: str(TS)}, terms,
        executor=ZERO, gross=0, trigger_kind=3,
        period_index=0, settled_in_period=0, firings=0,
        total_paid=0, held_balance=held, held_drawn_total=drawn)
    t0 = time.perf_counter()
    out = tau_manager.communicate_with_tau_multi(
        input_stream_values=values, source="readiness-shape",
        apply_rules_update=False)
    return time.perf_counter() - t0, out


def pct(data, q):
    s = sorted(data)
    return s[min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))]


def dist(data):
    return {"n": len(data), "min": min(data),
            "median": statistics.median(data), "p95": pct(data, 0.95),
            "max": max(data), "mean": statistics.mean(data),
            "sum128_s": sum(data) * 2}


_, out = timed_eval(500, 250)
facts["refund_verdict"] = fire_verdict(out)
_, out = timed_eval(0, 0)
facts["skip_verdict"] = fire_verdict(out)
for _ in range(3):
    timed_eval(500, 250)
refund = [timed_eval(500, 250)[0] for _ in range(64)]
skip = [timed_eval(0, 0)[0] for _ in range(64)]
facts["refund_eval"] = dist(refund)
facts["skip_eval"] = dist(skip)
json.dump(facts, open(args.out, "w"), indent=1)
print("DONE", label, facts["comparisons"], facts["refund_verdict"],
      facts["skip_verdict"], round(facts["refund_eval"]["median"], 4))
