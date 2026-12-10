"""Settlement-record probe, engine level (real apply_block).

One rule (due + on_arrival) settles three ways -- clock, arrival,
submitted -- and the payee reads each payment back by its own
address from book state, before and after a snapshot/restore
(restart) round trip and a DB-row round trip. Then: the record
cap fail-closed at book level, and the full-book (4,096 rules)
boot/read costs for the scale statement.

Run against the pristine supplement-5 tree it prints the before
state instead: settlement ids only, no records, no payee read.
"""
import importlib.util, json, os, statistics, sys, tempfile, time

tree = sys.argv[1]
sys.path.insert(0, tree)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tpt = load("tpt", tree + "/tests/test_payout_triggers.py")
tpa = load("tpa", tree + "/tests/test_payouts_apply.py")
from consensus import payouts as _payouts
from consensus.payouts import (
    PayoutBook, PayoutShapeError, PayoutTerms, canonical_json_bytes,
)
MAX_SETTLEMENT_RECORDS = getattr(_payouts, "MAX_SETTLEMENT_RECORDS", 512)
from consensus import periods

out = {"tree": tree}
from consensus.payouts import PayoutRuleState
out["has_records"] = "records" in PayoutRuleState.__dataclass_fields__
out["has_payments_to"] = hasattr(PayoutBook, "payments_to")

ALICE, BOB, CAROL, MALLORY = tpt.ALICE, tpt.BOB, tpt.CAROL, tpt.MALLORY
JAN1 = tpt.JAN1

ch = tpt.Chain({ALICE: 10_000, BOB: 0, CAROL: 0, MALLORY: 10_000,
                tpt.PROPOSER: 0})
terms = ch.install_rule(
    ALICE, tpt.SK_ALICE, height=20, ts=JAN1 - 3600,
    recipients=[BOB, CAROL], anchor_ts=JAN1,
    extra={"due": True, "on_arrival": True, "max_fires": 3})
out["rule_id"] = terms.rule_id
root_install = ch.book.root()

# 1. Clock: period 0 fires in block 21, leg 500 -> BOB (index 0).
ch.legs = {20: "1", 21: "500", 22: "0"}
ch.block([], height=21, ts=JAN1 + 3600)
out["after_clock"] = {
    "bob": ch.bal[BOB], "alice": ch.bal[ALICE],
    "settlements": list(ch.book.get(ALICE).settlements),
    "root_changed": ch.book.root() != root_install,
}
root_clock = ch.book.root()

# 2. Arrival: MALLORY credits ALICE 1000 in block 22; the route
# settles the same fixed 500 leg to BOB.
credit = tpt.transfer_tx(ALICE, 1000, tpt.SK_MALLORY, sender=MALLORY,
                         seq=0, tx_id="credit-1")
ch.block([credit], height=22, ts=JAN1 + 7200)
out["after_arrival"] = {
    "credit_accepted": ch.accepted(credit),
    "bob": ch.bal[BOB], "alice": ch.bal[ALICE],
    "settlements": list(ch.book.get(ALICE).settlements),
    "root_changed": ch.book.root() != root_clock,
}
root_arrival = ch.book.root()

# 3. Submitted: CAROL presents invoice-1 in block 23, legs
# 300 -> BOB, 200 -> CAROL (period total reaches the 1500 cap).
ch.legs = {20: "2", 21: "300", 22: "0", 23: "200", 24: "1"}
ex = tpa.execute_tx(settlement_id="invoice-1", gross=500)
ch.block([ex], height=23, ts=JAN1 + 10800)
out["after_submitted"] = {
    "accepted": ch.accepted(ex), "receipt": ch.receipt(ex),
    "bob": ch.bal[BOB], "carol": ch.bal[CAROL], "alice": ch.bal[ALICE],
    "settlements": list(ch.book.get(ALICE).settlements),
    "root_changed": ch.book.root() != root_arrival,
}

