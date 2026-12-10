#!/usr/bin/env python3
"""Tau B01 P0: horizon/renewal + representability probes, book level.
Read-only against tree-combined; run with PYTHONDONTWRITEBYTECODE=1."""
import json, sys, time
sys.path.insert(0, "/home/hatch/workspace/audit-tau/b01-index-update2-2026-12-10/tree-combined")
from consensus import periods
from consensus.payouts import (PayoutBook, PayoutTerms, PayoutShapeError,
    validate_payout_shape, clock_due_period, clock_settlement_id,
    payout_values, MAX_CLOCK_HORIZON_PERIODS, MAX_SETTLEMENT_RECORDS)
from consensus.serialization import canonical_json

OWNER = "aa" * 48; BOB = "bb" * 48
ANCHOR = 946684800  # 2000-01-31? no: 2000-01-01 UTC; only spacing matters
M = 1 << 24; MAX24 = M - 1

def terms(**kw):
    d = dict(owner=OWNER, max_per_execution=1000, max_per_period=1000,
             recipients=(BOB,), period_kind=periods.PERIOD_MONTH,
             anchor_ts=ANCHOR, sequence_number=0, due=True,
             end_period_index=208)
    d.update(kw); return PayoutTerms(**d)

def snap_bytes(book): return len(canonical_json(book.snapshot_rows()))

print("== 1. horizon install gate (monthly, install period 0) ==")
for end in (208, 209, 299, 4799):
    try:
        validate_payout_shape(terms(end_period_index=end), now_ts=ANCHOR)
        print(f"  end_period_index={end}: ACCEPTED (firings if dense: {end+1})")
    except PayoutShapeError as e:
        print(f"  end_period_index={end}: REFUSED: {e}")
# max_fires / max_total end conditions bypass install gate, backstop in due
for kw in (dict(end_period_index=None, max_fires=300),
           dict(end_period_index=None, max_total=10**9)):
    t = terms(**kw); validate_payout_shape(t, now_ts=ANCHOR)
    b = PayoutBook(); b.install(t, installed_ts=ANCHOR)
    ts209 = periods.period_start(ANCHOR, periods.PERIOD_MONTH, 209)
    ts208 = periods.period_start(ANCHOR, periods.PERIOD_MONTH, 208)
    print(f"  {kw}: install ACCEPTED; due@208={clock_due_period(b.get(OWNER), ts208)} "
          f"due@209={clock_due_period(b.get(OWNER), ts209)} (backstop inert)")

print("\n== 2. ids/storage growth per rule, N clock periods ==")
print("   shapes: paid(1 leg,record+id) / missed(clock+missed ids,no record)"
      " / insufficient(1 id,no record) / skip(record+id)")
for N in (209, 300, 512, 600):
    row = {}
    for shape in ("paid", "missed", "insufficient", "skip"):
        b = PayoutBook(); t = terms(end_period_index=None, max_fires=10**9)
        b.install(t, installed_ts=ANCHOR); st = b.get(OWNER)
        # bypass horizon backstop for measurement: clear installed_period
        st.installed_period = None
        refused = None
        for p in range(N):
            ts = periods.period_start(ANCHOR, periods.PERIOD_MONTH, p)
            sid = clock_settlement_id(t.rule_id, p)
            try:
                if shape == "paid":
                    b.settle_clock(OWNER, sid, 1, ts=ts, block=p, legs=[(BOB, 1)])
                elif shape == "missed":
                    st.period_index = p; b.settle_clock_missed(OWNER, sid, ts=ts)
                elif shape == "insufficient":
                    b.record_clock_insufficient(OWNER, p, ts=ts)
                else:
                    b.settle_clock_skip(OWNER, sid, ts=ts, block=p)
            except PayoutShapeError as e:
                refused = f"refused@{p}: {e}"; break
        t0 = time.perf_counter(); root = b.root(); dt = time.perf_counter() - t0
        row[shape] = (len(st.settlements), len(st.records), snap_bytes(b), dt, refused)
    print(f"  N={N} periods:")
    for shape, (ids, recs, by, dt, refused) in row.items():
        print(f"    {shape:13s} ids={ids:5d} records={recs:4d} snapshot={by:8d} B"
              f" ({by/max(N,1):7.1f} B/period) root={dt*1000:6.1f} ms"
              + (f"  [{refused}]" if refused else ""))
    paid = row["paid"][2]
    print(f"    full book 4096 rules, paid shape: {paid*4096:,} B"
          f"  missed shape: {row['missed'][2]*4096:,} B")

print("\n== 3. renewal/reinstall at book level ==")
def fresh_paid(end=208, upto=208, seq=0):
    b = PayoutBook(); t = terms(end_period_index=end, sequence_number=seq)
    b.install(t, installed_ts=ANCHOR)
    for p in range(upto + 1):
        ts = periods.period_start(ANCHOR, periods.PERIOD_MONTH, p)
        b.settle_clock(OWNER, clock_settlement_id(t.rule_id, p), 1,
                       ts=ts, block=p, legs=[(BOB, 1)])
    return b, t

