#!/usr/bin/env python3
"""Lab probe: 8 internal points, forkproven B01, supplement-8 tree copy
with the small closures in fix.patch applied. Book/code level only;
no live node, no Tau step, no posting."""
import hashlib, json, math, os, resource, statistics, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
TREE = os.path.join(HERE, "tree")
sys.path.insert(0, TREE); os.chdir(TREE)

from consensus.payouts import (
    PayoutBook, PayoutTerms, PayoutShapeError, canonical_json_bytes,
    clock_settlement_id, insufficient_settlement_id,
    arrival_settlement_id, arrival_settlement_id_for_tx,
    submitted_settlement_id, legs_from_outputs, compute_rule_id,
    encode_payments_cursor, decode_payments_cursor,
    insufficient_signals, verify_payment_proof,
    MAX_CLOCK_STEPS_PER_BLOCK, MAX_PAYOUT_RULES, MAX_SETTLEMENT_RECORDS,
    _record_leaf, _records_root, _row_root_payload)
from block import compute_tx_hash

ANCHOR = 1_700_000_000
def owner(i): return "%096x" % (i + 1)
def med(fn, n=5):
    ts = []
    for _ in range(n):
        t0 = time.perf_counter(); r = fn(); ts.append(time.perf_counter() - t0)
    return r, statistics.median(ts)
print("loadavg", [round(x, 2) for x in os.getloadavg()],
      "python", sys.version.split()[0])

def clock_terms(o, r, **kw):
    d = dict(owner=o, max_per_execution=10**6, max_per_period=10**6,
             recipients=(r,), period_kind=0, anchor_ts=ANCHOR,
             due=True, max_fires=10**6)
    d.update(kw); return PayoutTerms(**d)

print("\n== P1 outcome readability (book level) ==")
book = PayoutBook(); O, R = owner(1), owner(2)
st = book.install(clock_terms(O, R)); rid = st.terms.rule_id
root0 = book.root()
book.settle_clock_skip(O, clock_settlement_id(rid, 3), ts=ANCHOR + 3*86400, block=41)
print("skip: records", st.records, "payee_read", book.payments_to(R),
      "root_changed", book.root() != root0)
print("insufficient first/second write:",
      book.record_clock_insufficient(O, 4, ts=ANCHOR + 4*86400),
      book.record_clock_insufficient(O, 4, ts=ANCHOR + 4*86400 + 60),
      "records", len(st.records), "payee_read", book.payments_to(R),
      "signals_helper", insufficient_signals(st.settlements))
root1, nrec, nset = book.root(), len(st.records), len(st.settlements)
for label, fn in [
    ("refused no-legs", lambda: book.check_execution(
        O, clock_settlement_id(rid, 5), [], ts=ANCHOR + 5*86400)),
    ("refused over-cap", lambda: book.check_execution(
        O, clock_settlement_id(rid, 5), [(R, 10**6 + 1)], ts=ANCHOR + 5*86400)),
    ("malformed leg index", lambda: legs_from_outputs(
        {20: "1", 21: "5", 22: "7"}, st.terms)),
    ("malformed leg count", lambda: legs_from_outputs({20: "9"}, st.terms)),
]:
    try:
        fn(); print(label, "NOT REFUSED?!")
    except PayoutShapeError as e:
        print(f"{label}: PayoutShapeError({e}) records {len(st.records)}=={nrec} "
              f"settlements {len(st.settlements)}=={nset} root_same {book.root() == root1}")

print("\n== P2 next-firing fee guarantee (arithmetic; fee order code-read) ==")
L, F = 5000, 20  # legs total; total_fee example, presenter-paid under fee_limit
print(f"clock: fee=0; balance==legs {L} fires, leaves 0; next period legs {L} "
      f"> balance 0 -> insufficient signal, stays due, re-stepped inside "
      f"{MAX_CLOCK_STEPS_PER_BLOCK}/block meter, no fee ever owed")
print(f"submitted presenter!=owner: owner balance==legs {L} settles, leaves 0, "
      f"presenter pays fee {F}; next execution needs owner re-funded {L} "
      f"and presenter fee {F} again -- no reserve is held for either")
print(f"submitted presenter==owner: balance {L+F-1} (legs+fee-1) -> legs check "
      f"passes, fee check fails, whole tx rejected, settlement id not "
      f"recorded (reusable); balance {L+F} settles, leaves 0")