state = ch.book.get(ALICE)
if out["has_records"]:
    out["records"] = state.records
    out["payments_to_bob"] = ch.book.payments_to(BOB)
    out["payments_to_carol"] = ch.book.payments_to(CAROL)
    out["payments_to_mallory"] = ch.book.payments_to(MALLORY)
    out["record_bytes_each"] = [
        len(canonical_json_bytes(r)) for r in state.records]

    # Restart parity: snapshot rows -> restore, root + reads equal.
    rows = ch.book.snapshot_rows()
    restored = PayoutBook.restore(rows)
    out["restart"] = {
        "root_equal": restored.root() == ch.book.root(),
        "bob_read_equal": restored.payments_to(BOB)
        == ch.book.payments_to(BOB),
        "records_equal": restored.get(ALICE).records == state.records,
    }

    # DB-row round trip + facade payee read + getpayouts command.
    import config, db
    tmp = tempfile.mkdtemp(prefix="b01-record-db-")
    config.STRING_DB_PATH = os.path.join(tmp, "probe.db")
    db._db_conn = None
    db.init_db()
    with db._db_lock, db._db_conn:
        db._write_payout_rows({"rows": rows})
    loaded = db.load_payout_state()
    from_db = PayoutBook.restore(loaded)
    from consensus.facade import TipAdmissionView
    view = TipAdmissionView()
    facade_bob = view.get_payout_payments(BOB)
    import commands.getpayouts as gp
    cmd = json.loads(gp.execute(f"getpayouts {BOB}", None))
    out["db_round_trip"] = {
        "root_equal": from_db.root() == ch.book.root(),
        "facade_bob": facade_bob,
        "facade_matches_book": facade_bob == ch.book.payments_to(BOB),
        "command_payments_received":
            cmd["data"]["payments_received"] if "data" in cmd else cmd,
        "command_semantics":
            cmd["data"]["semantics"] if "data" in cmd else None,
    }

    # Skip + refund records carry their verdict, no legs for skip.
    sk = PayoutBook()
    sk.install(PayoutTerms(
        owner=ALICE, max_per_execution=1000, max_per_period=1500,
        recipients=(BOB,), period_kind=periods.PERIOD_WEEK,
        anchor_ts=JAN1, due=True, max_fires=4))
    sk.settle_clock_skip(ALICE, "clock:r:0", ts=JAN1, block=21)
    sk.settle_clock(ALICE, "clock:r:1", 300, ts=JAN1, block=22,
                    legs=[(BOB, 300)], verdict="refund")
    out["skip_refund_records"] = sk.get(ALICE).records

    # Record cap, fail-closed, book level: 512 settlements settle,
    # the 513th is refused named; nothing is forgotten and the
    # pays-once key of the first id still refuses its replay.
    cap_book = PayoutBook()
    cap_terms = PayoutTerms(
        owner=ALICE, max_per_execution=10**9, max_per_period=10**12,
        recipients=(BOB,), period_kind=periods.PERIOD_WEEK,
        anchor_ts=JAN1)
    cap_book.install(cap_terms)
    for i in range(MAX_SETTLEMENT_RECORDS):
        sid = f"submitted:{CAROL}:inv-{i}"
        cap_book.check_execution(ALICE, sid, [(BOB, 1)], ts=JAN1)
        cap_book.settle(ALICE, sid, 1, ts=JAN1, block=100 + i,
                        legs=[(BOB, 1)])
    cap = {"records": len(cap_book.get(ALICE).records),
           "settlements_kept": len(cap_book.get(ALICE).settlements),
           "row_bytes_at_cap": len(canonical_json_bytes(
               cap_book.snapshot_rows()[0]))}
    try:
        cap_book.check_execution(
            ALICE, f"submitted:{CAROL}:inv-512", [(BOB, 1)], ts=JAN1)
        cap["check_513"] = "allowed"
    except PayoutShapeError as e:
        cap["check_513"] = f"refused: {e}"
    try:
        cap_book.settle(ALICE, "arrival:late", 1, ts=JAN1, block=999,
                        legs=[(BOB, 1)])
        cap["settle_513"] = "allowed"
    except PayoutShapeError as e:
        cap["settle_513"] = f"refused: {e}"
    try:
        cap_book.check_execution(
            ALICE, f"submitted:{CAROL}:inv-0", [(BOB, 1)], ts=JAN1)
        cap["replay_first"] = "allowed"
    except PayoutShapeError as e:
        cap["replay_first"] = f"refused: {e}"
    cap["records_after_refusals"] = len(cap_book.get(ALICE).records)
    cap["bob_payments_read"] = len(cap_book.payments_to(BOB))
    out["record_cap"] = cap

    # Scale: a full book, 4,096 rules, one record each.
    full = PayoutBook()
    for i in range(4096):
        owner = f"{i + 1:096x}"
        full.install(PayoutTerms(
            owner=owner, max_per_execution=1000, max_per_period=1500,
            recipients=(BOB,), period_kind=periods.PERIOD_WEEK,
            anchor_ts=JAN1, due=True, max_fires=4))
        full.settle(owner, f"clock:{full.get(owner).terms.rule_id}:0",
                    500, ts=JAN1, block=21, legs=[(BOB, 500)])
    rows_full = full.snapshot_rows()
    snap_bytes = len(canonical_json_bytes(rows_full))

    def timed(fn, n=3):
        vals = []
        for _ in range(n):
            t0 = time.perf_counter()
            r = fn()
            vals.append(time.perf_counter() - t0)
        return r, round(statistics.median(vals), 4)

    restored_full, t_restore = timed(lambda: PayoutBook.restore(rows_full))
    _root, t_root = timed(lambda: restored_full.root())
    # root() caches; measure a cold root on a fresh restore.
    def cold_root():
        return PayoutBook.restore(rows_full).root()
    _r, t_cold_root = timed(cold_root)
    pays, t_payee_scan = timed(lambda: full.payments_to(BOB))
    from consensus.payouts import clock_due_period
    def due_scan():
        return sum(1 for o in full.owners()
                   if clock_due_period(full.get(o), JAN1) is not None)
    due_n, t_due_scan = timed(due_scan)
    out["scale_full_book"] = {
        "rules": len(full), "snapshot_bytes": snap_bytes,
        "restore_s_median": t_restore,
        "root_cached_s_median": t_root,
        "restore_plus_cold_root_s_median": t_cold_root,
        "payee_scan_s_median": t_payee_scan,
        "payee_entries": len(pays),
        "due_scan_s_median": t_due_scan, "due_after_settle": due_n,
        "loadavg": [round(x, 2) for x in os.getloadavg()],
    }

print(json.dumps(out, indent=1, default=str))
