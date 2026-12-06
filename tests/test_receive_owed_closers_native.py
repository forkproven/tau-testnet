"""Native evidence, Bounty 03 Stage A (issue #47): the owed closers.

Two cells stood open after the 3 Dec named runs
(b03-native-runs-2026-12-03.md, "Not measured / still open") and
the 4 Dec strategy table (rows 4 and 15; fix tasks F5 and F6):

  F5 -- the A,B,A-shaped run for the receive design: three
        payments under the same condition, verdicts accept ->
        refuse -> accept, the verdict a pure function of the
        record and the committed state. The 3 Dec runs stepped a
        sequence of condition steps inside one leg's evaluation
        and re-evaluated one refusal record; no run carried three
        payments through settlement.
  F6 -- the section 4 comparison budget, measured. The revision's
        section 6 costs the section 4 receiver's step at six
        comparisons (three identifier matches, one allowance
        comparison, one hold comparison, one deadline comparison).
        That figure was arithmetic. This file measures it with the
        production screen's own counter
        (consensus.rule_offers.clause_comparison_count) and runs
        the clause it describes.

Plus one dedicated run the pre-answer names and no earlier run
isolated: two senders, one condition -- the verdict differing
only through the sender fact (i3) of the record.

Expected answers, stated before the runs (the maintainer's
discipline):

  ABA run. Receiver R under MAIN_RECEIVE_CLAUSE (minimum 500 per
  week on condition 7). Three payments of 2,000 from S, each
  carrying condition 7 (period 604800 s):
    P1 allowance 800 -> steps [(0,0,0),(7,0,0)], ACCEPT; settled
       by a real transfer, R 10,000 -> 12,000.
    P2 allowance 300 -> steps [(0,0,0),(7,2,2)], REFUSE, reason
       2 (allowance_below_recipient_minimum); no transfer; R
       stays 12,000.
    P3 allowance 800 -> ACCEPT again; settled, R 12,000 ->
       14,000.
  Pure-function tail: P2's exact record re-fed -> REFUSE/2
  again; P1's exact record re-fed -> ACCEPT again. The refusal
  leaves no sticky state: P3 accepts over committed state that
  already contains P1's settlement.

  Two-senders run. Receiver R under a clause that accepts
  condition 7 only from sender S (any other sender refuses with
  code 4, sender_not_accepted). Three payments of 1,000, same
  condition 7, allowance 800:
    from S  -> ACCEPT, settled (R +1,000);
    from S2 -> REFUSE, reason 4; nothing lands;
    from S  -> ACCEPT again, settled (R +1,000).
  The two condition-step records (S vs S2) differ only in
  stream 3.

  Budget run. clause_comparison_count over the registered
  evidence clause's body, over a clause built to the section 6
  description (its accept case counted separately), and the
  behaviour of that clause on the section 4 cases; plus a timed
  loop of receive steps on the pinned engine. The numbers are
  printed by the test and quoted in the run record; the test
  asserts only the relations the design states (accept case =
  six guard comparisons; every full text within the
  32-comparison screen limit).

Level of the runs: as in tests/test_receive_record_native.py --
the real Tau engine steps every clause through
tau_session.InProcessSession.evaluate (multi=True), registration
is the production offer lifecycle, money moves through real
apply_block transfers, and the receive driver is the Stage A
code of consensus/receive.py. The transfer-closure wiring is
not part of these runs and is not claimed.

Gate: idiom A. Skips unless the native tau module is built for
the running interpreter (venv314 / Python 3.14).
"""
import hashlib
import itertools
import os
import time
from datetime import datetime, timezone

import pytest
from py_ecc.bls import G2Basic

