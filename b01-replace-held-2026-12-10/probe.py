"""Replace-install over held>0 probe, engine level (real apply_block).

Reuses the scripted-evaluator harness from tests/test_payouts_apply.py.
Scenario: install rule, settle a submitted execution whose only leg
pays 300 into the rule's held balance (recipient index 255), then
try to replace-install a fresh rule for the same owner.
Controls: removal over held>0 (existing refusal), replace-install
with held==0 (must stay allowed).
"""
import importlib.util, json, sys, traceback
tree = sys.argv[1]
sys.path.insert(0, tree)
spec = importlib.util.spec_from_file_location(
    "tpa", tree + "/tests/test_payouts_apply.py")
tpa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tpa)
from consensus.payouts import parse_payout_install

out = {}

def held_chain():
    ch, terms = tpa._installed_chain()
    # one leg: 300 -> recipient index 255 (held balance)
    ch.legs = {20: "1", 21: "300", 22: "255"}
    ex = tpa.execute_tx(settlement_id="fund-held-1", gross=300)
    ch.block([ex], height=21, ts=tpa.NOW)
    assert ch.accepted(ex), ch.receipt(ex)
    assert ch.book.get(tpa.ALICE).held == 300, ch.book.get(tpa.ALICE).held
    assert ch.bal[tpa.ALICE] == 10_000 - 300
    return ch, terms

# R1: replace-install over held=300
ch, terms = held_chain()
out["r1_held_before"] = ch.book.get(tpa.ALICE).held
out["r1_rule_before"] = terms.rule_id
rep = tpa.install_tx(seq=1, max_per_period=2000)
rep_terms = parse_payout_install(rep)
out["r1_replacement_rule"] = rep_terms.rule_id
try:
    ch.block([rep], height=22, ts=tpa.NOW)
    out["r1_block"] = "applied"
    out["r1_accepted"] = ch.accepted(rep)
    out["r1_receipt"] = ch.receipt(rep)
    st = ch.book.get(tpa.ALICE)
    out["r1_held_after"] = st.held if st else None
    out["r1_rule_after"] = st.terms.rule_id if st else None
    out["r1_alice_balance"] = ch.bal[tpa.ALICE]
except Exception as e:
    out["r1_block"] = f"raised {type(e).__name__}: {e}"
    out["r1_trace_tail"] = traceback.format_exc().strip().splitlines()[-3:]

# R2 control: removal over held=300 (existing clean refusal)
ch, terms = held_chain()
rm = tpa.remove_tx(seq=1, rule_id=terms.rule_id)
ch.block([rm], height=22, ts=tpa.NOW)
out["r2_remove_accepted"] = ch.accepted(rm)
out["r2_remove_receipt"] = ch.receipt(rm)
out["r2_held_after"] = ch.book.get(tpa.ALICE).held

# R3 control: replace-install with held==0 stays allowed
ch, terms = tpa._installed_chain()
rep = tpa.install_tx(seq=1, max_per_period=2000)
ch.block([rep], height=21, ts=tpa.NOW)
out["r3_replace_held0_accepted"] = ch.accepted(rep)
out["r3_rule_after"] = ch.book.get(tpa.ALICE).terms.rule_id
out["r3_replacement_rule"] = parse_payout_install(rep).rule_id

# R4 control: draw held to zero, then replace-install is allowed
# (the supplement-4 reinstall path, once funds are out).
ch, terms = held_chain()
ch.legs = {20: "1", 21: "300", 22: "0"}
draw = tpa.execute_tx(seq=1, settlement_id="draw-held-1", gross=300,
                      extra={"source": "held"})
ch.block([draw], height=22, ts=tpa.NOW)
out["r4_draw_accepted"] = ch.accepted(draw)
out["r4_held_after_draw"] = ch.book.get(tpa.ALICE).held
out["r4_bob_balance"] = ch.bal[tpa.BOB]
rep = tpa.install_tx(seq=1, max_per_period=2000)
ch.block([rep], height=23, ts=tpa.NOW)
out["r4_replace_after_draw_accepted"] = ch.accepted(rep)
out["r4_rule_after"] = ch.book.get(tpa.ALICE).terms.rule_id

print(json.dumps(out, indent=1, default=str))
