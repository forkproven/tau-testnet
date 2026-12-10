"""K-05 amendment tests (Bounty 01): the bounded block-end clock sweep.

Design: DESIGN-B01-K05-AMENDMENT-DRAFT-2026-12-07.md. The sweep steps
at most MAX_CLOCK_STEPS_PER_BLOCK (128) due rules per block; the rest
are deferred -- never skipped -- in owner order, resuming after a
cursor that is part of the book's consensus state (root + snapshot
rows), so it survives restarts, snapshots and replays.

T1-T4, T6-T9 run here against the apply path (the test_payout_triggers
harness). T5 (two-node parity) runs on the live rig; T10 is the
no-regression suite run recorded with these results.
"""

from consensus import periods
from consensus.payouts import (
    MAX_CLOCK_STEPS_PER_BLOCK,
    PAYOUT_STREAM_INDEX,
    PayoutBook,
    clock_due_period,
    clock_settlement_id,
)
from test_payout_triggers import (
    JAN1,
    WEEK,
    Chain,
    _key,
    install_tx,
)

B = MAX_CLOCK_STEPS_PER_BLOCK

SK_SINK, SINK = _key(77777)
PROPOSER = "d4" * 48

FIRE_LEGS = {20: "1", 21: "10", 22: "0"}   # fire: pay 10 to recipient 0
# Explicit skip: the fire verdict lives on o37 (FIRE_VERDICT_STREAM);
# o37 = 0 declines the firing and the caller consumes the due point
# with a zero settlement (settle_clock_skip).
SKIP_LEGS = {20: "0", 21: "0", 22: "0", 37: "0"}


def _owners(n):
    return [_key(20_000 + i) for i in range(n)]  # (sk, pubkey) pairs


def _chain(n_owners):
    pairs = _owners(n_owners)
    balances = {pk: 10_000 for _, pk in pairs}
    balances[SINK] = 0
    balances[PROPOSER] = 0
    ch = Chain(balances)
    ch.legs = dict(FIRE_LEGS)
    return ch, pairs


def _install_many(ch, pairs, *, height, ts):
    txs = []
    for sk, pk in pairs:
        ch.lm.rule_offers.accepted_clauses[(pk, PAYOUT_STREAM_INDEX)] = (
            "always (o20[t] = 1)."
        )
        txs.append(install_tx(
            owner=pk, sk=sk, seq=0, recipients=[SINK],
            period_kind=periods.PERIOD_WEEK,
            extra={"due": True, "max_fires": 10},
        ))
    ch.block(txs, height=height, ts=ts)
    for tx in txs:
        assert ch.accepted(tx), ch.receipt(tx)
    return [pk for _, pk in pairs]


def _fires(ch, owner):
    state = ch.book.get(owner)
    return 0 if state is None else state.fires


def _total_fires(ch, owners):
    return sum(_fires(ch, o) for o in owners)


def _saturated(n, *, legs=None):
    """A chain with n weekly due rules, all due at JAN1 (period 0).

    Returns the owners in the book's canonical (sorted) order -- the
    order the sweep visits them.
    """
    ch, pairs = _chain(n)
    if legs is not None:
        ch.legs = dict(legs)
    _install_many(ch, pairs, height=20, ts=JAN1 - 3600)
    owners = ch.book.owners()
    assert _total_fires(ch, owners) == 0  # nothing due before the anchor
    return ch, owners


# T1: 130 due, budget 128 -- exactly 128 step, 2 stay due, cursor set.
def test_t1_saturation_defers_the_remainder():
    ch, owners = _saturated(B + 2)
    ch.block([], height=21, ts=JAN1)
    assert _total_fires(ch, owners) == B
    assert ch.bal[SINK] == 10 * B
    stepped = [o for o in owners if _fires(ch, o) == 1]
    deferred = [o for o in owners if _fires(ch, o) == 0]
    assert stepped == owners[:B]           # owner order, no reordering
    assert deferred == owners[B:]
    assert ch.book.sweep_cursor == owners[B - 1]
    for o in deferred:                     # deferred, not consumed
        assert clock_due_period(ch.book.get(o), JAN1) == 0


# T2: exactly 128 due -- all step in one block, cursor stays clear.
def test_t2_exact_budget_completes_and_clears_cursor():
    ch, owners = _saturated(B)
    ch.block([], height=21, ts=JAN1)
    assert _total_fires(ch, owners) == B
    assert ch.book.sweep_cursor is None


