#!/usr/bin/env python3
"""Read-only audit probe: points 2,3,4,5,9,10 on tree-copy (combined tree copy).
No native engine: module absent in this env (checked separately); bv wrap is
arithmetic modulo 2^w, labelled as such, not a native run."""
import copy, math, re, sys
from pathlib import Path
ROOT = Path(__file__).parent / "tree-copy"
sys.path.insert(0, str(ROOT))
from consensus.payouts import (PayoutBook, PayoutTerms, PayoutShapeError,
    validate_payout_shape, legs_from_outputs, fire_verdict, payout_values,
    parse_payout_execute, clock_due_period, MAX_LEGS)
from consensus.rule_offers import (clause_body_v1, validate_clause_target,
    clause_output_streams, clause_comparison_count, screen_clause_structure,
    RuleOfferShapeError)
from consensus.approvals import screen_stream_widths
from consensus.fees import parse_fee_limit, parse_consensus_fee, MAX_FEE_VALUE

OWNER, R1, R2 = "aa"*48, "bb"*48, "cc"*48
def terms(**kw):
    d = dict(owner=OWNER, max_per_execution=10**12, max_per_period=10**12,
             recipients=(R1, R2), period_kind=2, anchor_ts=0, due=True,
             end_period_index=208)
    d.update(kw); return PayoutTerms(**d)
def out(count, pairs, verdict=None):
    o = {20: str(count)}
    for i,(amt,idx) in enumerate(pairs):
        o[21+2*i]=str(amt); o[22+2*i]=str(idx)
    if verdict is not None: o[37]=str(verdict)
    return o

print("== 3 widths / representability ==")
M24 = 2**24-1
print(f"bv24 max={M24} bv64 max={2**64-1} 4 legs bv24 max total={4*M24}")
# caps: no upper bound in shape validation
for cap in (M24, M24+1, 2**63-1, 2**64, 10**30):
    try:
        validate_payout_shape(terms(max_per_execution=cap, max_per_period=cap), now_ts=0)
        print(f"cap {cap}: install shape ACCEPTED")
    except Exception as e: print(f"cap {cap}: refused {e}")
# gross presented: parse accepts any int (admission adds gross>=0 only)
for g in (-1, M24+1, 2**64, 10**30):
    print("gross parse", g, parse_payout_execute({"owner":OWNER,"settlement_id":"x","gross":g}))
# feeds unmasked / unclamped
v = payout_values({2:str(10**30),5:"0"}, terms(), executor=OWNER, gross=10**30,
    trigger_kind=2, period_index=0, settled_in_period=M24+5, firings=0,
    total_paid=2**64+5, held_balance=M24+7, held_drawn_total=2**64+9)
print("feeds i1,i2,i26,i29,i31,i32 =", v[1], v[2], v[26], v[29], v[31], v[32])
print("mod 2^24: i26 feed ->", (M24+5)%2**24, " i31 feed ->", (M24+7)%2**24,
      " gross ->", (10**30)%2**24)
print("evidence-clause guard i26+i1<=150 at i26=16777200,i1=100: true sum", 16777200+100,
      "mod2^24", (16777200+100)%2**24, "<=150?", (16777200+100)%2**24<=150)
# staging: leg amounts are Python ints from outputs, no width cap in staging
big = legs_from_outputs(out(4, [(2**64,0)]*4), terms())
print("staging 4x2^64 legs total =", sum(a for _,a in big), "(caps/balance are the only check)")
for label,o in [("count5",out(5,[(1,0)]*4)),("count-absent",{21:"5"}),
                ("amt0",out(1,[(0,0)])),("idx8",out(1,[(5,8)])),
                ("idx255-held",out(1,[(5,255)])),("garbage-idx",{20:"1",21:"5",22:"junk"}),
                ("garbage-amt",{20:"1",21:"junk",22:"0"}),
                ("garbage-count",{20:"junk",21:"5",22:"0"}),
                ("stray-pair count0",out(0,[(999,1)])),
                ("stray-pair count1",{20:"1",21:"5",22:"0",23:"999",24:"1"})]:
    try: print(label, "->", legs_from_outputs(o, terms()))
    except Exception as e: print(label, "-> PayoutShapeError:", e)
for label,o in [("verdict absent",{}),("verdict0",{37:"0"}),("verdict2",{37:"2"}),
                ("verdict3",{37:"3"}),("verdict garbage",{37:"junk"})]:
    try: print(label, "->", fire_verdict(o))
    except Exception as e: print(label, "-> PayoutShapeError:", e)
