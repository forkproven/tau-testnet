import json, os, statistics, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "tree"))
from consensus.payouts import (PayoutBook, PayoutTerms, PayoutShapeError,
    verify_payment_proof, canonical_json_bytes, MAX_CLOCK_STEPS_PER_BLOCK)
def pk(n): return f"{n:096x}"
BOB, CAROL = pk(0xB0B), pk(0xCA401)
def terms(owner, seq=0):
    return PayoutTerms(owner=owner, max_per_execution=10**9,
        max_per_period=10**12, recipients=(BOB, CAROL), anchor_ts=0,
        sequence_number=seq, due=True, max_fires=10**6)
out={}
# 1 proof + held_delta + tamper + after removal bundle still verifies
book=PayoutBook(); alice=pk(0xA11CE); book.install(terms(alice))
book.settle(alice,"arrival:tx1",500,ts=100,block=21,legs=[(BOB,500)])
book.settle(alice,"arrival:held",300,ts=100,block=22,legs=[("held:"+book.get(alice).terms.rule_id,300)],held_delta=300)
book.settle(alice,"submitted:e:inv",300,ts=100,block=23,legs=[(BOB,300)],held_delta=-300)
# held would go negative check is in settle before record; redo properly:
out["held_delta_record"]=book.get(alice).records[-1]["held_delta"]
bundle=book.payment_proof(alice,"arrival:tx1")
out["proof_verify"]=verify_payment_proof(bundle, book.root())
out["proof_bytes"]=len(canonical_json_bytes(bundle))
out["proof_hashes"]=len(bundle["record_proof"])+len(bundle["row_proof"])
tamper=json.loads(json.dumps(bundle)); tamper["record"]["legs"][0][1]=501
out["tamper_rejected"]=not verify_payment_proof(tamper, book.root())
root_before=book.root(); book.remove(alice)
out["after_removal_read"]=book.payments_to(BOB)
out["after_removal_bundle_still_verifies"]=verify_payment_proof(bundle, root_before)
# 2 pagination/coverage/cursor errors, worst-case answer bound arithmetic
book=PayoutBook(); book.install(terms(alice))
for i in range(250):
    book.settle(alice,f"submitted:e:{i}",1,ts=100,block=30+i,legs=[(BOB,1)])
p1=book.payments_to_page(BOB,limit=100); p2=book.payments_to_page(BOB,limit=100,cursor=p1["next_cursor"])
p3=book.payments_to_page(BOB,limit=100,cursor=p2["next_cursor"])
out["pages"]=[len(p1["entries"]),len(p2["entries"]),len(p3["entries"]),p3["next_cursor"]]
out["coverage"]=p1["coverage"]
for name,fn in [("limit_101",lambda:book.payments_to_page(BOB,limit=101)),
                ("limit_0",lambda:book.payments_to_page(BOB,limit=0)),
                ("foreign_cursor",lambda:book.payments_to_page(CAROL,cursor=p1["next_cursor"])),
                ("malformed_cursor",lambda:book.payments_to_page(BOB,cursor="zz"))]:
    try: fn(); out[name]="NO ERROR"
    except PayoutShapeError as e: out[name]=str(e)
book.settle(alice,"submitted:e:250",1,ts=100,block=999,legs=[(BOB,1)])
try: book.payments_to_page(BOB,cursor=p1["next_cursor"]); out["stale_cursor"]="NO ERROR"
except PayoutShapeError as e: out["stale_cursor"]=str(e)
out["worst_case_entries_one_payee"]=4096*512
out["dust_record_bytes"]=len(canonical_json_bytes(book.get(alice).records[0]))
# 3 full book proof size + root recompute cost (4096 rules, 1 record; then 512-record rule)
full=PayoutBook()
for i in range(4096):
    o=pk(i+1); full.install(terms(o,seq=i))
    full.settle(o,"arrival:t",1,ts=100,block=1,legs=[(BOB,1)])
t0=time.perf_counter(); r=full.root(); out["full_root_first_s"]=round(time.perf_counter()-t0,4)
b=full.payment_proof(pk(4096),"arrival:t")
out["full_book_proof"]={"bytes":len(canonical_json_bytes(b)),
  "hashes":len(b["record_proof"])+len(b["row_proof"]),
  "verify":verify_payment_proof(b,r)}
# root recompute after one settlement at full book (cache invalidated)
times=[]
for i in range(3):
    full.settle(pk(1),f"submitted:e:x{i}",1,ts=100,block=2+i,legs=[(BOB,1)])
    t0=time.perf_counter(); full.root(); times.append(time.perf_counter()-t0)
out["full_root_recompute_median_s"]=round(statistics.median(times),4)
# 512 records one rule proof depth
deep=PayoutBook(); deep.install(terms(alice))
for i in range(512):
    deep.settle(alice,f"submitted:e:{i}",1,ts=100,block=i,legs=[(BOB,1)])
b=deep.payment_proof(alice,"submitted:e:511")
out["deep_proof"]={"hashes":len(b["record_proof"])+len(b["row_proof"]),
  "bytes":len(canonical_json_bytes(b)),"verify":verify_payment_proof(b,deep.root())}
out["max_proof_hashes_bound"]=9+12  # ceil log2 512 + log2 4096
# 4 fairness rotation simulation of sweep order logic (owner order, cursor, 128 attempts incl refusals)
owners=[pk(i+1) for i in range(256)]
def sweep(order,cursor,refuse):
    import bisect
    if cursor is not None:
        cut=bisect.bisect_right(order,cursor); order=order[cut:]+order[:cut]
    attempted=order[:MAX_CLOCK_STEPS_PER_BLOCK]
    served=[o for o in attempted if o not in refuse]
    complete=len(order)<=MAX_CLOCK_STEPS_PER_BLOCK
    return attempted,served,(None if complete else attempted[-1])
refuse=set(owners[:128])
a1,s1,c1=sweep(owners,None,refuse); a2,s2,c2=sweep(owners,c1,refuse)
out["fairness_refused_head"]={"block1_attempted":len(a1),"block1_served":len(s1),
  "block2_served":len(s2),"tail_reached_block2":owners[-1] in a2}
# cursor owner removed
remaining=[o for o in owners if o!=owners[127]]
a3,s3,c3=sweep(remaining,owners[127],set())
out["fairness_cursor_removed_first_attempted_is_next"]=a3[0]==owners[128]
out["sustained_clock_attempts_per_day"]=128*2880
out["loadavg"]=os.getloadavg()
print(json.dumps(out,indent=1,default=str))
