"""Measured sizes for the payee-completeness build. Book level."""
import sys, time
sys.path.insert(0, "/home/hatch/workspace/audit-tau/b01-index-update2-2026-12-10/tree-combined")
from consensus.payouts import (PayoutBook, PayoutTerms,
    PayoutCompletenessTooLarge, canonical_json_bytes,
    verify_payee_completeness, _records_payload)

def H(c): return c * 96
def pk(n): return "%096x" % n
ALICE, CAROL, BOB, DAVE, EVE = H("a"), H("c"), H("b"), H("d"), H("e")
def terms(owner, recips, seq=1):
    return PayoutTerms(owner=owner, max_per_execution=100000,
        max_per_period=16000000, recipients=tuple(recips),
        period_kind=1, anchor_ts=0, sequence_number=seq, due=True)

# Typical small book (audit probe shape).
book = PayoutBook()
book.install(terms(ALICE, [BOB, DAVE])); book.install(terms(CAROL, [BOB]))
book.settle(ALICE, "clock:%s:1" % book.get(ALICE).terms.rule_id, 500,
            ts=10, block=21, legs=[(BOB, 500)], src="c", record_ts=1765000000)
book.settle(ALICE, "submitted:%s:inv-dave" % H("e"), 700, ts=20,
            block=22, legs=[(DAVE, 700)], src="s", record_ts=1765001000)
book.settle(CAROL, "clock:%s:1" % book.get(CAROL).terms.rule_id, 300,
            ts=30, block=23, legs=[(BOB, 300)], src="p",
            record_ts=1765002000)
for label, payee in (("typical_declared_paid", BOB),
                     ("typical_undeclared_absent", EVE)):
    b = book.payee_completeness(payee)
    print(label, len(canonical_json_bytes(b)),
          "verify", verify_payee_completeness(b, book.root()),
          "index_proof_nodes", len(b["declared_index"]["proof"]),
          "row_proof_nodes", len(b["row_proof"]))
print("declared_entry_bytes", len(canonical_json_bytes(
    book.declared_entries()[0])))
print("subroot_entry_bytes", len(canonical_json_bytes(
    book.payee_completeness(BOB)["rules"][0]["row"]
    ["recipient_subroots"][0])))
rec_old = {"id": "clock:x:1", "block": 123456,
           "legs": [[BOB, 500]], "verdict": "paid", "held_delta": 0}
rec_new = dict(rec_old, src="c", ts=1765000000)
print("record_bytes_old_new_delta",
      len(canonical_json_bytes(_records_payload([rec_old])[0])),
      len(canonical_json_bytes(_records_payload([rec_new])[0])),
      len(canonical_json_bytes(_records_payload([rec_new])[0]))
      - len(canonical_json_bytes(_records_payload([rec_old])[0])))

# One rule at the 512-record cap, worst submitted id shape,
# every record paying the payee: largest single-rule bundle.
big = PayoutBook(); big.install(terms(ALICE, [BOB] + [pk(i) for i in range(1, 8)]))
sid = "submitted:" + H("e") + ":" + "x" * 128
for i in range(512):
    big.settle(ALICE, sid + str(i % 10) + ":" + str(i), 16777215,
               ts=i * 86400, block=900000 + i,
               legs=[(BOB, 16777215)], src="s",
               record_ts=1765000000 + i)
t0 = time.time(); b = big.payee_completeness(BOB); t1 = time.time()
print("one_rule_512_worst_id_bundle", len(canonical_json_bytes(b)),
      "build_s", round(t1 - t0, 3),
      "verify", verify_payee_completeness(b, big.root()))

# Index at cap shape: 4,096 rules x 8 distinct recipients.
cap = PayoutBook()
for i in range(4096):
    cap.install(terms(pk(100000 + i),
                      [pk(200000 + i * 8 + j) for j in range(8)]))
t0 = time.time(); root, count = cap.declared_index(); t1 = time.time()
print("declared_index_cap_count", count, "root_s", round(t1 - t0, 3))
payee = pk(200000 + 2048 * 8)
b = cap.payee_completeness(payee)
print("cap_book_one_declaring_rule_bundle",
      len(canonical_json_bytes(b)),
      "verify", verify_payee_completeness(b, cap.root()),
      "index_proof_nodes", len(b["declared_index"]["proof"]))
b = cap.payee_completeness(pk(999999))
print("cap_book_absent_bundle", len(canonical_json_bytes(b)),
      "verify", verify_payee_completeness(b, cap.root()),
      "index_proof_nodes", len(b["declared_index"]["proof"]))

# Payee declared by every rule, no payments: bundle bound bites.
allb = PayoutBook()
for i in range(4096):
    allb.install(terms(pk(100000 + i), [BOB]))
try:
    b = allb.payee_completeness(BOB)
    print("declared_by_all_4096_bundle", len(canonical_json_bytes(b)))
except PayoutCompletenessTooLarge as exc:
    print("declared_by_all_4096", exc)
