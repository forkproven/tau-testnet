"""Probe audit 2: 6 celah Kioway-update. Book-level + simulasi rotasi persis engine.
Tree supp8 di sys.path. Tanpa engine Tau."""
import sys, json, hashlib, math, copy
sys.path.insert(0, "/home/hatch/workspace/audit-tau/b01-supplement8-2026-12-10/tree")
from consensus.payouts import (PayoutBook, PayoutTerms, clock_due_period,
    clock_settlement_id, MAX_CLOCK_STEPS_PER_BLOCK)
from consensus import periods
from consensus.rule_offers import clause_comparison_count, clause_paren_depth
from consensus.governance import build_mechanism_metadata

def owner(i): return f"{i:096x}"
def terms(i, anchor=1_000_000, kind=periods.PERIOD_WEEK, **kw):
    d = dict(owner=owner(i), max_per_execution=10_000, max_per_period=10_000,
             recipients=(owner(999),), period_kind=kind, anchor_ts=anchor,
             due=True, max_fires=100)
    d.update(kw); return PayoutTerms(**d)

print("== 1 due encoding ==")
b = PayoutBook(); st = b.install(terms(1))
A = 1_000_000; W = periods.SECONDS_PER_WEEK
for ts in [A-1, A, A+W-1, A+W, A+3*W]:
    print(f"ts-anchor={ts-A} due={clock_due_period(st, ts)} period_index_field={st.period_index}")
print("fields state:", sorted(st.__dataclass_fields__))
print("snapshot row keys:", sorted(b.snapshot_rows()[0]))
# insufficient signal: tetap due; skip: consume; refusal(None di engine): tak ada tulisan
b.record_clock_insufficient(owner(1), 0, ts=A)
print("after insufficient signal due@A:", clock_due_period(st, A), "settlements:", st.settlements)
b.settle_clock_skip(owner(1), clock_settlement_id(st.terms.rule_id, 0), ts=A, block=1)
print("after skip due@A:", clock_due_period(st, A), "due@A+W:", clock_due_period(st, A+W))
# end conditions
for kw in [dict(end_period_index=0, max_fires=None), dict(max_fires=1), dict(max_total=5)]:
    bb = PayoutBook(); s = bb.install(terms(2, **kw))
    if "max_fires" in kw and kw["max_fires"] == 1: s.fires = 1
    if "max_total" in kw: s.total_spent = 5
    print(kw, "due@A:", clock_due_period(s, A), "due@A+W:", clock_due_period(s, A+W))
# month clamp
anc = 1767225600  # 2026-01-01? anchor day check via periods only
import datetime
anc31 = int(datetime.datetime(2026,1,31,tzinfo=datetime.timezone.utc).timestamp())
print("month starts:", [datetime.datetime.fromtimestamp(periods.period_start(anc31,2,n),datetime.timezone.utc).date().isoformat() for n in range(4)])

print("\n== 2 omission root ==")
def book_with(settle):
    bb = PayoutBook(); s = bb.install(terms(1))
    if settle:
        bb.settle_clock(owner(1), clock_settlement_id(s.terms.rule_id,0), 5000,
                        ts=A, block=7, legs=[(owner(999),5000)])
    return bb
r_no, r_yes = book_with(False).root(), book_with(True).root()
print("root omit-step:", r_no); print("root with-step:", r_yes); print("beda:", r_no != r_yes)
# cursor-only change
bb = book_with(False); r0 = bb.root(); bb.set_sweep_cursor(owner(1)); r1 = bb.root()
bb.set_sweep_cursor(None); print("cursor-only beda:", r0 != r1, "kembali sama:", bb.root() == r0)
# insufficient signal pertama mengubah root, kedua tidak
bb = book_with(False); r0 = bb.root(); bb.record_clock_insufficient(owner(1),0,ts=A); r1 = bb.root()
bb.record_clock_insufficient(owner(1),0,ts=A+10); print("signal1 beda:", r0!=r1, "signal2 sama:", bb.root()==r1)
# empty book omit
print("empty root:", PayoutBook().root())
print("mech empty payout key present:", "payout_rules_root" in build_mechanism_metadata("supermajority"))
print("mech nonempty key:", build_mechanism_metadata("supermajority", payout_rules_root=r_yes).get("payout_rules_root") == r_yes)

print("\n== 3 rotasi delay (logika engine persis: bisect_right cursor, 128 attempt, due tetap) ==")
def simulate(n_pay, f_perm, target_last=True, periods_run=1):
    # owners terurut; F permanen (insufficient/refusal-None) + N payable di depan target
    owners = [f"{i:04d}" for i in range(f_perm + n_pay + 1)]
    target = owners[-1]; kind = {}
    for i,o in enumerate(owners):
        kind[o] = "F" if i < f_perm else ("T" if o == target else "P")
    cursor = None; due = set(owners); blocks = 0; attempts_f = 0
    while blocks < 10000:
        blocks += 1
        order = owners[:]
        if cursor is not None:
            import bisect; cut = bisect.bisect_right(order, cursor)
            order = order[cut:] + order[:cut]
        steps = 0; last = None; complete = True
        for o in order:
            if o not in due: continue
            if steps >= MAX_CLOCK_STEPS_PER_BLOCK:
                complete = False; break
            steps += 1; last = o
            if kind[o] == "F": attempts_f += 1  # tetap due
            elif kind[o] == "T": return blocks, attempts_f
            else: due.discard(o)  # payable settle, tak due lagi periode ini
        cursor = None if complete else last
    return None, attempts_f
for n,f in [(0,0),(127,0),(128,0),(0,127),(0,128),(0,4095),(2000,2000),(4095,0),(100,300),(300,100)]:
    blk, af = simulate(n,f)
    print(f"N={n} F={f} blocks={blk} ceil((N+F+1)/128)={math.ceil((n+f+1)/128)} F-attempts={af}")