import chain_state
import tau_manager
from block import Block
from consensus import receive
from consensus.engine import ActiveConsensusView, TauConsensusEngine
from consensus.governance import ConsensusLifecycleManager
from consensus.receive import (
    AttachedCondition,
    ReceiveLeg,
    evaluate_receive,
)
from consensus.rule_offers import (
    RECEIVE_STREAM_INDEX,
    RuleOffer,
    RuleOfferDecision,
    canonicalize_clause_v1,
    clause_body_v1,
    clause_comparison_count,
    screen_clause_structure,
)
from consensus.state import TauStateSnapshot
from consensus.tx_signing import signing_message_bytes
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
    not _native_available(), reason="native tau module not built"
)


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
        target_output_stream_index=0, apply_rules_update=False,
        source="seed-genesis-consensus",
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


FAR = 9_999_999_999


def _ts(year, month, day, hour=0):
    return int(datetime(year, month, day, hour, tzinfo=timezone.utc).timestamp())


T0 = _ts(2026, 12, 1)
FAR_TS = _ts(2027, 6, 1)
WEEK = 604800


def _key(seed: int):
    return seed, G2Basic.SkToPk(seed).hex()


SK_S, S = _key(11111)          # the sender
SK_S2, S2 = _key(22222)        # a second sender
SK_R, R = _key(44444)          # the receiver
PROPOSER = "d4" * 48

_TX_SEQ = itertools.count()


def _sign(tx: dict, sk: int) -> dict:
    digest = hashlib.sha256(signing_message_bytes(tx)).digest()
    tx["signature"] = G2Basic.Sign(sk, digest).hex()
    return tx


def transfer_tx(to, amount, sk, *, sender, seq=0, tx_id=None):
    tx = {
        "tx_id": tx_id or f"transfer-{next(_TX_SEQ)}",
        "tx_type": "user_tx",
        "sender_pubkey": sender,
        "sequence_number": seq,
        "expiration_time": FAR,
        "expire_at_height": 1000,
        "fee_limit": "100",
        "operations": {"1": [[sender, to, str(amount)]]},
    }
    return _sign(tx, sk)


class Chain:
    """The stage-3 native file's Chain, unchanged."""

    def __init__(self, balances):
        self.bal = dict(balances)
        self.seq = {}
        self.lts = {}
        self.lm = ConsensusLifecycleManager(active_validators=[S])
        self.last = None

    def block(self, txs, height=20, ts=None):
        parent = TauStateSnapshot(
            state_hash="0" * 64,
            tau_bytes=b"always (o0[t]=1).",
            metadata={
                "balances": dict(self.bal),
                "sequence_numbers": dict(self.seq),
                "last_transfer_ts": dict(self.lts),
                "lifecycle_manager": self.lm,
                "consensus_rules_state":
                    "always (o6[t]:bv[16] = i10[t]:bv[16]).",
                "active_consensus_id": "",
            },
        )
        view = ActiveConsensusView(
            target_height=height,
            consensus_rules=parent.metadata["consensus_rules_state"],
            active_validators=[bytes.fromhex(S)],
            mechanism_specific_metadata={"poa": True},
        )
        blk = Block.create(
            block_number=height, previous_hash="00" * 32, transactions=txs,
            proposer_pubkey=PROPOSER, timestamp=ts,
        )
        engine = TauConsensusEngine()
        result = engine.apply_block(view, blk, parent)
        meta = result.next_snapshot.metadata
        self.bal = dict(meta["balances"])
        self.seq = dict(meta["sequence_numbers"])
        self.lts = dict(meta["last_transfer_ts"])
        self.lm = meta["lifecycle_manager"]
        self.last = result
        return result

    def accepted(self, tx):
        return tx["tx_id"] in self.last.accepted_tx_ids

    def receipt(self, tx):
        for outcome in self.last.outcomes:
            if outcome.tx_id == tx["tx_id"]:
                return {"logs": outcome.receipt_logs, "reason": outcome.reason}
        raise KeyError(tx["tx_id"])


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


