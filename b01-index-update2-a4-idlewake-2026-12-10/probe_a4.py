#!/usr/bin/env python3
"""A4 before/after probe. Usage: probe_a4.py <tree> ; JSON to stdout.
Engine-level via tests/test_payout_triggers.Chain (scripted legs, real
apply+sweep+book). Works on supp8 (before) and integrated tree (after);
after-only scenarios are gated on clock_retries existing."""
import json, os, sys
TREE = os.path.abspath(sys.argv[1])
sys.path.insert(0, TREE); sys.path.insert(0, os.path.join(TREE, "tests"))
os.chdir(TREE)
import test_payout_triggers as T
from consensus import periods
from consensus.payouts import (PayoutBook, PayoutTerms, PayoutShapeError,
    clock_due_period, validate_payout_shape)
JAN1, WEEK = T.JAN1, T.WEEK
ALICE, BOB, CAROL, PROPOSER = T.ALICE, T.BOB, T.CAROL, T.PROPOSER
HAS_A4 = "clock_retries" in PayoutTerms.__dataclass_fields__
out = {"tree": TREE, "has_a4": HAS_A4, "loadavg": os.getloadavg()}

def chain(balance=10000):
    return T.Chain({ALICE: balance, BOB: 0, CAROL: 0, PROPOSER: 0})

def install(ch, retries=None, balance_note=None):
    extra = {"due": True, "max_fires": 1000000}
    if retries is not None:
        extra["clock_retries"] = retries
    return ch.install_rule(ALICE, T.SK_ALICE, height=20, ts=JAN1 - 3600,
        recipients=[BOB], max_per_execution=10000, max_per_period=10000, period_kind=1,
        extra=extra)

def run_blocks(ch, specs, height0=21):
    """specs: list of (ts, legs_dict). Returns per-block evals/state."""
    rows = []
    for i, (ts, legs) in enumerate(specs):
        evals = {"n": 0}
        def fn(vals, legs=legs, evals=evals):
            evals["n"] += 1
            return dict(legs)
        ch.legs_fn = fn
        ch.block([], height=height0 + i, ts=ts)
        st = ch.book.get(ALICE)
        rows.append({"height": height0 + i, "ts_offset_s": ts - JAN1,
            "evals": evals["n"], "settlements": list(st.settlements),
            "records": len(st.records), "fires": st.fires,
            "bob": ch.bal[BOB], "alice": ch.bal[ALICE],
            "due_at_ts": clock_due_period(st, ts),
            "installed_period": getattr(st, "installed_period", "ABSENT"),
            "clock_attempts": getattr(st, "clock_attempts", "ABSENT")})
    return rows

REFUSE = {20: "1", 21: "20000", 22: "0", 37: "1"}   # leg > 10000 cap
PAY5K = {20: "1", 21: "5000", 22: "0", 37: "1"}

# 1. refusing due rule, retries default: 3 blocks period0 + 1 period1
ch = chain(); install(ch)
out["refuse_default"] = run_blocks(ch, [(JAN1, REFUSE), (JAN1 + 3600, REFUSE),
    (JAN1 + 7200, REFUSE), (JAN1 + WEEK, REFUSE)])

# 2. insufficient: signal, stays due, funded late fires same period
ch = chain(balance=100); install(ch)
rows = run_blocks(ch, [(JAN1, PAY5K), (JAN1 + 3600, PAY5K)])
ch.bal[ALICE] = 10000
rows += run_blocks(ch, [(JAN1 + 7200, PAY5K)], height0=23)
out["insufficient_then_funded"] = rows

# 3. horizon validation at install period 0 (now=JAN1)
def validate(end):
    kw = dict(owner=ALICE, max_per_execution=10000, max_per_period=10000,
        recipients=(BOB,), period_kind=periods.PERIOD_WEEK, anchor_ts=JAN1,
        due=True, end_period_index=end)
    try:
        validate_payout_shape(PayoutTerms(**kw), now_ts=JAN1); return "accepted"
    except PayoutShapeError as e:
        return f"refused: {e}"
