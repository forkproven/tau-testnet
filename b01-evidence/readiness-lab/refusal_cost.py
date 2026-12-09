#!/usr/bin/env python3
"""Readiness A-iv (2026-12-09): what a clock evaluation that ends
in refusal costs, measured through the production apply path
(K-05 tree consensus/engine.py block-end sweep, native interpreter,
item5 harness family).

Two clause variants, one owner each:
  refuse: at the clock trigger the clause returns verdict 1 with a
          20,000 leg against a 10,000 per-execution cap ->
          check_execution refuses; the sweep settles nothing.
  skip:   at the clock trigger the clause returns verdict 0.

Blocks: install at JAN1-3600, then empty blocks at JAN1, +1h, +2h
(same weekly period) and JAN1+WEEK (next period). Per block we
record the native payout evaluations the sweep made and the book
state (settlements recorded, fires, held).
Lab only. Facts JSON written to --out.
"""
import argparse
import json
import os
import sys
import time

LAB = "/home/hatch/workspace/audit-tau/readiness-lab"
TREE = "/home/hatch/workspace/audit-tau/gap-widen-2026-12-07/b01-k05/tree"
NATIVE = ("/home/hatch/workspace/audit-tau/tau-lang/build-Release/"
          "bindings/python/nanobind")
os.environ.setdefault("TAU_NATIVE_PATH", NATIVE)
sys.path.insert(0, NATIVE)
sys.path.insert(0, TREE)
sys.path.insert(0, os.path.join(TREE, "tests"))
os.chdir(TREE)

ap = argparse.ArgumentParser()
ap.add_argument("--mode", choices=["refuse", "skip"], required=True)
ap.add_argument("--out", required=True)
args = ap.parse_args()

import chain_state  # noqa: E402
import tau_manager  # noqa: E402
import tau_native  # noqa: E402
from consensus import periods  # noqa: E402
from consensus.payouts import PAYOUT_STREAM_INDEX  # noqa: E402
from test_payout_triggers import JAN1, WEEK, Chain, _key, install_tx  # noqa: E402

if args.mode == "refuse":
    CLAUSE = (
        "always ( (i30[t]:bv[16] = { #x0003 }:bv[16] -> ("
        "o20[t]:bv[24] = { #x000001 }:bv[24]"
        " && o21[t]:bv[24] = { #x004e20 }:bv[24]"
        " && o22[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000001 }:bv[24]))"
        " && (i30[t]:bv[16] != { #x0003 }:bv[16] -> ("
        "o20[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000000 }:bv[24])) )."
    )
else:
    CLAUSE = (
        "always ( (i30[t]:bv[16] = { #x0003 }:bv[16] -> ("
        "o20[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000000 }:bv[24]))"
        " && (i30[t]:bv[16] != { #x0003 }:bv[16] -> ("
        "o20[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000000 }:bv[24])) )."
    )

iface = tau_native.TauInterface(os.path.join(TREE, "genesis.tau"))
tau_manager.tau_direct_interface = iface
tau_manager.tau_test_mode = False
tau_manager.tau_ready.set()
chain_state.save_application_rules_state("")
with open(os.path.join(TREE, "rules", "04_handle_valid_transfer.tau")) as fh:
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
    apply_rules_update=True, source="seed-test-clause")

REAL_MULTI = tau_manager.communicate_with_tau_multi
STATS = {"native_calls": 0}


def native_multi(self, **kwargs):
    vals = kwargs.get("input_stream_values") or {}
    out = {1: str(vals.get(1, "0")), 8: "0", 9: str(self.fee), 5: "1"}
    marker = vals.get(3)
    if isinstance(marker, str) and marker.startswith("{ #x"):
        kw = dict(kwargs)
        kw["wait_for_ready"] = False
        res = REAL_MULTI(**kw)
        STATS["native_calls"] += 1
        merged = dict(out)
        for k, v in (res or {}).items():
            merged[int(k)] = v
        return merged
    return out


Chain._multi = native_multi

SK_OWNER, OWNER = _key(20001)
SK_SINK, SINK = _key(77777)
PROPOSER = "d4" * 48
balances = {OWNER: 10_000, SINK: 0, PROPOSER: 0}
ch = Chain(balances)
ch.lm.rule_offers.accepted_clauses[(OWNER, PAYOUT_STREAM_INDEX)] = CLAUSE
tx = install_tx(
    owner=OWNER, sk=SK_OWNER, seq=0, recipients=[SINK],
    period_kind=periods.PERIOD_WEEK,
    extra={"due": True, "max_fires": 10})
ch.block([tx], height=20, ts=JAN1 - 3600)
assert ch.accepted(tx), ch.receipt(tx)

rows = []
for height, ts in ((21, JAN1), (22, JAN1 + 3600), (23, JAN1 + 7200),
                   (24, JAN1 + WEEK)):
    STATS["native_calls"] = 0
    t0 = time.perf_counter()
    ch.block([], height=height, ts=ts)
    dt = time.perf_counter() - t0
    st = ch.book.get(OWNER)
    rows.append({
        "height": height, "ts": ts, "block_s": dt,
        "native_payout_evals": STATS["native_calls"],
        "settlements": list(st.settlements), "fires": st.fires,
        "held": st.held, "total_spent": st.total_spent,
        "owner_balance": ch.bal.get(OWNER),
        "sink_balance": ch.bal.get(SINK),
    })
    print(rows[-1])

json.dump({"mode": args.mode, "clause": CLAUSE, "blocks": rows},
          open(args.out, "w"), indent=1)
