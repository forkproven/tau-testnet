#!/usr/bin/env python3
"""Idle-wake live run: real SoleMiner + createblock + SQLite DB + apply
sweep on the integrated tree, empty mempool throughout. Tau evaluation
is scripted (legs fn) and eligibility/BLS are stubbed exactly as
tests/test_miner_retractable_wake.py does; everything else -- miner
gate, builder re-check, block seal, DB persistence, sweep -- is the
tree's own code. JSON to stdout."""
import json, os, sys, tempfile, time
TREE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tree")
sys.path.insert(0, TREE); os.chdir(TREE)
import chain_state, config, db, tau_manager
from commands import createblock
from consensus import bls, periods
from consensus.engine import TauConsensusEngine
from consensus.payouts import PAYOUT_STREAM_INDEX, PayoutTerms
from miner.service import SoleMiner

ALICE, BOB = "a" * 96, "b" * 96
out = {"loadavg_start": os.getloadavg()}
LEGS = {20: "1", 21: "5000", 22: "0", 37: "1"}
evals = {"n": 0}
def multi(**kw):
    vals = kw.get("input_stream_values") or {}
    marker = vals.get(3)
    if isinstance(marker, str) and marker.startswith("{ #x"):
        evals["n"] += 1
        return dict(LEGS)
    return {1: str(vals.get(1, "0")), 8: "0", 9: "0", 5: "1"}

def fresh_node(balance, anchor_offset=-3600):
    tmp = tempfile.mkdtemp(prefix="idle-node-")
    config.set_database_path(os.path.join(tmp, "node.sqlite"))
    if getattr(db, "_db_conn", None) is not None:
        db._db_conn.close(); db._db_conn = None
    db.init_db()
    chain_state.load_genesis("data/genesis.json")
    chain_state._lifecycle_manager.active_validators = {config.MINER_PUBKEY}
    chain_state._balances.clear(); chain_state._sequence_numbers.clear()
    chain_state._application_rules_state = ""
    chain_state._tau_engine_state_hash = ""
    chain_state._balances[ALICE] = balance
    chain_state._balances[BOB] = 0
    now = int(time.time())
    lm = chain_state._lifecycle_manager
    terms = PayoutTerms(owner=ALICE, max_per_execution=10000,
        max_per_period=10000, recipients=(BOB,),
        period_kind=periods.PERIOD_DAY, anchor_ts=now + anchor_offset,
        due=True, max_fires=1000)
    lm.payout_rules.install(terms, installed_ts=now)
    config.MINER_PRIVKEY = "1" * 64  # load_genesis reloads config
    lm.rule_offers.accepted_clauses[(ALICE, PAYOUT_STREAM_INDEX)] = \
        "always (o20[t] = 1)."
    return now

config.MINER_PRIVKEY = "1" * 64
tau_manager.communicate_with_tau = lambda **kw: "require_bls_sig"
tau_manager.communicate_with_tau_multi = multi
createblock._BLS_AVAILABLE = True
bls.verify = lambda *a, **k: True
TauConsensusEngine.query_eligibility = lambda self, *a, **k: True
tau_manager.tau_ready.set()

def head():
    return db.get_canonical_head_block()["header"]["block_number"]
def state():
    st = chain_state._lifecycle_manager.payout_rules.get(ALICE)
    return {"settlements": [s.split(":")[0] + ":" + s.rsplit(":", 1)[1]
                             for s in st.settlements],
            "records": len(st.records), "fires": st.fires,
            "alice": chain_state._balances.get(ALICE),
            "bob": chain_state._balances.get(BOB),
            "mempool": db.count_mempool_txs(), "head": head()}

# A. funded due rule, empty mempool, ordinary interval 3600 s (so only
#    the clock wake can seal): one wake block, rule fires in it.
fresh_node(10000); evals["n"] = 0
miner = SoleMiner(threshold=10, max_block_interval=3600.0)
t0 = time.time(); miner.try_mine()
out["A_funded_due"] = {"wall_s": round(time.time() - t0, 3),
                       "evals": evals["n"], **state()}
miner.try_mine()  # settled: no longer due
out["A_second_try"] = state()

# B. not due (anchor tomorrow): no block.
fresh_node(10000, anchor_offset=86400)
SoleMiner(threshold=10, max_block_interval=3600.0).try_mine()
out["B_not_due"] = state()

# C. builder re-check: wake_if_due with nothing due seals nothing;
#    with a due rule it seals (miner hint bypassed both ways).
fresh_node(10000, anchor_offset=86400)
r = createblock.create_block_from_mempool(wake_if_due=True)
out["C_builder_not_due"] = {"sealed": "block_hash" in r, **state()}
fresh_node(10000)
r = createblock.create_block_from_mempool(wake_if_due=True)
out["C_builder_due"] = {"sealed": "block_hash" in r, **state()}

# D. unfunded due rule, accelerated wake interval 5 s (throttle is
#    max_block_interval; default 30 s gate probed in E): poll
#    try_mine every 0.25 s for 11 s. Scan throttle is 2 s, so
#    without the wake throttle this would seal ~6 blocks.
fresh_node(100); evals["n"] = 0
miner = SoleMiner(threshold=10, max_block_interval=5.0)
sealed_at = []; last = head(); t0 = time.time()
while time.time() - t0 < 11.0:
    miner.try_mine()
    if head() != last:
        last = head(); sealed_at.append(round(time.time() - t0, 2))
    time.sleep(0.25)
out["D_unfunded_throttle_5s"] = {"poll_s": 11.0, "sealed_at_s": sealed_at,
    "blocks": len(sealed_at), "evals": evals["n"], **state()}

# E. default 30 s gate, exact: first wake seals, immediate retries
#    seal nothing; gate reopens only after the interval.
fresh_node(100); evals["n"] = 0
miner = SoleMiner(threshold=10, max_block_interval=30.0)
miner.try_mine(); first = state()
for _ in range(3):
    miner.try_mine()
out["E_default_30s"] = {"first": first, "after_3_immediate_retries": state(),
    "evals": evals["n"]}
miner._last_clock_wake = time.time() - 29.0
miner._last_clock_scan = 0.0
out["E_gate_at_29s"] = miner._clock_wake_allowed()
miner._last_clock_wake = time.time() - 31.0
miner._last_clock_scan = 0.0
out["E_gate_at_31s"] = miner._clock_wake_allowed()
# scan throttle: immediate second scan is refused
out["E_scan_throttle_immediate"] = miner._clock_wake_allowed()
out["loadavg_end"] = os.getloadavg()
print(json.dumps(out, indent=1, default=str))