# 3a renew inside last paid period (208): double-pay?
b, t = fresh_paid()
ts208 = periods.period_start(ANCHOR, periods.PERIOD_MONTH, 208)
t2 = terms(end_period_index=208 + 208, sequence_number=1)
# note: end 416 vs install period 208 -> within horizon gate
validate_payout_shape(t2, now_ts=ts208)
b.install(t2, installed_ts=ts208)  # book-level replace (engine guards held/lock only)
st = b.get(OWNER)
print(f"  3a renew in period 208 (already paid under old rule): new rule_id!=old: {t2.rule_id != t.rule_id}, "
      f"records={len(st.records)} settlements={len(st.settlements)} fires={st.fires} "
      f"due@208={clock_due_period(st, ts208)} -> period 208 pays AGAIN (double-pay)")
print(f"     payee read after renewal: payments_to(BOB) entries={len(b.payments_to(BOB))} (archive gone from node)")

# 3b renew in first period past expiry (209): no gap, no double
b, t = fresh_paid()
ts209 = periods.period_start(ANCHOR, periods.PERIOD_MONTH, 209)
t2 = terms(end_period_index=209 + 208, sequence_number=1)
validate_payout_shape(t2, now_ts=ts209); b.install(t2, installed_ts=ts209)
print(f"  3b renew in period 209: due@209={clock_due_period(b.get(OWNER), ts209)} (fires, no gap/no double)")

# 3c renew late (211): gap
b, t = fresh_paid()
ts211 = periods.period_start(ANCHOR, periods.PERIOD_MONTH, 211)
t2 = terms(end_period_index=211 + 208, sequence_number=1)
validate_payout_shape(t2, now_ts=ts211); b.install(t2, installed_ts=ts211)
print(f"  3c renew in period 211: due@211={clock_due_period(b.get(OWNER), ts211)}; "
      f"periods 209,210 skipped, never caught up (gap=2)")

# 3d identical-terms reinstall: same rule_id, pays-once reset
b = PayoutBook(); t = terms(end_period_index=None, max_fires=10)
b.install(t, installed_ts=ANCHOR)
b.settle_clock(OWNER, clock_settlement_id(t.rule_id, 0), 1, ts=ANCHOR, block=0, legs=[(BOB, 1)])
print(f"  3d identical reinstall: due@0 before={clock_due_period(b.get(OWNER), ANCHOR)}", end="")
b.install(t, installed_ts=ANCHOR)
print(f" after={clock_due_period(b.get(OWNER), ANCHOR)} same rule_id, fires reset to {b.get(OWNER).fires}"
      f" -> same clock id pays again; submitted ids likewise wiped")
# submitted id replay across renewal
b.settle(OWNER, "submitted:exec:invoice-7", 1, ts=ANCHOR, block=1, legs=[(BOB, 1)])
b.install(t, installed_ts=ANCHOR)
print(f"     submitted invoice-7 already_settled after reinstall: "
      f"{b.get(OWNER).already_settled('submitted:exec:invoice-7')} (replayable)")

# 3e held>0 at book level (engine refuses replace/remove; book.install does not)
b = PayoutBook(); t = terms()
b.install(t, installed_ts=ANCHOR); st = b.get(OWNER); st.held = 300
b.install(terms(sequence_number=1, end_period_index=416), installed_ts=ts208)
print(f"  3e book.install with held=300: new held={b.get(OWNER).held} (vanishes at book level;"
      f" only engine guard existing.held>0 prevents it in apply)")
# held stuck past horizon: refund firing is clock verdict 2, due is None past horizon
b = PayoutBook(); t = terms(); b.install(t, installed_ts=ANCHOR)
b.get(OWNER).held = 300
print(f"     held=300 past horizon: due@209={clock_due_period(b.get(OWNER), ts209)}"
      f" -> clock refund firing inert; replace/remove refused while held>0 (engine);"
      f" only submitted held-source draw remains, if clause admits it")

# 3f counters reset: max_total authorization multiplies per renewal
b = PayoutBook(); t = terms(end_period_index=None, max_total=100)
b.install(t, installed_ts=ANCHOR)
b.settle_clock(OWNER, clock_settlement_id(t.rule_id, 0), 100, ts=ANCHOR, block=0, legs=[(BOB, 100)])
b.install(t, installed_ts=ANCHOR)
print(f"  3f max_total=100 fully spent, identical reinstall: total_spent={b.get(OWNER).total_spent}"
      f" fires={b.get(OWNER).fires} (authorization re-armed; owner-signed, but lock/destination"
      f" protection ends at expiry)")

print("\n== 4. representability: unbounded terms accepted ==")
for kw in (dict(max_per_execution=10**30, max_per_period=10**30),
           dict(end_period_index=None, max_total=10**30),
           dict(end_period_index=None, max_fires=10**30)):
    try:
        validate_payout_shape(terms(**kw), now_ts=ANCHOR)
        print(f"  { {k: str(v)[:14] for k, v in kw.items()} }: ACCEPTED")
    except Exception as e:
        print(f"  {kw}: {type(e).__name__}: {e}")
