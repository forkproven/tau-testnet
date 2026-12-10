#!/usr/bin/env python3
"""R4 later-fire, corrected run (v2) -- supersedes r4-later-fire.json.

Why v1 was wrong: run_later_fire in r4_inprocess.py seeded ONLY the
refuse clause into the resident spec (one seed_clause call). The
resident spec is what every payout evaluation runs against, so the
"conforming" rule was evaluated with the refusing text too: in v1
both rules end periods 0 and 1 with missed: records, fires 0,
sink 0. The conforming leg was registered in accepted_clauses but
never entered the spec.

Fix, two parts:
  1. BOTH clause families are seeded into the resident spec.
  2. Each clause is scoped to its owner on i12 (the policy-owner
     input payout_values feeds), following the production guard
     idiom (consensus/admission.py: "Guard the rule on your own
     identity -- reference i12"). Without the scope, two bare
     clauses writing o20/o21/o37 under the same i30=3 antecedent
     would contradict each other in the composed spec.

Rules under test (all: weekly, anchor JAN1, due, max_fires 10,
max_per_execution 10000, max_per_period 10000, balance 10000):
  PD   period-dependent: leg 20000 while i27 = 0 (refused by the
       cap), leg 5000 while i27 != 0 (conforms). The direct B2
       subject (R4-DESIGN.md): refuses in P, would fire in P+1.
  CONF always-conforming control: leg 5000 every period.
  REF  always-refusing control (the v1 subject): leg 20000 every
       period; in P+1 it must be stepped again (fresh missed
       record), i.e. the P refusal must not consume P+1's due
       point.

Same Chain harness, same REAL native evaluation (native_multi
pattern from r4_inprocess.py), same amended tree, same block
schedule as v1 (install at 20; steps at 21/22/23/24).
No live nodes.
"""
from __future__ import annotations

import json
import os
import sys
import time

SCEN = "/home/hatch/workspace/audit-tau/b01-scenarios-2026-12-09"
TREE = "/home/hatch/workspace/audit-tau/b01-insufficient-balance-fix-2026-12-10/tree-fixed"
NATIVE = ("/home/hatch/workspace/audit-tau/tau-lang/build-Release/"
          "bindings/python/nanobind")
OUT = "/home/hatch/workspace/audit-tau/b01-insufficient-balance-fix-2026-12-10/r4-later-fire-v2-fixed.json"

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
    JAN1, WEEK, Chain, _key, install_tx)

FIRE = ("o20[t]:bv[24] = { #x000001 }:bv[24]"
        " && o21[t]:bv[24] = { LEG }:bv[24]"
        " && o22[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000001 }:bv[24]")
SKIP = ("o20[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000000 }:bv[24]")
CLOCK = "i30[t]:bv[16] = { #x0003 }:bv[16]"
NOT_CLOCK = "i30[t]:bv[16] != { #x0003 }:bv[16]"
P0 = "i27[t]:bv[64] = { #x0000000000000000 }:bv[64]"
NOT_P0 = "i27[t]:bv[64] != { #x0000000000000000 }:bv[64]"
LEG_REFUSE = "#x004e20"   # 20,000
LEG_CONFORM = "#x001388"  # 5,000


def guard(pk):
    return "i12[t]:bv[384] = { #x%s }:bv[384]" % pk


def clause_pd(pk):
    g = guard(pk)
    return ("always ( ((" + g + " && " + CLOCK + " && " + P0 + ") -> ("
            + FIRE.replace("LEG", LEG_REFUSE) + "))"
            " && ((" + g + " && " + CLOCK + " && " + NOT_P0 + ") -> ("
            + FIRE.replace("LEG", LEG_CONFORM) + "))"
            " && ((" + g + " && " + NOT_CLOCK + ") -> (" + SKIP + ")) ).")