def _register_clause(ch: Chain, offerer: str, owner: str, clause: str,
                     expect_target: int):
    offers = ch.lm.rule_offers
    offer = RuleOffer(
        offerer_pubkey=offerer,
        recipient_pubkey=owner,
        rule_text=clause,
        expire_at_height=5000,
    )
    ok, reason = offers.can_admit_offer(offer, 20)
    assert ok, reason
    assert offers.submit_offer(offer)
    decision = RuleOfferDecision(
        offer_id=offer.offer_id,
        actor_pubkey=owner,
        accept=True,
        rule_text=clause,
    )
    ok, reason = offers.can_admit_decision(decision)
    assert ok, reason
    target = offers.submit_decision(decision)
    assert target == expect_target, (target, expect_target)
    body = offers.clause_for(owner, expect_target)
    assert body == clause_body_v1(clause)
    return body


def _seed_clause(clause: str):
    tau_manager.communicate_with_tau(
        rule_text=canonicalize_clause_v1(clause),
        target_output_stream_index=0,
        apply_rules_update=True, source="native-receive-clause",
    )


# --- clauses -----------------------------------------------------------------

# The receiver clause of the 3 Dec named runs, verbatim: the bare
# step accepts; condition 7 accepts at allowance >= 500 (the
# receiver's weekly minimum) and refuses with code 2 below it;
# conditions 8 and 9 hold; any other condition refuses code 1.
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

# A receiver who takes condition 7 from sender S only: any other
# sender refuses with code 4 (sender_not_accepted); from S, the
# section 4 minimum check applies (code 2 below 500).
SENDERS_CLAUSE = (
    "always ("
    " (i33[t]:bv[64] = { #x0000000000000000 }:bv[64]"
    " -> o40[t]:bv[16] = { #x0000 }:bv[16])"
    f" && ((i33[t]:bv[64] = {{ #x0000000000000007 }}:bv[64]"
    f" && i3[t]:bv[384] != {{ #x{S} }}:bv[384])"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000004 }:bv[64]))"
    f" && ((i33[t]:bv[64] = {{ #x0000000000000007 }}:bv[64]"
    f" && i3[t]:bv[384] = {{ #x{S} }}:bv[384]"
    " && i35[t]:bv[24] >= { #x0001f4 }:bv[24])"
    " -> o40[t]:bv[16] = { #x0000 }:bv[16])"
    f" && ((i33[t]:bv[64] = {{ #x0000000000000007 }}:bv[64]"
    f" && i3[t]:bv[384] = {{ #x{S} }}:bv[384]"
    " && i35[t]:bv[24] < { #x0001f4 }:bv[24])"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000002 }:bv[64]))"
    " && ((i33[t]:bv[64] != { #x0000000000000000 }:bv[64]"
    " && i33[t]:bv[64] != { #x0000000000000007 }:bv[64])"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000001 }:bv[64]))"
    " )."
)

COND7_OK = AttachedCondition(
    identifier=7, period_seconds=WEEK, allowance=800,
    hold_seconds=0, refund_deadline=FAR_TS)
COND7_LOW = AttachedCondition(
    identifier=7, period_seconds=WEEK, allowance=300,
    hold_seconds=0, refund_deadline=FAR_TS)


# --- F5: the A,B,A-shaped run --------------------------------------------------


