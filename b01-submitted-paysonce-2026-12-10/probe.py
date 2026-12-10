"""Submitted pays-once probe: squat, prune replay, namespace burn,
clock/arrival normality. Simulates the engine's submitted path at
book level: before the fix the raw presenter id is the key; after
the fix the engine derives submitted:<executor>:<raw> via
payouts.submitted_settlement_id (used here when present)."""
import json, sys
sys.path.insert(0, sys.argv[1])
from consensus import periods
from consensus import payouts as P

A, B, ALICE, MALLORY = "aa"*48, "bb"*48, "11"*48, "22"*48
JAN1 = 1767225600
scoped = getattr(P, "submitted_settlement_id", None)

def key(executor, raw):
    return scoped(executor, raw) if scoped else raw

def book():
    b = P.PayoutBook()
    b.install(P.PayoutTerms(owner=A, max_per_execution=1000,
        max_per_period=10**9, recipients=(B,),
        period_kind=periods.PERIOD_MONTH, anchor_ts=JAN1,
        sequence_number=1, due=True, max_fires=1000))
    return b

def attempt(b, executor, raw, amount=1):
    k = key(executor, raw)
    try:
        total = b.check_execution(A, k, [(B, amount)], ts=JAN1)
    except P.PayoutShapeError as e:
        return f"refused: {e}"
    b.settle(A, k, total, ts=JAN1)
    return f"settled {total}"

out = {"scoped_helper_present": scoped is not None}

# S1 squat: Mallory burns invoice-1, then Alice presents it.
b = book()
out["s1_mallory_first"] = attempt(b, MALLORY, "invoice-1")
out["s1_alice_legit"] = attempt(b, ALICE, "invoice-1")
out["s1_alice_replay_own"] = attempt(b, ALICE, "invoice-1")
out["s1_spent"] = b.get(A).spent_in_period

# S2 prune replay / cap: Alice settles invoice-1, then fills with
# distinct submitted ids, then replays invoice-1 and tries a new id.
b = book()
out["s2_first"] = attempt(b, ALICE, "invoice-1")
filled = refused = 0
first_refusal = None
for i in range(600):
    r = attempt(b, ALICE, f"fill-{i}")
    if r.startswith("settled"):
        filled += 1
    else:
        refused += 1
        if first_refusal is None:
            first_refusal = (i, r)
out["s2_filled_settled"] = filled
out["s2_filled_refused"] = refused
out["s2_first_refusal"] = first_refusal
out["s2_replay_invoice1"] = attempt(b, ALICE, "invoice-1")
out["s2_new_id_after_fill"] = attempt(b, ALICE, "invoice-2")
out["s2_keys_kept"] = len(b.get(A).settlements)
out["s2_spent"] = b.get(A).spent_in_period

# S3 namespace burn: submitted raw id equal to this period's clock id.
b = book()
cid = P.clock_settlement_id(b.get(A).terms.rule_id, 0)
out["s3_submitted_clock_id"] = attempt(b, MALLORY, cid)
out["s3_clock_key_burned"] = b.get(A).already_settled(cid)
try:
    b.settle_clock(A, cid, 1, ts=JAN1)
    out["s3_clock_settle"] = "settled 1"
except Exception as e:
    out["s3_clock_settle"] = f"refused: {e}"

# S4 clock/arrival normality + arrival flood vs clock key.
b = book()
cid = P.clock_settlement_id(b.get(A).terms.rule_id, 0)
b.settle_clock(A, cid, 5, ts=JAN1)
aid = P.arrival_settlement_id("tx-1")
b.settle(A, aid, 5, ts=JAN1)
out["s4_clock_dup_refused"] = b.get(A).already_settled(cid)
out["s4_arrival_dup_refused"] = b.get(A).already_settled(aid)
for i in range(600):
    b.settle(A, P.arrival_settlement_id(f"flood-{i}"), 1, ts=JAN1)
out["s4_clock_key_after_600_arrivals"] = b.get(A).already_settled(cid)
out["s4_keys_kept"] = len(b.get(A).settlements)
# submitted still works after arrival flood
out["s4_submitted_after_flood"] = attempt(b, ALICE, "invoice-9")

print(json.dumps(out, indent=1))