# T3: 129 due -- block 2 steps only the deferred rule; no refires.
def test_t3_next_block_resumes_after_cursor():
    ch, owners = _saturated(B + 1)
    ch.block([], height=21, ts=JAN1)
    assert _total_fires(ch, owners) == B
    assert ch.book.sweep_cursor == owners[B - 1]
    ch.block([], height=22, ts=JAN1)
    assert _total_fires(ch, owners) == B + 1
    assert _fires(ch, owners[B]) == 1
    assert all(_fires(ch, o) == 1 for o in owners)
    assert ch.book.sweep_cursor is None
    assert ch.bal[SINK] == 10 * (B + 1)


# T4: a deferred rule fires exactly once, in its own period, later.
def test_t4_deferred_rule_fires_once_in_its_own_period():
    ch, owners = _saturated(B + 1)
    ch.block([], height=21, ts=JAN1)
    ch.block([], height=22, ts=JAN1)
    deferred = owners[B]
    state = ch.book.get(deferred)
    rid = state.terms.rule_id
    assert state.settlements == [clock_settlement_id(rid, 0)]
    # Period 1 saturates too: the first B owners fire, the last one
    # is deferred by the same budget, and one more block settles it.
    ch.block([], height=23, ts=JAN1 + WEEK)
    assert _fires(ch, deferred) == 1
    assert ch.book.sweep_cursor == owners[B - 1]
    ch.block([], height=24, ts=JAN1 + WEEK)
    assert all(_fires(ch, o) == 2 for o in owners)
    state = ch.book.get(deferred)
    assert state.settlements == [
        clock_settlement_id(rid, 0), clock_settlement_id(rid, 1)]
    assert ch.book.sweep_cursor is None


# T6: restart mid-backlog -- the cursor rides the snapshot round trip.
def test_t6_cursor_survives_snapshot_restore_mid_backlog():
    ch, owners = _saturated(B + 2)
    ch.block([], height=21, ts=JAN1)
    cursor = ch.book.sweep_cursor
    assert cursor == owners[B - 1]
    root_at_cursor = ch.book.root()
    restored = PayoutBook.restore(ch.book.snapshot_rows())
    assert restored.sweep_cursor == cursor
    assert restored.root() == root_at_cursor
    ch.lm.payout_rules = restored          # the restart
    ch.block([], height=22, ts=JAN1)
    assert _total_fires(ch, owners) == B + 2
    assert ch.book.sweep_cursor is None


# T7: replay determinism -- two independent runs agree at every block.
def test_t7_two_independent_runs_agree():
    ch1, owners1 = _saturated(B + 2)
    ch2, owners2 = _saturated(B + 2)
    assert owners1 == owners2
    for height, ts in ((21, JAN1), (22, JAN1), (23, JAN1 + WEEK)):
        ch1.block([], height=height, ts=ts)
        ch2.block([], height=height, ts=ts)
        assert ch1.book.root() == ch2.book.root()
        assert ch1.bal == ch2.bal
        assert ch1.book.sweep_cursor == ch2.book.sweep_cursor
    # The offline recompute: a book restored from the snapshot rows
    # alone reproduces the head root.
    assert PayoutBook.restore(ch1.book.snapshot_rows()).root() \
        == ch1.book.root()


# T8: a skip verdict is a step too -- it consumes budget like a firing.
def test_t8_skip_verdicts_consume_budget():
    ch, owners = _saturated(B + 2, legs=SKIP_LEGS)
    ch.block([], height=21, ts=JAN1)
    consumed = [o for o in owners
                if ch.book.get(o).settlements]
    assert len(consumed) == B
    assert ch.book.sweep_cursor == owners[B - 1]
    assert _total_fires(ch, owners) == 0   # skips settle nothing
    ch.block([], height=22, ts=JAN1)
    assert all(ch.book.get(o).settlements for o in owners)
    assert ch.book.sweep_cursor is None
    assert ch.bal[SINK] == 0


# T9: the cursor's owner is removed mid-backlog -- the pass falls
# back to the full owner order and the deferred rules still step.
def test_t9_cursor_owner_removed_mid_backlog():
    ch, owners = _saturated(B + 2)
    ch.block([], height=21, ts=JAN1)
    cursor = ch.book.sweep_cursor
    assert cursor == owners[B - 1]
    assert ch.book.remove(cursor) is True
    ch.block([], height=22, ts=JAN1)
    assert _fires(ch, owners[B]) == 1
    assert _fires(ch, owners[B + 1]) == 1
    assert ch.book.get(cursor) is None
    assert ch.book.sweep_cursor is None
