#!/usr/bin/env python3
"""Insufficient-payer-balance at a clock step -- measurement.

The one open failure class in the B01 revision response (issue #34
comment 7582763120, cluster 4 point 4 / decision 4): a clock rule
whose leg exceeds the payer's free balance at the due period.

Code under test (both trees): _step_triggered_payout returns None
on `balance < total` (engine.py, verdict != 2 branch). The sweep
then differs by tree:
  baseline: `stepped is None` -> continue (due point kept,
            re-stepped every block).
  amended (A4): `stepped is None` -> _refuse_clock_step (spend one
            declared retry, else settle_clock_missed: due point
            consumed + missed:<rule>:<period> record).

Harness: the R4 later-fire v2 pattern -- Chain harness from
tests/test_payout_triggers.py, REAL native evaluation
(native_multi), owner-scoped (i12) clause seeded into the resident
spec. No live nodes.

Setup per case: payer balance 3,000; fixed clock leg 5,000 to SINK;
caps max_per_execution 10,000 / max_per_period 10,000 (the leg
conforms; only the balance refuses); max_fires 10; weekly, anchor
JAN1, due. Install at JAN1-3600 (period -1, not due). Funder holds
100,000 and funds the payer +10,000 by ordinary transfer in the
funding block (txs apply before the block-end sweep, so a preserved
due point fires in that same block).

Cases:
  A  retries default (amended 0 / baseline n/a): two unfunded steps
     in period 0, fund later in period 0, then period 1 (+1 repeat
     block for idempotency).
  B  amended only, clock_retries=2: three unfunded steps in
     period 0 (initial + 2 retries), fund later in period 0,
     then period 1.
  B2 amended only, clock_retries=2: one unfunded step, fund
     between retries in period 0, then period 1.

Usage: insufficient_balance.py <tree> <amended|baseline> <out.json>
"""
from __future__ import annotations

import json
import os
import sys
import time

TREE = sys.argv[1]
MODE = sys.argv[2]
OUT = sys.argv[3]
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
from consensus import periods  # noqa: E402
from consensus.payouts import PAYOUT_STREAM_INDEX  # noqa: E402
from test_payout_triggers import (  # noqa: E402
    JAN1, WEEK, Chain, _key, install_tx, transfer_tx)

FIRE = ("o20[t]:bv[24] = { #x000001 }:bv[24]"
        " && o21[t]:bv[24] = { #x001388 }:bv[24]"   # leg 5,000
        " && o22[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000001 }:bv[24]")
SKIP = ("o20[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000000 }:bv[24]")
CLOCK = "i30[t]:bv[16] = { #x0003 }:bv[16]"
NOT_CLOCK = "i30[t]:bv[16] != { #x0003 }:bv[16]"


def clause_fixed(pk):
    g = "i12[t]:bv[384] = { #x%s }:bv[384]" % pk
    return ("always ( ((" + g + " && " + CLOCK + ") -> (" + FIRE + "))"
            " && ((" + g + " && " + NOT_CLOCK + ") -> (" + SKIP + ")) ).")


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

SINK_SK, SINK = _key(77777)
FUNDER_SK, FUNDER = _key(77778)
PROPOSER = "d4" * 48


def book_row(ch, owner):
    st = ch.book.get(owner)
    if st is None:
        return None
    return {"period_index": st.period_index,
            "spent_in_period": st.spent_in_period,
            "settlements": list(st.settlements),
            "fires": st.fires, "held": st.held,
            "held_drawn_total": st.held_drawn_total,
            "total_spent": st.total_spent,
            "clock_attempts": getattr(st, "clock_attempts", None),
            "clock_attempts_period": getattr(
                st, "clock_attempts_period", None)}


