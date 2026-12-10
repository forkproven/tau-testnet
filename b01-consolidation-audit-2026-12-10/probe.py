#!/usr/bin/env python3
"""Lab probe: idle-chain gate, due-scan cost, storage components, cursor shape.
Tree: supplement-8 full tree. Book/miner level only; no live node, no Tau step."""
import hashlib, json, os, statistics, sys, time

AUDIT = "/home/hatch/workspace/audit-tau"
TREE = os.path.join(AUDIT, "b01-supplement8-2026-12-10/tree")
sys.path.insert(0, TREE); os.chdir(TREE)

from consensus.payouts import (PayoutBook, PayoutTerms, clock_due_period,
                               canonical_json_bytes)

def med(fn, n=5):
    ts = []
    for _ in range(n):
        t0 = time.perf_counter(); r = fn(); ts.append(time.perf_counter() - t0)
    return r, statistics.median(ts), ts

ANCHOR = 1_700_000_000
NOW = ANCHOR + 10 * 86_400 + 3600  # period 10, daily

def owner(i): return "%096x" % (i + 1)

def make_book(n=4096, records=1, settled_keys=1, due=True):
    book = PayoutBook()
    for i in range(n):
        st = book.install(PayoutTerms(
            owner=owner(i), max_per_execution=10**6, max_per_period=10**6,
            recipients=(owner(9000 + i),), period_kind=0, anchor_ts=ANCHOR,
            due=due, max_fires=10**6 if due else None))
        st.settlements = ["clock:%s:%d" % (st.terms.rule_id, k)
                          for k in range(settled_keys)]
        st.records = [{"id": "clock:%s:%d" % (st.terms.rule_id, k),
                       "block": 100 + k,
                       "legs": [[owner(9000 + i), 500]],
                       "verdict": "paid", "held_delta": 0}
                      for k in range(records)]
    return book

print("loadavg", [round(x, 2) for x in os.getloadavg()])

# --- 1. Miner gate: real SoleMiner._should_mine, db mocked, empty mempool ---
import config, db
config.MINER_PRIVKEY = "1" * 64
from miner.service import SoleMiner
miner = SoleMiner.__new__(SoleMiner)
miner._threshold = 10; miner._max_block_interval = 30.0
miner._last_mine_time = time.time() - 10_000  # interval long past
miner._last_due_attempt = 0.0; miner._wake_for_due = False
db.count_mempool_txs = lambda: 0
db.get_canonical_head_block = lambda: {"header": {"block_number": 50},
                                       "block_hash": "ab" * 32}
db.has_due_retractables = lambda h, t: False   # no retractable due
# clock rule due in the book (below) is invisible to this gate:
print("miner empty-mempool, interval past, no retractable due -> _should_mine =",
      miner._should_mine(), " wake_for_due =", miner._wake_for_due)
db.has_due_retractables = lambda h, t: True
# eligibility would be consulted next; stop before Tau by checking wake flag path
try:
    print("miner empty-mempool, retractable due -> _should_mine =",
          miner._should_mine(), " wake_for_due =", miner._wake_for_due)
except Exception as e:
    print("miner retractable-due path reached eligibility/Tau gate:", type(e).__name__, e,
          " wake_for_due =", miner._wake_for_due)

# --- 2. Due scan cost: full book, typical and record-cap settlements lists ---
cap_book = make_book(records=512, settled_keys=0)
for o in cap_book.owners():  # 512 submitted keys: clock id absent, full list scan
    st = cap_book.get(o)
    st.settlements = ["submitted:%s:invoice-%d" % (owner(7), k) for k in range(512)]
for label, book in [("typical 1 key/rule", make_book()),
                    ("cap 512 submitted keys/rule", cap_book)]:
    due, t_full, _ = med(lambda: sum(
        1 for o in book.owners()
        if clock_due_period(book.get(o), NOW) is not None))
    has, t_any, _ = med(lambda: any(
        clock_due_period(book.get(o), NOW) is not None for o in book.owners()))
    # worst has_due: nobody due (all settled current period) -> full scan, False
    for o in book.owners():
        st = book.get(o)
        st.settlements.append("clock:%s:10" % st.terms.rule_id)
    has2, t_none, _ = med(lambda: any(
        clock_due_period(book.get(o), NOW) is not None for o in book.owners()))
    print(f"due-scan {label}: due={due} full median {t_full:.4f}s | "
          f"has_due(first due) {has} {t_any:.6f}s | has_due(none due) {has2} {t_none:.4f}s")