# F refused-consume-once (desain A4, BUKAN kode supp8): F keluar sesudah attempt pertama
def simulate_consume(n_pay, f_ref):
    owners = [f"{i:04d}" for i in range(f_ref + n_pay + 1)]; target = owners[-1]
    kind = {o: ("F" if i < f_ref else ("T" if o==target else "P")) for i,o in enumerate(owners)}
    cursor=None; due=set(owners); blocks=0
    while True:
        blocks+=1; order=owners[:]
        if cursor is not None:
            import bisect; cut=bisect.bisect_right(order,cursor); order=order[cut:]+order[:cut]
        steps=0; last=None; complete=True
        for o in order:
            if o not in due: continue
            if steps>=128: complete=False; break
            steps+=1; last=o
            if kind[o]=="T": return blocks
            due.discard(o)
        cursor=None if complete else last
print("consume-once N=0 F=300 blocks:", simulate_consume(0,300), "(sama di rotasi pertama; beda di periode berikut)")

print("\n== 4 mutasi intra-blok (book-level urutan engine) ==")
bb = PayoutBook(); s = bb.install(terms(1))
bb.settle(owner(1), "submitted:x:1", 100, ts=A, block=5, legs=[(owner(999),100)])  # loop
bb.settle(owner(1), "arrival:tx1", 200, ts=A, block=5, legs=[(owner(999),200)])    # loop arrival
bb.settle_clock(owner(1), clock_settlement_id(s.terms.rule_id,0), 5000, ts=A, block=5, legs=[(owner(999),5000)])
print("record order:", [(i,r["id"][:12],r["block"]) for i,r in enumerate(s.records)])
print("proof index clock:", bb.payment_proof(owner(1), clock_settlement_id(s.terms.rule_id,0))["record_index"])
bb2 = PayoutBook(); bb2.install(terms(1)); bb2.remove(owner(1))
print("removed owners:", bb2.owners(), "due candidates:", [o for o in bb2.owners()])
bb3 = PayoutBook(); old = bb3.install(terms(1)); old.fires=9; old.held=0
new = bb3.install(terms(1, anchor=A))  # replace = install ulang
print("replace resets fires/settlements:", new.fires, new.settlements, "due:", clock_due_period(new,A))

print("\n== 5 hidrasi ==")
bb = PayoutBook(); s = bb.install(terms(1)); bb.install(terms(2))
bb.settle_clock(owner(1), clock_settlement_id(s.terms.rule_id,0), 5000, ts=A, block=7, legs=[(owner(999),5000)])
bb.set_sweep_cursor(owner(1)); rows = bb.snapshot_rows()
rb = PayoutBook.restore(copy.deepcopy(rows))
print("roundtrip root sama:", rb.root()==bb.root(), "cursor:", rb.sweep_cursor==owner(1))
def try_restore(label, mutate):
    r = copy.deepcopy(rows); mutate(r)
    try:
        x = PayoutBook.restore(r); print(label, "-> OK owners", len(x.owners()), "cursor", x.sweep_cursor, "root==orig", x.root()==bb.root())
    except Exception as e: print(label, "-> REJECT", type(e).__name__, e)
try_restore("rule_id rusak", lambda r: r[0].update(rule_id="0"*64))
try_restore("owner duplikat", lambda r: r.insert(1, copy.deepcopy(r[0])))
try_restore("cursor owner tak ada", lambda r: r[-1].update(sweep_cursor=owner(555)))
try_restore("cursor sentinel hilang", lambda r: r.pop())
try_restore("cursor sentinel ganda", lambda r: r.append({"sweep_cursor": owner(2)}))
try_restore("records 600 (>512)", lambda r: r[0].update(records=[{"id":f"x{i}","block":1,"legs":[],"verdict":"paid","held_delta":0} for i in range(600)]))
try_restore("held negatif", lambda r: r[0].update(held=-5))
try_restore("fires negatif", lambda r: r[0].update(fires=-1))
try_restore("settlements duplikat", lambda r: r[0].update(settlements=r[0]["settlements"]*2))
try_restore("period_kind 99", lambda r: r[0].update(period_kind=99))
try_restore("recipients kosong", lambda r: r[0].update(recipients=[]))
try_restore("max_per_execution negatif", lambda r: r[0].update(max_per_execution=-1))
try_restore("records bukan list dict", lambda r: r[0].update(records="abc"))
try_restore("settlements bukan list", lambda r: r[0].update(settlements="clock:x"))
# cap buku restore: 4097 rows
many = []
for i in range(4097):
    t = terms(i+10); many.append({**{k: getattr(t,k) for k in
        ["max_per_execution","max_per_period","period_kind","anchor_ts","sequence_number","due","on_arrival","locked","end_period_index","max_fires","max_total"]},
        "rule_id": t.rule_id, "owner": t.owner, "recipients": list(t.recipients),
        "period_index": -1, "spent_in_period": 0, "settlements": [], "records": []})
try:
    x = PayoutBook.restore(many); print("restore 4097 rules -> OK len", len(x.owners()))
except Exception as e: print("restore 4097 -> REJECT", e)

print("\n== 6 clause ==")
txt = open("/home/hatch/workspace/audit-tau/b01-consolidation-audit-2026-12-10/evidence-clause.txt","rb").read()
print("bytes", len(txt), "sha256", hashlib.sha256(txt).hexdigest())
s = txt.decode()
print("comparisons (fungsi tree supp8)", clause_comparison_count(s), "depth", clause_paren_depth(s))
print("trailing newline:", txt.endswith(b"\n"))
