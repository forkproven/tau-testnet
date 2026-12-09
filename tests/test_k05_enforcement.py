"""K-05 ENFORCEMENT runs (Bounty 01): the cap as behaviour, not as
a design bound -- the treatment clHODL's PR #178 gives its 16-run
cap, at our 128 bound, on the pinned engine with the amendment
applied.

  E1  Saturation far beyond the cap (300 due rules): the sweep
      steps exactly 128 per block; the remainder is deferred, not
      skipped; every rule settles exactly once within three
      blocks; the cursor tracks the backlog and clears at the end.
  E2  The cursor survives a REAL cold restart mid-backlog: the
      book is written through db.py's own writer to a fresh
      SQLite database, the process state is dropped, the book is
      rebuilt by db.py's own loader + PayoutBook.restore, and the
      backlog drains exactly where it left off.
  W1  Wake deferral: the last owner in the order waits two extra
      blocks under a 300-rule backlog and still fires exactly
      once, for its own period; no owner fires twice.
  W2  The boundary case, stated with a measurement: a backlog
      that outlives its whole period -- the two deferred rules
      fire for the NEXT period; the missed period is skipped by
      the pre-existing period rule (a due point is the current
      period's, never caught up), not by the K-05 budget.
  F1  Clock-fee accounting, many accounts at once: 200 owners due
      in one block -- the block steps 128, charges NO fee to
      anyone (clock settlements are node-started and fee-free),
      and the only balance movements are the legs themselves.
      The bound is per block, not per owner: splitting rules
      across accounts dilutes nothing.
"""

import time

import config
import db as node_db
from consensus import periods
from consensus.payouts import (
    MAX_CLOCK_STEPS_PER_BLOCK,
    PayoutBook,
    clock_settlement_id,
)
from test_k05_sweep_budget import (
    FIRE_LEGS,
    SINK,
    _chain,
    _fires,
    _install_many,
    _saturated,
    _total_fires,
)
from test_payout_triggers import JAN1, WEEK

B = MAX_CLOCK_STEPS_PER_BLOCK
PROPOSER = "d4" * 48
TIMINGS = {}


def _settlements(ch, owner):
    state = ch.book.get(owner)
    return [] if state is None else list(state.settlements)


# E1 ------------------------------------------------------------------
def test_e1_saturation_300_defers_and_all_settle():
    ch, owners = _saturated(300)
    ch.block([], height=21, ts=JAN1)
    assert _total_fires(ch, owners) == B
    assert ch.book.sweep_cursor == owners[B - 1]
    ch.block([], height=22, ts=JAN1)
    assert _total_fires(ch, owners) == 2 * B
    assert ch.book.sweep_cursor == owners[2 * B - 1]
    ch.block([], height=23, ts=JAN1)
    assert _total_fires(ch, owners) == 300
    assert ch.book.sweep_cursor is None
    assert ch.bal[SINK] == 10 * 300
    for o in owners:
        state = ch.book.get(o)
        assert state.settlements == [
            clock_settlement_id(state.terms.rule_id, 0)]


# E2 ------------------------------------------------------------------
def test_e2_cursor_survives_a_real_db_restart_mid_backlog(tmp_path):
    ch, owners = _saturated(B + 2)
    ch.block([], height=21, ts=JAN1)
    cursor = ch.book.sweep_cursor
    assert cursor == owners[B - 1]
    root_at_cursor = ch.book.root()

    old_path = config.STRING_DB_PATH
    old_conn = node_db._db_conn
    try:
        config.STRING_DB_PATH = str(tmp_path / "node.db")
        node_db._db_conn = None
        node_db.init_db()
        node_db._write_payout_rows(
            {"rows": ch.book.snapshot_rows()})
        # The writer is a building block of the atomic canonical
        # save; the caller owns the commit, as in production.
        node_db._db_conn.commit()
        node_db._db_conn.close()
        node_db._db_conn = None
        # Cold restart: a fresh connection, the loader, restore.
        node_db.init_db()
        rows = node_db.load_payout_state()
        restored = PayoutBook.restore(rows)
    finally:
        try:
            if node_db._db_conn is not None:
                node_db._db_conn.close()
        except Exception:
            pass
        node_db._db_conn = old_conn
        config.STRING_DB_PATH = old_path

    assert restored.sweep_cursor == cursor
    assert restored.root() == root_at_cursor
    assert len(restored) == B + 2

    ch.lm.payout_rules = restored          # the restarted node
    ch.block([], height=22, ts=JAN1)
    assert _total_fires(ch, owners) == B + 2
    assert ch.book.sweep_cursor is None
    assert ch.bal[SINK] == 10 * (B + 2)


# W1 ------------------------------------------------------------------
def test_w1_deferred_wake_still_fires_exactly_once():
    ch, owners = _saturated(300)
    last = owners[-1]
    seen = []
    for height in (21, 22, 23):
        ch.block([], height=height, ts=JAN1)
        seen.append(_fires(ch, last))
    assert seen == [0, 0, 1]               # waited, then fired
    state = ch.book.get(last)
    assert state.settlements == [
        clock_settlement_id(state.terms.rule_id, 0)]
    for o in owners:                       # nobody fired twice
        assert _fires(ch, o) == 1
        assert len(_settlements(ch, o)) == 1


# W2 ------------------------------------------------------------------
def test_w2_backlog_outliving_the_period_measured():
    ch, owners = _saturated(B + 2)
    ch.block([], height=21, ts=JAN1)
    deferred = owners[B:]
    assert all(_fires(ch, o) == 0 for o in deferred)
    # No block lands for a week: the backlog outlives period 0.
    ch.block([], height=22, ts=JAN1 + WEEK + 60)
    for o in deferred:
        state = ch.book.get(o)
        # The deferred rules fire -- for period 1. Period 0's due
        # point is gone: the pre-existing period rule skips a
        # missed period and never catches up (book semantics,
        # test_clock_due_period_skips_missed_periods). K-05's
        # deferral is within the period; across the boundary the
        # older rule governs, and this run states it instead of
        # hiding it.
        assert state.fires == 1
        assert state.settlements == [
            clock_settlement_id(state.terms.rule_id, 1)]


# F1 ------------------------------------------------------------------
def test_f1_clock_steps_charge_no_fee_at_200_accounts():
    ch, owners = _saturated(200)
    assert ch.bal[PROPOSER] == 0
    t0 = time.perf_counter()
    ch.block([], height=21, ts=JAN1)
    TIMINGS["sweep_block_200_due"] = time.perf_counter() - t0
    stepped = [o for o in owners if _fires(ch, o) == 1]
    deferred = [o for o in owners if _fires(ch, o) == 0]
    assert len(stepped) == B and len(deferred) == 200 - B
    # The only movements are the legs: each stepped owner paid its
    # own 10; deferred owners paid nothing; the proposer (fee
    # beneficiary of this harness) received nothing -- a clock
    # step is node-started work and charges no one a fee.
    assert all(ch.bal[o] == 10_000 - 10 for o in stepped)
    assert all(ch.bal[o] == 10_000 for o in deferred)
    assert ch.bal[SINK] == 10 * B
    assert ch.bal[PROPOSER] == 0
    print(f"\nMEASURED sweep block (200 due, {B} stepped): "
          f"{TIMINGS['sweep_block_200_due']:.3f}s")
