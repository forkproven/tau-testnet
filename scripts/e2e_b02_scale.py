#!/usr/bin/env python3
"""Bounty 02 (issue #42) -- read cost of the shipped view at journal
scale (readiness addendum exposure 2).

The maintainer run (e2e_b02_maintainer.py) measured the view at 18
journal entries / 19 heights. This script extends that scenario as
far as the chain's own rules allow:

  * the A, B displacement pair of the maintainer scenario, then
    further distinct rule sends until main's shared-spec budget
    (10 accepted rules) refuses the next one -- the refusal is
    recorded verbatim;
  * then ordinary transfers, fifty per block, until the journal
    (tau_journal_v1) holds at least 1000 entries -- every transfer
    block journals one evaluation step per transaction;
  * then re-times point 3 (the head view, serving the per-unit
    displaced accounting) and point 7 (the head view and a full
    per-height sweep of every height), exactly as the maintainer
    run timed them.

USAGE
    python scripts/e2e_b02_scale.py --dir <scratch> [--target 1000]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)
os.environ.setdefault(
    "TAU_NATIVE_PATH",
    "/home/hatch/workspace/audit-tau/tau-lang/build-Release/bindings/python/nanobind",
)

import e2e_authority as base  # noqa: E402
import e2e_b02_stagea as sa  # noqa: E402

A_TEXT = sa.RULE_INSTALL_A        # o26={7} && o27={9}
B_TEXT = sa.RULE_DISPLACE_A       # o26={3}


def send_rule_and_confirm(rig, who, text):
    res = rig.send_on(rig.a, who,
                      {"tx_type": "user_tx", "operations": {"0": text}})
    if not base.ok(res):
        return None, res
    txh = base.tx_hash(res)
    ok = rig.settle(
        lambda: (rig.txstatus(rig.a, txh) or {}).get("status") == "confirmed",
        f"rule send {txh}")
    return (txh if ok else None), res


def timed_view(rig, node, *args, reps=5):
    times = []
    view = None
    for _ in range(reps):
        t_q = time.time()
        view = rig.view(node, *args)
        times.append(time.time() - t_q)
    return view, times


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", required=True)
    parser.add_argument("--target", type=int, default=1000)
    parser.add_argument("--resume", action="store_true",
                        help="the root already holds the rule phase "
                             "(journal >= 36); skip re-sending rules")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.dir)
    sa.ROOT = root
    if not os.path.exists(os.path.join(root, "keys.json")):
        sa.provision(root)
    rig = sa.Rig(root)
    a = rig.a
    facts = {"journal_target": args.target}
    started = False
    try:
        a.start()
        started = True
        if not a.wait_ready(timeout=420):
            print("node A did not become ready")
            return 1
        rig.mine()
        facts["journal_at_start"] = len(a.journal())
        facts["height_at_start"] = a.height()

        # The maintainer pair, then distinct o26 sends until the
        # shared-spec budget refuses.
        if args.resume:
            facts["resumed"] = True
            head = rig.view(a)
            units0 = head.get("units") or []
            a_units0 = [u for u in units0
                        if u.get("introduced_at_height") == 1]
            tx_a = (a_units0[0].get("introduced_by_tx")
                    if a_units0 else None)
            if not tx_a:
                print("resume: unit A not found in the head view")
                return 1
            facts["tx_a"] = tx_a
            facts["rules_accepted"] = len(units0)
            _txh, refusal = send_rule_and_confirm(
                rig, "alice",
                "always ( o26[t]:bv[64] = { 4242 }:bv[64] ).")
            facts["rule_budget_refusal"] = refusal
            facts["journal_after_rules"] = len(a.journal())
            facts["height_after_rules"] = a.height()
            rules = len(units0)
        else:
            tx_a, _ = send_rule_and_confirm(rig, "alice", A_TEXT)
            tx_b, _ = send_rule_and_confirm(rig, "alice", B_TEXT)
            if not tx_a or not tx_b:
                print("the A, B pair did not confirm; aborting")
                return 1
            facts["tx_a"] = tx_a
            rules = 2
            refusal = None
            for i in range(64):
                text = ("always ( o26[t]:bv[64] = { " + str(1000 + i)
                        + " }:bv[64] ).")
                txh, res = send_rule_and_confirm(rig, "alice", text)
                if txh:
                    rules += 1
                else:
                    refusal = res
                    break
            facts["rules_accepted"] = rules
            facts["rule_budget_refusal"] = refusal
            facts["journal_after_rules"] = len(a.journal())
            facts["height_after_rules"] = a.height()
        print(f"rules accepted: {rules}; journal "
              f"{facts['journal_after_rules']}; refusal: "
              f"{json.dumps(refusal)[:200]}", flush=True)

        # Grow the journal with ordinary transfers, fifty per block
        # (block creation is the slow step; batching amortizes it).
        facts["transfers_per_block"] = 50
        t0 = time.time()
        transfers = 0
        batches = 0
        while len(a.journal()) < args.target and batches < 800:
            for _ in range(50):
                res = rig.send_on(a, "alice", {
                    "tx_type": "user_tx",
                    "operations": {"1": [[rig.pk["alice"], rig.pk["bob"],
                                          "1"]]},
                })
                if not base.ok(res):
                    print("transfer refused:", json.dumps(res)[:300])
                    return 1
                transfers += 1
            rig.mine()
            batches += 1
            if batches % 5 == 0:
                print(f"  batches {batches}: journal {len(a.journal())}, "
                      f"height {a.height()}, {time.time() - t0:.0f}s",
                      flush=True)
        facts["transfers"] = transfers
        facts["transfer_seconds"] = round(time.time() - t0, 1)
        facts["journal_final"] = len(a.journal())
        facts["height_final"] = a.height()

        # Point 3 at scale: the head view serves the displaced
        # accounting for every unit the journal holds.
        view, times = timed_view(rig, a)
        units = view.get("units") or []
        a_units = [u for u in units if u.get("introduced_by_tx") == tx_a]
        a_unit = a_units[0] if a_units else {}
        a_displaced = a_unit.get("displaced_conjuncts") or []
        facts["point3_head_view"] = {
            "seconds_min": round(min(times), 4),
            "seconds_median": round(sorted(times)[len(times) // 2], 4),
            "seconds_all": [round(t, 4) for t in times],
            "available": view.get("available"),
            "units_served": len(units),
            "units_not_in_force": sum(
                1 for u in units if u.get("status") != "in_force"),
            "units_with_displaced_accounting": sum(
                1 for u in units if u.get("displaced_conjuncts")),
            "a_unit_status": a_unit.get("status"),
            "a_unit_displaced_conjunct": a_displaced[0] if a_displaced
            else None,
        }
        # One mid-chain height, timed on its own.
        h_mid = facts["height_final"] // 2
        _v, mid_times = timed_view(rig, a, h_mid, reps=3)
        facts["mid_height_view"] = {
            "height": h_mid,
            "seconds": [round(t, 4) for t in mid_times],
        }

        # Point 7 at scale: full per-height sweep of every height.
        t_q = time.time()
        sweep = rig.sweep(a)
        sweep_s = time.time() - t_q
        facts["point7_sweep"] = {
            "seconds_total": round(sweep_s, 3),
            "heights": len(sweep),
            "tip_height": a.height(),
            "seconds_per_height": round(sweep_s / max(1, len(sweep)), 4),
            "unavailable_heights_from_1": [
                int(h) for h, v in sweep.items()
                if int(h) >= 1 and v.get("available") is not True],
        }
    finally:
        if started:
            try:
                a.stop()
            except Exception:
                pass
    with open(os.path.join(root, "scale-facts.json"), "w") as fh:
        json.dump(facts, fh, indent=1, default=str)
    print(json.dumps(facts, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