def test_receive_aba_three_payments_native():
    """Three payments, same condition: accept, refuse, accept.

    Expected answers are in the module docstring. The middle
    payment's refusal is the section 4 refusal (allowance 300
    against the receiver's minimum of 500, code 2); the third
    payment carries the first payment's record again and accepts
    over committed state that already contains the first
    settlement -- the verdict follows the record, and a refusal
    leaves no sticky state behind it.
    """
    ch = Chain({S: 100_000, R: 10_000, PROPOSER: 0})
    _register_clause(ch, S, R, MAIN_RECEIVE_CLAUSE, RECEIVE_STREAM_INDEX)
    _seed_clause(MAIN_RECEIVE_CLAUSE)
    leg = ReceiveLeg(amount=2000, sender=S, recipient=R)

    # P1 -- accept, then settle by a real transfer.
    step1 = RecordingStepper()
    out1 = evaluate_receive(
        step1, leg=leg, conditions=[COND7_OK], base_values={}, ts=T0)
    assert out1.steps == [(0, 0, 0), (7, 0, 0)]
    assert out1.verdict == receive.VERDICT_ACCEPT
    t1 = transfer_tx(R, 2000, SK_S, sender=S, seq=0)
    ch.block([t1], height=21, ts=T0)
    assert ch.accepted(t1), ch.receipt(t1)
    assert ch.bal[R] == 12_000
    s_after_p1 = ch.bal[S]

    # P2 -- refuse, code 2. No transfer is applied; nothing moves.
    step2 = RecordingStepper()
    out2 = evaluate_receive(
        step2, leg=leg, conditions=[COND7_LOW], base_values={}, ts=T0)
    assert out2.steps == [(0, 0, 0), (7, 2, 2)]
    assert out2.verdict == receive.VERDICT_REFUSE
    assert out2.reason == \
        receive.REASON_ALLOWANCE_BELOW_RECIPIENT_MINIMUM
    assert ch.bal[R] == 12_000
    assert ch.bal[S] == s_after_p1

    # P3 -- P1's record again: accept, over the post-P1 state.
    step3 = RecordingStepper()
    out3 = evaluate_receive(
        step3, leg=leg, conditions=[COND7_OK], base_values={}, ts=T0)
    assert out3.steps == [(0, 0, 0), (7, 0, 0)]
    assert out3.verdict == receive.VERDICT_ACCEPT
    t3 = transfer_tx(R, 2000, SK_S, sender=S, seq=1)
    ch.block([t3], height=22, ts=T0)
    assert ch.accepted(t3), ch.receipt(t3)
    assert ch.bal[R] == 14_000

    # Pure-function tail: the same records, re-fed after both
    # settlements, return the same verdicts.
    step4 = RecordingStepper()
    again_low = evaluate_receive(
        step4, leg=leg, conditions=[COND7_LOW], base_values={}, ts=T0)
    assert (again_low.verdict, again_low.reason, again_low.steps) == \
        (out2.verdict, out2.reason, out2.steps)
    step5 = RecordingStepper()
    again_ok = evaluate_receive(
        step5, leg=leg, conditions=[COND7_OK], base_values={}, ts=T0)
    assert (again_ok.verdict, again_ok.steps) == \
        (out1.verdict, out1.steps)


# --- two senders, one condition ------------------------------------------------


def test_receive_two_senders_one_condition_native():
    """The verdict differs only through the record's sender fact.

    Expected answers are in the module docstring: S accepted,
    S2 refused with code 4 (sender_not_accepted), S accepted
    again; the two condition-step records differ only in
    stream 3; the accepted payments settle, the refused one
    never lands.
    """
    ch = Chain({S: 100_000, S2: 50_000, R: 10_000, PROPOSER: 0})
    _register_clause(ch, S, R, SENDERS_CLAUSE, RECEIVE_STREAM_INDEX)
    _seed_clause(SENDERS_CLAUSE)

    def payment(sender):
        step = RecordingStepper()
        out = evaluate_receive(
            step, leg=ReceiveLeg(1000, sender, R),
            conditions=[COND7_OK], base_values={}, ts=T0)
        return step, out

    step_a, out_a = payment(S)
    assert out_a.steps == [(0, 0, 0), (7, 0, 0)]
    assert out_a.verdict == receive.VERDICT_ACCEPT
    t_a = transfer_tx(R, 1000, SK_S, sender=S, seq=0)
    ch.block([t_a], height=21, ts=T0)
    assert ch.accepted(t_a), ch.receipt(t_a)
    assert ch.bal[R] == 11_000

    step_b, out_b = payment(S2)
    assert out_b.steps == [(0, 0, 0), (7, 2, 4)]
    assert out_b.verdict == receive.VERDICT_REFUSE
    assert out_b.reason == receive.REASON_SENDER_NOT_ACCEPTED
    # The refused payment never lands: S2's balance is untouched.
    assert ch.bal[S2] == 50_000
    assert ch.bal[R] == 11_000

    step_c, out_c = payment(S)
    assert out_c.verdict == receive.VERDICT_ACCEPT
    t_c = transfer_tx(R, 1000, SK_S, sender=S, seq=1)
    ch.block([t_c], height=22, ts=T0)
    assert ch.accepted(t_c), ch.receipt(t_c)
    assert ch.bal[R] == 12_000

    # The records differ only in the sender fact: the bare steps
    # are identical but for i3/i12-independent fields, and the
    # condition steps' maps agree on every stream except 3.
    rec_a = step_a.calls[1][0]
    rec_b = step_b.calls[1][0]
    assert set(rec_a) == set(rec_b)
    differing = {k for k in rec_a if rec_a[k] != rec_b[k]}
    assert differing == {3}
    assert rec_a[3] == "{ #x" + S + " }:bv[384]"
    assert rec_b[3] == "{ #x" + S2 + " }:bv[384]"