out["validate_end_208"] = validate(208)
out["validate_end_209"] = validate(209)
if HAS_A4:
    def validate_retries(r):
        kw = dict(owner=ALICE, max_per_execution=10000, max_per_period=10000,
            recipients=(BOB,), period_kind=periods.PERIOD_WEEK, anchor_ts=JAN1,
            due=True, max_fires=10, clock_retries=r)
        try:
            validate_payout_shape(PayoutTerms(**kw), now_ts=JAN1); return "accepted"
        except PayoutShapeError as e:
            return f"refused: {e}"
    out["validate_retries"] = {str(r): validate_retries(r) for r in (-1, 0, 3, 4)}

    # 4. retries=2 always refusing: expect 3 evals period0, missed, period1 fresh
    ch = chain(); install(ch, retries=2)
    out["refuse_retries2"] = run_blocks(ch, [(JAN1, REFUSE), (JAN1 + 3600, REFUSE),
        (JAN1 + 7200, REFUSE), (JAN1 + 10800, REFUSE), (JAN1 + WEEK, REFUSE)])

    # 5. insufficient does not spend retry budget (retries=1):
    #    insuff, insuff, refuse(spends retry), refuse(missed)
    ch = chain(balance=100); install(ch, retries=1)
    rows = run_blocks(ch, [(JAN1, PAY5K), (JAN1 + 3600, PAY5K)])
    ch.bal[ALICE] = 10000
    rows += run_blocks(ch, [(JAN1 + 7200, REFUSE), (JAN1 + 10800, REFUSE),
        (JAN1 + 14400, REFUSE)], height0=23)
    out["insufficient_then_refuse_retries1"] = rows

    # 6. horizon backstop: installed pre-anchor (JAN1-3600), refusing;
    #    period 208 still due (missed), period 209 inert
    ch = chain(); install(ch)
    out["horizon_backstop"] = run_blocks(ch, [
        (JAN1 + 208 * WEEK, REFUSE), (JAN1 + 209 * WEEK, REFUSE)])

    # 7. record-cap interaction, engine level
    for nrec, legs, label in [(511, REFUSE, "cap511_refuse"),
                              (512, PAY5K, "cap512_conforming"),
                              (511, PAY5K, "cap511_conforming")]:
        ch = chain(); install(ch)
        st = ch.book.get(ALICE)
        for i in range(nrec):
            ch.book.settle(ALICE, f"submitted:e:{i}", 1, ts=JAN1 - 3600,
                           block=i, legs=[(BOB, 1)])
        out[label] = run_blocks(ch, [(JAN1, legs), (JAN1 + 3600, legs)])

    # 8. book level: missed form, root, snapshot/restore, old-row restore,
    #    rule-id stability at retries=0 vs retries=2, missed id bytes
    def terms(retries=0):
        return PayoutTerms(owner=ALICE, max_per_execution=10000,
            max_per_period=10000, recipients=(BOB,),
            period_kind=periods.PERIOD_WEEK, anchor_ts=JAN1, due=True,
            max_fires=1000000, clock_retries=retries)
    book = PayoutBook(); book.install(terms(), installed_ts=JAN1 - 3600)
    st = book.get(ALICE); root0 = book.root()
    book.settle_clock_missed(ALICE, f"clock:{st.terms.rule_id}:0", ts=JAN1)
    restored = PayoutBook.restore(book.snapshot_rows())
    out["book_missed"] = {
        "settlements": list(st.settlements), "records": len(st.records),
        "fires": st.fires, "due_period0": clock_due_period(st, JAN1),
        "due_period1": clock_due_period(st, JAN1 + WEEK),
        "root_changed": book.root() != root0,
        "restore_root_equal": restored.root() == book.root(),
        "payee_read": book.payments_to(BOB),
        "installed_period": st.installed_period,
        "missed_id_len": len(st.settlements[1]),
        "clock_id_len": len(st.settlements[0])}
    # old (supp8-shaped) row: strip A4 fields -> restores, id recomputes
    rows = book.snapshot_rows()
    for row in rows:
        for k in ("clock_retries", "installed_period", "clock_attempts",
                  "clock_attempts_period"):
            row.pop(k, None)
    try:
        old = PayoutBook.restore(rows)
        out["old_row_restore"] = {"ok": True,
            "installed_period": old.get(ALICE).installed_period,
            "due_period1": clock_due_period(old.get(ALICE), JAN1 + WEEK),
            "due_period209": clock_due_period(old.get(ALICE), JAN1 + 209 * WEEK)}
    except Exception as e:
        out["old_row_restore"] = {"ok": False, "error": repr(e)}
    out["rule_id_retries0"] = terms(0).rule_id
    out["rule_id_retries2_differs"] = terms(2).rule_id != terms(0).rule_id
    # growth bound arithmetic: ids per missed period, max periods
    out["missed_growth"] = {"ids_per_period": 2,
        "bytes_per_period_ids_only": len(st.settlements[0]) + len(st.settlements[1]),
        "max_due_periods_installed0": 209}
print(json.dumps(out, indent=1, default=str))
