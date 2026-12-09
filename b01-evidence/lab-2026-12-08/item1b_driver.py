#!/usr/bin/env python3
"""Item 1b (2026-12-08 lab): proof run for the DECOMPOSED split form
of COMPOSITION_CLAUSE_V2's arrival legs, on the same native engine
and the same seeding/stepping path as item1_driver.py.

Old form (item1):  leg = ((i1 * share) / 100)            in bv[24]
New form:          leg = ((i1 / 100) * share)
                         + (((i1 - ((i1 / 100) * 100)) * share) / 100)
                   i.e. q = i1/100, r = i1 - 100*q, leg = q*share
                   + (r*share)/100. Intermediates: q <= 167,772;
                   q*100 <= 16,777,200; q*share <= 11,744,040
                   (share 70); r <= 99; r*share <= 6,930 -- no
                   intermediate reaches 2^24 = 16,777,216, and
                   q*share + floor(r*share/100) is exactly
                   floor(i1*share/100) in unbounded math.

Modes:
  --form old|new --mode boundary   the item1 amount set (21 rows),
                                   with a legs_from_outputs check
                                   per row (production downstream)
  --form old|new --mode regression amounts 0..1000 (all) + a
                                   deterministic sample of 400 in
                                   1001..10000 (seed 20261208)

Lab only. Writes the --out JSON next to this file's lab dir.
"""
import argparse
import json
import os
import random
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

ap = argparse.ArgumentParser()
ap.add_argument("--form", choices=["old", "new"], required=True)
ap.add_argument("--mode", choices=["boundary", "regression"],
                required=True)
ap.add_argument("--out", required=True)
args = ap.parse_args()

import chain_state  # noqa: E402  (node import order first)
import tau_manager  # noqa: E402
import tau_native  # noqa: E402
from consensus.payouts import (  # noqa: E402
    PayoutShapeError, PayoutTerms, legs_from_outputs, payout_values)

GENESIS_TAU = os.path.join(TREE, "genesis.tau")
TRANSFER_RULE = os.path.join(TREE, "rules", "04_handle_valid_transfer.tau")
OWNER = "aa" * 48  # dummy owner pubkey for the i12 feed only
ZERO = "00" * 48
TS = 1796467200  # 2026-12-01 12:00 UTC-ish; arrival case reads no time gate

texts = json.load(open(TEXTS))
CANON = texts["canonical_clause"]


def decomposed(text):
    """Replace each single-product leg term with the decomposed
    form. Asserts each original term occurs exactly once."""
    def leg(share_hex):
        i1 = "i1[t]:bv[24]"
        d = "{ #x000064 }:bv[24]"
        s = "{ %s }:bv[24]" % share_hex
        q = "(%s / %s)" % (i1, d)
        r = "(%s - (%s * %s))" % (i1, q, d)
        return "((%s * %s) + ((%s * %s) / %s))" % (q, s, r, s, d)

    out = text
    for h in ("#x000046", "#x000014", "#x00000a"):
        old = ("((i1[t]:bv[24] * { %s }:bv[24]) / "
               "{ #x000064 }:bv[24])" % h)
        assert out.count(old) == 1, (h, out.count(old))
        out = out.replace(old, leg(h))
    return out


NEW = decomposed(CANON)
CLAUSE = CANON if args.form == "old" else NEW

# Record both clause texts once, for the file.
texts_path = os.path.join(LAB, "item1b-texts.json")
record = {}
if os.path.exists(texts_path):
    record = json.load(open(texts_path))
record["old_canonical_clause"] = CANON
record["new_decomposed_clause"] = NEW
with open(texts_path, "w") as fh:
    json.dump(record, fh, indent=1)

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


def step(amount, with_legcheck=False):
    values = payout_values(
        {2: str(16_777_215), 5: str(TS)}, terms,
        executor=ZERO, gross=amount, trigger_kind=1,
        period_index=0, settled_in_period=0, firings=0,
        total_paid=0, held_balance=0, held_drawn_total=0)
    out = tau_manager.communicate_with_tau_multi(
        input_stream_values=values, source="item1b",
        apply_rules_update=False)
    o = {k: parse(v) for k, v in out.items()}
    legs = [o.get(21), o.get(23), o.get(25)]
    total = sum(x for x in legs if isinstance(x, int))
    expected = [amount * 70 // 100, amount * 20 // 100,
                amount * 10 // 100]
    row = {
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
    }
    if with_legcheck:
        try:
            got = legs_from_outputs(out, terms)
            row["legcheck"] = {
                "legs": [[k, v] for k, v in got],
                "total": sum(v for _, v in got),
            }
        except PayoutShapeError as exc:
            row["legcheck"] = {"error": "PayoutShapeError: %s" % exc}
    return row


if args.mode == "boundary":
    AMOUNTS = [
        0, 1, 99, 100, 101, 2000,
        8388, 8389, 8390,        # marox bps-analog region (ours: /100)
        10000, 100000,
        239674, 239675, 239676,  # leg70 old-form wrap at 239675
        300000,                  # leg70 old-form wrapped but positive
        838860, 838861, 838862,  # leg20 old-form wrap at 838861
        1677721, 1677722,        # leg10 old-form wrap at 1677722
        16777215,                # bv[24] maximum input
    ]
else:
    rng = random.Random(20261208)
    AMOUNTS = list(range(0, 1001)) + sorted(
        rng.sample(range(1001, 10001), 400))

rows = []
for n, amt in enumerate(AMOUNTS):
    row = step(amt, with_legcheck=(args.mode == "boundary"))
    rows.append(row)
    if args.mode == "boundary" or n % 200 == 0:
        print(amt, row["leg70_owner_free_o21"], row["leg20_held_o23"],
              row["leg10_collab_o25"], "sum", row["sum_legs"],
              "resid", row["residual_amount_minus_sum_legs"],
              "floor_ok", row["matches_floor_math"], flush=True)

facts = {
    "engine": "native tau (tau-lang build-Release nanobind, "
              "CPython 3.14)",
    "python": sys.executable,
    "tree": TREE,
    "form": args.form,
    "mode": args.mode,
    "clause": ("COMPOSITION_CLAUSE_V2 canonical (old single-product "
               "form)" if args.form == "old" else
               "COMPOSITION_CLAUSE_V2 with decomposed arrival legs "
               "(item1b-texts.json)"),
    "evaluation": "tau_manager.communicate_with_tau_multi with "
                  "consensus.payouts.payout_values, trigger_kind=1 "
                  "(identical path to item1_driver.py)",
    "rows": rows,
}
out_path = os.path.join(LAB, args.out)
with open(out_path, "w") as fh:
    json.dump(facts, fh, indent=1)
print("WROTE", out_path, "rows", len(rows))
