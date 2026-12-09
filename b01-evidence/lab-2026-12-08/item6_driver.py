#!/usr/bin/env python3
"""Item 6 (2026-12-08 lab): the month-end / February calendar
boundary, isolated -- parts A (period arithmetic) and B (engine
apply path). Part C (two live nodes) is item6b_driver.py.

The design's lifecycle runs cross Nov -> Dec but never isolate
a period ending exactly on a month boundary, and no run crosses
February. The maintainer's canonical calendar case (gmikeyg,
20 Nov): a payment dated the 31st in a short month. The tree's
month semantics (consensus/periods.py): the anchor's day-of-month
is kept, clamped to the target month's last day, recomputed from
the anchor every period -- clamping must not drift.

Part A: the boundary matrix of consensus/periods.py itself --
period starts and period_index_at at exact boundary instants,
for a 31st anchor across Feb 2027 (28 days), Feb 2028 (leap,
29 days), Feb 2026, and a clamp-and-return sequence (Mar 31
anchor); plus the February window-length validation.

Part B: the production apply path (the test_payout_triggers
Chain harness, scripted legs as in the K-05 tests -- the
calendar logic under test, periods.period_index_at +
clock_due_period + the block-end sweep + settle_clock, is
100% production code; the evaluator decides only the legs).
Monthly due rules anchored 2027-01-31 and 2028-01-31 are
stepped block by block across the boundary at exact-second
timestamps: fire / no-fire, settlement ids, balances. A third
rule with end_period_index=1 isolates a last period ending
exactly on the Feb -> Mar boundary instant.

Lab only. Writes item6-facts.json.
"""
import json
import os
import sys
from datetime import datetime, timezone

LAB = os.path.dirname(os.path.abspath(__file__))
TREE = "/home/hatch/workspace/audit-tau/gap-widen-2026-12-07/b01-k05/tree"
sys.path.insert(0, TREE)
sys.path.insert(0, os.path.join(TREE, "tests"))
os.chdir(TREE)

from consensus import periods  # noqa: E402
from consensus.payouts import (  # noqa: E402
    PAYOUT_STREAM_INDEX, clock_due_period, clock_settlement_id)
from test_payout_triggers import Chain, _key, install_tx  # noqa: E402


def TS(y, m, d, hh=0, mm=0, ss=0):
    return int(datetime(y, m, d, hh, mm, ss,
                        tzinfo=timezone.utc).timestamp())