def clause_fixed(pk, leg):
    g = guard(pk)
    return ("always ( ((" + g + " && " + CLOCK + ") -> ("
            + FIRE.replace("LEG", leg) + "))"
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
PROPOSER = "d4" * 48


def seed_clause(clause):
    tau_manager.communicate_with_tau(
        rule_text=clause, target_output_stream_index=0,
        apply_rules_update=True, source="seed-test-clause")


def book_row(ch, owner):
    st = ch.book.get(owner)
    if st is None:
        return None
    return {"period_index": st.period_index,
            "spent_in_period": st.spent_in_period,
            "settlements": list(st.settlements),
            "fires": st.fires, "held": st.held,
            "total_spent": st.total_spent,
            "installed_period": getattr(st, "installed_period", None),
            "clock_attempts": getattr(st, "clock_attempts", None)}


def main():
    sk_pd, pk_pd = _key(20001)
    sk_cf, pk_cf = _key(20002)
    sk_rf, pk_rf = _key(20003)
    clauses = {"period_dependent": clause_pd(pk_pd),
               "conforming": clause_fixed(pk_cf, LEG_CONFORM),
               "refusing": clause_fixed(pk_rf, LEG_REFUSE)}
    for text in clauses.values():
        seed_clause(text)
    balances = {pk_pd: 10_000, pk_cf: 10_000, pk_rf: 10_000,
                SINK: 0, PROPOSER: 0}
    ch = Chain(balances)
    owners = {"period_dependent": (sk_pd, pk_pd),
              "conforming": (sk_cf, pk_cf),
              "refusing": (sk_rf, pk_rf)}
    for name, (sk, pk) in owners.items():
        ch.lm.rule_offers.accepted_clauses[(pk, PAYOUT_STREAM_INDEX)] = (
            clauses[name])
    for name, (sk, pk) in owners.items():
        tx = install_tx(owner=pk, sk=sk, seq=0, recipients=[SINK],
                        period_kind=periods.PERIOD_WEEK,
                        extra={"due": True, "max_fires": 10,
                               "max_per_execution": 10000,
                               "max_per_period": 10000,
                               "anchor_ts": JAN1})
        ch.block([tx], height=20, ts=JAN1 - 3600)
        assert ch.accepted(tx), f"install not accepted: {name}"
    rows = []
    for height, ts in ((21, JAN1), (22, JAN1 + 3600),
                       (23, JAN1 + WEEK), (24, JAN1 + WEEK + 3600)):
        STATS["native_calls"] = 0
        t0 = time.perf_counter()
        ch.block([], height=height, ts=ts)
        dt = time.perf_counter() - t0
        row = {"height": height, "ts": ts, "block_s": round(dt, 4),
               "native_payout_evals": STATS["native_calls"],
               "sink_balance": ch.bal.get(SINK)}
        for name, (_sk, pk) in owners.items():
            row[name + "_rule"] = book_row(ch, pk)
        rows.append(row)
        print(row)

    def has(row, name, suffix, period):
        st = row[name + "_rule"]["settlements"]
        return any(s.startswith(suffix + ":") and s.endswith(":" + str(period))
                   for s in st)

    b21, b23 = rows[0], rows[2]
    checks = {
        "a_pd_refusal_missed_for_p0_only": (
            b21["period_dependent_rule"]["fires"] == 0
            and b21["period_dependent_rule"]["total_spent"] == 0
            and has(b21, "period_dependent", "missed", 0)
            and not has(b23, "period_dependent", "missed", 1)),
        "b_pd_fires_in_p1": (
            b23["period_dependent_rule"]["fires"] == 1
            and b23["period_dependent_rule"]["total_spent"] == 5000
            and has(b23, "period_dependent", "clock", 1)),
        "c_conforming_fires_both_periods": (
            b21["conforming_rule"]["fires"] == 1
            and b21["conforming_rule"]["total_spent"] == 5000
            and b23["conforming_rule"]["fires"] == 2
            and b23["conforming_rule"]["total_spent"] == 10000),
        "refusing_rerun_in_p1_due_point_intact": (
            b21["refusing_rule"]["fires"] == 0
            and has(b21, "refusing", "missed", 0)
            and has(b23, "refusing", "missed", 1)
            and b23["refusing_rule"]["fires"] == 0
            and b23["refusing_rule"]["total_spent"] == 0),
        "sink_totals": (
            b21["sink_balance"] == 5000 and b23["sink_balance"] == 15000),
    }
    print("CHECKS:", json.dumps(checks, indent=1))
    result = {
        "mode": "later-fire-v2",
        "tree": TREE,
        "supersedes": "r4-later-fire.json (v1: only the refuse clause "
                      "was seeded into the resident spec, so the "
                      "conforming rule was evaluated with the "
                      "refusing text; both rules showed missed "
                      "records in both periods, fires 0, sink 0)",
        "note": "Three owner-scoped (i12) clauses seeded into the "
                "resident spec: period-dependent (leg 20000 while "
                "i27=0, leg 5000 while i27!=0), always-conforming "
                "(leg 5000), always-refusing (leg 20000). Caps "
                "10000 per execution and per period; balances "
                "10000 each. Checks: (a) the period-dependent "
                "rule's P0 refusal is a missed record for P0 only; "
                "(b) the same rule fires in P+1; (c) the conforming "
                "rule fires in both periods; the always-refusing "
                "rule is stepped again in P+1 (fresh missed record "
                "-- its P+1 due point was not consumed by P).",
        "clauses": clauses,
        "checks": checks,
        "blocks": rows,
    }
    json.dump(result, open(OUT, "w"), indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