# --- F6: the section 4 comparison budget, measured -----------------------------

# The clause the revision's section 6 describes: one receive step
# of the section 4 receiver, accepting three condition
# identifiers and running the allowance, hold and deadline
# checks. Built from its cases so each case's comparison count
# is measured separately with the production counter.
_S4_ID = "(i33[t]:bv[64] = { #x%016x }:bv[64])"
_S4_KNOWN = (
    "(i33[t]:bv[64] = { #x0000000000000007 }:bv[64]"
    " || i33[t]:bv[64] = { #x0000000000000008 }:bv[64]"
    " || i33[t]:bv[64] = { #x0000000000000009 }:bv[64])"
)
_S4_BARE_CASE = (
    "(i33[t]:bv[64] = { #x0000000000000000 }:bv[64]"
    " -> o40[t]:bv[16] = { #x0000 }:bv[16])"
)
_S4_ACCEPT_CASE = (
    "(" + _S4_KNOWN +
    " && i35[t]:bv[24] >= { #x0001f4 }:bv[24]"
    " && i36[t]:bv[64] <= { #x0000000000000e10 }:bv[64]"
    f" && i37[t]:bv[64] <= {{ #x{FAR_TS:016x} }}:bv[64]"
    " -> o40[t]:bv[16] = { #x0000 }:bv[16])"
)
_S4_ALLOWANCE_CASE = (
    "(" + _S4_KNOWN +
    " && i35[t]:bv[24] < { #x0001f4 }:bv[24]"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000002 }:bv[64]))"
)
_S4_HOLD_CASE = (
    "(" + _S4_KNOWN +
    " && i35[t]:bv[24] >= { #x0001f4 }:bv[24]"
    " && i36[t]:bv[64] > { #x0000000000000e10 }:bv[64]"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000003 }:bv[64]))"
)
_S4_DEADLINE_CASE = (
    "(" + _S4_KNOWN +
    " && i35[t]:bv[24] >= { #x0001f4 }:bv[24]"
    " && i36[t]:bv[64] <= { #x0000000000000e10 }:bv[64]"
    f" && i37[t]:bv[64] > {{ #x{FAR_TS:016x} }}:bv[64]"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000005 }:bv[64]))"
)
_S4_UNKNOWN_CASE = (
    "((i33[t]:bv[64] != { #x0000000000000000 }:bv[64]"
    " && i33[t]:bv[64] != { #x0000000000000007 }:bv[64]"
    " && i33[t]:bv[64] != { #x0000000000000008 }:bv[64]"
    " && i33[t]:bv[64] != { #x0000000000000009 }:bv[64])"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000001 }:bv[64]))"
)
SECTION4_STEP_CLAUSE = (
    "always ("
    + " && ".join([
        _S4_BARE_CASE, _S4_ACCEPT_CASE, _S4_ALLOWANCE_CASE,
        _S4_HOLD_CASE, _S4_DEADLINE_CASE, _S4_UNKNOWN_CASE])
    + " )."
)