print("fee_limit: max", MAX_FEE_VALUE, "parse(max)=",parse_fee_limit(str(MAX_FEE_VALUE)),
      "parse(max+1)=",parse_fee_limit(str(MAX_FEE_VALUE+1)),
      "parse(-1)=",parse_fee_limit(-1),"parse(absent handled as 0 in engine)")
print("o9 parse: absent",parse_consensus_fee(None),"10",parse_consensus_fee("{ #x0a }:bv[24]"),
      "bv24max",parse_consensus_fee(str(M24)))
try: print("o9 >2^63-1", parse_consensus_fee(str(2**63)))
except Exception as e: print("o9 >2^63-1 -> FeeRuleError:", e)

print("\n== 2 canonical state combos / hydration (restore) ==")
book = PayoutBook(); st = book.install(terms(), installed_ts=0)
book.settle_clock(OWNER, f"clock:{st.terms.rule_id}:0", 100, ts=0,
                  legs=[(R1,100)])
rows = book.snapshot_rows()
def restore(label, mutate):
    r = copy.deepcopy(rows); mutate(r[0])
    try:
        b = PayoutBook.restore(r); s=b.get(OWNER)
        print(f"{label}: RESTORED held={s.held} fires={s.fires} total={s.total_spent} "
              f"spent={s.spent_in_period} recs={len(s.records)} sett={len(s.settlements)} root={b.root()[:12]}")
    except Exception as e: print(f"{label}: refused {type(e).__name__}: {e}")
restore("baseline", lambda r: None)
restore("held=-5", lambda r: r.update(held=-5))
restore("held=10^30", lambda r: r.update(held=10**30))
restore("fires=-1 total=-9 spent=-3", lambda r: r.update(fires=-1,total_spent=-9,spent_in_period=-3))
restore("record verdict=bogus", lambda r: r["records"][0].update(verdict="bogus"))
restore("record legs negative", lambda r: r["records"][0].update(legs=[[R1,-100]]))
restore("record held_delta=-999 held=0", lambda r: r["records"][0].update(held_delta=-999))
restore("record w/o settlement key", lambda r: r.update(settlements=[]))
restore("settlement key w/o record", lambda r: r.update(records=[]))
restore("duplicate settlement keys", lambda r: r.update(settlements=r["settlements"]*3))
restore("missed w/o clock key", lambda r: r.update(
    settlements=[f"missed:{r['rule_id']}:1"], records=[]))
restore("clock+insufficient same period", lambda r: r["settlements"].append(
    f"insufficient:{r['rule_id']}:0"))
restore("600 records", lambda r: r.update(records=r["records"]*600))
restore("attempts=99 retries=0", lambda r: r.update(clock_attempts=99,clock_attempts_period=0))
restore("installed_period=-50", lambda r: r.update(installed_period=-50))
restore("caps negative (id recomputes? no: id binds caps)", lambda r: r.update(max_per_execution=-1))
# skip at record cap: due point NOT consumed (engine catches PayoutShapeError, pass)
b2 = PayoutBook(); s2 = b2.install(terms(), installed_ts=0)
s2.records = [{"id":f"x{i}","block":0,"legs":[],"verdict":"paid","held_delta":0} for i in range(512)]
try:
    b2.settle_clock_skip(OWNER, f"clock:{s2.terms.rule_id}:0", ts=0); print("skip@512: settled")
except Exception as e:
    print("skip@512: raises", e, "| clock key written?", 
          f"clock:{s2.terms.rule_id}:0" in s2.settlements, "| still due period:",
          clock_due_period(s2,0))
# conforming legs at cap: check_execution refuses -> refusal/missed path
try:
    b2.check_execution(OWNER, f"clock:{s2.terms.rule_id}:0", [(R1,1)], ts=0)
except Exception as e: print("paid-legs@512 check_execution refuses:", e)
# A4 retry counting
for retries in (0,2,3):
    b3=PayoutBook(); s3=b3.install(terms(clock_retries=retries), installed_ts=0)
    seq=[]
    for attempt in range(1,7):
        if b3.clock_attempt(OWNER,0): seq.append(f"attempt{attempt}:retry-remains")
        else:
            b3.settle_clock_missed(OWNER,f"clock:{s3.terms.rule_id}:0",ts=0)
            seq.append(f"attempt{attempt}:missed"); break
    print(f"retries={retries}:", seq, "settlements=",s3.settlements)

print("\n== 4 wall-clock regimes (arithmetic) ==")
for label,sec in [("mempool/idle-wake 30s",30),("retractable wake 2s",2),("mempool threshold ~1s loop",1)]:
    print(label, {n:f"{n*sec}s span-first-to-last={(n-1)*sec}s" for n in (1,4,16,32,782)})
