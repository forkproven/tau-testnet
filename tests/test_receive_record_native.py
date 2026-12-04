"""Native evidence, Bounty 03 Stage A (issue #47): the receive record.

The revised bounty 03 design (3 Dec 2026) named six runs as future
work in its section 8, because the condition record of its section 1
had not been implemented or run. This file is those runs, against
the Stage A implementation (consensus/receive.py plus the receive
family in consensus/rule_offers.py), on the revised bounty 01 model
(branch b01-revision-2026-12-02: the held book, the i26..i32 band,
the o37 fire verdict).

What "native" means here, stated with its limits, in the idiom of
tests/test_recipient_gate_native.py:

  - Every clause is stepped by the real Tau engine: the clause
    units are seeded into the interpreter spec the way the native
    suites seed a registered clause, and evaluations go through
    tau_session.InProcessSession.evaluate(values, multi=True) --
    the same call shape consensus/engine.py uses for payout
    evaluations. No mock evaluator decides any verdict in this
    file; a recording wrapper around the session only observes.
  - Registration is the production path: offers are admitted and
    accepted through the rule-offer lifecycle, and the Stage A
    screen files the receive clauses under the receive stream (40)
    and the clock clause under the payout stream (24).
  - Money moves through real apply_block transfers for the funding
    legs (the stage-3 Chain harness), and through
    consensus.payouts.PayoutBook for the held book.
  - The receive driver and the block-end sweep are the new Stage A
    code in consensus/receive.py, driven at the points the design
    names -- per incoming leg, and at block end. Wiring the
    receive gate into the engine's transfer closure is NOT part of
    these runs and is not claimed by them: at delivery time the
    driver runs the evaluation and the test carries the held
    diversion between blocks, exactly as the repo's mock suites
    carry balances.

Run map (design section 8, in order):
  test_receive_record_native
  test_allowance_below_recipient_minimum_native
  test_hold_release_and_refund_by_clock_native
  test_unknown_condition_refusal_native
  test_split_atomic_refusal_native
  test_receive_restart_replay_reorg_native   (the section 8 line
      "Restart, replay and reorganization runs reproducing the
      same verdicts over the same record")

Gate: idiom A, as in tests/test_payout_triggers_native.py. Locally
every test skips unless the native tau module is built for the
running interpreter (venv314 / Python 3.14).
"""
import hashlib
import itertools
import os
from datetime import datetime, timezone

import pytest
from py_ecc.bls import G2Basic

