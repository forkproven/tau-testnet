"""Cheap probe: payee completeness gaps + field-addition sizes + index pricing.
Read-only against tree-combined; imports its payouts module."""
import sys, json, copy
sys.path.insert(0, "/home/hatch/workspace/audit-tau/b01-index-update2-2026-12-10/tree-combined")
from consensus.payouts import (PayoutBook, PayoutTerms, verify_payment_proof,
                               _records_root, _records_payload, canonical_json_bytes)

def H(c): return c * 96
ALICE, CAROL, BOB, DAVE = H("a"), H("c"), H("b"), H("d")
def terms(owner, recips, seq=1):
    return PayoutTerms(owner=owner, max_per_execution=100000, max_per_period=100000,
                       recipients=tuple(recips), period_kind=1, anchor_ts=0,
                       sequence_number=seq, due=True)

book = PayoutBook()
book.install(terms(ALICE, [BOB, DAVE]))
book.install(terms(CAROL, [BOB]))
# Alice pays BOB 500 (block21), then DAVE only 700 (block22, no BOB leg),
# Carol pays BOB 300 (block23). Skip record with no legs (block24).
book.settle(ALICE, "clock:%s:1" % book.get(ALICE).terms.rule_id, 500, ts=10, block=21, legs=[(BOB,500)])
book.settle(ALICE, "submitted:%s:inv-dave" % H("e"), 700, ts=20, block=22, legs=[(DAVE,700)])
book.settle(CAROL, "clock:%s:1" % book.get(CAROL).terms.rule_id, 300, ts=30, block=23, legs=[(BOB,300)])
book.settle_clock_skip(ALICE, "clock:%s:2" % book.get(ALICE).terms.rule_id, ts=40, block=24)

page = book.payments_to_page(BOB, limit=100)
print("payee_entries", [(e["payer"][:4], e["block"], e["amount"]) for e in page["entries"]])
print("coverage", page["coverage"])
# Inclusion bundle for Alice->BOB only: does it exclude Carol->BOB or Alice->DAVE?
sid = book.get(ALICE).records[0]["id"]
bundle = book.payment_proof(ALICE, sid)
print("bundle_bytes", len(canonical_json_bytes(bundle)),
      "verifies", verify_payment_proof(bundle, book.root()),
      "row_records_count", bundle["row"]["records_count"])
print("bundle_mentions_carol_rule", CAROL in json.dumps(bundle),
      "bundle_mentions_dave_leg", DAVE in json.dumps(bundle))
# Full-rule reveal (all Alice records) DOES recompute records_root -> completeness
# within that one rule at that root; bundle alone (1 record, count=3) does not.
st = book.get(ALICE)
print("alice_records", len(st.records),
      "full_reveal_root_matches", _records_root(ALICE, st) == bundle["row"]["records_root"],
      "full_reveal_bytes", len(canonical_json_bytes(_records_payload(st.records))))
# Remove Carol: her BOB payment vanishes from read; coverage cannot distinguish.
root_before = book.root()
carol_sid = book.get(CAROL).records[0]["id"]
carol_bundle = book.payment_proof(CAROL, carol_sid)
book.remove(CAROL)
page2 = book.payments_to_page(BOB, limit=100)
print("after_remove_entries", [(e["payer"][:4], e["amount"]) for e in page2["entries"]],
      "coverage", page2["coverage"]["installed_rules"], page2["coverage"]["records_scanned"])
print("kept_carol_bundle_vs_old_root", verify_payment_proof(carol_bundle, root_before),
      "vs_new_root", verify_payment_proof(carol_bundle, book.root()))
# Empty indistinguishable: never-paid payee vs removed-rule payee shape
print("never_paid_entries", book.payments_to_page(H("f"), limit=100)["entries"])

# --- Field-addition canonical sizes (typical clock 1-leg record, block 6-digit) ---
base = {"id": "clock:" + "a"*64 + ":12", "block": 123456,
        "legs": [[BOB, 500]], "verdict": "paid", "held_delta": 0}