# --- 3. Storage components (canonical snapshot rows) ---
book = make_book()
rows = book.snapshot_rows()
snap = canonical_json_bytes(rows)
print(f"typical snapshot rows canonical: {len(snap)} bytes "
      f"(posted supp6: 3,801,111) rows={len(rows)} cursor_row={rows[-1]}")
one = make_book(n=1, records=512, settled_keys=0)
st = one.get(owner(0))
st.settlements = ["submitted:%s:invoice-%d" % (owner(7), k) for k in range(512)]
row = one.snapshot_rows()[0]
row_b = len(canonical_json_bytes(row))
print(f"one rule 512 submitted records row canonical: {row_b} bytes "
      f"(posted supp6: 196,011); x4096 = {row_b*4096} = {row_b*4096/1e9:.4f} GB")
for part in ("settlements", "records", "recipients"):
    print(f"  component {part}: {len(canonical_json_bytes(row[part]))} bytes/rule, "
          f"x4096 = {len(canonical_json_bytes(row[part]))*4096/1e6:.1f} MB")
terms_only = {k: v for k, v in row.items()
              if k not in ("settlements", "records")}
print(f"  component terms+counters: {len(canonical_json_bytes(terms_only))} bytes/rule")
# DB payload: json.dumps default separators for the two JSON columns + ids
db_payload = (len(json.dumps(row["settlements"])) + len(json.dumps(row["records"]))
              + len(json.dumps(row["recipients"])) + len(row["rule_id"])
              + len(row["owner"]))
print(f"  DB JSON-column payload/rule at cap: {db_payload} bytes; "
      f"x4096 = {db_payload*4096/1e9:.4f} GB (excl. SQLite page/index overhead)")
# insufficient signal key size + growth
sig = "insufficient:%s:10" % st.terms.rule_id
print(f"  insufficient signal key: {len(sig)} chars, never pruned, no record slot; "
      f"one per period per unfunded due rule")

# --- 4. Cursor shape ---
book2 = make_book(n=3, records=2)
payee = owner(9000)
page = book2.payments_to_page(payee, limit=1)
cur = page["next_cursor"]
print("cursor decoded:", json.loads(bytes.fromhex(cur).decode()))
for bad in (0, -1, 101):
    try:
        book2.payments_to_page(payee, limit=bad); print("limit", bad, "accepted?!")
    except Exception as e:
        print("limit", bad, "->", e)

# --- 5. Clause evidence text + posted texts hashes ---
texts = json.load(open(os.path.join(AUDIT, "lab-2026-12-08/item1b-texts.json")))
print("item1b-texts keys:", sorted(texts))
old = texts["old_canonical_clause"].encode()
print(f"clause old_canonical_clause: {len(old)} bytes sha256={hashlib.sha256(old).hexdigest()}")
real = texts["new_decomposed_clause"]
b = real.encode()
print(f"clause new_decomposed_clause: {len(b)} bytes sha256={hashlib.sha256(b).hexdigest()}")
for k in (0, 1):
    c = real.replace("{ #x00000000000000fa }", "{ #x%016x }" % (250 - k))
    c = c.replace("{ #x000046 }", "{ #x%06x }" % (70 - (k % 20)))
    print(f"clause_k({k}): {len(c.encode())} bytes "
          f"sha256={hashlib.sha256(c.encode()).hexdigest()}")
names = ["B01-REVISION-POST-2026-12-10.md"] + [
    f"B01-SUPPLEMENT{s}-POST-2026-12-10.md"
    for s in ("", "2", "3", "4", "5", "6", "7", "8")]
for name in names:
    data = open(os.path.join(AUDIT, name), "rb").read()
    print(f"{name}: {len(data)} bytes {data.count(bytes([10]))} lines "
          f"sha256={hashlib.sha256(data).hexdigest()}")