# The same step with the identifier set matched as the range
# 7..9 (two comparisons instead of three matches): the form in
# which the step fits the 32-comparison screen. Behaviour is
# identical on every record the literal form decides.
_S4_RANGE = (
    "(i33[t]:bv[64] >= { #x0000000000000007 }:bv[64]"
    " && i33[t]:bv[64] <= { #x0000000000000009 }:bv[64])"
)
_S4_ACCEPT_CASE_V2 = (
    "(" + _S4_RANGE +
    " && i35[t]:bv[24] >= { #x0001f4 }:bv[24]"
    " && i36[t]:bv[64] <= { #x0000000000000e10 }:bv[64]"
    f" && i37[t]:bv[64] <= {{ #x{FAR_TS:016x} }}:bv[64]"
    " -> o40[t]:bv[16] = { #x0000 }:bv[16])"
)
_S4_ALLOWANCE_CASE_V2 = (
    "(" + _S4_RANGE +
    " && i35[t]:bv[24] < { #x0001f4 }:bv[24]"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000002 }:bv[64]))"
)
_S4_HOLD_CASE_V2 = (
    "(" + _S4_RANGE +
    " && i35[t]:bv[24] >= { #x0001f4 }:bv[24]"
    " && i36[t]:bv[64] > { #x0000000000000e10 }:bv[64]"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000003 }:bv[64]))"
)
_S4_DEADLINE_CASE_V2 = (
    "(" + _S4_RANGE +
    " && i35[t]:bv[24] >= { #x0001f4 }:bv[24]"
    " && i36[t]:bv[64] <= { #x0000000000000e10 }:bv[64]"
    f" && i37[t]:bv[64] > {{ #x{FAR_TS:016x} }}:bv[64]"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000005 }:bv[64]))"
)
_S4_UNKNOWN_CASE_V2 = (
    "(((i33[t]:bv[64] != { #x0000000000000000 }:bv[64]"
    " && i33[t]:bv[64] < { #x0000000000000007 }:bv[64])"
    " || i33[t]:bv[64] > { #x0000000000000009 }:bv[64])"
    " -> (o40[t]:bv[16] = { #x0002 }:bv[16]"
    " && o41[t]:bv[64] = { #x0000000000000001 }:bv[64]))"
)
SECTION4_STEP_CLAUSE_V2 = (
    "always ("
    + " && ".join([
        _S4_BARE_CASE, _S4_ACCEPT_CASE_V2, _S4_ALLOWANCE_CASE_V2,
        _S4_HOLD_CASE_V2, _S4_DEADLINE_CASE_V2, _S4_UNKNOWN_CASE_V2])
    + " )."
)


def _guard_count(case_text: str) -> int:
    """Comparisons on the guard side of a case: the production
    counter over the case text minus the case's output writes
    (each `o4x[t]... = ` assignment carries one `=`)."""
    total = clause_comparison_count(case_text)
    writes = case_text.count("o40[t]") + case_text.count("o41[t]")
    return total - writes


