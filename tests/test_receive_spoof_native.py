"""Sender-spoof resistance of the receive record (Bounty 03, #47).

Added 3 Dec 2026 in answer to the stream-safety point raised on
issue #47: can a sender-supplied value sitting on a record stream
(i33..i39) in the caller's base map survive into a receive
evaluation and change the verdict?

The record map is built by consensus.receive.receive_values, which
copies the base map and then writes the record streams
unconditionally, after every base value is already in place. These
tests run that construction through the genuine Tau interpreter
(the production session evaluate, as in
tests/test_receive_record_native.py) with a hostile base map:

A. Base map claims an unknown condition (i33 = 42) on a leg that
   carries no condition: the fed record is the zero record and the
   leg is accepted. The sender's 42 never reaches the clause.
B. Base map claims "no condition" (i33 = 0) on a leg that carries
   unknown condition 42: the condition step feeds 42 and the leg is
   refused with code 1. The sender's 0 does not mask the record.
C. Base map inflates the allowance stream (i35 = 800) on a leg
   whose condition 7 publishes allowance 300, below the receiver's
   minimum of 500: the condition step feeds 300 and the leg is
   refused with code 2. The sender's 800 does not lift the record.
"""

import os
from datetime import datetime, timezone

import pytest
from py_ecc.bls import G2Basic

import chain_state
import tau_manager
from consensus import receive
from consensus.receive import (
    AttachedCondition,
    ReceiveLeg,
    evaluate_receive,
)
from tau_session import InProcessSession


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENESIS_TAU = os.path.join(REPO_ROOT, "genesis.tau")
TRANSFER_RULE = os.path.join(REPO_ROOT, "rules", "04_handle_valid_transfer.tau")


def _native_available():
    try:
        import tau_native

        tau_native.load_tau_module()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _native_available(), reason="native tau module not built")


def _seed_interpreter(iface):
    import json

    tau_manager.tau_direct_interface = iface
    tau_manager.tau_test_mode = False
    tau_manager.tau_ready.set()
    chain_state.save_application_rules_state("")
    with open(TRANSFER_RULE) as fh:
        tau_manager.communicate_with_tau(
            rule_text=fh.read(), target_output_stream_index=0,
            apply_rules_update=False, source="seed-transfer-rule",
        )
    with open(os.path.join(REPO_ROOT, "data", "genesis.json")) as fh:
        consensus_rules = json.load(fh)["consensus_rules"]
    tau_manager.communicate_with_tau(
        rule_text=chain_state._preprocess_tau_spec_text(consensus_rules),
        target_output_stream_index=0,
        apply_rules_update=False, source="seed-genesis-consensus",
    )


@pytest.fixture(autouse=True)
def live_tau():
    import tau_native

    iface = tau_native.TauInterface(GENESIS_TAU)
    old_iface = tau_manager.tau_direct_interface
    old_mode = tau_manager.tau_test_mode
    prev_rules_state = chain_state.get_application_rules_state()
    _seed_interpreter(iface)
    yield iface
    tau_manager.tau_direct_interface = old_iface
    tau_manager.tau_test_mode = old_mode
    tau_manager.tau_ready.clear()
    chain_state.save_application_rules_state(prev_rules_state)


def _key(seed: int):
    return seed, G2Basic.SkToPk(seed).hex()


SK_S, S = _key(11111)
SK_R, R = _key(44444)


def _ts(year, month, day, hour=0):
    return int(datetime(year, month, day, hour, tzinfo=timezone.utc).timestamp())


T0 = _ts(2026, 12, 1)
FAR_TS = _ts(2027, 6, 1)
WEEK = 604800


class RecordingStepper:
    """step(values) -> outputs, through the real interpreter."""

    def __init__(self):
        self.session = InProcessSession()
        self.calls = []

    def __call__(self, values):
        outputs = self.session.evaluate(
            values, multi=True, apply_rules_update=False, record=False)
        self.calls.append((dict(values), dict(outputs or {})))
        return outputs or {}