print(f"arrival: crediting sender pays fee {F}; owner needs legs {L} covered "
      f"by balance incl. credit; shortfall -> no signal, credit stays whole, "
      f"that credit's route does not retry")

print("\n== P3 record-to-transaction binding ==")
book2 = PayoutBook(); st2 = book2.install(clock_terms(O, R))
tx_body = {"tx_type": "user_tx", "sender_pubkey": owner(9),
           "sequence_number": 7, "operations": {"1": [[owner(9), O, "101"]]}}
tx_exec = dict(tx_body); tx_exec["tx_id"] = compute_tx_hash(tx_body)
print("old derivation proposer(tx_id injected):",
      arrival_settlement_id(tx_exec["tx_id"]))
print("old derivation follower(body, no tx_id):", arrival_settlement_id("0"),
      " (index fallback)")
print("new derivation proposer:", arrival_settlement_id_for_tx(tx_exec))
print("new derivation follower:", arrival_settlement_id_for_tx(tx_body),
      "equal", arrival_settlement_id_for_tx(tx_exec)
      == arrival_settlement_id_for_tx(tx_body),
      "== arrival:+compute_tx_hash(body)",
      arrival_settlement_id_for_tx(tx_body)
      == "arrival:" + compute_tx_hash(tx_body))
tx_squat = dict(tx_body); tx_squat["tx_id"] = "credit-101"
print("sender-chosen tx_id ignored by new derivation:",
      arrival_settlement_id_for_tx(tx_squat)
      == arrival_settlement_id_for_tx(tx_body))
sid = arrival_settlement_id_for_tx(tx_body)
book2.settle(O, sid, 20, ts=ANCHOR, block=42, legs=[(R, 20)])
rec = st2.records[0]
print("record fields exactly:", sorted(rec), rec)
bundle = book2.payment_proof(O, sid)
print("proof verifies:", verify_payment_proof(bundle, book2.root()),
      "record_proof hashes", len(bundle["record_proof"]),
      "row_proof hashes", len(bundle["row_proof"]),
      "bundle canonical bytes", len(canonical_json_bytes(bundle)))
import copy
for label, mut in [("amount+1", lambda b: b["record"]["legs"][0].__setitem__(1, 21)),
                   ("block+1", lambda b: b["record"].__setitem__("block", 43)),
                   ("fee field added", lambda b: b["record"].__setitem__("fee", 999)),
                   ("tx position added", lambda b: b["record"].__setitem__("tx_index", 0))]:
    b = copy.deepcopy(bundle); mut(b)
    print(f"tamper {label}: verify={verify_payment_proof(b, book2.root())}")
print("submitted id form:", submitted_settlement_id(owner(9), "invoice-1"))
print("clock id form:", clock_settlement_id(rid, 3))

print("\n== P4 cursor format v1 byte-exact ==")
book3 = PayoutBook(); st3 = book3.install(clock_terms(O, R))
for k in range(250):
    book3.settle(O, submitted_settlement_id(owner(9), f"inv-{k}"), 1,
                 ts=ANCHOR, block=100 + k, legs=[(R, 1)])
page = book3.payments_to_page(R, limit=100)
cur = page["next_cursor"]; raw = bytes.fromhex(cur)
print("page1 entries", len(page["entries"]), "cursor hex chars", len(cur),
      "raw bytes", len(raw))
print("cursor raw:", raw.decode())
print("cursor hex:", cur)
print("decoded:", json.loads(raw), "offset roundtrip",
      decode_payments_cursor(cur, payee=R, state=book3.root()))
p2 = book3.payments_to_page(R, limit=100, cursor=cur)
p3 = book3.payments_to_page(R, limit=100, cursor=p2["next_cursor"])
print("pages", len(page["entries"]), len(p2["entries"]), len(p3["entries"]),
      "final cursor", p3["next_cursor"])
def expect(label, c, payee=R):
    try:
        book3.payments_to_page(payee, limit=100, cursor=c)
        print(label, "ACCEPTED?!")
    except PayoutShapeError as e:
        print(f"{label}: {e}")
d = json.loads(raw)
expect("old-format {payee,root,offset}",
       json.dumps({"payee": R, "root": book3.root(), "offset": 100},
                  sort_keys=True, separators=(",", ":")).encode().hex())
expect("offset tampered, chk stale",
       canonical_json_bytes({**d, "offset": 101}).hex())