def sz(r): return len(canonical_json_bytes(r))
print("\nbase_record_bytes", sz(base))
adds = {
 "origin_kind_enum(1char key 'src':'c')": {"src": "c"},
 "origin_kind_word('origin':'clock')": {"origin": "clock"},
 "funding_source('fund':'free'/'held')": {"fund": "held"},
 "gross('gross':500000)": {"gross": 500000},
 "block_ts('ts':1767225600)": {"ts": 1767225600},
 "executor_96hex": {"executor": H("e")},
 "fee_beneficiary_96hex+fee": {"fee_to": H("9"), "fee": 10},
 "period_index": {"period": 12},
}
for name, extra in adds.items():
    r = dict(base); r.update(extra)
    print(f"add {name}: +{sz(r)-sz(base)} B/record, x512/rule +{(sz(r)-sz(base))*512} B, x4096x512 +{(sz(r)-sz(base))*512*4096/1e6:.1f} MB")
# leg-kind per leg: [recipient, amount, kind] vs [recipient, amount]
for nlegs in (1, 4):
    r = dict(base); r["legs"] = [[BOB, 500]]*nlegs
    r2 = dict(base); r2["legs"] = [[BOB, 500, 0]]*nlegs
    r3 = dict(base); r3["legs"] = [[BOB, 500, "pay"]]*nlegs
    print(f"leg_kind_int {nlegs}legs +{sz(r2)-sz(r)} B; leg_kind_word +{sz(r3)-sz(r)} B")
# recipient index instead of address (already known at install): leg [idx, amount]
r = dict(base); r["legs"] = [[0, 500]]
print("leg_by_index_instead_of_address", sz(r), "vs base", sz(base), "delta", sz(r)-sz(base))
# unknown field stripped by canonical payload -> uncommitted today
r = dict(base); r["ts"] = 1767225600; r["origin"] = "clock"
print("payload_strips_unknown", _records_payload([r])[0] == base)

# --- Index-design pricing arithmetic ---
print("\ndeclared_index_entries_worst", 4096*8, "typical_1recip", 4096)
entry_decl = {"payee": BOB, "owner": ALICE, "rule_id": "a"*64}
print("declared_entry_canonical_B", sz(entry_decl),
      "worst_book_MB", sz(entry_decl)*4096*8/1e6, "typical_MB", sz(entry_decl)*4096/1e6)
subroot = {"root": "a"*64, "count": 512, "total": 16777215}
print("per_recipient_subroot_entry_B", sz(subroot),
      "per_rule_8recip_B", sz(subroot)*8, "book_worst_MB", sz(subroot)*8*4096/1e6)
leg_entry = {"payee": BOB, "owner": ALICE, "rule_id": "a"*64, "index": 511, "block": 123456, "amount": 500}
print("per_leg_index_entry_B", sz(leg_entry),
      "worst_4096x512x4legs_GB", sz(leg_entry)*4096*512*4/1e9,
      "typical_4096entries_MB", sz(leg_entry)*4096/1e6)
# unbounded retention arithmetic (records never pruned, no cap): per rule-year
for label, rec_b, per_year in [("weekly clock typical 244B",244,52),("daily clock typical 244B",244,365),
                               ("busy arrival/submitted 10/day 286B",286,3650),("meter-max clock share",244,0)]:
    if per_year: print(f"unbounded {label}: {rec_b*per_year} B/rule/year (+key ~77-237B each)")
print("unbounded full-book clock at meter 256/blk 30s: records B/yr",
      256*2880*365*244/1e9, "GB/yr typical; worst-clock 587B:", 256*2880*365*587/1e9, "GB/yr")
print("cap512 generation ceiling: records max", 4096*512, "example-shape row book GB ~0.76, worst ~2.08 (consolidated 16.2)")