def _seed_clause(clause: str):
    from consensus.rule_offers import canonicalize_clause_v1

    tau_manager.communicate_with_tau(
        rule_text=canonicalize_clause_v1(clause),
        target_output_stream_index=0,
        apply_rules_update=True, source="native-receive-clause",
    )


# The receiver's clause, unchanged from
# tests/test_receive_record_native.py: bare step accepts; condition
# 7 accepts at allowance >= 500 and refuses with code 2 below it;
# conditions 8 and 9 hold; any other condition refuses with code 1.
MAIN_RECEIVE_CLAUSE = (
    "always ("
    " (i33[t]:bv[64] = { #x0000000000000000 }:bv[64]"
    " -> o40[t]:bv[16] = { #x0000 }:bv[16])"
    " && ((i33[t]:bv[64] = { #x0000000000000007 }:bv[64]"
    " && i35[t]:bv[24] >= { #x0001f4 }:bv[24])"
    " -> o40[t]:bv[16] = { #x0000 }:bv[16])"
    " && ((i33[t]:bv[64] = { #x0000000000000007 }:bv[64]"
    " && i35[t]:bv[24] < { #x0001f4 }:bv[24])"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000002 }:bv[64]))"
    " && ((i33[t]:bv[64] = { #x0000000000000008 }:bv[64]"
    " || i33[t]:bv[64] = { #x0000000000000009 }:bv[64])"
    " -> o40[t]:bv[16] = { #x0001 }:bv[16])"
    " && ((i33[t]:bv[64] != { #x0000000000000000 }:bv[64]"
    " && i33[t]:bv[64] != { #x0000000000000007 }:bv[64]"
    " && i33[t]:bv[64] != { #x0000000000000008 }:bv[64]"
    " && i33[t]:bv[64] != { #x0000000000000009 }:bv[64])"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000001 }:bv[64]))"
    " )."
)

COND7_LOW = AttachedCondition(
    identifier=7, period_seconds=WEEK, allowance=300,
    hold_seconds=0, refund_deadline=FAR_TS)
COND42_UNKNOWN = AttachedCondition(
    identifier=42, period_seconds=0, allowance=0,
    hold_seconds=0, refund_deadline=FAR_TS)

LEG = ReceiveLeg(amount=2000, sender=S, recipient=R,
                 leg_kind=receive.LEG_KIND_ORDINARY, leg_index=0)


def test_spoof_unknown_condition_not_injected_native():
    _seed_clause(MAIN_RECEIVE_CLAUSE)
    step = RecordingStepper()
    hostile = {33: "42", 34: "1", 35: "1", 36: "999999", 37: "1",
               38: "3", 39: "7"}
    outcome = evaluate_receive(
        step, leg=LEG, conditions=[], base_values=hostile, ts=T0)
    assert outcome.verdict == receive.VERDICT_ACCEPT
    assert outcome.steps == [(0, 0, 0)]
    fed = step.calls[0][0]
    assert [fed[s] for s in (33, 34, 35, 36, 37)] == ["0"] * 5
    assert fed[38] == "1"
    assert fed[39] == "0"


def test_spoof_zero_does_not_mask_real_condition_native():
    _seed_clause(MAIN_RECEIVE_CLAUSE)
    step = RecordingStepper()
    hostile = {33: "0", 34: "0", 35: "0", 36: "0", 37: "0"}
    outcome = evaluate_receive(
        step, leg=LEG, conditions=[COND42_UNKNOWN],
        base_values=hostile, ts=T0)
    assert outcome.verdict == receive.VERDICT_REFUSE
    assert outcome.reason == 1
    fed = [values for values, _ in step.calls]
    assert fed[1][33] == "42"


def test_spoof_inflated_allowance_does_not_lift_record_native():
    _seed_clause(MAIN_RECEIVE_CLAUSE)
    step = RecordingStepper()
    hostile = {35: "800"}
    outcome = evaluate_receive(
        step, leg=LEG, conditions=[COND7_LOW],
        base_values=hostile, ts=T0)
    assert outcome.verdict == receive.VERDICT_REFUSE
    assert outcome.reason == 2
    fed = [values for values, _ in step.calls]
    assert fed[1][33] == "7"
    assert fed[1][35] == "300"