expect("uppercase hex", cur.upper())
expect("0x prefix", "0x" + cur)
expect("extra key", canonical_json_bytes({**d, "x": 1}).hex())
expect("spaced json", json.dumps(d, sort_keys=True).encode().hex())
expect("foreign payee (valid chk)",
       encode_payments_cursor(owner(3), book3.root(), 100))
expect("stale state (valid chk)",
       encode_payments_cursor(R, "00" * 32, 100))
expect("offset beyond entries (valid chk)",
       encode_payments_cursor(R, book3.root(), 251))
expect("offset == entries (valid: empty page, null cursor)",
       encode_payments_cursor(R, book3.root(), 250))

print("\n== P5 total-live envelope, one table (canonical bytes) ==")
def make_book(n=4096, records=1, settled=1):
    b = PayoutBook()
    for i in range(n):
        s = b.install(clock_terms(owner(i), owner(9000 + i)))
        s.settlements = [f"clock:{s.terms.rule_id}:{k}" for k in range(settled)]
        s.records = [{"id": f"clock:{s.terms.rule_id}:{k}", "block": 100 + k,
                      "legs": [[owner(9000 + i), 500]], "verdict": "paid",
                      "held_delta": 0} for k in range(records)]
    return b
typical = make_book()
snap = canonical_json_bytes(typical.snapshot_rows())
print("typical full book snapshot rows canonical bytes:", len(snap),
      "rows", len(typical.snapshot_rows()),
      "sentinel row bytes", len(canonical_json_bytes(
          typical.snapshot_rows()[-1])))
root_typ, t_root_typ = med(lambda: (setattr(typical, "_root_cache", None),
                                    typical.root())[1])
