import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "tree"))
from consensus.payouts import (PayoutBook, PayoutTerms, clock_due_period,
    clock_settlement_id, insufficient_settlement_id, MAX_SETTLEMENT_RECORDS)
def pk(n): return f"{n:096x}"
ALICE, BOB = pk(0xA11CE), pk(0xB0B)
def terms(owner, seq=0):
    return PayoutTerms(owner=owner, max_per_execution=10**9,
        max_per_period=10**12, recipients=(BOB,), anchor_ts=0,
        sequence_number=seq, due=True, max_fires=10**6)
out = {}
book = PayoutBook(); book.install(terms(ALICE))
st = book.get(ALICE); rid = st.terms.rule_id
out["due_before"] = clock_due_period(st, 100)
root0 = book.root()
out["signal_first"] = book.record_clock_insufficient(ALICE, 0, ts=100)
out["signal_second_same_period"] = book.record_clock_insufficient(ALICE, 0, ts=100)
out["settlements"] = list(st.settlements)
out["records_after_signal"] = len(st.records)
out["fires"] = st.fires; out["total_spent"] = st.total_spent
out["due_after_signal"] = clock_due_period(st, 100)
out["root_changed_by_signal"] = book.root() != root0
out["payee_read_after_signal"] = book.payments_to(BOB)
# restart parity
restored = PayoutBook.restore(book.snapshot_rows())
out["restore_root_equal"] = restored.root() == book.root()
out["restore_signal_present"] = (
    insufficient_settlement_id(rid, 0) in restored.get(ALICE).settlements)
out["restore_due"] = clock_due_period(restored.get(ALICE), 100)
# funded firing settles late in same period, after signal
book.settle_clock(ALICE, clock_settlement_id(rid, 0), 5000, ts=100,
                  block=23, legs=[(BOB, 5000)])
out["due_after_funded_fire"] = clock_due_period(st, 100)
out["records_after_fire"] = [(r["id"], r["verdict"]) for r in st.records]
out["payee_read_after_fire"] = [
    (e["amount"], e["block"], e["verdict"]) for e in book.payments_to(BOB)]
# cap-slot preservation: 511 records, signal, funded settle = 512th
cap = PayoutBook(); cap.install(terms(ALICE))
for i in range(MAX_SETTLEMENT_RECORDS - 1):
    cap.settle(ALICE, f"submitted:e:{i}", 1, ts=100, block=i, legs=[(BOB, 1)])
out["cap_records_before"] = len(cap.get(ALICE).records)
out["cap_signal"] = cap.record_clock_insufficient(ALICE, 0, ts=100)
out["cap_records_after_signal"] = len(cap.get(ALICE).records)
cap.settle_clock(ALICE, clock_settlement_id(cap.get(ALICE).terms.rule_id, 0),
                 5000, ts=100, block=999, legs=[(BOB, 5000)])
out["cap_records_after_funded_fire"] = len(cap.get(ALICE).records)
out["loadavg"] = os.getloadavg()
print(json.dumps(out, indent=1, default=str))
