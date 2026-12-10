"""Probe for the P0/P1 closures, book level, tree-combined.

Run from the tree root with venv314-twonode. Measures: payee page
slice-before-build vs the old build-all-then-slice shape at the
256x512 sample; submitted-id canonical expansion at the charset
bound vs control characters; pacing wrap arithmetic; monthly
horizon 299 vs 208; renewal carry-over; meter composition.
"""
import os
import statistics
import sys
import time

sys.path.insert(0, os.getcwd())  # run from the tree root

from consensus import periods
from consensus.payouts import (
    MAX_BV24_VALUE, PayoutBook, PayoutEvalMeter, PayoutShapeError,
    PayoutTerms, canonical_json_bytes, clock_due_period,
    clock_settlement_id, encode_payments_cursor, pacing_feed_overflows,
    parse_payout_execute, validate_payout_shape,
)

B = "bb" * 48
C = "cc" * 48
JAN1 = 1767225600  # 2026-01-01 UTC


def median_time(fn, reps=5):
    times = []
    for _ in range(reps):
        t0 = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


print("== 1. payee page: slice-before-build vs build-all (256x512, all hit)")
book = PayoutBook()
for i in range(256):
    owner = f"{i:04x}" * 24
    state = book.install(PayoutTerms(
        owner=owner, max_per_execution=1000, max_per_period=100000,
        recipients=(B, C), period_kind=1, anchor_ts=JAN1,
        sequence_number=1))
    state.records = [{
        "id": f"submitted:{C}:inv-{j}", "block": j,
        "legs": [[B, 100]], "verdict": "paid", "held_delta": 0}
        for j in range(512)]
book.root()  # warm root cache, as in the audit's warm measurement
old = median_time(lambda: book.payments_to(B)[:100])
new = median_time(lambda: book.payments_to_page(B, limit=100))
absent = median_time(lambda: book.payments_to_page(C, limit=100))
print(f"old build-all page100 : {old:.3f} s")
print(f"new slice page100     : {new:.3f} s  ({old / new:.1f}x faster)")
print(f"absent payee page100  : {absent:.3f} s")
print(f"4096x512 arithmetic   : old ~{old * 16:.1f} s/page, "
      f"new ~{new * 16:.2f} s/page")
assert book.payments_to_page(B, limit=100)["entries"] == \
    book.payments_to(B)[:100]

print("\n== 2. submitted id canonical bytes (record + key copies)")
for label, raw in [("128 printable, no quote/backslash", "x" * 128),
                   ("128 control chars (now refused)", "\x01" * 128)]:
    key = f"submitted:{C}:{raw}"
    print(f"{label}: key canonical {len(canonical_json_bytes(key))} B, "
          f"record id canonical {len(canonical_json_bytes(raw))} B")
try:
    parse_payout_execute({"owner": B, "settlement_id": "\x01" * 128,
                          "gross": 1})
    print("control id ACCEPTED (unexpected)")
except PayoutShapeError as exc:
    print(f"control id refused: {exc}")

print("\n== 3. pacing overflow-refuse")
spent, gross = (1 << 24) - 100, 200
print(f"spent={spent} gross={gross}: bv[24] sum wraps to "
      f"{(spent + gross) % (1 << 24)} (guard i26+i1<=150 would pass); "
      f"overflow-refuse={pacing_feed_overflows(spent, gross)}")
print(f"spent={spent} gross=99: sum exact {spent + 99}, "
      f"overflow-refuse={pacing_feed_overflows(spent, 99)}")

print("\n== 4. horizon per kind")
for kind, name in [(periods.PERIOD_DAY, "day"), (periods.PERIOD_WEEK, "week"),
                   (periods.PERIOD_MONTH, "month")]:
    for end in (208, 209, 299, 300):
        terms = PayoutTerms(
            owner=B, max_per_execution=100, max_per_period=100,
            recipients=(C,), period_kind=kind, anchor_ts=JAN1,
            due=True, end_period_index=end)
        try:
            validate_payout_shape(terms, now_ts=JAN1)
            verdict = "accepted"
        except PayoutShapeError:
            verdict = "refused"
        print(f"{name:5s} end={end}: {verdict}")

print("\n== 5. renewal carry-over")
book2 = PayoutBook()
old_terms = PayoutTerms(
    owner=B, max_per_execution=1000, max_per_period=1500,
    recipients=(C,), period_kind=periods.PERIOD_MONTH, anchor_ts=JAN1,
    sequence_number=1, due=True, end_period_index=0)
book2.install(old_terms, installed_ts=JAN1)
book2.settle_clock(B, clock_settlement_id(old_terms.rule_id, 0), 100,
                   ts=JAN1, legs=[(C, 100)])
new_terms = PayoutTerms(
    owner=B, max_per_execution=1000, max_per_period=1500,
    recipients=(C,), period_kind=periods.PERIOD_MONTH, anchor_ts=JAN1,
    sequence_number=2, due=True, end_period_index=5)
renewed = book2.install(new_terms, installed_ts=JAN1 + 3600)
print(f"early renewal settlements: {renewed.settlements}")
print(f"due in paid period: {clock_due_period(renewed, JAN1 + 3600)}, "
      f"due next period: {clock_due_period(renewed, JAN1 + 31 * 86400)}")

print("\n== 6. meter composition")
meter = PayoutEvalMeter()
loop = sum(1 for _ in range(1000) if meter.try_loop())
sweep = sum(1 for _ in range(1000) if meter.try_sweep())
print(f"1000 loop attempts admitted {loop}, then 1000 sweep attempts "
      f"admitted {sweep}, total {meter.total_used} (cap 256)")

print("\n== 7. cursor cap")
longest = encode_payments_cursor(B, "ab" * 32, 4096 * 512)
print(f"longest issuable cursor: {len(longest)} hex chars (cap 462)")
print(f"bv24 max {MAX_BV24_VALUE}, 4-leg exec ceiling "
      f"{4 * MAX_BV24_VALUE}")
print("\nprobe ok")