def run_case(name, payer_seed, extra, schedule):
    """schedule: list of (height, ts, fund_amount_or_0, label)."""
    sk, pk = _key(payer_seed)
    clause = clause_fixed(pk)
    tau_manager.communicate_with_tau(
        rule_text=clause, target_output_stream_index=0,
        apply_rules_update=True, source="seed-test-clause")
    ch = Chain({pk: 3_000, FUNDER: 100_000, SINK: 0, PROPOSER: 0})
    ch.lm.rule_offers.accepted_clauses[(pk, PAYOUT_STREAM_INDEX)] = clause
    tx = install_tx(owner=pk, sk=sk, seq=0, recipients=[SINK],
                    period_kind=periods.PERIOD_WEEK,
                    extra=dict({"due": True, "max_fires": 10,
                                "max_per_execution": 10000,
                                "max_per_period": 10000,
                                "anchor_ts": JAN1}, **extra))
    ch.block([tx], height=20, ts=JAN1 - 3600)
    assert ch.accepted(tx), f"install not accepted: {name}"
    rows = [{"height": 20, "ts": JAN1 - 3600, "label": "install",
             "payer_balance": ch.bal.get(pk),
             "sink_balance": ch.bal.get(SINK),
             "rule": book_row(ch, pk)}]
    funder_seq = 0
    for height, ts, fund, label in schedule:
        txs = []
        if fund:
            ftx = transfer_tx(pk, fund, FUNDER_SK, sender=FUNDER,
                              seq=funder_seq)
            funder_seq += 1
            txs = [ftx]
        STATS["native_calls"] = 0
        t0 = time.perf_counter()
        ch.block(txs, height=height, ts=ts)
        dt = time.perf_counter() - t0
        row = {"height": height, "ts": ts, "label": label,
               "block_s": round(dt, 4),
               "native_payout_evals": STATS["native_calls"],
               "payer_balance": ch.bal.get(pk),
               "sink_balance": ch.bal.get(SINK),
               "funder_balance": ch.bal.get(FUNDER),
               "proposer_balance": ch.bal.get(PROPOSER),
               "rule": book_row(ch, pk)}
        if txs:
            row["fund_tx_accepted"] = ch.accepted(txs[0])
        rows.append(row)
        print(name, row)
    return {"case": name, "extra": extra, "clause": clause,
            "blocks": rows}


def main():
    cases = []
    cases.append(run_case(
        "A_retries_default", 31001, {},
        [(21, JAN1, 0, "p0 step1 unfunded (3000 < 5000)"),
         (22, JAN1 + 3600, 0, "p0 step2 unfunded"),
         (23, JAN1 + 7200, 10_000, "p0 fund +10000"),
         (24, JAN1 + WEEK, 0, "p1 step"),
         (25, JAN1 + WEEK + 3600, 0, "p1 repeat (idempotency)")]))
    if MODE == "amended":
        cases.append(run_case(
            "B_retries2_fund_after_budget", 31002,
            {"clock_retries": 2},
            [(21, JAN1, 0, "p0 step1 unfunded"),
             (22, JAN1 + 3600, 0, "p0 step2 unfunded (retry 1)"),
             (23, JAN1 + 7200, 0, "p0 step3 unfunded (retry 2)"),
             (24, JAN1 + 10800, 10_000, "p0 fund +10000 after budget"),
             (25, JAN1 + WEEK, 0, "p1 step")]))
        cases.append(run_case(
            "B2_retries2_fund_between_retries", 31003,
            {"clock_retries": 2},
            [(21, JAN1, 0, "p0 step1 unfunded"),
             (22, JAN1 + 3600, 10_000, "p0 fund +10000 between retries"),
             (23, JAN1 + WEEK, 0, "p1 step")]))
    result = {
        "mode": MODE,
        "tree": TREE,
        "setup": "payer balance 3000, fixed clock leg 5000 to sink, "
                 "caps 10000/10000 (leg conforms; only balance "
                 "refuses), max_fires 10, weekly anchor JAN1, due; "
                 "install JAN1-3600; funding +10000 ordinary "
                 "transfer in the funding block (applies before "
                 "the block-end sweep); Chain fee 0.",
        "cases": cases,
    }
    json.dump(result, open(OUT, "w"), indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
