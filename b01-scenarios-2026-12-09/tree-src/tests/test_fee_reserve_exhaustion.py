"""Fee-reserve exhaustion (kioway-dev's evidence-gate item),
measured against our design.

Our design deliberately carries no per-holding fee reserve --
the mechanism kioway's text needs and lists as owed. The
reserves that can actually run dry here are (a) the owner's free
balance, which covers a firing's legs, and (b) the rule's held
balance, which covers a refund (verdict 2) firing. Both
exhaustions are measured on the production apply paths:

  R1  Clock firing, free balance short: the rule is due, its
      clause names a 500 leg, the owner holds 400. The step
      settles NOTHING -- no firing counted, no settlement
      recorded, balances and book root unchanged, the due point
      NOT consumed. The owner is topped up; the same due point
      then fires in full. Fail-closed, and recovery needs no
      repair: the reserve is the balance, and refilling it is
      the recovery.
  R2  Refund firing, held balance short: held holds 300, the
      clause's refund leg names 500. Nothing settles; held,
      balances and the due point are untouched. A refund leg of
      300 then settles out of held in the same period.
  R3  Submitted execution, free balance short: an execution
      whose legs exceed the owner's balance is not accepted
      and settles nothing.

The behaviour is the baseline engine's (the K-05 amendment does
not touch these paths; the T10 differential in
B01-K05-TESTS.md covers the claim).
"""

from consensus import periods
from consensus.payouts import HELD_LEG_INDEX, clock_due_period
from test_payout_triggers import (
    ALICE,
    BOB,
    CAROL,
    JAN1,
    NOW,
    PROPOSER,
    SK_ALICE,
    SK_CAROL,
    WEEK,
    Chain,
    transfer_tx,
)
from test_payouts_apply import execute_tx


def test_r1_clock_firing_with_the_balance_drained_settles_nothing():
    ch = Chain({ALICE: 400, BOB: 0, CAROL: 10_000, PROPOSER: 0})
    ch.install_rule(ALICE, SK_ALICE, height=20, ts=JAN1 - 3600,
                    recipients=[BOB], period_kind=periods.PERIOD_WEEK,
                    anchor_ts=JAN1,
                    extra={"due": True, "max_fires": 3})
    ch.legs = {20: "1", 21: "500", 22: "0"}
    root_after_install = ch.book.root()

    ch.block([], height=21, ts=JAN1)       # due, but 400 < 500
    state = ch.book.get(ALICE)
    assert state.fires == 0
    assert state.settlements == []
    assert state.total_spent == 0
    assert ch.bal[ALICE] == 400 and ch.bal[BOB] == 0
    assert ch.book.root() == root_after_install
    assert clock_due_period(state, JAN1) == 0   # still due

    top_up = transfer_tx(ALICE, 200, SK_CAROL, sender=CAROL, seq=0)
    ch.block([top_up], height=22, ts=JAN1)
    assert ch.accepted(top_up), ch.receipt(top_up)
    ch.block([], height=23, ts=JAN1)       # the same due point fires
    state = ch.book.get(ALICE)
    assert state.fires == 1
    assert ch.bal[BOB] == 500
    assert ch.bal[ALICE] == 400 + 200 - 500


def test_r2_refund_firing_with_the_held_balance_drained():
    ch = Chain({ALICE: 10_000, BOB: 0, CAROL: 0, PROPOSER: 0})
    ch.install_rule(ALICE, SK_ALICE, height=20, ts=JAN1 - 3600,
                    recipients=[BOB], period_kind=periods.PERIOD_WEEK,
                    anchor_ts=JAN1,
                    extra={"due": True, "max_fires": 5})
    # Period 0: the firing pays 300 into the rule's own held
    # balance (a held leg), the reserve a refund later draws on.
    ch.legs = {20: "1", 21: "300", 22: str(HELD_LEG_INDEX)}
    ch.block([], height=21, ts=JAN1)
    state = ch.book.get(ALICE)
    assert state.held == 300 and state.fires == 1
    assert ch.bal[ALICE] == 10_000 - 300

    # Period 1: the clause turns to a refund (verdict 2) of 500,
    # more than held covers. Nothing settles; nothing is consumed.
    ch.legs_fn = lambda vals: {20: "1", 21: "500", 22: "0",
                               37: "2"}
    ch.block([], height=22, ts=JAN1 + WEEK)
    state = ch.book.get(ALICE)
    assert state.held == 300 and state.fires == 1
    assert len(state.settlements) == 1     # only the period-0 firing
    assert ch.bal[BOB] == 0 and ch.bal[ALICE] == 10_000 - 300
    assert clock_due_period(state, JAN1 + WEEK) == 1

    # A refund leg the held balance does cover settles in the
    # same period, out of held; the free balance never moves.
    ch.legs_fn = lambda vals: {20: "1", 21: "300", 22: "0",
                               37: "2"}
    ch.block([], height=23, ts=JAN1 + WEEK)
    state = ch.book.get(ALICE)
    assert state.held == 0 and state.fires == 2
    assert ch.bal[BOB] == 300
    assert ch.bal[ALICE] == 10_000 - 300


def test_r3_submitted_execution_beyond_the_balance_settles_nothing():
    ch = Chain({ALICE: 400, BOB: 0, CAROL: 0, PROPOSER: 0})
    ch.install_rule(ALICE, SK_ALICE, height=20, recipients=[BOB])
    ch.legs_fn = lambda vals: {20: "1", 21: str(int(vals.get(1, 0))),
                               22: "0"}
    tx = execute_tx(settlement_id="too-big", gross=1000, seq=0)
    ch.block([tx], height=21, ts=NOW)
    assert not ch.accepted(tx)
    state = ch.book.get(ALICE)
    assert state.settlements == [] and state.total_spent == 0
    assert ch.bal[ALICE] == 400 and ch.bal[BOB] == 0
