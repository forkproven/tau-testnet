#!/usr/bin/env python3
"""Item 1 (2026-12-08 lab): boundary regression of COMPOSITION_CLAUSE_V2's
arrival split on the REAL native Tau engine.

Path: exactly the item1_measure.py / native-suite idiom -- seed a
TauInterface (genesis.tau) behind tau_manager in the b01-f2f3-run tree,
seed the transfer rule + genesis consensus rules, seed the canonical
composition clause, then step it with communicate_with_tau_multi using
the production payout_values input map (trigger kind 1 = arrival,
i1 = gross). Outputs o20..o26/o37 are the interpreter's own.

Legs (arrival case): o20=leg count(3), o21=amount leg1 (70%, recip
idx o22=0, owner free), o23=amount leg2 (20%, recip idx o24=255 held),
o25=amount leg3 (10%, recip idx o26=1, collaborator), o37=verdict(1).

Lab only. Writes item1-facts.json next to this file.
"""
import json
import os
import sys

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

import chain_state  # noqa: E402  (node import order first)
import tau_manager  # noqa: E402
import tau_native  # noqa: E402
from consensus.payouts import PayoutTerms, payout_values  # noqa: E402

GENESIS_TAU = os.path.join(TREE, "genesis.tau")
TRANSFER_RULE = os.path.join(TREE, "rules", "04_handle_valid_transfer.tau")
OWNER = "aa" * 48  # dummy owner pubkey for the i12 feed only
ZERO = "00" * 48
TS = 1796467200  # 2026-12-01 12:00 UTC-ish; arrival case reads no time gate

texts = json.load(open(TEXTS))
CLAUSE = texts["canonical_clause"]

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
tau_manager.communicate_with_tau(
    rule_text=CLAUSE, target_output_stream_index=0,
    apply_rules_update=True, source="stage-b-composition-clause")

terms = PayoutTerms(
    owner=OWNER, recipients=[OWNER, "bb" * 48],
    max_per_execution=16_777_215, max_per_period=16_777_215,
    period_kind=2, anchor_ts=1795564800, on_arrival=True)


def parse(v):
    if v is None:
        return None
    s = str(v).strip()
    try:
        return int(s)
    except ValueError:
        return s


def step(amount):
    values = payout_values(
        {2: str(16_777_215), 5: str(TS)}, terms,
        executor=ZERO, gross=amount, trigger_kind=1,
        period_index=0, settled_in_period=0, firings=0,
        total_paid=0, held_balance=0, held_drawn_total=0)
    out = tau_manager.communicate_with_tau_multi(
        input_stream_values=values, source="item1-boundary",
        apply_rules_update=False)
    o = {k: parse(v) for k, v in out.items()}
    legs = [o.get(21), o.get(23), o.get(25)]
    total = sum(x for x in legs if isinstance(x, int))
    expected = [amount * 70 // 100, amount * 20 // 100, amount * 10 // 100]
    return {
        "amount": amount,
        "o20_count": o.get(20), "o37_verdict": o.get(37),
        "leg70_owner_free_o21": legs[0], "leg20_held_o23": legs[1],
        "leg10_collab_o25": legs[2],
        "idx_o22": o.get(22), "idx_o24": o.get(24), "idx_o26": o.get(26),
        "sum_legs": total,
        "residual_amount_minus_sum_legs": amount - total,
        "expected_floor_legs": expected,
        "expected_residual": amount - sum(expected),
        "matches_floor_math": legs == expected,
        "any_leg_zero": any(x == 0 for x in legs if isinstance(x, int)),
        "raw_outputs": {str(k): str(v) for k, v in sorted(out.items())},
    }


AMOUNTS = [
    0, 1, 99, 100, 101, 2000,
    8388, 8389, 8390,            # marox bps-analog boundary region (ours: /100)
    10000, 100000,
    239674, 239675, 239676,      # leg70 wrap: amount*70 >= 2^24 at 239675
    300000,                      # leg70 wrapped but positive
    838860, 838861, 838862,      # leg20 wrap: amount*20 >= 2^24 at 838861
    1677721, 1677722,            # leg10 wrap: amount*10 >= 2^24 at 1677722
    16777215,                    # bv[24] maximum input
]

rows = []
for amt in AMOUNTS:
    row = step(amt)
    rows.append(row)
    print(amt, row["leg70_owner_free_o21"], row["leg20_held_o23"],
          row["leg10_collab_o25"], "sum", row["sum_legs"],
          "resid", row["residual_amount_minus_sum_legs"],
          "floor_ok", row["matches_floor_math"], flush=True)

facts = {
    "engine": "native tau (tau-lang build-Release nanobind, CPython 3.14)",
    "python": sys.executable,
    "tree": TREE,
    "clause": "COMPOSITION_CLAUSE_V2 canonical, seeded via "
              "tau_manager.communicate_with_tau (apply_rules_update=True)",
    "evaluation": "tau_manager.communicate_with_tau_multi with "
                  "consensus.payouts.payout_values, trigger_kind=1",
    "form": "single-product: ((i1 * share) / 100) in bv[24], "
            "shares 70/20/10 (0x46/0x14/0x0a), divisor 100 (0x64)",
    "wrap_modulus": 2 ** 24,
    "rows": rows,
}
with open(os.path.join(LAB, "item1-facts.json"), "w") as fh:
    json.dump(facts, fh, indent=1)
print("WROTE", os.path.join(LAB, "item1-facts.json"))