# anchor overflow
for anchor in (253402300799, 10**15, 10**20):  # 9999-12-31, far future, absurd
    try:
        validate_payout_shape(terms(anchor_ts=anchor), now_ts=ANCHOR)
        idx = periods.period_index_at(anchor, periods.PERIOD_MONTH, ANCHOR)
        print(f"  anchor_ts={anchor}: shape ok, period_index_at={idx}")
    except Exception as e:
        print(f"  anchor_ts={anchor}: {type(e).__name__}: {e}")
# daily anchor huge: arithmetic only
print(f"  daily anchor 10^20 period_index_at(now)="
      f"{periods.period_index_at(10**20, periods.PERIOD_DAY, ANCHOR)}")

print("\n== 5. feed wrap (bv[24] clause view = value mod 2^24) ==")
t = terms()
vals = payout_values({2: str(M + 5000), 5: "0"}, t, executor="00"*48,
                     gross=M + 100, trigger_kind=2, period_index=3,
                     settled_in_period=M - 100, firings=7, total_paid=10**12,
                     held_balance=M, held_drawn_total=10**12)
for stream, name, raw in ((1, "i1 gross", M+100), (2, "i2 balance", M+5000),
                          (26, "i26 settled_in_period", M-100),
                          (31, "i31 held", M), (29, "i29 total_paid bv64", 10**12)):
    fed = vals[stream]; width = 64 if stream in (27, 29, 32) else 24
    print(f"  {name}: node feeds raw string {fed!r}; clause bv[{width}] sees {raw % (1<<width)}")
print(f"  max leg (bv24 output)={MAX24}; max 4-leg total={4*MAX24};"
      f" cap_per_execution above that is unreachable")

print("\n== 6. pacing guard wrap vs node caps (evidence-clause guard i26+i1<=150, leg=i1) ==")
def bv24(x): return x % M
for spent, gross, cap_exec, cap_period in (
        (M - 100, 200, 1000, 20_000_000),   # guard wraps, node caps loose
        (M - 100, 200, 150, 20_000_000),    # guard wraps, node exec cap binds
        (M - 100, 200, 1000, 150),          # guard wraps, node period cap binds
        (100, 200, 1000, 1000)):            # no wrap: guard refuses
    guard = bv24(bv24(spent) + bv24(gross)) <= 150
    b = PayoutBook(); tt = terms(max_per_execution=cap_exec, max_per_period=cap_period)
    b.install(tt, installed_ts=ANCHOR); st = b.get(OWNER)
    st.period_index = 0; st.spent_in_period = spent
    try:
        total = b.check_execution(OWNER, "submitted:e:x", [(BOB, gross)], ts=ANCHOR)
        node = f"node ACCEPTS leg total={total}"
    except PayoutShapeError as e:
        node = f"node REFUSES: {e}"
    print(f"  spent={spent} gross={gross} cap_exec={cap_exec} cap_period={cap_period}:"
          f" clause guard bv24 sum={bv24(bv24(spent)+bv24(gross))} passes={guard}; {node}")
# spent exactly 2^24: i26 feed wraps to 0, pacing resets
print(f"  spent=2^24 exactly: i26 clause view={bv24(M)} (pacing counter reads as fresh period)")
# held exactly 2^24: refund clause i31>0 false
print(f"  held=2^24 exactly: i31 clause view={bv24(M)} (evidence clause: i31=0 -> skip verdict,"
      f" refund never fires; held={M} stuck behind replace/remove refusal)")
print(f"  held=2^24+5: i31 view={bv24(M+5)} (refund leg=i31 pays 5, {M} remains)")

print("\n== 7. clause arithmetic wrap: shipped percentage template (mul-first) ==")
for gross in (1000, 100_000, 838_861, 1_000_000, MAX24):
    tmpl = bv24(bv24(gross) * 20) // 100          # TEMPLATE_PERCENTAGE_ROUTE_CLAUSE 20%
    decomp = (gross // 100) * 20 + ((gross % 100) * 20) // 100  # evidence-clause form
    print(f"  gross={gross:9d}: template leg={tmpl:9d} intended 20%={gross//5:9d}"
          f" division-first leg={decomp:9d}")
print(f"  mul-first 20% exact only while gross*20<2^24 i.e. gross<={MAX24//20}")

print("\n== 8. how spent/held reach >2^24 under node caps (book level) ==")
b = PayoutBook(); tt = terms(max_per_execution=4*MAX24, max_per_period=10**12)
b.install(tt, installed_ts=ANCHOR)
legs = [(BOB, MAX24)] * 4
total = b.check_execution(OWNER, "submitted:e:big", legs, ts=ANCHOR)
b.settle(OWNER, "submitted:e:big", total, ts=ANCHOR, block=1, legs=legs)
print(f"  one execution, 4 max legs: total={total} spent_in_period={b.get(OWNER).spent_in_period}"
      f" i26 clause view={bv24(total)}")
print(f"  records cap {MAX_SETTLEMENT_RECORDS} x max total {4*MAX24} = max held/spent scale"
      f" {MAX_SETTLEMENT_RECORDS*4*MAX24:,} (>>2^24, <<2^64: i29/i32 bv64 safe)")
print("\nDONE")