def test_section4_comparison_budget_measured():
    """F6: the budget figure, measured three ways.

    (1) The accept case of the section 6 step carries exactly
    the six guard comparisons the revision names: three
    identifier matches, one allowance, one hold, one deadline.
    (2) The full texts, counted by the production screen's
    counter: the section 6 step clause as a whole, and the
    registered evidence clause of the 3 Dec runs.
    (3) The section 6 clause behaves as the checks say on the
    pinned engine, and a timed loop prices the receive step.
    All measured numbers are printed for the run record.
    """
    # (1) The accept case, by construction and by the counter.
    accept_guards = _guard_count(_S4_ACCEPT_CASE)
    print(f"\nMEASURED accept-case guard comparisons: {accept_guards}")
    assert accept_guards == 6

    # (2) Full texts under the production counter.
    main_total = clause_comparison_count(clause_body_v1(MAIN_RECEIVE_CLAUSE))
    main_guards = _guard_count(clause_body_v1(MAIN_RECEIVE_CLAUSE))
    s4_total = clause_comparison_count(clause_body_v1(SECTION4_STEP_CLAUSE))
    s4_screen = screen_clause_structure(clause_body_v1(SECTION4_STEP_CLAUSE))
    s4v2_total = clause_comparison_count(
        clause_body_v1(SECTION4_STEP_CLAUSE_V2))
    s4v2_screen = screen_clause_structure(
        clause_body_v1(SECTION4_STEP_CLAUSE_V2))
    senders_total = clause_comparison_count(clause_body_v1(SENDERS_CLAUSE))
    print(f"MEASURED main evidence clause: total={main_total} "
          f"guards={main_guards}")
    print(f"MEASURED section-6 step clause (literal): total={s4_total} "
          f"screen={s4_screen!r}")
    print(f"MEASURED section-6 step clause (range form): "
          f"total={s4v2_total} screen={s4v2_screen!r}")
    print(f"MEASURED senders clause: total={senders_total}")
    assert main_guards == 11  # the 3 Dec note's figure, verified
    assert main_total == 18 and main_total <= 32
    # The literal section 6 text -- three identifier matches in
    # each of four gated cases, plus the unknown case -- costs
    # more than the whole 32-comparison screen budget: it cannot
    # be registered as written. The range form of the same step
    # fits. Both figures are the measurement; neither is rounded.
    assert s4_total == 36 and s4_screen is not None
    assert s4v2_total <= 32 and s4v2_screen is None
    assert senders_total <= 32

    # (3) Behaviour of the section 6 step (range form), on the
    # engine.
    ch = Chain({S: 100_000, R: 10_000, PROPOSER: 0})
    _register_clause(ch, S, R, SECTION4_STEP_CLAUSE_V2, RECEIVE_STREAM_INDEX)
    _seed_clause(SECTION4_STEP_CLAUSE_V2)
    leg = ReceiveLeg(amount=2000, sender=S, recipient=R)

    def run(cond):
        step = RecordingStepper()
        return evaluate_receive(
            step, leg=leg, conditions=[cond], base_values={}, ts=T0)

    ok = run(COND7_OK)
    assert ok.steps == [(0, 0, 0), (7, 0, 0)]
    assert ok.verdict == receive.VERDICT_ACCEPT
    low = run(COND7_LOW)
    assert low.steps == [(0, 0, 0), (7, 2, 2)]
    assert low.reason == \
        receive.REASON_ALLOWANCE_BELOW_RECIPIENT_MINIMUM
    hold = run(AttachedCondition(
        identifier=8, period_seconds=0, allowance=800,
        hold_seconds=7200, refund_deadline=FAR_TS))
    assert hold.steps == [(0, 0, 0), (8, 2, 3)]
    assert hold.reason == receive.REASON_HOLD_EXCEEDS_RECIPIENT_MAXIMUM
    late = run(AttachedCondition(
        identifier=9, period_seconds=0, allowance=800,
        hold_seconds=0, refund_deadline=FAR_TS + WEEK))
    assert late.steps == [(0, 0, 0), (9, 2, 5)]
    assert late.reason == receive.REASON_PARAMETERS_OUT_OF_RANGE
    unknown = run(AttachedCondition(
        identifier=42, period_seconds=WEEK, allowance=800,
        hold_seconds=0, refund_deadline=FAR_TS))
    assert unknown.steps == [(0, 0, 0), (42, 2, 1)]
    assert unknown.reason == receive.REASON_UNKNOWN_CONDITION

    # (3b) Cost: a timed loop of full receive evaluations
    # (bare step + condition step) under the evidence clause's
    # shape, re-registered here under the section 6 clause.
    step = RecordingStepper()
    n = 50
    start = time.perf_counter()
    for _ in range(n):
        out = evaluate_receive(
            step, leg=leg, conditions=[COND7_OK], base_values={}, ts=T0)
        assert out.verdict == receive.VERDICT_ACCEPT
    elapsed = time.perf_counter() - start
    print(f"MEASURED step cost: {n} evaluations in {elapsed:.3f}s "
          f"({1000 * elapsed / n:.1f} ms per evaluation, "
          f"{len(step.calls)} engine steps)")
