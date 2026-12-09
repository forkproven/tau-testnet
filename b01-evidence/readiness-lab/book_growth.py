#!/usr/bin/env python3
"""Readiness C3 (2026-12-09): cost of the payout book's per-block
consensus work as the book grows -- root(), snapshot_rows(),
restore(), and one evaluation-free sweep pass (owners walk +
clock_due_period per rule), timed against books of N rules built
with the K-05 tree's production consensus/payouts.py.

Each rule: distinct owner, clock trigger with end_period_index,
20 recorded settlement ids, held 500, drawn 250 -- the item5
post-install fact shape. 5 reps per N, median reported.
Lab only. Facts JSON written to book_growth.json.
"""
import json
import os
import statistics
import sys
import time

K05 = "/home/hatch/workspace/audit-tau/gap-widen-2026-12-07/b01-k05/tree"
sys.path.insert(0, K05)
os.chdir(K05)

from consensus.payouts import (  # noqa: E402
    PayoutBook, PayoutTerms, clock_due_period)

TS = 1796467200


def build(n):
    book = PayoutBook()
    for i in range(n):
        owner = "%096x" % (i + 1)
        terms = PayoutTerms(
            owner=owner, max_per_execution=10000, max_per_period=10000,
            recipients=(("%096x" % (i + 100000)),),
            period_kind=2, anchor_ts=1795564800,
            due=True, end_period_index=3)
        st = book.install(terms)
        st.period_index = 0
        st.held = 500
        st.held_drawn_total = 250
        for k in range(20):
            st.settlements.append(f"arrival:tx{i}-{k}")
    return book


def timed(fn, reps=5):
    vals = []
    for _ in range(reps):
        t0 = time.perf_counter()
        fn()
        vals.append(time.perf_counter() - t0)
    return statistics.median(vals)


out = {}
for n in (131, 300, 1000, 2000, 4096):
    book = build(n)
    root_s = timed(lambda: (setattr(book, "_root_cache", None),
                            book.root()))
    snap = book.snapshot_rows()
    snap_s = timed(lambda: book.snapshot_rows())
    restore_s = timed(lambda: PayoutBook.restore(snap))

    def sweep_pass():
        for owner in book.owners():
            clock_due_period(book.get(owner), TS)
    sweep_s = timed(sweep_pass)
    out[n] = {"root_s": root_s, "snapshot_rows_s": snap_s,
              "restore_s": restore_s, "sweep_pass_noeval_s": sweep_s,
              "rows": len(snap)}
    print(n, {k: (round(v, 4) if isinstance(v, float) else v)
              for k, v in out[n].items()})
json.dump(out, open(os.path.join(
    "/home/hatch/workspace/audit-tau/readiness-lab",
    "book_growth.json"), "w"), indent=1)