print("wake blocks/day: 30s",86400//30,"2s",86400//2,"attempts/day 128/blk:",128*2880,128*43200)
print("single insufficient rule attempts/day: full-book rotation",2880//32,"alone",2880)
print("retention count-based: 512 records daily yrs",round(512/365.25,3),
      "weekly",round(512*7/365.25,3),"monthly",round(512/12,3),
      "| horizon 208 daily d / weekly yrs / monthly yrs",208,round(208*7/365.25,3),round(208/12,3))
print("A4 retries=3: 4 attempts; next-block cadence span 3 intervals =",
      {s:3*s for s in (30,2,1)}, "full-rotation separation 32 blk: span 96 blk =",
      {s:96*s for s in (30,2,1)}, "seconds")
print("insufficient stream bound new install: <=209 signals/rule;",
      "full book bytes/yr at 83B/signal daily:",4096*365*83)

print("\n== 9 screen: always-wrapped / disjunction ==")
forms = {
 "two wrappers": "always (o20[t]:bv[24] = { #x000001 }:bv[24] && o21[t]:bv[24] = { #x000005 }:bv[24] && o22[t]:bv[24] = { #x000000 }:bv[24]) || always (o20[t]:bv[24] = { #x000001 }:bv[24] && o21[t]:bv[24] = { #x000007 }:bv[24] && o22[t]:bv[24] = { #x000000 }:bv[24]).",
 "one wrapper, disj of conjunctions": "always ((o20[t]:bv[24] = { #x000001 }:bv[24] && o21[t]:bv[24] = { #x000005 }:bv[24] && o22[t]:bv[24] = { #x000000 }:bv[24]) || (o20[t]:bv[24] = { #x000001 }:bv[24] && o21[t]:bv[24] = { #x000007 }:bv[24] && o22[t]:bv[24] = { #x000000 }:bv[24])).",
 "one wrapper, single-output disj (+o20)": "always (o20[t]:bv[24] = { #x000001 }:bv[24] && o22[t]:bv[24] = { #x000000 }:bv[24] && (o21[t]:bv[24] = { #x000005 }:bv[24] || o21[t]:bv[24] = { #x000007 }:bv[24])).",
 "nested always in body": "always (always (o20[t]:bv[24] = { #x000001 }:bv[24])).",
 "bv64 leg widths": "always (o20[t]:bv[64] = { #x0000000000000001 }:bv[64] && o21[t]:bv[64] = i26[t]:bv[64] && o22[t]:bv[64] = { #x0000000000000000 }:bv[64]).",
 "mixed width same stream": "always (o20[t]:bv[24] = { #x000001 }:bv[24] && o20[t]:bv[64] = { #x0000000000000001 }:bv[64]).",
 "o29-o36 writers + o20": "always (o20[t]:bv[24] = { #x000001 }:bv[24] && o29[t]:bv[24] = { #x000001 }:bv[24] && o36[t]:bv[24] = { #x000001 }:bv[24]).",
 "no o20": "always (o21[t]:bv[24] = { #x000005 }:bv[24]).",
}
for label,text in forms.items():
    try:
        body = clause_body_v1(text)
        print(f"{label}: body ok streams={clause_output_streams(body)} "
              f"target={validate_clause_target(body)} cmp={clause_comparison_count(body)} "
              f"structure={screen_clause_structure(body)} widths={screen_stream_widths(body)}")
    except Exception as e: print(f"{label}: REJECTED {type(e).__name__}: {e}")

print("\n== 5/10 text + pins ==")
cons = (ROOT.parent.parent/"b01-index-update2-2026-12-10"/"B01-CONSOLIDATED-DESIGN-PRE-UPDATE2.md").read_text()
sec16 = (ROOT.parent.parent/"b01-index-update2-2026-12-10"/"section16.md").read_text()
both = cons+sec16
for pat in [r"bounded by construction",r"bound cost",r"flood bound",r"slowest admissible",
            r"worst metered",r"6ea436e8",r"7623ab8d",r"569b09de",r"931b4e6d",r"4cf1d00f",
            r"16 minutes",r"6\.5 hours",r"2,880",r"368,640"]:
    print(pat, len(re.findall(pat,both)))
print("Dockerfile TAU_LANG_REF:", re.search(r"TAU_LANG_REF=([0-9a-f]+)",
      (ROOT/"Dockerfile.standalone").read_text()).group(1))
print("delay exact: 32blk@30 span",31*30,"from-due<= ",32*30,
      "| 782blk@30",782*30,"s =",782*30/3600,"h span",781*30/3600)