print(f"typical full-book cold root median {t_root_typ:.4f}s root {root_typ}")
print("rss after typical book MB:",
      round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
one = make_book(n=1, records=512, settled=0)
s1 = one.get(owner(0))
s1.settlements = [submitted_settlement_id(owner(7), f"invoice-{k}")
                  for k in range(512)]
row = one.snapshot_rows()[0]
row_b = len(canonical_json_bytes(row))
print("one rule at record+submitted cap row bytes:", row_b,
      "x4096 =", row_b * 4096)
for part in ("settlements", "records", "recipients"):
    print(f"  {part}: {len(canonical_json_bytes(row[part]))} B/rule, "
          f"x4096 = {len(canonical_json_bytes(row[part])) * 4096}")
terms_only = {k: v for k, v in row.items()
              if k not in ("settlements", "records")}
print("  terms+counters:", len(canonical_json_bytes(terms_only)), "B/rule")
# per-rule root hashing inputs at cap: record leaves + settlement keys
leaf_in = sum(len(canonical_json_bytes(
    {"owner": owner(0), "rule_id": s1.terms.rule_id, "index": i,
     "record": r})) for i, r in enumerate(s1.records))
key_in = sum(len(canonical_json_bytes(k)) for k in s1.settlements)
_, t_rec_root = med(lambda: _records_root(owner(0), s1))
print(f"cap rule record-leaf hash inputs {leaf_in} B, settlement-key hash "
      f"inputs {key_in} B, records-root median {t_rec_root:.4f}s; "
      f"x4096 arithmetic: {(leaf_in + key_in) * 4096} B hash inputs, "
      f"{t_rec_root * 4096:.2f}s records-root time alone (arithmetic, "
      f"not a full-book cap measurement)")
# true worst row: max-length submitted ids (raw 128) in both copies,
# 4 legs, 8-digit amounts (bv[24] max), 8 declared recipients
worst = PayoutBook()
ws = worst.install(clock_terms(owner(0), owner(9000),
                               recipients=tuple(owner(9000 + i) for i in range(8))))
maxkey = submitted_settlement_id(owner(7), "x" * 128)
print("max submitted key chars:", len(maxkey))
ws.settlements = [maxkey[:-4] + "%04d" % k for k in range(512)]
ws.records = [{"id": ws.settlements[k], "block": 1000000 + k,
               "legs": [[owner(9000 + j), 16777215] for j in range(4)],
               "verdict": "paid", "held_delta": -16777215}
              for k in range(512)]
wrow = worst.snapshot_rows()[0]
print("worst-case row (max ids, 4 legs) bytes:", len(canonical_json_bytes(wrow)),
      "x4096 =", len(canonical_json_bytes(wrow)) * 4096)
for part in ("settlements", "records"):
    print(f"  worst {part}: {len(canonical_json_bytes(wrow[part]))} B/rule, "
          f"x4096 = {len(canonical_json_bytes(wrow[part])) * 4096}")
sig = insufficient_settlement_id(rid, 10)
print(f"insufficient signal key {len(sig)} chars; daily unfunded full book "
      f"growth/year canonical ~{4096 * 365 * (len(sig) + 3)} B "
      f"(key + JSON quotes/comma), outside the cap bound")
print(f"resident texts: 2 x 1809 = {2*1809} B typical, screen max "
      f"2 x 8192 = {2*8192} B; sweep cursor sentinel counted above; "
      f"payee cursor {len(cur)} hex chars client-held, not stored")

print("\n== P6 rerun vectors (raw values) ==")
print("rule_id example:", rid)
print("record leaf example:", _record_leaf(O, rid, 0, rec))
print("book root example (book2):", book2.root())
print("drain: ceil(4096/128) =", math.ceil(4096 / 128), "blocks,",
      math.ceil(4096 / 128) * 30 / 60, "min at 30s/block")
print("evidence clause sha256 (consolidated appendix):",
      "85ad0d5a4a92eeeaead341cc764237b7e6b4b4f38efa4f4f7d81da594fcbbd0c")

print("\n== P7 rule/record id preimage + collision ==")
plain = PayoutTerms(owner=O, max_per_execution=100, max_per_period=100,
                    recipients=(R,), period_kind=0, anchor_ts=ANCHOR)
trig = clock_terms(O, R)
locked_plain = PayoutTerms(owner=O, max_per_execution=100,
                           max_per_period=100, recipients=(R,),
                           period_kind=0, anchor_ts=ANCHOR, locked=True,
                           end_period_index=52)
for label, t in [("plain", plain), ("trigger", trig),
                 ("locked no-trigger", locked_plain)]:
    print(label, "rule_id", t.rule_id)
payload = {"owner": O, "max_per_execution": 100, "max_per_period": 100,
           "recipients": [R], "period_kind": 0, "anchor_ts": ANCHOR,
           "sequence_number": 0}
print("plain preimage canonical bytes:", len(canonical_json_bytes(payload)),
      "sha256 == rule_id:",
      hashlib.sha256(canonical_json_bytes(payload)).hexdigest() == plain.rule_id)
print("clause text in preimage: False (terms only); same terms, any clause, "
      "same rule_id:", compute_rule_id(plain) == plain.rule_id)
print("sequence_number+1 changes id:",
      PayoutTerms(owner=O, max_per_execution=100, max_per_period=100,
                  recipients=(R,), period_kind=0, anchor_ts=ANCHOR,
                  sequence_number=1).rule_id != plain.rule_id)
print("other owner same terms changes id:",
      PayoutTerms(owner=owner(5), max_per_execution=100,
                  max_per_period=100, recipients=(R,), period_kind=0,
                  anchor_ts=ANCHOR).rule_id != plain.rule_id)
book4 = PayoutBook(); s4 = book4.install(trig)
book4.settle(O, clock_settlement_id(rid, 0), 5, ts=ANCHOR, block=1,
             legs=[(R, 5)])
print("before reinstall records/settlements:",
      len(s4.records), len(s4.settlements))
s4b = book4.install(trig)  # identical terms, same id: row replaced
print("identical reinstall same rule_id:", s4b.terms.rule_id == rid,
      "records/settlements reset:", len(s4b.records), len(s4b.settlements))

print("\n== P8 submitted/pull scale choice (own arithmetic) ==")
for n in (4096, 100000):
    print(f"N={n}: clock drain ceil(N/128)={math.ceil(n/128)} blocks "
          f"={math.ceil(n/128)*30/3600:.2f}h at 30s; typical snapshot "
          f"~{len(snap) * n // 4096} B; cap worst ~{row_b * n} B; "
          f"due-scan scale x{n/4096:.1f} of measured full-book scan")
print("submitted-only at same 128/block service rate: same block count, "
      "but N signed txs + N presenter fees + presenter liveness, vs "
      "clock 0 txs, 0 fees, node sweep; submitted path exists today "
      "capped 512/rule, arrival is pull-by-credit")
print("book cap", MAX_PAYOUT_RULES, "records/rule", MAX_SETTLEMENT_RECORDS,
      "meter", MAX_CLOCK_STEPS_PER_BLOCK)
