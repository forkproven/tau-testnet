"""Meter-raise arithmetic inputs: book machinery at meter 128 vs 512.

Tau evaluation is NOT measured here (posted step measures are used
for that in REPORT.md); this measures the node-side sweep machinery
-- due scan, settle/record, root recompute, snapshot growth -- on a
full 4,096-rule book with every rule due, resident-text count held
at the proposed cap by construction (one shared clause shape).
"""
import bisect, json, os, statistics, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tree"))
from consensus.payouts import (PayoutBook, PayoutTerms, canonical_json_bytes,
    clock_due_period, clock_settlement_id)
def pk(n): return f"{n:096x}"
BOB = pk(0xB0B)
def full_book():
    book = PayoutBook()
    for i in range(4096):
        book.install(PayoutTerms(
            owner=pk(i + 1), max_per_execution=10**9,
            max_per_period=10**12, recipients=(BOB,), anchor_ts=0,
            sequence_number=i, due=True, max_fires=10**6))
    return book
def sweep(book, meter, ts=100, block=1):
    owners = book.owners(); cursor = book.sweep_cursor
    if cursor is not None:
        cut = bisect.bisect_right(owners, cursor)
        owners = owners[cut:] + owners[:cut]
    steps = 0; last = None; complete = True
    for owner in owners:
        st = book.get(owner)
        period = clock_due_period(st, ts)
        if period is None: continue
        if steps >= meter:
            complete = False; break
        steps += 1; last = owner
        book.settle_clock(owner, clock_settlement_id(st.terms.rule_id, period),
                          100, ts=ts, block=block, legs=[(BOB, 100)])
    book.set_sweep_cursor(None if complete else last)
    return steps
out = {}
for meter in (128, 512):
    sweep_times, root_times, scan_times = [], [], []
    for trial in range(5):
        book = full_book()
        t0 = time.perf_counter()
        due = sum(1 for o in book.owners()
                  if clock_due_period(book.get(o), 100) is not None)
        scan_times.append(time.perf_counter() - t0)
        rows_before = len(canonical_json_bytes(book.snapshot_rows()))
        t0 = time.perf_counter(); steps = sweep(book, meter)
        sweep_times.append(time.perf_counter() - t0)
        t0 = time.perf_counter(); book.root()
        root_times.append(time.perf_counter() - t0)
        rows_after = len(canonical_json_bytes(book.snapshot_rows()))
    out[f"meter_{meter}"] = {
        "due": due, "steps": steps,
        "due_scan_median_s": round(statistics.median(scan_times), 4),
        "sweep_settle_median_s": round(statistics.median(sweep_times), 4),
        "root_recompute_median_s": round(statistics.median(root_times), 4),
        "snapshot_rows_before_bytes": rows_before,
        "snapshot_rows_after_bytes": rows_after,
        "snapshot_growth_bytes": rows_after - rows_before,
        "growth_per_settlement_bytes": (rows_after - rows_before) / steps,
        "blocks_to_drain_4096": -(-4096 // meter),
        "attempts_per_day_at_2880_blocks": meter * 2880,
    }
# Posted step measures (consolidated design section 5/9/10) x meter.
posted = {"slowest_step_median_s": 0.0579,
          "evaluation_s_per_step_2_resident": 0.09,
          "worst_metered_block_128_s": 7.41,
          "p95_basis_block_128_s": 13.44}
out["posted_step_measures"] = posted
for meter in (128, 256, 512, 1024):
    out[f"arithmetic_meter_{meter}"] = {
        "slowest_median_x_meter_s": round(posted["slowest_step_median_s"] * meter, 2),
        "evaluation_x_meter_s": round(posted["evaluation_s_per_step_2_resident"] * meter, 2),
        "worst_block_scaled_s": round(posted["worst_metered_block_128_s"] * meter / 128, 2),
        "p95_basis_scaled_s": round(posted["p95_basis_block_128_s"] * meter / 128, 2),
        "delay_full_book_blocks": -(-4096 // meter),
        "delay_full_book_minutes_at_30s": round(-(-4096 // meter) * 0.5, 1),
    }
out["loadavg"] = os.getloadavg()
print(json.dumps(out, indent=1))
