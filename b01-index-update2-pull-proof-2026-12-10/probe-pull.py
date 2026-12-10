"""Request-pull + submitted/clock pays-once audit, real apply_block.

Scripted evaluator (same harness as tests/test_payouts_apply.py): the
clause is represented by legs chosen per trigger kind / executor, so
what is measured is the node machinery -- ids, caps, meters, fees,
ordering -- not Tau evaluation.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tree"))
sys.path.insert(0, os.path.join(HERE, "tree", "tests"))
from test_payouts_apply import (Chain, ALICE, BOB, CAROL, MALLORY, PROPOSER,
    SK_ALICE, SK_BOB, SK_CAROL, SK_MALLORY, install_tx, execute_tx, _ts, _sign)
from consensus.payouts import (PAYOUT_STREAM_INDEX, clock_due_period,
    clock_settlement_id, parse_payout_install, MAX_PULL_STEPS_PER_BLOCK,
    MAX_CLOCK_STEPS_PER_BLOCK, ZERO_PUBKEY)
import consensus.engine as engine

JAN15, FEB1, FEB15, MAR15 = _ts(2026,1,15,12), _ts(2026,2,1), _ts(2026,2,15,12), _ts(2026,3,15,12)
out = {"pull_meter_const": MAX_PULL_STEPS_PER_BLOCK,
       "clock_meter_const": MAX_CLOCK_STEPS_PER_BLOCK}

class PChain(Chain):
    def __init__(self, balances, fee=0):
        super().__init__(balances, fee=fee)
        self.evals = []          # (trigger_kind, executor_is_zero)
        self.legs_by_kind = {}   # kind -> legs dict; falls back to self.legs
        self.skip_unless_zero_executor = False
    def _multi(self, **kwargs):
        vals = kwargs.get("input_stream_values") or {}
        if 30 in vals:
            zero = ZERO_PUBKEY in str(vals.get(3, ""))
            self.evals.append((vals.get(30), zero))
            if self.skip_unless_zero_executor and not zero:
                out_ = {1: "0", 8: "0", 9: str(self.fee), 5: "1", 37: "0"}
                return out_
            saved = self.legs
            self.legs = self.legs_by_kind.get(vals.get(30), saved)
            try:
                return super()._multi(**kwargs)
            finally:
                self.legs = saved
        return super()._multi(**kwargs)

def installed(fee=0, owner_bal=10_000, **kw):
    ch = PChain({ALICE: owner_bal, BOB: 1_000, CAROL: 1_000,
                 MALLORY: 1_000, PROPOSER: 0}, fee=fee)
    ch.lm.rule_offers.accepted_clauses[(ALICE, PAYOUT_STREAM_INDEX)] = \
        "always (o20[t] = 1)."
    kw.setdefault("recipients", [BOB])
    kw.setdefault("anchor_ts", FEB1)
    kw.setdefault("max_per_execution", 1000)
    kw.setdefault("max_per_period", 10_000)
    extra = kw.pop("extra", {"due": True, "max_fires": 12})
    tx = install_tx(extra=extra, **kw)
    ch.block([tx], height=20, ts=JAN15)
    assert ch.accepted(tx), ch.receipt(tx)
    ch.legs = {20: "1", 21: "100", 22: "0"}
    return ch, parse_payout_install(tx)

def pull_tx(presenter=BOB, sk=SK_BOB, seq=0, **extra):
    tx = {"tx_id": f"pull-{presenter[:6]}-{seq}-{extra.get('tag','')}",
          "tx_type": "payout_execute", "sender_pubkey": presenter,
          "sequence_number": seq, "expiration_time": 9_999_999_999,
          "expire_at_height": 1000, "fee_limit": "100",
          "owner": ALICE, "settlement_id": "", "gross": 0,
          "pull_clock": True}
    tx.update({k: v for k, v in extra.items() if k != "tag"})
    return _sign(tx, sk)

def state(ch): return ch.book.get(ALICE)

# --- A. audit: submitted vs clock period id (pre-existing semantics)
ch, terms = installed()
rid = terms.rule_id
raw_clock_id = clock_settlement_id(rid, 0)
ex = execute_tx(executor=CAROL, sk=SK_CAROL, seq=0,
                settlement_id=raw_clock_id, gross=0)
ch.block([ex], height=21, ts=FEB15)
out["A_submitted_raw_clock_id"] = {
    "accepted": ch.accepted(ex),
    "settlements": list(state(ch).settlements),
    "bob_delta_total": ch.bal[BOB] - 1000,
    "fires": state(ch).fires,
    "note": "submitted paid 100 under submitted:<executor>:clock:... "
            "then the same block's sweep paid the clock period 100 again"}
# A2: period cap = one payment bounds the pair
ch, terms = installed(max_per_period=100, max_per_execution=100)
ex = execute_tx(executor=CAROL, sk=SK_CAROL, seq=0,
                settlement_id="inv-1", gross=0)
ch.block([ex], height=21, ts=FEB15)
out["A2_period_cap_100"] = {
    "bob_delta": ch.bal[BOB] - 1000, "fires": state(ch).fires,
    "settlements": list(state(ch).settlements),
    "due_still_open": clock_due_period(state(ch), FEB15)}
ch.block([], height=22, ts=MAR15)
out["A2_next_period_clock"] = {"bob_delta": ch.bal[BOB] - 1000,
                               "fires": state(ch).fires}

# --- B. pull: before due / at due / again / next block, presenter fee
ch, terms = installed(fee=10)
early = pull_tx(seq=0, tag="early")
ch.block([early], height=21, ts=JAN15 + 3600)
out["B_pull_before_due"] = {"accepted": ch.accepted(early),
    "receipt": ch.receipt(early), "bob": ch.bal[BOB],
    "evals": list(ch.evals), "settlements": list(state(ch).settlements)}
seq_bob = ch.seq.get(BOB, 0)
p1 = pull_tx(seq=seq_bob, tag="due")
ch.block([p1], height=22, ts=FEB15)
out["B_pull_at_due_same_block_sweep"] = {
    "accepted": ch.accepted(p1), "bob": ch.bal[BOB],
    "alice": ch.bal[ALICE], "proposer": ch.bal[PROPOSER],
    "fires": state(ch).fires, "total_spent": state(ch).total_spent,
    "settlements": list(state(ch).settlements),
    "records": [(r["id"], r["block"], r["legs"]) for r in state(ch).records],
    "due_after": clock_due_period(state(ch), FEB15),
    "evals": list(ch.evals)}
# second pull same period, other presenter; and next period pull pays
p2 = pull_tx(presenter=CAROL, sk=SK_CAROL, seq=ch.seq.get(CAROL, 0), tag="again")
ch.block([p2], height=23, ts=FEB15 + 3600)
out["B_pull_again_same_period"] = {"accepted": ch.accepted(p2),
    "receipt": ch.receipt(p2), "bob": ch.bal[BOB], "fires": state(ch).fires}
p3 = pull_tx(seq=ch.seq.get(BOB, 0), tag="next")
ch.block([p3], height=24, ts=MAR15)
out["B_pull_next_period"] = {"accepted": ch.accepted(p3), "bob": ch.bal[BOB],
    "fires": state(ch).fires, "settlements": list(state(ch).settlements)}

# --- C. same-block race: two pulls, one block, tx order decides
ch, terms = installed(fee=10)
pa = pull_tx(seq=0, tag="race-a")
pb = pull_tx(presenter=CAROL, sk=SK_CAROL, seq=0, tag="race-b")
ch.block([pa, pb], height=21, ts=FEB15)
out["C_two_pulls_one_block"] = {
    "first_accepted": ch.accepted(pa), "second_accepted": ch.accepted(pb),
    "second_receipt": ch.receipt(pb), "bob": ch.bal[BOB],
    "carol": ch.bal[CAROL], "fires": state(ch).fires,
    "records": len(state(ch).records)}
# C2: sweep first (empty block), pull after finds nothing due
ch, terms = installed()
ch.block([], height=21, ts=FEB15)
p = pull_tx(seq=0, tag="late")
ch.block([p], height=22, ts=FEB15 + 3600)
out["C2_sweep_then_pull"] = {"bob_delta": ch.bal[BOB] - 1000,
    "pull_accepted": ch.accepted(p), "fires": state(ch).fires}

# --- D. skip verdict on pull does not burn the period; sweep pays
ch, terms = installed()
ch.skip_unless_zero_executor = True
p = pull_tx(seq=0, tag="skip")
ch.block([p], height=21, ts=FEB15)
out["D_pull_skip_then_sweep_same_block"] = {
    "pull_accepted": ch.accepted(p), "receipt": ch.receipt(p),
    "bob_delta": ch.bal[BOB] - 1000, "fires": state(ch).fires,
    "settlements": list(state(ch).settlements), "evals": list(ch.evals)}

# --- E. insufficient: pull refuses, no signal from pull, sweep signals,
#        funding later in period, pull pays late
ch, terms = installed(owner_bal=50)
p = pull_tx(seq=0, tag="insuf")
ch.block([p], height=21, ts=FEB15)
out["E_pull_insufficient"] = {"accepted": ch.accepted(p),
    "receipt": ch.receipt(p), "bob_delta": ch.bal[BOB] - 1000,
    "settlements": list(state(ch).settlements),
    "due_still_open": clock_due_period(state(ch), FEB15)}
ch.bal[ALICE] = 10_000
p = pull_tx(seq=ch.seq.get(BOB, 0), tag="funded")
ch.block([p], height=22, ts=FEB15 + 3600)
out["E_pull_after_funding"] = {"accepted": ch.accepted(p),
    "bob_delta": ch.bal[BOB] - 1000, "fires": state(ch).fires,
    "settlements": list(state(ch).settlements)}

# --- F. max_total overrun: pull refuses like the sweep
ch, terms = installed(extra={"due": True, "max_total": 150})
p = pull_tx(seq=0, tag="mt1"); ch.block([p], height=21, ts=FEB15)
p = pull_tx(seq=ch.seq.get(BOB, 0), tag="mt2")
ch.block([p], height=22, ts=MAR15)
out["F_max_total_150"] = {"bob_delta": ch.bal[BOB] - 1000,
    "second_pull_accepted": ch.accepted(p), "receipt": ch.receipt(p),
    "fires": state(ch).fires, "total_spent": state(ch).total_spent}

# --- G. separate meter (constant patched 128 -> 2 for the probe):
#        3 due rules, 3 pulls one block; 3rd refused by pull meter,
#        sweep still pays it in the same block.
owners = [(ALICE, SK_ALICE), (CAROL, SK_CAROL), (MALLORY, SK_MALLORY)]
ch = PChain({ALICE: 10_000, BOB: 1_000, CAROL: 10_000, MALLORY: 10_000,
             PROPOSER: 0})
txs = []
for i, (owner, sk) in enumerate(owners):
    ch.lm.rule_offers.accepted_clauses[(owner, PAYOUT_STREAM_INDEX)] = \
        "always (o20[t] = 1)."
    txs.append(install_tx(owner=owner, sk=sk, seq=0, recipients=[BOB],
                          anchor_ts=FEB1, max_per_execution=1000,
                          max_per_period=10_000,
                          extra={"due": True, "max_fires": 12}))
ch.block(txs, height=20, ts=JAN15)
ch.legs = {20: "1", 21: "100", 22: "0"}
pulls = []
for i, (owner, _sk) in enumerate(owners):
    tx = pull_tx(presenter=BOB, sk=SK_BOB, seq=i, tag=f"meter{i}")
    tx["owner"] = owner
    pulls.append(_sign(tx, SK_BOB))
saved = engine.MAX_PULL_STEPS_PER_BLOCK
engine.MAX_PULL_STEPS_PER_BLOCK = 2
try:
    ch.block(pulls, height=21, ts=FEB15)
finally:
    engine.MAX_PULL_STEPS_PER_BLOCK = saved
out["G_pull_meter_patched_to_2"] = {
    "accepted": [ch.accepted(t) for t in pulls],
    "third_receipt": ch.receipt(pulls[2]),
    "bob_delta": ch.bal[BOB] - 1000,
    "fires_by_owner": [ch.book.get(o).fires for o, _ in owners],
    "note": "third period paid by the sweep in the same block"}

# --- H. scope limit: submitted after pull, clause ignores kind,
#        period cap allows both -> both pay (separate authorization)
ch, terms = installed()
p = pull_tx(seq=0, tag="scope"); ch.block([p], height=21, ts=FEB15)
ex = execute_tx(executor=CAROL, sk=SK_CAROL, seq=0,
                settlement_id="inv-9", gross=0)
ch.block([ex], height=22, ts=FEB15 + 3600)
out["H_submitted_after_pull_cap_allows"] = {
    "bob_delta": ch.bal[BOB] - 1000, "fires": state(ch).fires,
    "settlements": list(state(ch).settlements)}
# H2: clause gates on trigger kind 3 only -> submitted settles nothing
ch, terms = installed()
ch.legs_by_kind = {"2": {20: "0"}, "3": {20: "1", 21: "100", 22: "0"}}
ex = execute_tx(executor=CAROL, sk=SK_CAROL, seq=0,
                settlement_id="inv-10", gross=0)
ch.block([ex], height=21, ts=FEB15)
out["H2_clause_gates_kind3"] = {"submitted_accepted": ch.accepted(ex),
    "bob_delta": ch.bal[BOB] - 1000, "fires": state(ch).fires,
    "settlements": list(state(ch).settlements)}

# --- I. malformed pull forms refused; unsigned-flag rewrite fails sig
ch, terms = installed()
bad = pull_tx(seq=0, tag="badid", settlement_id="x")
ch.block([bad], height=21, ts=FEB15)
out["I_pull_with_id"] = {"accepted": ch.accepted(bad),
                         "receipt": ch.receipt(bad)}
# proposer flips a signed submitted tx into a pull: signature breaks
flip = execute_tx(executor=CAROL, sk=SK_CAROL, seq=0,
                  settlement_id="", gross=0)
flip["pull_clock"] = True
ch.block([flip], height=22, ts=FEB15)
out["I_proposer_flip_to_pull"] = {"accepted": ch.accepted(flip),
    "bob_delta": ch.bal[BOB] - 1000, "fires": state(ch).fires}

out["loadavg"] = os.getloadavg()
print(json.dumps(out, indent=1, default=str))
