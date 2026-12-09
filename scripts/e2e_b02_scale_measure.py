#!/usr/bin/env python3
"""Bounty 02 (issue #42) -- journal-scale measurements on the chain
grown by e2e_b02_scale.py (readiness addendum exposure 2).

The growth phase (see scale-facts growth record in the output) took
the journal of node A's chain to 606 entries: the shared-spec rule
budget caps accepted rules at 10, and ordinary transfers journal one
evaluation step each; per-send latency grew from ~2.4 s at journal
~150 to ~12-25 s at journal ~600, so growth was stopped at 606
entries and the read timings were taken there.

This script, on that existing root:
  * re-times point 3 (head view serving the displaced accounting)
    and point 7 (head view + full per-height sweep);
  * replays the whole chain on a fresh node C (relay A->C, replay
    from block 0) and compares the view at every height and every
    outcome row against node A.

USAGE
    python scripts/e2e_b02_scale_measure.py --dir <scale root>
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

REFUSAL = {
    "status": "error", "command": "sendtx",
    "error": {"code": "RULE_BUDGET",
              "message": "user_tx rule exceeds the shared rule budget: "
                         "the shared spec already holds 10 accepted "
                         "rules; the limit is 10."}}

GROWTH = {
    "journal_target": 1000,
    "journal_reached": None,  # filled live below
    "rules_accepted": 10,
    "rule_budget_refusal": REFUSAL,
    "journal_after_rules": 36,
    "transfers_mined": None,  # filled live below
    "transfers_per_block": 50,
    "growth_note": (
        "Rule sends are capped by main's shared-spec budget at 10 "
        "accepted rules (refusal recorded verbatim), so the journal "
        "was grown with ordinary transfers (one journal step entry "
        "per mined transfer). Segment 1 (batches of 50): batches "
        "1-5 took 598 s (~2.4 s/transfer at journal 36-286), batches "
        "6-10 a further 1614 s (~6.5 s/transfer at journal 286-536); "
        "batch 11 and 20 transfers of batch 12 landed before a host "
        "restart killed the driver. In the resumed segment, sendtx "
        "intervals at journal ~600 measured ~12-25 s per transfer "
        "(node log 2026-12-09 16:48-16:50 UTC) and still worsening; "
        "reaching 1000 entries projected a further ~1.5-2.5 h. "
        "Growth was stopped at 606 entries and the read timings "
        "taken there."),
}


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
    args = parser.parse_args(argv)

    root = os.path.abspath(args.dir)
    sa.ROOT = root
    rig = sa.Rig(root)
    a = rig.a
    c = rig.nodes["C"]
    facts = {"growth": dict(GROWTH)}
    started = []
    try:
        a.start()
        started.append(a)
        if not a.wait_ready(timeout=420):
            print("node A did not become ready")
            return 1
        journal = len(a.journal())
        tip = a.height()
        facts["growth"]["journal_reached"] = journal
        facts["growth"]["transfers_mined"] = journal - 36
        facts["journal_final"] = journal
        facts["height_final"] = tip

        # Point 3 at scale.
        view, times = timed_view(rig, a)
        units = view.get("units") or []
        a_units = [u for u in units
                   if u.get("introduced_at_height") == 1]
        a_unit = a_units[0] if a_units else {}
        facts["tx_a"] = a_unit.get("introduced_by_tx")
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
        h_mid = tip // 2
        _v, mid_times = timed_view(rig, a, h_mid, reps=3)
        facts["mid_height_view"] = {
            "height": h_mid,
            "seconds": [round(t, 4) for t in mid_times],
        }

        # Point 7 at scale.
        t_q = time.time()
        sweep = rig.sweep(a)
        sweep_s = time.time() - t_q
        facts["point7_sweep"] = {
            "seconds_total": round(sweep_s, 3),
            "heights": len(sweep),
            "tip_height": tip,
            "seconds_per_height": round(sweep_s / max(1, len(sweep)), 4),
            "unavailable_heights_from_1": [
                int(h) for h, v in sweep.items()
                if int(h) >= 1 and v.get("available") is not True],
        }

        # Replay of the whole chain on a fresh node C.
        t_r = time.time()
        c.start()
        started.append(c)
        ready = c.wait_ready(timeout=420)
        moved = base.relay(a, c) if ready else None
        replay_s = time.time() - t_r
        head_equal = (c.head().get("block_hash")
                      == a.head().get("block_hash"))
        sweep_c = rig.sweep(c)
        diffs = [h for h, ref in sweep.items()
                 if sweep_c.get(h, {}).get("sha256") != ref.get("sha256")]
        local = ("request_id", "diagnostics")
        rows_a = {r["tx_hash"]: {k: v for k, v in r["outcome"].items()
                                 if k not in local}
                  for r in sa.outcome_rows(a)}
        rows_c = {r["tx_hash"]: {k: v for k, v in r["outcome"].items()
                                 if k not in local}
                  for r in sa.outcome_rows(c)}
        facts["replay"] = {
            "node_c_ready": bool(ready),
            "relay": moved,
            "seconds_to_tip": round(replay_s, 1),
            "blocks_replayed": tip + 1,
            "head_equal": head_equal,
            "sweep_sha_diffs": diffs,
            "outcome_rows_a": len(rows_a),
            "outcome_rows_c": len(rows_c),
            "outcome_rows_equal": rows_a == rows_c,
        }
    finally:
        for node in started:
            try:
                node.stop()
            except Exception:
                pass
    with open(os.path.join(root, "scale-facts.json"), "w") as fh:
        json.dump(facts, fh, indent=1, default=str)
    print(json.dumps(facts, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
