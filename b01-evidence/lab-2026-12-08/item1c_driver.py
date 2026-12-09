#!/usr/bin/env python3
"""Item 1c (2026-12-08 lab): proof run for the DECOMPOSED form of
the locked percentage-route template
(TEMPLATE_PERCENTAGE_ROUTE_CLAUSE, 20/100, single leg o21),
on the same native engine and the same seeding/stepping path
as item1b_driver.py.

Old form (shipped template):
    o21 = ((i1 * 20) / 100)                       in bv[24]
    wraps when amount * 20 >= 2^24, i.e. amount >= 838,861.
New form (same decomposition as item1b, share 20):
    q = i1 / 100; r = i1 - 100*q
    o21 = (q * 20) + ((r * 20) / 100)
    Intermediates: q <= 167,772; q*100 <= 16,777,200;
    q*20 <= 3,355,440; r <= 99; r*20 <= 1,980 -- no
    intermediate reaches 2^24, and in unbounded math the form
    is exactly floor(i1*20/100).

Modes:
  --form old|new --mode boundary   boundary amount set, with a
                                   legs_from_outputs check per row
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
    PayoutShapeError, PayoutTerms, TEMPLATE_PERCENTAGE_ROUTE_CLAUSE,
    legs_from_outputs, payout_values)

GENESIS_TAU = os.path.join(TREE, "genesis.tau")
TRANSFER_RULE = os.path.join(TREE, "rules", "04_handle_valid_transfer.tau")
OWNER = "aa" * 48  # dummy owner pubkey for the i12 feed only
ZERO = "00" * 48
TS = 1796467200  # 2026-12-01 12:00 UTC-ish; arrival case reads no time gate

CANON = TEMPLATE_PERCENTAGE_ROUTE_CLAUSE


def decomposed(text):
    """Replace the template's single-product leg term with the
    decomposed form. Asserts the original term occurs once."""
    i1 = "i1[t]:bv[24]"
    d = "{ #x000064 }:bv[24]"
    s = "{ #x000014 }:bv[24]"
    q = "(%s / %s)" % (i1, d)
    r = "(%s - (%s * %s))" % (i1, q, d)
    new = "((%s * %s) + ((%s * %s) / %s))" % (q, s, r, s, d)
    old = ("((i1[t]:bv[24] * { #x000014 }:bv[24]) / "
           "{ #x000064 }:bv[24])")
    assert text.count(old) == 1, text.count(old)
    return text.replace(old, new)


NEW = decomposed(CANON)
CLAUSE = CANON if args.form == "old" else NEW

# Record both clause texts once, for the file.
texts_path = os.path.join(LAB, "item1c-texts.json")
record = {}
if os.path.exists(texts_path):
    record = json.load(open(texts_path))
record["old_template_clause"] = CANON
record["new_decomposed_template_clause"] = NEW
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
    apply_rules_update=True, source="item1c-template-clause")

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
        input_stream_values=values, source="item1c",
        apply_rules_update=False)
    o = {k: parse(v) for k, v in out.items()}
    leg = o.get(21)
    expected = amount * 20 // 100
    row = {
        "amount": amount,
        "o20_count": o.get(20), "o37_verdict": o.get(37),
        "leg20_route_o21": leg,
        "idx_o22": o.get(22),
        "expected_floor_leg": expected,
        "matches_floor_math": leg == expected,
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
        0, 1, 99, 100, 101,
        10000,                  # top of the shipped trace's caps
        300000,                 # below the wrap: old form exact
        838860, 838861, 838862,  # 20% wrap point at 838861
        1677722,                # deeper wrap (old leg -> 0)
        16777215,               # bv[24] maximum input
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
        print(amt, row["leg20_route_o21"], "expected",
              row["expected_floor_leg"], "floor_ok",
              row["matches_floor_math"], flush=True)

facts = {
    "engine": "native tau (tau-lang build-Release nanobind, "
              "CPython 3.14)",
    "python": sys.executable,
    "tree": TREE,
    "form": args.form,
    "mode": args.mode,
    "clause": ("TEMPLATE_PERCENTAGE_ROUTE_CLAUSE as shipped "
               "(old single-product form)" if args.form == "old"
               else "TEMPLATE_PERCENTAGE_ROUTE_CLAUSE with "
               "decomposed leg (item1c-texts.json)"),
    "evaluation": "tau_manager.communicate_with_tau_multi with "
                  "consensus.payouts.payout_values, trigger_kind=1 "
                  "(identical path to item1b_driver.py)",
    "rows": rows,
}
out_path = os.path.join(LAB, args.out)
with open(out_path, "w") as fh:
    json.dump(facts, fh, indent=1)
print("WROTE", out_path, "rows", len(rows))