def ISO(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


facts = {"tree": TREE, "partA": {}, "partB": {}}

# ------------------------------------------------------------------
# Part A -- periods.py boundary matrix
# ------------------------------------------------------------------
A = {}
a27 = TS(2027, 1, 31)
A["anchor_2027_01_31_starts"] = [
    ISO(periods.period_start(a27, periods.PERIOD_MONTH, i))
    for i in range(7)]
a28 = TS(2028, 1, 31)
A["anchor_2028_01_31_starts"] = [
    ISO(periods.period_start(a28, periods.PERIOD_MONTH, i))
    for i in range(4)]
a26 = TS(2026, 1, 31)
A["anchor_2026_01_31_p1"] = ISO(
    periods.period_start(a26, periods.PERIOD_MONTH, 1))
a331 = TS(2027, 3, 31)
A["anchor_2027_03_31_starts"] = [
    ISO(periods.period_start(a331, periods.PERIOD_MONTH, i))
    for i in range(4)]
a228 = TS(2027, 2, 28)
A["anchor_2027_02_28_p1"] = ISO(
    periods.period_start(a228, periods.PERIOD_MONTH, 1))
A["index_at_boundaries_anchor_2027_01_31"] = {
    ISO(t): periods.period_index_at(a27, periods.PERIOD_MONTH, t)
    for t in (TS(2027, 1, 30, 23, 59, 59), TS(2027, 1, 31),
              TS(2027, 2, 27, 23, 59, 59), TS(2027, 2, 28),
              TS(2027, 3, 30, 23, 59, 59), TS(2027, 3, 31),
              TS(2027, 4, 29, 23, 59, 59), TS(2027, 4, 30),
              TS(2027, 5, 31))}
# February window validation: period 1 of the 2027 anchor is
# [Feb 28, Mar 31) -- 31 days; period 0 is [Jan 31, Feb 28) --
# 28 days. A window of exactly the period's length is legal;
# one second longer must raise.
feb_len = periods.period_end(a27, periods.PERIOD_MONTH, 0) - a27
A["period0_length_days"] = feb_len // 86400
try:
    lo, hi = periods.window_bounds(a27, periods.PERIOD_MONTH, 0,
                                   0, feb_len)
    A["window_exact_period_length"] = [ISO(lo), ISO(hi)]
except ValueError as exc:
    A["window_exact_period_length"] = f"RAISED {exc}"
try:
    periods.window_bounds(a27, periods.PERIOD_MONTH, 0, 0,
                          feb_len + 1)
    A["window_one_second_too_long"] = "NOT RAISED (unexpected)"
except ValueError as exc:
    A["window_one_second_too_long"] = f"raised: {exc}"
facts["partA"] = A

# ------------------------------------------------------------------
# Part B -- engine apply path across the boundary
# ------------------------------------------------------------------
SK_SINK, SINK = _key(77777)
PROPOSER = "d4" * 48
FIRE_LEGS = {20: "1", 21: "10", 22: "0"}  # fire: pay 10 to recip 0


def run_case(name, anchor, steps, extra):
    """steps: list of (ts, expect_fire_period_or_None)."""
    sk, pk = _key(abs(hash(name)) % 100000 + 30000)
    balances = {pk: 10_000, SINK: 0, PROPOSER: 0}
    ch = Chain(balances)
    ch.legs = dict(FIRE_LEGS)
    ch.lm.rule_offers.accepted_clauses[(pk, PAYOUT_STREAM_INDEX)] = (
        "always (o20[t] = 1).")
    tx = install_tx(owner=pk, sk=sk, seq=0, recipients=[SINK],
                    period_kind=periods.PERIOD_MONTH,
                    anchor_ts=anchor, extra=extra)
    install_ts = anchor - 12 * 3600
    ch.block([tx], height=20, ts=install_ts)
    assert ch.accepted(tx), ch.receipt(tx)
    # NOTE: Chain.book re-restores fresh state objects per access;
    # always read the book state fresh after each block.
    rule_id = ch.book.get(pk).terms.rule_id
    rows = []
    height = 20
    for ts, expect in steps:
        height += 1
        fresh = ch.book.get(pk)
        due_before = clock_due_period(fresh, ts)
        sink_before = ch.bal[SINK]
        fires_before = fresh.fires
        ch.block([], height=height, ts=ts)
        after = ch.book.get(pk)
        rows.append({
            "ts": ISO(ts), "due_period_at_ts": due_before,
            "expected_fire_period": expect,
            "fires_delta": after.fires - fires_before,
            "sink_delta": ch.bal[SINK] - sink_before,
            "settlements": list(after.settlements),
            "period_index_after": after.period_index,
        })
    fin = ch.book.get(pk)
    return {"anchor": ISO(anchor), "rule_id": rule_id,
            "final_fires": fin.fires, "final_sink": ch.bal[SINK],
            "final_settlements": list(fin.settlements),
            "steps": rows}


cases = {}
cases["feb2027_anchor31"] = run_case(
    "feb2027", TS(2027, 1, 31),
    [(TS(2027, 1, 30, 23, 59, 59), None),
     (TS(2027, 1, 31), 0),
     (TS(2027, 2, 27, 23, 59, 59), None),
     (TS(2027, 2, 28), 1),
     (TS(2027, 2, 28, 0, 0, 1), None),
     (TS(2027, 3, 30, 23, 59, 59), None),
     (TS(2027, 3, 31), 2),
     (TS(2027, 4, 30), 3),
     (TS(2027, 5, 31), 4)],
    {"due": True, "max_fires": 10})
cases["feb2028_leap_anchor31"] = run_case(
    "feb2028", TS(2028, 1, 31),
    [(TS(2028, 1, 31), 0),
     (TS(2028, 2, 28, 23, 59, 59), None),
     (TS(2028, 2, 29), 1),
     (TS(2028, 3, 31), 2)],
    {"due": True, "max_fires": 10})
cases["end_period_on_boundary"] = run_case(
    "endidx", TS(2027, 1, 31),
    [(TS(2027, 1, 31), 0),
     (TS(2027, 2, 28), 1),
     (TS(2027, 3, 31), None),   # period 2 > end_period_index 1
     (TS(2027, 4, 30), None)],
    {"due": True, "end_period_index": 1})
facts["partB"] = cases

with open(os.path.join(LAB, "item6-facts.json"), "w") as fh:
    json.dump(facts, fh, indent=1)
print(json.dumps(facts, indent=1))
print("WROTE item6-facts.json")