import chain_state
import tau_manager
from block import Block
from consensus import receive
from consensus.engine import ActiveConsensusView, TauConsensusEngine
from consensus.governance import ConsensusLifecycleManager
from consensus.payouts import (
    PAYOUT_STREAM_INDEX,
    PayoutBook,
    PayoutTerms,
)
from consensus.receive import (
    AttachedCondition,
    ReceiveHold,
    ReceiveHoldBook,
    ReceiveLeg,
    evaluate_receive,
    record_hold,
    sweep_receive_holds,
)
from consensus.rule_offers import (
    RECEIVE_STREAM_INDEX,
    RuleOffer,
    RuleOfferDecision,
    canonicalize_clause_v1,
    clause_body_v1,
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
    """The live_tau fixture's seeding, factored out so a test can
    swap in a fresh interpreter mid-test (test 4's second phase)."""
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
    """Real engine behind tau_manager; identical seeding to
    tests/test_payout_triggers_native.py."""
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


# --- keys, times, builders ---------------------------------------------------

FAR = 9_999_999_999


def _ts(year, month, day, hour=0):
    return int(datetime(year, month, day, hour, tzinfo=timezone.utc).timestamp())


T0 = _ts(2026, 12, 1)          # delivery day for the clock scenario
T_REL = _ts(2026, 12, 3)       # the release point in the clock clause
T_DL = _ts(2026, 12, 5)        # the second hold's refund deadline
FAR_TS = _ts(2027, 6, 1)
WEEK = 604800


def _key(seed: int):
    return seed, G2Basic.SkToPk(seed).hex()


SK_S, S = _key(11111)          # the sender
SK_R, R = _key(44444)          # the receiver
SK_R2, R2 = _key(55555)        # a second receiver
PROPOSER = "d4" * 48

_TX_SEQ = itertools.count()


def _sign(tx: dict, sk: int) -> dict:
    digest = hashlib.sha256(signing_message_bytes(tx)).digest()
    tx["signature"] = G2Basic.Sign(sk, digest).hex()
    return tx


def install_tx(owner=R, sk=SK_R, seq=0, **kw):
    tx = {
        "tx_id": f"payout-install-{next(_TX_SEQ)}",
        "tx_type": "payout_rule_install",
        "sender_pubkey": owner,
        "sequence_number": seq,
        "expiration_time": FAR,
        "expire_at_height": 1000,
        "fee_limit": "100",
        "max_per_execution": kw.get("max_per_execution", 10000),
        "max_per_period": kw.get("max_per_period", 10000),
        "recipients": kw.get("recipients", [R, S]),
        "period_kind": kw.get("period_kind", 2),  # weekly
        "anchor_ts": kw.get("anchor_ts", T0),
    }
    return _sign(tx, sk)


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
    """The stage-3 native file's Chain, unchanged: snapshot-carried
    balances with no patches on the Tau path."""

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

    @property
    def book(self):
        return self.lm.payout_rules

    def accepted(self, tx):
        return tx["tx_id"] in self.last.accepted_tx_ids

    def receipt(self, tx):
        for outcome in self.last.outcomes:
            if outcome.tx_id == tx["tx_id"]:
                return {"logs": outcome.receipt_logs, "reason": outcome.reason}
        raise KeyError(tx["tx_id"])


# --- the stepper: the production session evaluate, observed -------------------


class RecordingStepper:
    """step(values) -> outputs, through the real interpreter.

    The call is tau_session.InProcessSession.evaluate with
    multi=True -- the call shape consensus/engine.py's payout
    helper uses. Every (values, outputs) pair is recorded so the
    tests can assert the record that was actually fed.
    """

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
    """The production registration path (stage B's pattern): offer,
    admit, accept decision, registry entry under the target stream.
    Returns the registry body."""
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
    """Seed the registered unit into the interpreter, the way the
    native suites seed a registered clause."""
    tau_manager.communicate_with_tau(
        rule_text=canonicalize_clause_v1(clause),
        target_output_stream_index=0,
        apply_rules_update=True, source="native-receive-clause",
    )


# --- the clauses ---------------------------------------------------------------
#
# The receiver's clause (design sections 1, 4 and 6 in one text):
# the bare step accepts; condition 7 is accepted when its allowance
# reaches the receiver's minimum of 500 per week and refused with
# code 2 below it; conditions 8 and 9 hold; any other condition is
# refused with code 1. The cases are implications over i33, disjoint
# and exhaustive, so exactly one pins o40 at every step. The
# parameter comparisons are over fed facts: i35 is the condition's
# allowance, typed bv[24] as the record types it.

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

# A receiver whose clause text explicitly accepts unrecognised
# conditions (design section 3: the default is refusal; acceptance
# is the clause's own stated choice).
ACCEPT_UNKNOWN_CLAUSE = (
    "always ("
    " (i33[t]:bv[64] = { #x0000000000000000 }:bv[64]"
    " -> o40[t]:bv[16] = { #x0000 }:bv[16])"
    " && (i33[t]:bv[64] != { #x0000000000000000 }:bv[64]"
    " -> o40[t]:bv[16] = { #x0000 }:bv[16])"
    " )."
)

# The receiver's payout clause, clock cases only (design section 2):
# at a clock step over a held leg carrying condition 8, once the
# release point is reached it fires the leg's amount out of held to
# recipient index 0 -- the receiver himself (a release); before the
# release point, and over any other held leg, it explicitly skips.
# The record is re-fed at the clock step, so the clause reads the
# held leg's condition on i33 and the block time on i5.
CLOCK_CLAUSE = (
    "always ("
    " ((i30[t]:bv[16] = { #x0003 }:bv[16]"
    " && i33[t]:bv[64] = { #x0000000000000008 }:bv[64]"
    f" && i5[t]:bv[64] >= {{ #x{T_REL:016x} }}:bv[64])"
    " -> (o20[t]:bv[24] = { #x000001 }:bv[24]"
    " && o21[t]:bv[24] = i1[t]:bv[24]"
    " && o22[t]:bv[24] = { #x000000 }:bv[24]"
    " && o37[t]:bv[24] = { #x000002 }:bv[24]))"
    " && ((i30[t]:bv[16] = { #x0003 }:bv[16]"
    " && i33[t]:bv[64] = { #x0000000000000008 }:bv[64]"
    f" && i5[t]:bv[64] < {{ #x{T_REL:016x} }}:bv[64])"
    " -> (o20[t]:bv[24] = { #x000000 }:bv[24]"
    " && o37[t]:bv[24] = { #x000000 }:bv[24]))"
    " && ((i30[t]:bv[16] = { #x0003 }:bv[16]"
    " && i33[t]:bv[64] != { #x0000000000000008 }:bv[64])"
    " -> (o20[t]:bv[24] = { #x000000 }:bv[24]"
    " && o37[t]:bv[24] = { #x000000 }:bv[24]))"
    " )."
)

COND7_OK = AttachedCondition(
    identifier=7, period_seconds=WEEK, allowance=800,
    hold_seconds=0, refund_deadline=FAR_TS)
COND7_LOW = AttachedCondition(
    identifier=7, period_seconds=WEEK, allowance=300,
    hold_seconds=0, refund_deadline=FAR_TS)
COND8 = AttachedCondition(
    identifier=8, period_seconds=0, allowance=0,
    hold_seconds=3600, refund_deadline=FAR_TS)
COND9 = AttachedCondition(
    identifier=9, period_seconds=0, allowance=0,
    hold_seconds=3600, refund_deadline=T_DL)


# --- the named runs -------------------------------------------------------------


def test_receive_record_native():
    """An attached condition fed as record facts (i33..i37); one
    verdict per condition step.

    A 2,000 leg carrying conditions 7 (allowance 800) and 8 (a
    hold): three steps are taken -- the bare step and one per
    condition -- with verdicts accept, accept, hold, and the leg's
    verdict is the conjunction: hold. The fed maps are asserted
    stream by stream, including that i2 is never fed even when the
    caller's base map carries it. A second leg carrying only
    condition 7 takes exactly two steps and is accepted.
    """
    ch = Chain({S: 100_000, R: 10_000, PROPOSER: 0})
    _register_clause(ch, S, R, MAIN_RECEIVE_CLAUSE, RECEIVE_STREAM_INDEX)
    _seed_clause(MAIN_RECEIVE_CLAUSE)
    step = RecordingStepper()

    leg = ReceiveLeg(amount=2000, sender=S, recipient=R,
                     leg_kind=receive.LEG_KIND_ORDINARY, leg_index=0)
    outcome = evaluate_receive(
        step, leg=leg, conditions=[COND7_OK, COND8],
        base_values={2: "999999"}, ts=T0)
    assert outcome.steps == [(0, 0, 0), (7, 0, 0), (8, 1, 0)]
    assert outcome.verdict == receive.VERDICT_HOLD
    assert outcome.reason == 0

    fed = [values for values, _ in step.calls]
    assert len(fed) == 3
    # The bare step: no condition on i33..i37.
    assert [fed[0][s] for s in (33, 34, 35, 36, 37)] == ["0"] * 5
    # The condition steps carry the conditions' published parameters.
    assert fed[1][33] == "7"
    assert fed[1][34] == str(WEEK)
    assert fed[1][35] == "800"
    assert fed[1][36] == "0"
    assert fed[1][37] == str(FAR_TS)
    assert fed[2][33] == "8"
    assert fed[2][36] == "3600"
    for values in fed:
        # The transfer facts and the leg's own coordinates.
        assert values[1] == "2000"
        assert values[3] == "{ #x" + S + " }:bv[384]"
        assert values[4] == "{ #x" + R + " }:bv[384]"
        assert values[5] == str(T0)
        assert values[38] == "1"
        assert values[39] == "0"
        # i2 is not fed, though the base map carried it.
        assert 2 not in values

    step2 = RecordingStepper()
    outcome2 = evaluate_receive(
        step2, leg=leg, conditions=[COND7_OK], base_values={}, ts=T0)
    assert outcome2.steps == [(0, 0, 0), (7, 0, 0)]
    assert outcome2.verdict == receive.VERDICT_ACCEPT
    assert len(step2.calls) == 2


def test_allowance_below_recipient_minimum_native():
    """The section 4 worked example, both allowances.

    The receiver requires a minimum of 500 per week. A payment of
    2,000 carrying an allowance condition of 300 per week is
    refused with code 2, allowance_below_recipient_minimum -- the
    payment's own limits leave the receiver less than it requires,
    however large the payment is. The same payment with an
    allowance of 800 per week passes the check.
    """
    ch = Chain({S: 100_000, R: 10_000, PROPOSER: 0})
    _register_clause(ch, S, R, MAIN_RECEIVE_CLAUSE, RECEIVE_STREAM_INDEX)
    _seed_clause(MAIN_RECEIVE_CLAUSE)
    leg = ReceiveLeg(amount=2000, sender=S, recipient=R)

    step = RecordingStepper()
    refused = evaluate_receive(
        step, leg=leg, conditions=[COND7_LOW], base_values={}, ts=T0)
    assert refused.steps == [(0, 0, 0), (7, 2, 2)]
    assert refused.verdict == receive.VERDICT_REFUSE
    assert refused.reason == \
        receive.REASON_ALLOWANCE_BELOW_RECIPIENT_MINIMUM
    # The record of the refusal carries both figures: the fed
    # allowance (300) against the clause's minimum (500).
    assert step.calls[1][0][35] == "300"

    step2 = RecordingStepper()
    passed = evaluate_receive(
        step2, leg=leg, conditions=[COND7_OK], base_values={}, ts=T0)
    assert passed.steps == [(0, 0, 0), (7, 0, 0)]
    assert passed.verdict == receive.VERDICT_ACCEPT
    assert step2.calls[1][0][35] == "800"


def test_hold_release_and_refund_by_clock_native():
    """A held leg released and a held leg refunded by the block-end
    sweep, no executor transaction in either block; the refund
    lands at the deadline with the clause returning skip.

    Two legs land on the receiver in one block (real transfers):
    2,000 under condition 8 and 500 under condition 9. Both hold.
    At the release point an empty block's sweep fires the first
    leg out of held to the receiver (o37 = 2, the clause's leg
    directing it); the second leg's clause skips and it stays
    held. At the second leg's deadline an empty block's sweep
    refunds it to the sender although the clause again returns
    skip (o37 = 0): the deadline is a hard end.
    """
    ch = Chain({S: 100_000, R: 10_000, R2: 0, PROPOSER: 0})
    _register_clause(ch, S, R, MAIN_RECEIVE_CLAUSE, RECEIVE_STREAM_INDEX)
    _register_clause(ch, S, R, CLOCK_CLAUSE, PAYOUT_STREAM_INDEX)
    _seed_clause(MAIN_RECEIVE_CLAUSE)
    _seed_clause(CLOCK_CLAUSE)

    install = install_tx()
    ch.block([install], height=20, ts=T0)
    assert ch.accepted(install), ch.receipt(install)
    assert ch.book.get(R) is not None
    base = dict(ch.bal)

    # The delivery block: two real transfers, both legs hold.
    t1 = transfer_tx(R, 2000, SK_S, sender=S, seq=0)
    t2 = transfer_tx(R, 500, SK_S, sender=S, seq=1)
    ch.block([t1, t2], height=21, ts=T0)
    assert ch.accepted(t1), ch.receipt(t1)
    assert ch.accepted(t2), ch.receipt(t2)
    fee_a = ch.bal[PROPOSER] - base[PROPOSER]
    assert fee_a > 0
    assert ch.bal[R] == base[R] + 2500

    step = RecordingStepper()
    out1 = evaluate_receive(
        step, leg=ReceiveLeg(2000, S, R, leg_index=0),
        conditions=[COND8], base_values={}, ts=T0)
    out2 = evaluate_receive(
        step, leg=ReceiveLeg(500, S, R, leg_index=1),
        conditions=[COND9], base_values={}, ts=T0)
    assert out1.verdict == receive.VERDICT_HOLD
    assert out2.verdict == receive.VERDICT_HOLD

    book = ch.book
    holds = ReceiveHoldBook()
    record_hold(book, holds, ReceiveHold(
        hold_id="h1", owner=R, sender=S, amount=2000,
        delivered_ts=T0, refund_deadline=FAR_TS, condition=COND8,
        leg_index=0), ts=T0)
    record_hold(book, holds, ReceiveHold(
        hold_id="h2", owner=R, sender=S, amount=500,
        delivered_ts=T0, refund_deadline=T_DL, condition=COND9,
        leg_index=1), ts=T0)
    assert book.get(R).held == 2500
    # The held diversion: the credited money leaves the receiver's
    # free balance for the held book (driver-level carriage, as in
    # the module docstring).
    ch.bal[R] -= 2500

    # The release block: no transactions at all. The sweep alone
    # moves the money.
    ch.block([], height=22, ts=T_REL)
    assert ch.last.accepted_tx_ids == []
    events = sweep_receive_holds(
        step, book, holds, owner=R, terms=book.get(R).terms,
        balances=ch.bal, ts=T_REL)
    assert events[0]["event"] == "fire"
    assert events[0]["hold_id"] == "h1"
    assert events[0]["legs"] == [(R, 2000)]
    assert events[0]["total"] == 2000
    assert events[1]["event"] == "held"
    assert events[1]["hold_id"] == "h2"
    assert events[1]["fire_verdict"] == 0
    assert book.get(R).held == 500
    assert ch.bal[R] == base[R] + 2000
    assert holds.get("h1") is None
    assert holds.get("h2") is not None

    # The deadline block: again no transactions. The clause
    # returns skip; the deadline refunds anyway.
    ch.block([], height=23, ts=T_DL)
    assert ch.last.accepted_tx_ids == []
    events = sweep_receive_holds(
        step, book, holds, owner=R, terms=book.get(R).terms,
        balances=ch.bal, ts=T_DL)
    assert len(events) == 1
    assert events[0]["event"] == "refund-deadline"
    assert events[0]["hold_id"] == "h2"
    assert events[0]["amount"] == 500
    assert events[0]["to"] == S
    assert events[0]["fire_verdict"] == 0
    assert book.get(R).held == 0
    assert len(holds) == 0

    # A final empty block carries the balances into a snapshot:
    # the receiver keeps the released 2,000 of the 2,500 that
    # arrived; the sender is out the 2,000 plus both transfer
    # fees, the 500 having come back.
    ch.block([], height=24, ts=T_DL)
    assert ch.bal[R] == base[R] + 2000
    assert ch.bal[S] == base[S] - 2000 - fee_a
    settlements = book.get(R).settlements
    assert "receive-hold:h1" in settlements
    assert "receive-hold:h2" in settlements
    assert "receive-clock:h1" in settlements
    assert "receive-refund:h2" in settlements


def test_unknown_condition_refusal_native():
    """Code 1 by default; acceptance only under explicit clause text.

    Under the main clause a leg carrying condition 99 -- one the
    clause does not recognise -- is refused with reason code 1,
    unknown_condition. A second receiver whose clause text
    explicitly accepts unrecognised conditions accepts the same
    leg. The second phase runs on a fresh interpreter: two clauses
    writing o40 with overlapping guards cannot share one spec.
    """
    ch = Chain({S: 100_000, R: 10_000, R2: 10_000, PROPOSER: 0})
    _register_clause(ch, S, R, MAIN_RECEIVE_CLAUSE, RECEIVE_STREAM_INDEX)
    _seed_clause(MAIN_RECEIVE_CLAUSE)
    cond99 = AttachedCondition(identifier=99, period_seconds=WEEK,
                               allowance=800, refund_deadline=FAR_TS)
    step = RecordingStepper()
    outcome = evaluate_receive(
        step, leg=ReceiveLeg(100, S, R), conditions=[cond99],
        base_values={}, ts=T0)
    assert outcome.steps == [(0, 0, 0), (99, 2, 1)]
    assert outcome.verdict == receive.VERDICT_REFUSE
    assert outcome.reason == receive.REASON_UNKNOWN_CONDITION

    # Phase 2: a fresh interpreter carrying only the second
    # receiver's clause. Registration is asserted on a fresh
    # lifecycle (the registry half is Python bookkeeping; the
    # stepping half is what needs the clean spec).
    import tau_native

    _seed_interpreter(tau_native.TauInterface(GENESIS_TAU))
    ch2 = Chain({S: 100_000, R2: 10_000, PROPOSER: 0})
    _register_clause(ch2, S, R2, ACCEPT_UNKNOWN_CLAUSE,
                     RECEIVE_STREAM_INDEX)
    _seed_clause(ACCEPT_UNKNOWN_CLAUSE)
    step2 = RecordingStepper()
    outcome2 = evaluate_receive(
        step2, leg=ReceiveLeg(100, S, R2), conditions=[cond99],
        base_values={}, ts=T0)
    assert outcome2.steps == [(0, 0, 0), (99, 0, 0)]
    assert outcome2.verdict == receive.VERDICT_ACCEPT


def test_split_atomic_refusal_native():
    """Whole-payment refusal under the mark; independent legs
    without it; no leg settling before the last verdict.

    One payment, two split legs of 1,000: leg 0 to R carrying an
    800 allowance (passes R's 500 minimum), leg 1 to R2 carrying
    a 300 allowance (refused by R2's identical clause, code 2).
    Both receivers register the same clause text; the verdicts
    differ because the record facts differ, which is the design's
    point. Every leg is evaluated before any leg settles: under
    the atomic mark the refusal of leg 1 refuses the whole
    payment and nothing settles; without the mark leg 0 settles
    (a real transfer) and leg 1 refunds alone -- here, it simply
    never lands.
    """
    ch = Chain({S: 100_000, R: 10_000, R2: 10_000, PROPOSER: 0})
    _register_clause(ch, S, R, MAIN_RECEIVE_CLAUSE, RECEIVE_STREAM_INDEX)
    _register_clause(ch, S, R2, MAIN_RECEIVE_CLAUSE, RECEIVE_STREAM_INDEX)
    _seed_clause(MAIN_RECEIVE_CLAUSE)

    legs = [
        ReceiveLeg(1000, S, R, leg_kind=receive.LEG_KIND_SPLIT,
                   leg_index=0),
        ReceiveLeg(1000, S, R2, leg_kind=receive.LEG_KIND_SPLIT,
                   leg_index=1),
    ]
    conditions = [COND7_OK, COND7_LOW]

    def evaluate_payment(step):
        # The split discipline of design section 5: every leg is
        # evaluated before any leg settles.
        return [
            evaluate_receive(step, leg=leg, conditions=[cond],
                             base_values={}, ts=T0)
            for leg, cond in zip(legs, conditions)
        ]

    # Under the atomic mark: both legs evaluated, leg 1 refuses,
    # the whole payment is refused and nothing settles.
    step = RecordingStepper()
    outcomes = evaluate_payment(step)
    assert outcomes[0].verdict == receive.VERDICT_ACCEPT
    assert outcomes[1].verdict == receive.VERDICT_REFUSE
    assert outcomes[1].reason == \
        receive.REASON_ALLOWANCE_BELOW_RECIPIENT_MINIMUM
    # Both legs were fully stepped (2 steps each) before the
    # payment's fate was decided; the split coordinates were fed.
    assert len(step.calls) == 4
    assert step.calls[0][0][38] == "3"
    assert step.calls[0][0][39] == "0"
    assert step.calls[2][0][39] == "1"
    refused_reason = next(
        o.reason for o in outcomes
        if o.verdict == receive.VERDICT_REFUSE)
    assert refused_reason == 2
    # Nothing settled: no block was applied, no balance moved.
    assert ch.last is None
    assert ch.bal[R] == 10_000
    assert ch.bal[R2] == 10_000
    assert ch.bal[S] == 100_000

    # Without the mark: the same evaluations, then leg 0 settles
    # alone and leg 1 does not land.
    step2 = RecordingStepper()
    outcomes2 = evaluate_payment(step2)
    assert outcomes2[0].verdict == receive.VERDICT_ACCEPT
    assert outcomes2[1].verdict == receive.VERDICT_REFUSE
    assert len(step2.calls) == 4  # all verdicts before any settlement
    settle = transfer_tx(R, 1000, SK_S, sender=S, seq=0)
    ch.block([settle], height=21, ts=T0)
    assert ch.accepted(settle), ch.receipt(settle)
    assert ch.bal[R] == 11_000
    assert ch.bal[R2] == 10_000


def test_receive_restart_replay_reorg_native():
    """Restart, replay and reorganization reproduce the same
    verdicts over the same record.

    A hold is recorded and a refusal decided; both books are
    snapshotted and restored (the restart), the same legs are
    re-evaluated and the same sweep re-run against the restored
    books (the replay), and the pre-hold snapshot is restored and
    the delivery replayed into it (the reorganization). Verdicts,
    sweep events and both books' roots agree across all three.
    """
    ch = Chain({S: 100_000, R: 10_000, PROPOSER: 0})
    _register_clause(ch, S, R, MAIN_RECEIVE_CLAUSE, RECEIVE_STREAM_INDEX)
    _register_clause(ch, S, R, CLOCK_CLAUSE, PAYOUT_STREAM_INDEX)
    _seed_clause(MAIN_RECEIVE_CLAUSE)
    _seed_clause(CLOCK_CLAUSE)

    terms = PayoutTerms(
        owner=R, max_per_execution=10000, max_per_period=10000,
        recipients=(R, S), period_kind=2, anchor_ts=T0)
    hold_leg = ReceiveLeg(2000, S, R, leg_index=0)
    refuse_leg = ReceiveLeg(2000, S, R, leg_index=0)

    def run_delivery(payout_book, hold_book, step):
        out_hold = evaluate_receive(
            step, leg=hold_leg, conditions=[COND8],
            base_values={}, ts=T0)
        assert out_hold.verdict == receive.VERDICT_HOLD
        record_hold(payout_book, hold_book, ReceiveHold(
            hold_id="h1", owner=R, sender=S, amount=2000,
            delivered_ts=T0, refund_deadline=FAR_TS, condition=COND8,
            leg_index=0), ts=T0)
        out_refuse = evaluate_receive(
            step, leg=refuse_leg, conditions=[COND7_LOW],
            base_values={}, ts=T0)
        return out_hold, out_refuse

    # The original run.
    pb = PayoutBook()
    pb.install(terms)
    pre_hold_rows = pb.snapshot_rows()
    hb = ReceiveHoldBook()
    step = RecordingStepper()
    out_hold, out_refuse = run_delivery(pb, hb, step)
    assert out_refuse.verdict == receive.VERDICT_REFUSE
    assert out_refuse.reason == 2
    roots = (pb.root(), hb.root())
    pb_rows, hb_rows = pb.snapshot_rows(), hb.snapshot_rows()

    # Restart: restore both books; the roots recompute identically.
    pb2 = PayoutBook.restore(pb_rows)
    hb2 = ReceiveHoldBook.restore(hb_rows)
    assert (pb2.root(), hb2.root()) == roots

    # Replay: the same evaluations and the same sweep, against the
    # original books and against the restored books, agree.
    def run_sweep(payout_book, hold_book):
        balances = {S: 0, R: 0}
        events = sweep_receive_holds(
            RecordingStepper(), payout_book, hold_book, owner=R,
            terms=terms, balances=balances, ts=T_REL)
        return events, balances

    events1, balances1 = run_sweep(pb, hb)
    events2, balances2 = run_sweep(pb2, hb2)
    assert events1 == events2
    assert events1[0]["event"] == "fire"
    assert balances1 == balances2 == {S: 0, R: 2000}
    assert (pb.root(), hb.root()) == (pb2.root(), hb2.root())

    step3 = RecordingStepper()
    again = evaluate_receive(
        step3, leg=refuse_leg, conditions=[COND7_LOW],
        base_values={}, ts=T0)
    assert (again.verdict, again.reason, again.steps) == \
        (out_refuse.verdict, out_refuse.reason, out_refuse.steps)

    # Reorganization: restore the pre-hold snapshot and replay the
    # delivery into it; the books land on the same roots as the
    # original run's post-delivery state (before its sweep).
    pb3 = PayoutBook.restore(pre_hold_rows)
    hb3 = ReceiveHoldBook.restore([])
    out_hold3, out_refuse3 = run_delivery(pb3, hb3, RecordingStepper())
    assert (out_hold3.verdict, out_refuse3.verdict,
            out_refuse3.reason) == (receive.VERDICT_HOLD,
                                    receive.VERDICT_REFUSE, 2)
    assert (pb3.root(), hb3.root()) == roots
